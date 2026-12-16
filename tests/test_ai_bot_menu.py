"""TDD behavior tests for AI submenu integration inside interactive.py bot menu, i18n, and per-course controls."""

import pytest

from moodle_sync import config, interactive, moodle, notify, state as state_mod
from moodle_sync.ai import config as ai_config, db as ai_db, telegram as ai_tg


@pytest.fixture
def bot(monkeypatch):
    """Capture interactive.send and interactive.edit calls cleanly (same pattern as test_interactive.py)."""
    sent: list[tuple[str, list | None]] = []
    edits: list[tuple[str, list | None]] = []
    answered: list[str] = []

    def fake_send(chat, text, rows=None):
        sent.append((text, rows))
        return 100 + len(sent)

    def fake_edit(chat, message_id, text, rows=None):
        edits.append((text, rows))

    def fake_api(method, **params):
        if method == "answerCallbackQuery":
            answered.append(params.get("callback_query_id", ""))
        return {}

    monkeypatch.setattr(interactive, "send", fake_send)
    monkeypatch.setattr(interactive, "edit", fake_edit)
    monkeypatch.setattr(interactive, "api", fake_api)
    monkeypatch.setitem(interactive.MENU, "open", False)
    interactive.STATE.clear()
    return {"sent": sent, "edits": edits, "answered": answered}


def click(data: str, message_id: int = 101) -> None:
    interactive.on_callback({"id": f"cb-{data}", "data": data, "message": {"message_id": message_id, "chat": {"id": 1}}}, "1")


class TestAIMenuNavigation:
    def test_menu_ai_submenu_toggle_and_return_to_main_menu_in_place(self, bot, monkeypatch):
        monkeypatch.setenv("LANGUAGE", "pl")
        # Open main menu
        assert interactive.handle_command("menu", [], "1") is True
        menu_rows = bot["sent"][-1][1]
        all_callbacks = [data for row in menu_rows for _, data in row]
        assert "h:ai" in all_callbacks

        # Tap AI tile -> opens AI submenu via editMessageText (same message, no new send)
        sent_before = len(bot["sent"])
        click("h:ai")
        assert len(bot["sent"]) == sent_before
        text, rows = bot["edits"][-1]
        assert "Asystent AI" in text
        assert "Wyłączony" in text
        assert "ANTHROPIC_API_KEY" in text  # clear warning when API key is missing
        assert "$0.0000" in text and "$3.50" in text
        cbs = [data for row in rows for _, data in row]
        assert "aim:tog" in cbs and "aim:crs" in cbs and "h" in cbs

        # Toggle ON -> persists to .env and refreshes SAME message
        click("aim:tog")
        assert ai_config.is_enabled() is True
        assert "AI_ENABLED=1" in config.ENV_FILE.read_text(encoding="utf-8")
        text_on, _ = bot["edits"][-1]
        assert "Włączony" in text_on
        assert len(bot["sent"]) == sent_before

        # Toggle OFF -> persists and refreshes SAME message
        click("aim:tog")
        assert ai_config.is_enabled() is False
        assert "Wyłączony" in bot["edits"][-1][0]

        # Return to main menu in SAME message
        click("h")
        assert "Menu" in bot["edits"][-1][0]
        assert len(bot["sent"]) == sent_before

    def test_missing_api_key_warning_disappears_when_key_is_set(self, bot, monkeypatch):
        monkeypatch.setenv("LANGUAGE", "en")
        click("h:ai")
        assert "ANTHROPIC_API_KEY" in bot["edits"][-1][0]

        monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test-key")
        click("aim:home")
        assert "ANTHROPIC_API_KEY" not in bot["edits"][-1][0]

    def test_slash_ai_without_args_opens_interactive_submenu(self, bot, monkeypatch):
        monkeypatch.setenv("LANGUAGE", "en")
        assert interactive.handle_command("ai", [], "1") is True
        text, rows = bot["sent"][-1]
        assert "AI Assistant" in text
        cbs = [data for row in rows for _, data in row]
        assert "aim:tog" in cbs and "aim:crs" in cbs and "h" in cbs

    def test_ai_courses_submenu_toggles_course_filter_and_returns(self, bot, monkeypatch):
        monkeypatch.setenv("LANGUAGE", "en")
        monkeypatch.setattr(moodle, "my_courses", lambda: [
            {"id": 10, "fullname": "Machine Learning"},
            {"id": 11, "fullname": "English C1"},
        ])
        click("h:ai")
        click("aim:crs")
        text, rows = bot["edits"][-1]
        assert "1. ✅ English C1" in text and "2. ✅ Machine Learning" in text
        assert ("↩️ Back", "aim:home") in rows[-1]

        # Tap first course (English C1 sorted alphabetically) -> added to blacklist (🔕)
        click("aim:ct:0")
        assert "English C1" in ai_config.course_blacklist()
        text_after, rows_after = bot["edits"][-1]
        assert "1. 🔕 English C1" in text_after
        assert any("🔕 1" == lbl for row in rows_after for lbl, _ in row)
        assert any(cb == "aim:call" for row in rows_after for _, cb in row)

        # Reset filter ("All") -> back to all courses
        click("aim:call")
        assert ai_config.course_blacklist() == [] and ai_config.course_whitelist() == []

        # Back to AI submenu in same message
        click("aim:home")
        assert "AI Assistant" in bot["edits"][-1][0]

    def test_ai_courses_submenu_falls_back_gracefully_without_moodle(self, bot, monkeypatch):
        monkeypatch.setenv("LANGUAGE", "en")
        monkeypatch.setattr(moodle, "my_courses", lambda: (_ for _ in ()).throw(moodle.NotConfigured("no token")))
        state_mod.save({"downloaded": {"f1": {"path": "Algorithms/Lectures/w1.pdf"}}})
        click("aim:crs")
        text, rows = bot["edits"][-1]
        assert "1. ✅ Algorithms" in text
        assert any("1" in lbl for row in rows for lbl, _ in row)

    def test_ai_courses_bulk_actions_all_current_semester_and_deselect_all(self, bot, monkeypatch):
        from moodle_sync import courseprefs, studyplan
        from moodle_sync.ai import filters

        monkeypatch.setenv("LANGUAGE", "pl")
        courses = [
            {"id": 10, "fullname": "Analiza matematyczna I (sem 1)", "startdate": 1_728_000_000},
            {"id": 11, "fullname": "Uczenie maszynowe (sem 3)", "startdate": 1_791_000_000},
            {"id": 12, "fullname": "Nowoczesne zastosowania sztucznej inteligencji w biomolekułach", "startdate": 1_791_000_000},
        ]
        monkeypatch.setattr(moodle, "my_courses", lambda: courses)
        # Mute course 10 for files and assign semesters 1 vs 3 (current = 3)
        monkeypatch.setattr(studyplan, "plan_url", lambda: "https://ects.example/plan")
        monkeypatch.setattr(studyplan, "load_plan", lambda st: [
            {"number": 1, "year": 2024, "season": "winter", "subjects": []},
            {"number": 3, "year": 2026, "season": "winter", "subjects": []},
        ])
        monkeypatch.setattr(studyplan, "assign_courses", lambda cs, plan, cfg, st: {
            10: {"semester": 1}, 11: {"semester": 3}, 12: {"semester": 3},
        })
        monkeypatch.setattr(studyplan, "term_of", lambda ts: (2026, "winter"))
        courseprefs.switch(courses[0], ["files"], False)

        click("aim:crs")
        # 1) "Ten semestr" selects ONLY active current-semester courses (11 & 12, NOT sem-1 course 10)
        click("aim:csem")
        wl = ai_config.course_whitelist()
        assert "Uczenie maszynowe (sem 3)" in wl
        assert "Nowoczesne zastosowania sztucznej inteligencji w biomolekułach" in wl
        assert "Analiza matematyczna I (sem 1)" not in wl

        # 2) "Odznacz" disables ALL courses cleanly without error
        click("aim:cnone")
        assert ai_config.is_none_selected() is True
        for c in courses:
            allowed, _ = filters.course_allowed(c["fullname"], ai_config.course_whitelist(), ai_config.course_blacklist())
            assert allowed is False
        text_none, _ = bot["edits"][-1]
        assert "__NONE__" not in text_none  # never expose internal sentinel to user
        assert "🔕" in text_none and "✅" not in text_none.split("\n", 2)[-1]

        # Toggling one course back ON enables just that course; toggling it OFF again returns to none-selected (NOT all!)
        click("aim:ct:0")
        assert len(ai_config.course_whitelist()) == 1
        click("aim:ct:0")
        assert ai_config.is_none_selected() is True

        # 3) "Wszystkie" clears filters so all courses are enabled again
        click("aim:call")
        assert ai_config.course_whitelist() == [] and ai_config.course_blacklist() == []
        for c in courses:
            assert filters.course_allowed(c["fullname"], [], [])[0] is True

    def test_ai_courses_use_studyplan_folder_names_avoid_duplicates_and_handle_commas_and_splits(self, bot, monkeypatch):
        from moodle_sync import studyplan
        from moodle_sync.ai import filters

        monkeypatch.setenv("LANGUAGE", "pl")
        courses = [
            {"id": 1, "fullname": "Struktury danych 26/27"},
            {"id": 2, "fullname": "Jan Nowak, Wydział (GR1+GR2) , II st., 2 sem, 26/27z"},
            {"id": 3, "fullname": 'Zespołowy projekt badawczy "edycja 2026"'},
            {"id": 4, "fullname": "Modelowanie QSAR, QSPR"},
            {"id": 5, "fullname": "Biostatystyka 25/26"},
        ]
        monkeypatch.setattr(moodle, "my_courses", lambda: courses)
        state_mod.save({
            "downloaded": {
                "f1": {"path": "Semestr 2/Struktury danych/Laboratoria/dijkstra.py"},
                "f2": {"path": "Semestr 1/Biostatystyka/Wyklady/w1.pdf"},
                "f3": {"path": "Semestr 1/Zespołowy projekt badawczy I/brief.pdf"},
                "f4": {"path": "Semestr 2/Zespołowy projekt badawczy II/brief2.pdf"},
            }
        })
        monkeypatch.setattr(studyplan, "plan_url", lambda: "https://ects.example/plan")
        monkeypatch.setattr(studyplan, "load_plan", lambda st: [
            {"number": 1, "year": 2025, "season": "summer", "subjects": []},
            {"number": 2, "year": 2026, "season": "winter", "subjects": []},
        ])
        monkeypatch.setattr(studyplan, "assign_courses", lambda cs, plan, cfg, st: {
            1: {"semester": 2, "key": "2:sd", "subject": "Struktury danych"},
            2: {"semester": 2, "key": "2:en", "subject": "Język angielski II"},
            3: {"semester": 1, "key": "1:zpb", "subject": "Zespołowy projekt badawczy I"},
            4: {"semester": 2, "key": None, "subject": None},
            5: {"semester": 1, "key": "1:bio", "subject": "Biostatystyka"},
        })
        monkeypatch.setattr(studyplan, "course_splits", lambda cs, plan, st, cfg: {
            3: [
                (1, "Semestr 1", "Zespołowy projekt badawczy I"),
                (2, "Semestr 2", "Zespołowy projekt badawczy II"),
            ]
        })
        monkeypatch.setattr(studyplan, "term_of", lambda ts: (2026, "winter"))

        click("aim:crs")
        text, _ = bot["edits"][-1]
        # No Moodle-fullname duplicates next to ECTS folder names
        assert "Struktury danych 26/27" not in text
        assert "Jan Nowak" not in text
        assert "edycja 2026" not in text
        assert "Struktury danych" in text
        assert "Język angielski II" in text
        assert "Modelowanie QSAR, QSPR" in text

        # Tap "Ten semestr" -> selects semester 2 folder names cleanly (with comma course intact)
        click("aim:csem")
        config.reload()
        wl = ai_config.course_whitelist()
        assert set(wl) == {
            "Język angielski II",
            "Modelowanie QSAR, QSPR",
            "Struktury danych",
            "Zespołowy projekt badawczy II",
        }
        # No shredded comma pieces in the refreshed UI
        refreshed_text, _ = bot["edits"][-1]
        assert "QSPR" in refreshed_text
        assert "1. ✅ 2 sem" not in refreshed_text
        assert "\n" + "QSPR" not in refreshed_text

        # Real Stage 0 course matching against on-disk paths works!
        assert filters.course_allowed(
            filters.infer_course_name("Semestr 2/Struktury danych/Laboratoria/dijkstra.py"), wl, [],
        ) == (True, "")
        assert filters.course_allowed(
            filters.infer_course_name("Semestr 2/Zespołowy projekt badawczy II/brief2.pdf"), wl, [],
        ) == (True, "")
        assert filters.course_allowed(
            filters.infer_course_name("Semestr 1/Zespołowy projekt badawczy I/brief.pdf"), wl, [],
        ) == (False, "course_not_whitelisted")
        assert filters.course_allowed(
            filters.infer_course_name("Semestr 1/Biostatystyka/Wyklady/w1.pdf"), wl, [],
        ) == (False, "course_not_whitelisted")

    def test_single_course_sync_runs_ai_before_upload_when_enabled(self, bot, monkeypatch):
        from types import SimpleNamespace

        from moodle_sync import ai

        events: list[str] = []
        monkeypatch.setattr(moodle, "my_courses", lambda: [{"id": 7, "fullname": "Struktury danych"}])
        monkeypatch.setattr(
            interactive, "cli",
            lambda *args: events.append(args[0]) or SimpleNamespace(returncode=0, stdout="Pobrano: 2"),
        )
        monkeypatch.setattr(
            ai, "run_sync_step",
            lambda *, poll_telegram=True: events.append(f"ai(poll={poll_telegram})") or 0,
        )

        # AI disabled -> upload runs right after download, no AI call
        monkeypatch.setenv("AI_ENABLED", "0")
        click("syc:7")
        assert events == ["download", "upload"]

        # AI enabled -> AI step runs AFTER download and BEFORE upload (safe for KEEP_LOCAL=0), without Telegram poll conflict
        events.clear()
        monkeypatch.setenv("AI_ENABLED", "1")
        click("syc:7")
        assert events == ["download", "ai(poll=False)", "upload"]


class TestProposalCardsI18nAndStyle:
    def test_proposal_cards_and_buttons_localize_in_pl_and_en(self, tmp_path, monkeypatch):
        database = ai_db.AIDatabase(tmp_path / "ai.db")
        job, _ = database.upsert_discovered(
            sha256="h1", source_path="/tmp/w1.pdf", course_name="ML", filename="w1.pdf",
            status=ai_db.JobStatus.PROPOSED, detected_mode="notes", selected_model="light",
            page_count=5, char_count=2000, est_input_tokens=600, est_cost_light=0.002, est_cost_strong=0.008,
            warnings=("low_text",),
        )
        for lang, expected_title, expected_skip in (("pl", "Propozycja AI", "Pomiń"), ("en", "AI Proposal", "Skip")):
            monkeypatch.setenv("LANGUAGE", lang)
            card = ai_tg.format_proposal_card(job)
            buttons = ai_tg.proposal_buttons(job)
            assert expected_title in card
            assert any(expected_skip in lbl for row in buttons for lbl, _ in row)
            # Phone keyboard check & 64-byte callback_data check
            kb = notify.keyboard(buttons)
            for row in kb["inline_keyboard"]:
                for btn in row:
                    assert len(btn["callback_data"].encode("utf-8")) <= 64

    def test_zero_ellipsis_truncation_and_proportional_rows_across_all_ai_screens(self, tmp_path, monkeypatch):
        """Every AI button in PL & EN must fit cleanly on a narrow phone screen without '...' truncation."""
        database = ai_db.AIDatabase(tmp_path / "ai.db")
        long_courses = [
            "Nowoczesne zastosowania sztucznej inteligencji w modelowaniu biomolekuł (grupa 2)",
            "Zaawansowana analiza danych wielowymiarowych i metody bayesowskie w praktyce",
            "Język angielski specjalistyczny C1 dla kierunków informatycznych",
            "Statystyka matematyczna i procesy stochastyczne",
            "Programowanie równoległe i rozproszone na GPU",
        ]

        for lang in ("pl", "en"):
            monkeypatch.setenv("LANGUAGE", lang)

            # 1) AI submenu (both OFF and ON)
            for enabled in (False, True):
                ai_config.set_enabled(enabled)
                _, menu_rows = ai_tg.build_menu_screen(database)
                kb = notify.keyboard(menu_rows)
                for row in kb["inline_keyboard"]:
                    for btn in row:
                        assert "…" not in btn["text"], (lang, "menu", btn)
                        assert notify.fits(btn["text"], len(row)), (lang, "menu", btn, len(row))

            # 2) Courses screen with very long course names
            text, crs_rows = ai_tg.build_courses_screen(long_courses)
            for full_name in long_courses:
                assert full_name in text  # full name always visible in message body
            kb = notify.keyboard(crs_rows)
            for row in kb["inline_keyboard"]:
                for btn in row:
                    assert "…" not in btn["text"], (lang, "courses", btn)
                    assert notify.fits(btn["text"], len(row)), (lang, "courses", btn, len(row))

            # 3) Proposal cards across all modes and both model tiers
            for mode in ("notes", "workflow", "options", "solutions", "english", "notebook_map"):
                for tier in ("light", "strong"):
                    job = ai_db.JobRecord(
                        id=7, sha256="x", source_path="/tmp/a.pdf", rel_path="a.pdf", moodle_file_id="",
                        course_name="ML", filename="a.pdf", status=ai_db.JobStatus.PROPOSED, skip_reason="",
                        detected_mode=mode, selected_mode="", selected_model=tier, page_count=5, char_count=2000,
                        text_density=400.0, est_input_tokens=600, est_cost_light=0.002, est_cost_strong=0.008,
                        warnings=(), page_range="", custom_instruction="", telegram_message_id=None,
                        output_path="", output_rel_path="", cached_file_type="pdf", cached_pages_json="",
                        cached_tabular_context="", last_error="", created_at=0.0, updated_at=0.0,
                    )
                    kb = notify.keyboard(ai_tg.proposal_buttons(job))
                    for row in kb["inline_keyboard"]:
                        for btn in row:
                            assert "…" not in btn["text"], (lang, mode, tier, btn)
                            assert notify.fits(btn["text"], len(row)), (lang, mode, tier, btn, len(row))


class TestSafeStartupAndOptionalDeps:
    def test_moodle_sync_works_cleanly_when_ai_disabled_and_no_api_key(self, bot, monkeypatch):
        from moodle_sync import runner, storage, telegram_bot

        monkeypatch.delenv("AI_ENABLED", raising=False)
        monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
        monkeypatch.setattr("requests.post", lambda *a, **k: pytest.fail("no HTTP POST expected"))
        monkeypatch.setattr("requests.get", lambda *a, **k: pytest.fail("no HTTP GET expected"))

        # Sync step skips cleanly without touching DB or network
        assert runner.run_ai_step() == 2
        assert not config.AI_DB_FILE.exists()

        # Storage backup (no rclone) and bot status/menu run cleanly without errors
        storage.backup_state()
        assert "moodle-sync" in telegram_bot.cmd_status("1")
        assert interactive.handle_command("menu", [], "1") is True
        click("h:ai")
        assert "ANTHROPIC_API_KEY" in bot["edits"][-1][0]

    def test_extractors_fallback_cleanly_without_optional_packages(self, tmp_path, monkeypatch):
        import builtins
        from types import SimpleNamespace

        from pptx import Presentation

        from moodle_sync.ai import extractors

        # Prepare a real PPTX, CSV, and dummy XLSX before blocking optional imports
        deck = tmp_path / "slides.pptx"
        prs = Presentation()
        slide = prs.slides.add_slide(prs.slide_layouts[1])
        slide.shapes.title.text = "Fallback Slide"
        slide.placeholders[1].text = "Extracted via pure stdlib ZIP and XML without python-pptx."
        prs.save(deck)
        (tmp_path / "data.csv").write_text("a,b\n1,2\n", encoding="utf-8")
        (tmp_path / "book.xlsx").write_bytes(b"dummy")
        dummy_pdf = tmp_path / "lec.pdf"
        dummy_pdf.write_bytes(b"%PDF-1.4")

        real_import = builtins.__import__

        def block_optional(name, *args, **kwargs):
            if name in ("pypdf", "pptx", "openpyxl"):
                raise ImportError(f"Simulated missing optional package: {name}")
            return real_import(name, *args, **kwargs)

        monkeypatch.setattr(builtins, "__import__", block_optional)
        monkeypatch.setattr(
            extractors.subprocess, "run",
            lambda cmd, **kw: SimpleNamespace(returncode=0, stdout="Page 1 via pdftotext\x0c", stderr=""),
        )

        # PPTX uses pure-stdlib ZIP/XML fallback, PDF uses pdftotext, tabular reads CSV and ignores XLSX cleanly
        pptx_doc = extractors.extract_document(deck)
        assert "Fallback Slide" in pptx_doc.text and "data.csv" in pptx_doc.tabular_context
        pdf_doc = extractors.extract_document(dummy_pdf, include_tabular=False)
        assert "Page 1 via pdftotext" in pdf_doc.text


class TestMultiProviderTelegramUX:
    def test_provider_switcher_updates_env_shows_key_hints_and_provider_budget_modes(self, bot, monkeypatch):
        monkeypatch.setenv("LANGUAGE", "pl")
        monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-1")
        monkeypatch.setenv("AI_BUDGET_USD", "3.72")

        # 1) Open AI submenu -> Anthropic active with $3.72 budget
        click("h:ai")
        text, rows = bot["edits"][-1]
        assert "Anthropic" in text and "claude-haiku-4-5" in text and "$3.72" in text
        cbs = [data for row in rows for _, data in row]
        assert "aim:prv" in cbs

        # 2) Open provider picker -> Anthropic active (✅), Ollama local (🏠), Gemini missing key (⚪)
        click("aim:prv")
        _, prov_rows = bot["edits"][-1]
        flat = {cb: lbl for row in prov_rows for lbl, cb in row}
        assert flat["aim:ps:anthropic"].startswith("✅")
        assert flat["aim:ps:ollama"].startswith("🏠")
        assert flat["aim:ps:gemini"].startswith("⚪")
        assert "aim:home" in flat

        # 3) Switch to Gemini (no GEMINI_API_KEY yet) -> warns with exact var name, shows free tier & daily counter
        click("aim:ps:gemini")
        assert ai_config.active_provider() == "gemini"
        assert "AI_PROVIDER=gemini" in config.ENV_FILE.read_text(encoding="utf-8")
        text_gem, _ = bot["edits"][-1]
        assert "Gemini" in text_gem
        assert "GEMINI_API_KEY" in text_gem
        assert "darmowy tier" in text_gem.lower()
        assert "Dziś:" in text_gem

        # Set AI_DAILY_LIMIT=50 -> shows "Dziś: 0 / 50"
        monkeypatch.setenv("AI_DAILY_LIMIT", "50")
        click("aim:home")
        assert "0 / 50" in bot["edits"][-1][0]

        # 4) Switch to Ollama -> NO missing key warning, shows local/free mode
        click("aim:ps:ollama")
        text_ol = bot["edits"][-1][0]
        assert "Ollama" in text_ol
        assert "API_KEY" not in text_ol
        assert "lokalny" in text_ol.lower()

        # 5) Switch to OpenAI with budget=0 -> shows "(bez limitu)"
        monkeypatch.setenv("OPENAI_API_KEY", "sk-oa-1")
        monkeypatch.setenv("OPENAI_BUDGET_USD", "0")
        click("aim:ps:openai")
        text_oa = bot["edits"][-1][0]
        assert "OpenAI" in text_oa and "bez limitu" in text_oa.lower()
        assert "OPENAI_API_KEY" not in text_oa

    def test_proposal_cards_use_fast_strong_buttons_provider_display_and_legacy_callbacks(self, tmp_path, monkeypatch):
        database = ai_db.AIDatabase(tmp_path / "ai.db")
        job, _ = database.upsert_discovered(
            sha256="mp1", source_path="/tmp/lec.pdf", course_name="ML", filename="lec.pdf",
            status=ai_db.JobStatus.PROPOSED, detected_mode="notes", selected_model="light",
            page_count=5, char_count=2000, est_input_tokens=600, est_cost_light=0.002, est_cost_strong=0.008,
        )

        # PL & EN universal Fast/Strong buttons (no hardcoded Haiku/Sonnet)
        for lang, fast_lbl, strong_lbl in (("pl", "Szybki", "Dokładny"), ("en", "Fast", "Strong")):
            monkeypatch.setenv("LANGUAGE", lang)
            btns = ai_tg.proposal_buttons(job)
            labels = [lbl for row in btns for lbl, _ in row]
            assert any(fast_lbl in lbl for lbl in labels)
            assert any(strong_lbl in lbl for lbl in labels)
            assert not any("Haiku" in lbl or "Sonnet" in lbl for lbl in labels)
            # Zero "..." truncation on phone
            kb = notify.keyboard(btns)
            for row in kb["inline_keyboard"]:
                for btn in row:
                    assert "…" not in btn["text"]
                    assert notify.fits(btn["text"], len(row))

        # Provider-specific card body display: Ollama local, Gemini free tier, unknown custom model
        monkeypatch.setenv("LANGUAGE", "pl")
        monkeypatch.setenv("AI_PROVIDER", "ollama")
        assert "Lokalnie" in ai_tg.format_proposal_card(job)

        monkeypatch.setenv("AI_PROVIDER", "gemini")
        assert "Darmowy" in ai_tg.format_proposal_card(job)

        monkeypatch.setenv("AI_PROVIDER", "custom")
        monkeypatch.setenv("CUSTOM_FAST_MODEL", "my-mystery-llm-7b")
        assert "koszt nieznany" in ai_tg.format_proposal_card(job).lower()

        # Legacy callback compatibility: old cards sending ai:sonnet:<id> or ai:haiku:<id> still switch model cleanly
        monkeypatch.setattr(ai_tg, "_tg_post", lambda *a, **k: {})
        ai_tg.handle_callback({"id": "l1", "data": f"ai:sonnet:{job.id}", "message": {"message_id": 1}}, "42", db=database)
        assert database.get_job(job.id).selected_model == "strong"
        ai_tg.handle_callback({"id": "l2", "data": f"ai:haiku:{job.id}", "message": {"message_id": 1}}, "42", db=database)
        assert database.get_job(job.id).selected_model == "light"

    def test_provider_picker_buttons_fit_on_phone_in_pl_and_en(self, monkeypatch):
        for lang in ("pl", "en"):
            monkeypatch.setenv("LANGUAGE", lang)
            _, rows = ai_tg.build_providers_screen()
            kb = notify.keyboard(rows)
            for row in kb["inline_keyboard"]:
                for btn in row:
                    assert "…" not in btn["text"], (lang, btn)
                    assert notify.fits(btn["text"], len(row)), (lang, btn, len(row))
