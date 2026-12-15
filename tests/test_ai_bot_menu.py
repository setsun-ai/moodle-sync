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
        assert "Machine Learning" in str(rows) and "English C1" in str(rows)
        assert ("↩️ Back", "aim:home") in rows[-1]

        # Tap first course (English C1 sorted alphabetically) -> added to blacklist (🔕)
        click("aim:ct:0")
        assert "English C1" in ai_config.course_blacklist()
        _, rows_after = bot["edits"][-1]
        assert any("🔕 English C1" == lbl for row in rows_after for lbl, _ in row)
        assert any(cb == "aim:crst" for row in rows_after for _, cb in row)

        # Reset filter -> back to all courses
        click("aim:crst")
        assert ai_config.course_blacklist() == [] and ai_config.course_whitelist() == []

        # Back to AI submenu in same message
        click("aim:home")
        assert "AI Assistant" in bot["edits"][-1][0]

    def test_ai_courses_submenu_falls_back_gracefully_without_moodle(self, bot, monkeypatch):
        monkeypatch.setenv("LANGUAGE", "en")
        monkeypatch.setattr(moodle, "my_courses", lambda: (_ for _ in ()).throw(moodle.NotConfigured("no token")))
        state_mod.save({"downloaded": {"f1": {"path": "Algorithms/Lectures/w1.pdf"}}})
        click("aim:crs")
        _, rows = bot["edits"][-1]
        assert any("Algorithms" in lbl for row in rows for lbl, _ in row)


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
