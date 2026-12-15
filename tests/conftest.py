"""
Shared test setup. Every test runs in isolation from the real configuration:
- data files (state.json, .env, courses.json, downloads/) point to a temp dir,
- all secrets and notification channels are removed from the environment,
  so a test can NEVER send a real Telegram/Discord/e-mail message,
- the language is English unless a test changes it.
"""

import pytest

from moodle_sync import config

SENSITIVE_OR_STATEFUL = [
    "MOODLE_BASE_URL", "MOODLE_TOKEN", "LANGUAGE", "SITE_LABEL", "MOODLE_LANG", "TIMEZONE",
    "DOWNLOAD_DIR", "MAX_FILE_MB", "SUBMITTED_FILES", "RCLONE_REMOTE", "DRIVE_DEST", "KEEP_LOCAL", "STATE_BACKUP_DEST",
    "TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID", "TELEGRAM_FILE_BUTTONS", "AUTOSEND_FILES", "DISCORD_WEBHOOK_URL", "NTFY_TOPIC", "NTFY_SERVER",
    "SMTP_HOST", "SMTP_PORT", "SMTP_USER", "SMTP_PASSWORD", "EMAIL_TO", "EMAIL_FROM",
    "HEALTHCHECK_URL", "WATCH_ALL_FORUMS", "SYNC_CLASSES", "OTHER_SITES",
    "STUDY_PLAN_URL", "STUDY_START", "SEMESTER_FOLDERS", "SYLLABUS", "STUDY_CATALOG",
    "MOODLE_ACTIONS", "MOODLE_PRIVATE_TOKEN", "STUDENT_ID", "SUBMISSION_NAME",
    "NOTIFY_FILES", "NOTIFY_DEADLINES", "NOTIFY_REMINDERS", "NOTIFY_LABEL", "QUIET_HOURS", "REMIND_HOURS", "NOTIFY_ANNOUNCEMENTS", "NOTIFY_GRADES", "NOTIFY_ERRORS", "NOTIFY_SUMMARY",
    "AI_ENABLED", "AI_COURSE_WHITELIST", "AI_COURSE_BLACKLIST", "AI_BUDGET_USD", "AI_DAILY_LIMIT",
    "AI_MAX_PAGES", "AI_MAX_CHARS", "AI_LOW_TEXT_THRESHOLD", "AI_NOTES_DIR",
    "AI_PROVIDER", "AI_BASE_URL", "AI_API_KEY",
    "AI_MODEL_LIGHT", "AI_MODEL_STRONG", "AI_FAST_MODEL", "AI_STRONG_MODEL",
    "ANTHROPIC_API_KEY", "ANTHROPIC_BASE_URL", "ANTHROPIC_FAST_MODEL", "ANTHROPIC_STRONG_MODEL", "ANTHROPIC_BUDGET_USD",
    "GEMINI_API_KEY", "GEMINI_BASE_URL", "GEMINI_FAST_MODEL", "GEMINI_STRONG_MODEL", "GEMINI_BUDGET_USD",
    "OPENAI_API_KEY", "OPENAI_BASE_URL", "OPENAI_FAST_MODEL", "OPENAI_STRONG_MODEL", "OPENAI_BUDGET_USD",
    "OPENROUTER_API_KEY", "OPENROUTER_BASE_URL", "OPENROUTER_FAST_MODEL", "OPENROUTER_STRONG_MODEL", "OPENROUTER_BUDGET_USD",
    "GROQ_API_KEY", "GROQ_BASE_URL", "GROQ_FAST_MODEL", "GROQ_STRONG_MODEL", "GROQ_BUDGET_USD",
    "OLLAMA_API_KEY", "OLLAMA_BASE_URL", "OLLAMA_FAST_MODEL", "OLLAMA_STRONG_MODEL",
    "CUSTOM_BASE_URL", "CUSTOM_FAST_MODEL", "CUSTOM_STRONG_MODEL", "CUSTOM_BUDGET_USD",
]


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    for key in SENSITIVE_OR_STATEFUL:
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("LANGUAGE", "en")
    monkeypatch.setenv("LOW_DISK_GB", "0")  # tests don't depend on this machine's free space
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(config, "ENV_FILE", tmp_path / ".env")
    monkeypatch.setattr(config, "STATE_FILE", tmp_path / "state.json")
    monkeypatch.setattr(config, "LOCK_FILE", tmp_path / ".lock")
    monkeypatch.setattr(config, "GOOGLE_TOKEN_FILE", tmp_path / "google_token.json")
    monkeypatch.setattr(config, "CLIENT_SECRET_FILE", tmp_path / "client_secret.json")
    monkeypatch.setattr(config, "COURSES_FILES", [tmp_path / "courses.json", tmp_path / "przedmioty.json"])
    monkeypatch.setattr(config, "AI_DB_FILE", tmp_path / "ai_state.db")
    return tmp_path


def make_file(**overrides) -> dict:
    """A file record as produced by files.iter_course_files."""
    record = {
        "id": "url:https://m.example/webservice/pluginfile.php/1/mod_resource/content/1/a.pdf",
        "course_id": 10, "course_name": "Algorithms", "section_name": "General",
        "module_id": 100, "modname": "resource", "module_name": "Slides",
        "filepath": "/", "filename": "a.pdf",
        "fileurl": "https://m.example/webservice/pluginfile.php/1/mod_resource/content/1/a.pdf",
        "filesize": 1000, "timemodified": 1_700_000_000,
    }
    record.update(overrides)
    return record
