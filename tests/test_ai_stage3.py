"""Stage 3 tests: Telegram HITL cards, <=64B buttons, Reply refinement, polling idempotency, .ai.md delivery, and sync integration."""

from pathlib import Path
from types import SimpleNamespace

from pypdf import PdfWriter

from moodle_sync import config, files, interactive, notify, runner, state as state_mod
from moodle_sync.__main__ import main as cli_main
from moodle_sync.ai import classifier, config as ai_config, db as ai_db, llm, service, telegram as ai_tg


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


class MockLLMClient:
    def __init__(self, reply: str | None = None):
        self.calls: list[llm.LLMRequest] = []
        self.reply = reply or (
            "## TL;DR\n"
            "- Regresja liniowa minimalizuje błąd średniokwadratowy.\n"
            "- Wymaga liniowej zależności i braku współliniowości.\n"
            "- Regularyzacja L2 ogranicza wariancję wag.\n"
            "- Zawsze waliduj na zbiorze testowym.\n"
            "- Uważaj na wartości odstające.\n\n"
            "## Rdzeń tematu\nSzczegółowe opracowanie w stylu light transparent."
        )

    def complete(self, request: llm.LLMRequest) -> llm.LLMResponse:
        self.calls.append(request)
        cost = classifier.estimate_cost_usd(800, 350, request.model)
        return llm.LLMResponse(
            text=self.reply,
            usage=llm.LLMUsage(input_tokens=800, output_tokens=350, model=request.model, cost_usd=cost),
            stop_reason="end_turn",
        )


def _mock_telegram(monkeypatch):
    """Capture all Telegram sendMessage/editMessageText/sendDocument/answerCallbackQuery calls."""
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "123456:fake_token")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "42")
    events: list[tuple[str, dict]] = []
    msg_counter = {"id": 100}

    class Resp:
        def __init__(self, body: dict):
            self.status_code = 200
            self._body = body
            self.text = ""

        def json(self):
            return self._body

    def fake_post(url, json=None, data=None, files=None, **kwargs):
        method = url.rsplit("/", 1)[-1]
        if method == "sendMessage":
            msg_counter["id"] += 1
            events.append((method, dict(json or {})))
            return Resp({"ok": True, "result": {"message_id": msg_counter["id"]}})
        if method == "sendDocument":
            doc_name = files["document"][0] if files and "document" in files else ""
            events.append((method, {**dict(data or {}), "_filename": doc_name}))
            return Resp({"ok": True, "result": {"message_id": msg_counter["id"] + 1}})
        events.append((method, dict(json or data or {})))
        return Resp({"ok": True, "result": True})

    monkeypatch.setattr(notify.requests, "post", fake_post)
    monkeypatch.setattr(interactive.requests, "post", fake_post)
    monkeypatch.setattr(ai_tg.requests, "post", fake_post)
    return events


class TestProposalCardsAndButtons:
    def test_anti_spam_groups_multiple_candidates_and_skips_junk(self, tmp_path, monkeypatch):
        events = _mock_telegram(monkeypatch)
        dl = config.download_dir()
        f1 = _make_pdf(dl / "ML" / "Wyklady" / "lec1.pdf", ["Linear regression details and theory " * 6])
        f2 = _make_pdf(dl / "ML" / "Wyklady" / "lec2.pdf", ["Logistic regression and cross entropy " * 6])
        f_dup = _make_pdf(dl / "ML" / "Wyklady" / "lec1 (2).pdf", ["Linear regression details and theory " * 6])
        f_zip = dl / "ML" / "Wyklady" / "archive.zip"
        f_zip.write_bytes(b"PK\x03\x04")

        database = ai_db.AIDatabase()
        ingest = service.ingest_new_files([f1, f2, f_dup, f_zip], download_root=dl, db=database)
        assert len(ingest.proposed) == 2
        assert ingest.duplicates == 1
        assert ingest.auto_skipped == 1

        sent_count = ai_tg.send_proposals(ingest, db=database)
        assert sent_count == 2
        send_msgs = [payload for method, payload in events if method == "sendMessage"]
        # 1 grouped summary header + 2 proposal cards
        assert len(send_msgs) == 3
        assert "2" in send_msgs[0]["text"]

        # Verify every callback_data fits strictly within Telegram's 64-byte limit
        for card in send_msgs[1:]:
            rows = card["reply_markup"]["inline_keyboard"]
            for row in rows:
                for btn in row:
                    assert len(btn["callback_data"].encode("utf-8")) <= 64
                    assert btn["callback_data"].startswith("ai:")

        # Verify telegram_message_id stored for Reply lookup
        j1 = database.get_job(ingest.proposed[0].id)
        assert j1.telegram_message_id is not None

    def test_zero_candidates_sends_nothing(self, tmp_path, monkeypatch):
        events = _mock_telegram(monkeypatch)
        dl = config.download_dir()
        dl.mkdir(parents=True, exist_ok=True)
        junk = dl / "ML" / "data.csv"
        junk.parent.mkdir(parents=True, exist_ok=True)
        junk.write_text("a,b\n1,2\n", encoding="utf-8")

        database = ai_db.AIDatabase()
        ingest = service.ingest_new_files([junk], download_root=dl, db=database)
        assert ai_tg.send_proposals(ingest, db=database) == 0
        assert events == []


class TestApprovalReplyAndIdempotency:
    def test_button_approval_runs_llm_saves_ai_md_sends_tldr_and_attachment_and_is_idempotent(self, tmp_path, monkeypatch):
        events = _mock_telegram(monkeypatch)
        dl = config.download_dir()
        src = _make_pdf(dl / "ML" / "Wyklady" / "wyklad_01.pdf", ["Gradient descent and linear models " * 6])
        original_bytes = src.read_bytes()

        database = ai_db.AIDatabase()
        ingest = service.ingest_new_files([src], download_root=dl, db=database)
        ai_tg.send_proposals(ingest, db=database)
        job = database.get_job(ingest.proposed[0].id)

        client = MockLLMClient()
        cq = {"id": "cb1", "data": f"ai:n:{job.id}", "message": {"message_id": job.telegram_message_id, "chat": {"id": 42}}}
        assert ai_tg.handle_callback(cq, "42", db=database, client=client) is True
        assert len(client.calls) == 1

        # Original file untouched
        assert src.read_bytes() == original_bytes

        # Output written to <course>/ai-notes/<stem>.ai.md
        out_file = dl / "ML" / "ai-notes" / "wyklad_01.ai.md"
        assert out_file.exists()
        assert "Regresja liniowa" in out_file.read_text(encoding="utf-8")

        # Telegram received TL;DR message + .ai.md document attachment
        docs = [payload for method, payload in events if method == "sendDocument"]
        assert len(docs) == 1 and docs[0]["_filename"] == "wyklad_01.ai.md"
        texts = [payload["text"] for method, payload in events if method == "sendMessage"]
        assert any("TL;DR" in t and "Regresja liniowa" in t for t in texts)

        # Duplicate click MUST NOT call LLM API a second time (idempotency!)
        events.clear()
        assert ai_tg.handle_callback(cq, "42", db=database, client=client) is True
        assert len(client.calls) == 1

    def test_oversized_file_blocked_until_reply_narrows_page_range(self, tmp_path, monkeypatch):
        events = _mock_telegram(monkeypatch)
        monkeypatch.setenv("AI_MAX_PAGES", "5")
        dl = config.download_dir()
        book = _make_pdf(dl / "ML" / "Wyklady" / "textbook.pdf", [f"Chapter page {i} detailed math " * 5 for i in range(1, 13)])

        database = ai_db.AIDatabase()
        ingest = service.ingest_new_files([book], download_root=dl, db=database)
        ai_tg.send_proposals(ingest, db=database)
        job = database.get_job(ingest.proposed[0].id)
        assert "oversized" in job.warnings

        # Tapping Notes directly must NOT call LLM API
        client = MockLLMClient()
        cq = {"id": "cb2", "data": f"ai:n:{job.id}", "message": {"message_id": job.telegram_message_id, "chat": {"id": 42}}}
        ai_tg.handle_callback(cq, "42", db=database, client=client)
        assert len(client.calls) == 0
        assert database.get_job(job.id).status == ai_db.JobStatus.PROPOSED

        # Now user Replies with page range "tylko strony 3-6" -> clears oversized fuse!
        reply_msg = {
            "message_id": 500,
            "chat": {"id": 42},
            "text": "tylko strony 3-6, skup się na wzorach",
            "reply_to_message": {"message_id": job.telegram_message_id},
        }
        assert ai_tg.handle_reply(reply_msg, "42", db=database) is True
        updated = database.get_job(job.id)
        assert updated.page_range == "3-6"
        assert "wzorach" in updated.custom_instruction
        assert "oversized" not in updated.warnings

        # Now approving succeeds and sends ONLY pages 3-6 to LLM!
        ai_tg.handle_callback(cq, "42", db=database, client=client)
        assert len(client.calls) == 1
        assert "Chapter page 3" in client.calls[0].user
        assert "Chapter page 6" in client.calls[0].user
        assert "Chapter page 1 " not in client.calls[0].user
        assert "Chapter page 10" not in client.calls[0].user
        assert events  # messages sent

    def test_budget_limit_blocks_execution_and_notifies_telegram(self, tmp_path, monkeypatch):
        events = _mock_telegram(monkeypatch)
        monkeypatch.setenv("AI_BUDGET_USD", "0.0001")
        dl = config.download_dir()
        src = _make_pdf(dl / "ML" / "Wyklady" / "lec.pdf", ["Lots of machine learning text " * 10])
        database = ai_db.AIDatabase()
        ingest = service.ingest_new_files([src], download_root=dl, db=database)
        ai_tg.send_proposals(ingest, db=database)
        job = database.get_job(ingest.proposed[0].id)

        client = MockLLMClient()
        cq = {"id": "cb3", "data": f"ai:n:{job.id}", "message": {"message_id": job.telegram_message_id, "chat": {"id": 42}}}
        ai_tg.handle_callback(cq, "42", db=database, client=client)
        assert len(client.calls) == 0
        assert database.get_job(job.id).status == ai_db.JobStatus.BUDGET_BLOCKED
        texts = [p["text"] for m, p in events if m == "sendMessage"]
        assert any("budżet" in t.lower() or "budget" in t.lower() for t in texts)


class TestPollingCommandsAndSyncIntegration:
    def test_ai_on_off_commands_via_telegram_and_polling_offset(self, tmp_path, monkeypatch):
        events = _mock_telegram(monkeypatch)
        updates = [
            {"update_id": 10, "message": {"message_id": 1, "chat": {"id": 999}, "text": "/ai on"}},  # wrong chat -> ignored
            {"update_id": 11, "message": {"message_id": 2, "chat": {"id": 42}, "text": "/ai on"}},
            {"update_id": 12, "message": {"message_id": 3, "chat": {"id": 42}, "text": "/ai status"}},
            {"update_id": 13, "message": {"message_id": 4, "chat": {"id": 42}, "text": "/ai off"}},
        ]
        seen_offsets = []

        def fake_get(url, params=None, timeout=None):
            seen_offsets.append(params.get("offset"))
            offset = params.get("offset")
            batch = [u for u in updates if offset is None or u["update_id"] >= offset]
            return SimpleNamespace(
                status_code=200,
                raise_for_status=lambda: None,
                json=lambda: {"ok": True, "result": batch},
            )

        monkeypatch.setattr(ai_tg.requests, "get", fake_get)
        database = ai_db.AIDatabase()
        processed = ai_tg.poll_updates(db=database)
        assert processed == 3  # wrong chat ignored, 3 valid commands processed
        assert ai_config.is_enabled() is False  # last command was /ai off
        assert database.get_meta("telegram_offset") == "14"

        # Polling again with same server state processes 0 updates (idempotent)
        assert ai_tg.poll_updates(db=database) == 0
        assert seen_offsets == [None, 14]
        assert len([m for m, _ in events if m == "sendMessage"]) == 3

    def test_cli_dry_run_and_enable_disable(self, tmp_path, capsys):
        dl = config.download_dir()
        _make_pdf(dl / "Stats" / "Wyklady" / "w1.pdf", ["Probability distributions and variance " * 6])
        assert cli_main(["ai", "on"]) == 0
        assert ai_config.is_enabled() is True
        for argv in (
            ["ai", "scan", "--dry-run", str(dl)],
            ["ai", "scan", str(dl), "--dry-run"],
            ["ai", "scan", "--dry-run", "--dir", str(dl)],
            ["ai", "scan", "--dir", str(dl), "--dry-run"],
        ):
            assert cli_main(argv) == 0
            out = capsys.readouterr().out
            assert "w1.pdf" in out and "PROPOSE" in out
        assert cli_main(["ai", "off"]) == 0
        assert ai_config.is_enabled() is False

    def test_runner_step_ai_skipped_when_disabled_and_only_processes_new_files(self, tmp_path, monkeypatch):
        # Disabled by default -> returns 2 (skipped)
        assert runner.run_ai_step() == 2

        events = _mock_telegram(monkeypatch)
        monkeypatch.setenv("AI_ENABLED", "1")
        monkeypatch.setattr(ai_tg.requests, "get", lambda *a, **k: SimpleNamespace(
            status_code=200, raise_for_status=lambda: None, json=lambda: {"ok": True, "result": []},
        ))
        dl = config.download_dir()
        old_file = _make_pdf(dl / "ML" / "Wyklady" / "old_file.pdf", ["Old lecture content " * 8])
        new_file = _make_pdf(dl / "ML" / "Wyklady" / "new_file.pdf", ["Brand new lecture content " * 8])
        assert old_file.exists() and new_file.exists()

        # state.json only lists new_file as downloaded in the current run
        st = state_mod.load()
        st["last_downloaded_paths"] = ["ML/Wyklady/new_file.pdf"]
        state_mod.save(st)

        assert runner.run_ai_step() == 0
        texts = [p["text"] for m, p in events if m == "sendMessage"]
        assert any("new_file.pdf" in t for t in texts)
        assert not any("old_file.pdf" in t for t in texts)
        # Consumed -> running step again does not re-propose
        assert state_mod.load().get("last_downloaded_paths") == []
        assert files.course_of_path("ML/Wyklady/new_file.pdf") == "ML"

    def test_two_step_options_then_reply_then_workflow_and_model_toggle_and_skip(self, tmp_path, monkeypatch):
        events = _mock_telegram(monkeypatch)
        dl = config.download_dir()
        brief = _make_pdf(dl / "ML" / "Projekty" / "projekt_tematy.pdf", [
            "Projekt zaliczeniowy. Wybierz jeden z tematow: "
            "Temat 1: Churn prediction. Temat 2: Anomaly detection. Temat 3: Time series forecasting."
        ])
        database = ai_db.AIDatabase()
        ingest = service.ingest_new_files([brief], download_root=dl, db=database)
        ai_tg.send_proposals(ingest, db=database)
        job = database.get_job(ingest.proposed[0].id)

        # Toggle model from strong -> light -> strong
        cq_light = {"id": "m1", "data": f"ai:ml:{job.id}", "message": {"message_id": job.telegram_message_id, "chat": {"id": 42}}}
        ai_tg.handle_callback(cq_light, "42", db=database)
        assert database.get_job(job.id).selected_model == "light"
        cq_strong = {"id": "m2", "data": f"ai:ms:{job.id}", "message": {"message_id": job.telegram_message_id, "chat": {"id": 42}}}
        ai_tg.handle_callback(cq_strong, "42", db=database)
        assert database.get_job(job.id).selected_model == "strong"

        # Step 1: Spis opcji
        client = MockLLMClient()
        cq_opt = {"id": "o1", "data": f"ai:o:{job.id}", "message": {"message_id": job.telegram_message_id, "chat": {"id": 42}}}
        ai_tg.handle_callback(cq_opt, "42", db=database, client=client)
        assert (dl / "ML" / "ai-notes" / "projekt_tematy.options.ai.md").exists()
        assert len(client.calls) == 1

        # Reply directly to the options result message choosing topic 2
        opt_msg_id = database.get_job(job.id).telegram_message_id
        reply = {"message_id": 600, "chat": {"id": 42}, "text": "Wybieram temat 2", "reply_to_message": {"message_id": opt_msg_id}}
        assert interactive.on_text(reply, "42") is True
        assert "temat 2" in database.get_job(job.id).custom_instruction.lower()

        # Step 2: Full workflow via w2 button
        cq_w2 = {"id": "w2", "data": f"ai:w2:{job.id}", "message": {"message_id": opt_msg_id, "chat": {"id": 42}}}
        ai_tg.handle_callback(cq_w2, "42", db=database, client=client)
        assert (dl / "ML" / "ai-notes" / "projekt_tematy.ai.md").exists()
        assert len(client.calls) == 2
        assert "Wybieram temat 2" in client.calls[1].user

        # Verify interactive /ai command & skip button
        assert interactive.handle_command("ai", ["on"], "42") is True
        assert ai_config.is_enabled() is True
        other = _make_pdf(dl / "ML" / "Wyklady" / "skip_me.pdf", ["Some extra lecture slides text " * 6])
        ingest2 = service.ingest_new_files([other], download_root=dl, db=database)
        ai_tg.send_proposals(ingest2, db=database)
        j2 = database.get_job(ingest2.proposed[0].id)
        cq_skip = {"id": "sk1", "data": f"ai:k:{j2.id}", "message": {"message_id": j2.telegram_message_id, "chat": {"id": 42}}}
        interactive.on_callback(cq_skip, "42")
        assert database.get_job(j2.id).status == ai_db.JobStatus.SKIPPED
        assert events

    def test_long_problem_set_auto_chunks_into_multiple_llm_calls(self, tmp_path, monkeypatch):
        dl = config.download_dir()
        pages = [f"Zadanie {i}. Oblicz wartosc oczekiwana rozkladu dla parametru {i}." for i in range(1, 13)]
        pdf = _make_pdf(dl / "Stats" / "Cwiczenia" / "zestaw_zadan.pdf", ["\n".join(pages[:6]), "\n".join(pages[6:])])
        full_tasks = "\n\n".join(pages)
        fake_doc = SimpleNamespace(
            path=pdf, file_type="pdf", pages=[full_tasks], text=full_tasks,
            page_count=2, char_count=len(full_tasks), text_density=float(len(full_tasks) / 2),
            low_text_warning=False, warnings=[], tabular_context="",
        )
        monkeypatch.setattr(service.extractors, "extract_document", lambda p: fake_doc)
        database = ai_db.AIDatabase()
        ingest = service.ingest_new_files([pdf], download_root=dl, db=database)
        job = ingest.proposed[0]
        client = MockLLMClient()
        res = service.execute_job(job.id, classifier.AnalysisMode.SOLUTIONS, db=database, client=client)
        assert res.status == "done"
        assert len(client.calls) == 2  # 12 tasks split into 8 + 4
        assert "Paczka 1" in res.output_path.read_text(encoding="utf-8")
        assert "Paczka 2" in res.output_path.read_text(encoding="utf-8")
