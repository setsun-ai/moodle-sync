"""Tests for file lifecycle alignment with moodle-sync (KEEP_LOCAL=0, relocate, rclone, queue, dry-run, DB backup)."""

from pathlib import Path

from pypdf import PdfWriter

from moodle_sync import config, files, interactive, notify, runner, state as state_mod, storage
from moodle_sync.__main__ import main as cli_main
from moodle_sync.ai import classifier, config as ai_config, db as ai_db, filters, llm, service, telegram as ai_tg


def _make_pdf(path: Path, pages_text: list[str]) -> Path:
    from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

    writer = PdfWriter()
    for text in pages_text:
        page = writer.add_blank_page(width=595, height=842)
        if text:
            font = DictionaryObject({
                NameObject("/Type"): NameObject("/Font"),
                NameObject("/Subtype"): NameObject("/Type1"),
                NameObject("/BaseFont"): NameObject("/Helvetica"),
            })
            font_ref = writer._add_object(font)
            page[NameObject("/Resources")] = DictionaryObject({
                NameObject("/Font"): DictionaryObject({NameObject("/F1"): font_ref}),
            })
            safe = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)").replace("\n", " ")
            stream = DecodedStreamObject()
            stream.set_data(f"BT /F1 12 Tf 50 750 Td ({safe}) Tj ET".encode("latin-1", errors="replace"))
            page[NameObject("/Contents")] = writer._add_object(stream)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "wb") as fh:
        writer.write(fh)
    return path


class MockLLM:
    def __init__(self, reply: str = "## TL;DR\n- Punkt 1\n- Punkt 2\n\n## Rdzeń tematu\nTreść."):
        self.calls: list[llm.LLMRequest] = []
        self.reply = reply

    def complete(self, request: llm.LLMRequest) -> llm.LLMResponse:
        self.calls.append(request)
        cost = classifier.estimate_cost_usd(500, 200, request.model)
        return llm.LLMResponse(
            text=self.reply,
            usage=llm.LLMUsage(input_tokens=500, output_tokens=200, model=request.model, cost_usd=cost),
            stop_reason="end_turn",
        )


def _mock_telegram(monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "123:tok")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "42")
    events: list[tuple[str, dict]] = []
    counter = {"id": 200}

    class Resp:
        def __init__(self, body):
            self.status_code = 200
            self._body = body
            self.text = ""

        def json(self):
            return self._body

    def fake_post(url, json=None, data=None, files=None, **kwargs):
        method = url.rsplit("/", 1)[-1]
        if method == "sendMessage":
            counter["id"] += 1
            events.append((method, dict(json or {})))
            return Resp({"ok": True, "result": {"message_id": counter["id"]}})
        if method == "sendDocument":
            fname, fh = files["document"]
            body_bytes = fh.read()
            events.append((method, {**dict(data or {}), "_filename": fname, "_bytes": body_bytes}))
            return Resp({"ok": True, "result": {"message_id": counter["id"] + 1}})
        events.append((method, dict(json or data or {})))
        return Resp({"ok": True, "result": True})

    monkeypatch.setattr(notify.requests, "post", fake_post)
    monkeypatch.setattr(interactive.requests, "post", fake_post)
    monkeypatch.setattr(ai_tg.requests, "post", fake_post)
    return events


class TestKeepLocalZeroCacheAndRelocateFallback:
    def test_cached_pages_and_tabular_survive_keep_local_zero_and_clear_on_done_and_skip(self, tmp_path, monkeypatch):
        events = _mock_telegram(monkeypatch)
        monkeypatch.setenv("AI_MAX_PAGES", "4")
        dl = config.download_dir()
        pdf = _make_pdf(dl / "ML" / "Labs" / "lab1.pdf", [f"Lab page {i} instructions and metrics " * 5 for i in range(1, 7)])
        csv_file = dl / "ML" / "Labs" / "dataset.csv"
        csv_file.write_text("id,target\n1,0\n2,1\n3,0\n", encoding="utf-8")

        database = ai_db.AIDatabase()
        ingest = service.ingest_new_files([pdf], download_root=dl, db=database, file_ids={pdf.resolve(): "url:f1"})
        ai_tg.send_proposals(ingest, db=database)
        job = database.get_job(ingest.proposed[0].id)
        assert job.cached_pages_json != ""
        assert "dataset.csv" in job.cached_tabular_context
        assert "oversized" in job.warnings

        # Simulate KEEP_LOCAL=0: rclone move deletes BOTH pdf and sibling csv from local disk!
        pdf.unlink()
        csv_file.unlink()
        assert not pdf.exists() and not csv_file.exists()

        # Reply with page range works from SQLite cache and clears oversized fuse!
        reply = {
            "message_id": 700,
            "chat": {"id": 42},
            "text": "tylko strony 2-4",
            "reply_to_message": {"message_id": job.telegram_message_id},
        }
        assert ai_tg.handle_reply(reply, "42", db=database) is True
        updated = database.get_job(job.id)
        assert updated.page_range == "2-4"
        assert "oversized" not in updated.warnings

        # Approve -> LLM gets ONLY pages 2-4 AND still gets sibling dataset.csv tabular context!
        client = MockLLM()
        cq = {"id": "c1", "data": f"ai:w:{job.id}", "message": {"message_id": updated.telegram_message_id, "chat": {"id": 42}}}
        ai_tg.handle_callback(cq, "42", db=database, client=client, upload_to_cloud=False)
        assert len(client.calls) == 1
        assert "Lab page 2" in client.calls[0].user and "Lab page 4" in client.calls[0].user
        assert "Lab page 1 " not in client.calls[0].user
        assert "dataset.csv" in client.calls[0].user

        # Cache MUST be cleared after job reaches DONE (keeps DB & Drive backup small)
        finished = database.get_job(job.id)
        assert finished.status == ai_db.JobStatus.DONE
        assert finished.cached_pages_json == ""
        assert finished.cached_tabular_context == ""
        assert events

        # Also verify cache is cleared on SKIP
        pdf2 = _make_pdf(dl / "ML" / "Wyklady" / "lec2.pdf", ["Lecture 2 content " * 8])
        ingest2 = service.ingest_new_files([pdf2], download_root=dl, db=database)
        j2 = database.get_job(ingest2.proposed[0].id)
        assert j2.cached_pages_json != ""
        database.mark_skipped(j2.id, "user_skipped")
        j2_after = database.get_job(j2.id)
        assert j2_after.cached_pages_json == "" and j2_after.cached_tabular_context == ""

    def test_rclone_fallback_uses_relocated_path_from_state_json(self, tmp_path, monkeypatch):
        monkeypatch.setenv("RCLONE_REMOTE", "gdrive")
        monkeypatch.setenv("DRIVE_DEST", "Moodle")
        dl = config.download_dir()
        orig = _make_pdf(dl / "OldCourse" / "Other materials" / "lec.pdf", ["Relocated lecture content " * 6])
        cloud_copy = tmp_path / "cloud_backup_lec.pdf"
        cloud_copy.write_bytes(orig.read_bytes())

        database = ai_db.AIDatabase()
        ingest = service.ingest_new_files([orig], download_root=dl, db=database, file_ids={orig.resolve(): "url:reloc1"})
        job = ingest.proposed[0]

        # Clear cache + delete local file + simulate files.relocate() updating state.json path!
        with database._connect() as conn:
            conn.execute("UPDATE jobs SET cached_pages_json = '', cached_tabular_context = '' WHERE id = ?", (job.id,))
        orig.unlink()
        state_mod.save({"downloaded": {"url:reloc1": {"path": "NewCourse/Lectures/lec.pdf", "key": "k"}}})

        rclone_calls = []

        def fake_rclone(*args, quiet=False):
            rclone_calls.append(args)
            if args[0] == "copyto":
                Path(args[2]).write_bytes(cloud_copy.read_bytes())
                return 0
            return 0

        monkeypatch.setattr(storage, "rclone", fake_rclone)
        client = MockLLM()
        res = service.execute_job(job.id, classifier.AnalysisMode.NOTES, db=database, client=client)
        assert res.status == "done"
        assert any(c[0] == "copyto" and c[1] == "gdrive:Moodle/NewCourse/Lectures/lec.pdf" for c in rclone_calls)
        # Output placed under the relocated course folder!
        assert res.output_rel_path == "NewCourse/ai-notes/lec.ai.md"


class TestSafeSendDBCollisionAndImmediateCloudUpload:
    def test_collision_detected_via_db_after_keep_local_zero_and_immediate_upload_deletes_local(self, tmp_path, monkeypatch):
        events = _mock_telegram(monkeypatch)
        monkeypatch.setenv("RCLONE_REMOTE", "gdrive")
        monkeypatch.setenv("DRIVE_DEST", "Moodle")
        monkeypatch.setenv("KEEP_LOCAL", "0")
        monkeypatch.setattr(storage, "status", lambda: (True, "gdrive:Moodle"))

        uploaded = []

        def fake_rclone(*args, quiet=False):
            uploaded.append(args)
            if args[0] == "copyto":
                # Verify source file exists locally at upload time
                assert Path(args[1]).is_file()
                return 0
            return 0

        monkeypatch.setattr(storage, "rclone", fake_rclone)

        dl = config.download_dir()
        f1 = _make_pdf(dl / "ML" / "Lectures" / "intro.pdf", ["Lecture intro content version one " * 6])
        f2 = _make_pdf(dl / "ML" / "Labs" / "intro.pdf", ["Lab intro content version two different " * 6])

        database = ai_db.AIDatabase()
        ingest = service.ingest_new_files([f1, f2], download_root=dl, db=database)
        ai_tg.send_proposals(ingest, db=database)
        j1, j2 = ingest.proposed

        # Approve job 1 via bot/poll callback (upload_to_cloud=True):
        # sends attachment from temp first, uploads to Drive, deletes local copy because KEEP_LOCAL=0!
        client = MockLLM()
        cq1 = {"id": "u1", "data": f"ai:n:{j1.id}", "message": {"message_id": 201, "chat": {"id": 42}}}
        ai_tg.handle_callback(cq1, "42", db=database, client=client, upload_to_cloud=True)

        assert any(c[0] == "copyto" and c[2] == "gdrive:Moodle/ML/ai-notes/intro.ai.md" for c in uploaded)
        assert not (dl / "ML" / "ai-notes" / "intro.ai.md").exists()  # deleted locally after upload (KEEP_LOCAL=0)
        docs = [p for m, p in events if m == "sendDocument"]
        assert len(docs) == 1 and docs[0]["_filename"] == "intro.ai.md" and b"Punkt 1" in docs[0]["_bytes"]

        # Now approve job 2 (same filename 'intro.pdf' in same course, different SHA-256!):
        # Even though intro.ai.md no longer exists locally, DB collision check MUST give it a unique name!
        cq2 = {"id": "u2", "data": f"ai:n:{j2.id}", "message": {"message_id": 202, "chat": {"id": 42}}}
        ai_tg.handle_callback(cq2, "42", db=database, client=client, upload_to_cloud=True)
        j2_done = database.get_job(j2.id)
        assert j2_done.output_rel_path != "ML/ai-notes/intro.ai.md"
        assert j2_done.output_rel_path.startswith("ML/ai-notes/intro-")
        assert j2_done.output_rel_path.endswith(".ai.md")
        assert any(c[0] == "copyto" and c[2] == f"gdrive:Moodle/{j2_done.output_rel_path}" for c in uploaded)
        assert not (dl / j2_done.output_rel_path).exists()


class TestQueueSafetyAndDryRunKeepLocalZero:
    def test_files_queue_only_records_when_ai_enabled_and_enabling_clears_stale(self, tmp_path, monkeypatch):
        # Download with AI disabled -> queue stays empty
        dl = config.download_dir()
        course = [{"id": 10, "fullname": "Algorithms"}]
        f_rec = {
            "id": "url:https://m.example/1/a.pdf",
            "course_id": 10, "course_name": "Algorithms", "section_name": "Lectures",
            "module_id": 1, "modname": "resource", "module_name": "W1", "filepath": "/",
            "filename": "a.pdf", "fileurl": "https://m.example/1/a.pdf", "filesize": 10, "timemodified": 1_700_000_000,
        }
        monkeypatch.setattr(files.moodle, "my_courses", lambda: course)
        monkeypatch.setattr(files, "collect_files", lambda c: [f_rec])
        monkeypatch.setattr(files, "submitted_files", lambda c, s: [])
        monkeypatch.setattr(files, "download_file", lambda f, dest: (dest.parent.mkdir(parents=True, exist_ok=True), dest.write_bytes(b"1234567890")) and 10)

        assert files.run() == 0
        assert state_mod.load().get("ai_pending_files") in (None, [])

        # Enable AI -> downloads are queued per-file; re-enabling after stale queue clears old entries
        state_mod.save({**state_mod.load(), "ai_pending_files": [{"id": "old", "path": "Old/stale.pdf"}]})
        ai_config.set_enabled(True)
        assert state_mod.load().get("ai_pending_files") == []

        f_rec2 = {**f_rec, "id": "url:https://m.example/2/b.pdf", "filename": "b.pdf"}
        monkeypatch.setattr(files, "collect_files", lambda c: [f_rec, f_rec2])
        assert files.run() == 0
        assert state_mod.load().get("ai_pending_files") == [
            {"id": "url:https://m.example/2/b.pdf", "path": "Algorithms/Lectures/b.pdf"}
        ]
        # Second download with 0 new files MUST NOT wipe pending queue before step_ai runs!
        assert files.run() == 0
        assert len(state_mod.load().get("ai_pending_files")) == 1
        assert dl.exists()

    def test_dry_run_works_on_empty_download_dir_using_state_json_without_downloads(self, tmp_path, monkeypatch, capsys):
        monkeypatch.setenv("AI_COURSE_BLACKLIST", "BHP")
        monkeypatch.setattr("requests.post", lambda *a, **k: (_ for _ in ()).throw(AssertionError("no HTTP POST")))
        monkeypatch.setattr("requests.get", lambda *a, **k: (_ for _ in ()).throw(AssertionError("no HTTP GET")))
        # DOWNLOAD_DIR does not exist / is empty (KEEP_LOCAL=0)
        assert not config.download_dir().exists()
        state_mod.save({
            "downloaded": {
                "f1": {"path": "ML/Lectures/wyklad_01.pdf", "ts": 1},
                "f2": {"path": "ML/Labs/data.csv", "ts": 2},
                "f3": {"path": "BHP/Lectures/instrukcja.pdf", "ts": 3},
                "f4": {"path": "ML/Submitted work/hw1/moje.pdf", "ts": 4},
                "f5": {"path": "ML/ai-notes/wyklad_01.ai.md", "ts": 5},
            }
        })

        assert cli_main(["ai", "scan", "--dry-run"]) == 0
        out = capsys.readouterr().out
        assert "state.json" in out
        assert "[CANDIDATE]" in out and "wyklad_01.pdf" in out
        assert "[AUTO_SKIP]" in out and "data.csv" in out
        assert "[COURSE_FILTERED]" in out and "instrukcja.pdf" in out
        assert not config.AI_DB_FILE.exists()

    def test_dry_run_falls_back_to_rclone_lsf_when_both_dir_and_state_empty(self, tmp_path, monkeypatch, capsys):
        monkeypatch.setenv("RCLONE_REMOTE", "gdrive")
        monkeypatch.setattr(storage, "remote_files", lambda: {"ML/Lectures/slides.pptx", "ML/archive.zip"})
        assert cli_main(["ai", "scan", "--dry-run"]) == 0
        out = capsys.readouterr().out
        assert "rclone" in out.lower()
        assert "slides.pptx" in out and "archive.zip" in out


class TestSQLiteBackupAndRestore:
    def test_backup_and_restore_preserves_ai_state_db_and_budget(self, tmp_path, monkeypatch):
        monkeypatch.setenv("RCLONE_REMOTE", "gdrive")
        monkeypatch.setenv("STATE_BACKUP_DEST", "_moodle_sync")
        monkeypatch.setattr(storage, "status", lambda: (True, "gdrive:Moodle"))
        cloud_store: dict[str, bytes] = {}

        def fake_rclone(*args, quiet=False):
            if args[0] == "copyto":
                src, dst = args[1], args[2]
                if dst.startswith("gdrive:"):
                    cloud_store[dst] = Path(src).read_bytes()
                    return 0
                if src in cloud_store:
                    Path(dst).write_bytes(cloud_store[src])
                    return 0
                return 3
            return 0

        monkeypatch.setattr(storage, "rclone", fake_rclone)
        state_mod.save({"downloaded": {}})
        database = ai_db.AIDatabase()
        job, _ = database.upsert_discovered(
            sha256="keepme", source_path="/tmp/a.pdf", course_name="ML", filename="a.pdf",
            status=ai_db.JobStatus.DONE, detected_mode="notes", selected_model="light",
        )
        database.record_usage(job.id, "claude-haiku-4-5", 1000, 500, 0.42)

        storage.backup_state()
        assert "gdrive:_moodle_sync/ai_state.db" in cloud_store

        # Wipe local files and restore from cloud backup
        config.STATE_FILE.unlink()
        config.AI_DB_FILE.unlink()
        assert storage.restore(force=False) == 0
        restored_db = ai_db.AIDatabase()
        assert restored_db.get_by_sha256("keepme") is not None
        assert restored_db.total_spent_usd() == 0.42
        assert runner.run_ai_step() == 2  # still disabled by default


class TestCourseNameInference:
    def test_cli_dry_run_dir_uses_first_subdir_as_course_name_not_root_dir(self, tmp_path, monkeypatch, capsys):
        """Regression: `ai scan --dry-run --dir /tmp/test_ai` with /tmp/test_ai/angielski/file.pdf."""
        monkeypatch.setenv("AI_COURSE_WHITELIST", "angielski")
        scan_root = tmp_path / "test_ai"
        _make_pdf(
            scan_root / "angielski" / "Describing_Graphs_Trends_Charts_C1 (SV).pdf",
            ["Complete the gaps with C1 vocabulary describing upward trends and charts. " * 4],
        )
        assert cli_main(["ai", "scan", "--dry-run", "--dir", str(scan_root)]) == 0
        out = capsys.readouterr().out
        assert "[PROPOSE] angielski / Describing_Graphs_Trends_Charts_C1 (SV).pdf" in out
        assert "course_not_whitelisted" not in out
        assert "test_ai /" not in out

    def test_cli_dry_run_dir_nested_subfolder_uses_first_segment_under_root(self, tmp_path, monkeypatch, capsys):
        monkeypatch.setenv("AI_COURSE_WHITELIST", "Jezyk angielski II")
        scan_root = tmp_path / "test_ai"
        _make_pdf(
            scan_root / "Jezyk angielski II" / "Cwiczenia" / "Tydzien 1" / "unit5.pdf",
            ["Complete the gaps and role card discussion questions for C1 students. " * 4],
        )
        assert cli_main(["ai", "scan", "--dry-run", "--dir", str(scan_root)]) == 0
        out = capsys.readouterr().out
        assert "[PROPOSE] Jezyk angielski II / unit5.pdf" in out
        assert "Cwiczenia /" not in out
        assert "Tydzien 1 /" not in out
        assert "test_ai /" not in out

    def test_flat_folder_file_directly_in_root_uses_predictable_fallback(self, tmp_path, capsys):
        scan_root = tmp_path / "flat_dir"
        pdf = _make_pdf(scan_root / "notes.pdf", ["Linear algebra eigenvalues and eigenvectors explanation " * 4])
        assert filters.infer_course_name(pdf, scan_root) == "General"
        assert filters.infer_course_name("notes.pdf") == "General"
        assert cli_main(["ai", "scan", "--dry-run", "--dir", str(scan_root)]) == 0
        out = capsys.readouterr().out
        assert "[PROPOSE] General / notes.pdf" in out

    def test_unified_course_inference_across_semester_and_relative_paths(self, tmp_path):
        root = tmp_path / "downloads"
        assert filters.infer_course_name(root / "angielski" / "a.pdf", root) == "angielski"
        assert filters.infer_course_name(root / "Jezyk angielski II" / "Cwiczenia" / "a.pdf", root) == "Jezyk angielski II"
        assert filters.infer_course_name(root / "Semester 2" / "Jezyk angielski II" / "Cwiczenia" / "a.pdf", root) == "Jezyk angielski II"
        assert filters.infer_course_name(root / "Semestr 3" / "Statystyka" / "a.pdf", root) == "Statystyka"
        assert filters.infer_course_name("ML/Lectures/w1.pdf") == "ML"
        assert filters.infer_course_name("Semester 2/ML/Lectures/w1.pdf") == "ML"
        assert filters.infer_course_name("flat_file.pdf") == "General"
