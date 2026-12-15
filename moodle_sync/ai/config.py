"""Configuration for the optional AI analysis module (all values read dynamically from .env / env)."""

import re
from contextlib import contextmanager
from pathlib import Path

from .. import config as core_config, state as state_mod

_CLI_OVERRIDE: bool | None = None

DEFAULT_MODEL_LIGHT = "claude-haiku-4-5"
DEFAULT_MODEL_STRONG = "claude-sonnet-4-5"
DEFAULT_BUDGET_USD = 3.50
DEFAULT_MAX_PAGES = 40
DEFAULT_MAX_CHARS = 80_000
DEFAULT_LOW_TEXT_THRESHOLD = 120
DEFAULT_NOTES_DIR = "ai-notes"
NONE_SENTINEL = "__NONE__"

# Pricing in USD per 1M tokens: (input_per_1m, output_per_1m)
MODEL_PRICING_BY_FAMILY: dict[str, tuple[float, float]] = {
    "haiku": (1.00, 5.00),
    "sonnet": (3.00, 15.00),
    "opus": (15.00, 75.00),
}


@contextmanager
def override_enabled(cli_override: bool | None):
    """Temporarily apply a CLI --ai / --no-ai override for the duration of a sync run."""
    global _CLI_OVERRIDE
    previous = _CLI_OVERRIDE
    _CLI_OVERRIDE = cli_override
    try:
        yield
    finally:
        _CLI_OVERRIDE = previous


def is_enabled(cli_override: bool | None = None) -> bool:
    """Global AI toggle: explicit override -> active runner override -> AI_ENABLED in .env (default OFF)."""
    if cli_override is not None:
        return bool(cli_override)
    if _CLI_OVERRIDE is not None:
        return bool(_CLI_OVERRIDE)
    return core_config.env_bool("AI_ENABLED", False)


def set_enabled(enabled: bool) -> None:
    """Persist AI_ENABLED=1|0 in .env; when enabling, drop stale pending queue so old files don't flood Telegram."""
    core_config.set_env_var("AI_ENABLED", "1" if enabled else "0")
    if enabled and core_config.STATE_FILE.exists():
        st = state_mod.load()
        changed = False
        if st.get("ai_pending_files"):
            st["ai_pending_files"] = []
            changed = True
        if st.get("last_downloaded_paths"):
            st["last_downloaded_paths"] = []
            changed = True
        if changed:
            state_mod.save(st)


def _parse_csv_list(key: str) -> list[str]:
    raw = core_config.env(key)
    if not raw:
        return []
    return [part.strip() for part in raw.split(",") if part.strip()]


def course_whitelist() -> list[str]:
    return _parse_csv_list("AI_COURSE_WHITELIST")


def course_blacklist() -> list[str]:
    return _parse_csv_list("AI_COURSE_BLACKLIST")


def is_none_selected() -> bool:
    """True when the user explicitly deselected every course for AI."""
    return course_whitelist() == [NONE_SENTINEL]


def select_courses(course_names: list[str]) -> None:
    """Allow only the given courses for AI (or none if the list is empty)."""
    cleaned = [name.strip() for name in course_names if name and name.strip() and name.strip() != NONE_SENTINEL]
    if not cleaned:
        deselect_all_courses()
        return
    core_config.set_env_var("AI_COURSE_WHITELIST", ", ".join(cleaned))
    core_config.set_env_var("AI_COURSE_BLACKLIST", "")


def deselect_all_courses() -> None:
    """Exclude every course from AI cleanly without relying on an empty whitelist."""
    core_config.set_env_var("AI_COURSE_WHITELIST", NONE_SENTINEL)
    core_config.set_env_var("AI_COURSE_BLACKLIST", "")


def toggle_course_filter(course_name: str) -> None:
    """Toggle a course in AI_COURSE_WHITELIST (if active) or AI_COURSE_BLACKLIST (default)."""
    from ..textutil import normalize_for_matching

    target = course_name.strip()
    if not target or target == NONE_SENTINEL:
        return
    norm_target = normalize_for_matching(target)
    wl = course_whitelist()
    bl = course_blacklist()

    if is_none_selected():
        select_courses([target])
        return

    if wl:
        if any(normalize_for_matching(c) == norm_target for c in wl):
            new_wl = [c for c in wl if normalize_for_matching(c) != norm_target]
            if new_wl:
                core_config.set_env_var("AI_COURSE_WHITELIST", ", ".join(new_wl))
            else:
                deselect_all_courses()
        else:
            new_wl = [*wl, target]
            new_bl = [c for c in bl if normalize_for_matching(c) != norm_target]
            core_config.set_env_var("AI_COURSE_WHITELIST", ", ".join(new_wl))
            if len(new_bl) != len(bl):
                core_config.set_env_var("AI_COURSE_BLACKLIST", ", ".join(new_bl))
        return

    if any(normalize_for_matching(c) == norm_target for c in bl):
        new_bl = [c for c in bl if normalize_for_matching(c) != norm_target]
    else:
        new_bl = [*bl, target]
    core_config.set_env_var("AI_COURSE_BLACKLIST", ", ".join(new_bl))


def reset_course_filters() -> None:
    """Clear both AI course whitelist and blacklist (all active courses allowed)."""
    core_config.set_env_var("AI_COURSE_WHITELIST", "")
    core_config.set_env_var("AI_COURSE_BLACKLIST", "")


def budget_usd() -> float:
    raw = core_config.env("AI_BUDGET_USD", str(DEFAULT_BUDGET_USD))
    try:
        value = float(raw)
    except ValueError:
        return DEFAULT_BUDGET_USD
    return max(0.0, value)


def max_pages() -> int:
    return max(1, core_config.env_int("AI_MAX_PAGES", DEFAULT_MAX_PAGES))


def max_chars() -> int:
    return max(1_000, core_config.env_int("AI_MAX_CHARS", DEFAULT_MAX_CHARS))


def low_text_threshold() -> int:
    return max(1, core_config.env_int("AI_LOW_TEXT_THRESHOLD", DEFAULT_LOW_TEXT_THRESHOLD))


def notes_dir_name() -> str:
    raw = core_config.env("AI_NOTES_DIR", DEFAULT_NOTES_DIR)
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "-", raw).strip(".-")
    return cleaned or DEFAULT_NOTES_DIR


def model_light() -> str:
    return core_config.env("AI_MODEL_LIGHT", DEFAULT_MODEL_LIGHT) or DEFAULT_MODEL_LIGHT


def model_strong() -> str:
    return core_config.env("AI_MODEL_STRONG", DEFAULT_MODEL_STRONG) or DEFAULT_MODEL_STRONG


def model_for_tier(tier: str) -> str:
    return model_strong() if tier == "strong" else model_light()


def model_pricing(model_name: str) -> tuple[float, float]:
    """Return (input_usd_per_1m, output_usd_per_1m) for a model name."""
    lowered = model_name.lower()
    for family, prices in MODEL_PRICING_BY_FAMILY.items():
        if family in lowered:
            return prices
    return MODEL_PRICING_BY_FAMILY["sonnet"]


def api_key() -> str:
    return core_config.env("ANTHROPIC_API_KEY")


def db_path() -> Path:
    return core_config.AI_DB_FILE
