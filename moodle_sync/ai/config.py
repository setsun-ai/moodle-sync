"""Configuration and multi-provider presets for the optional AI analysis module (.env / env)."""

import json
import re
from contextlib import contextmanager
from dataclasses import dataclass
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


@dataclass(frozen=True)
class ProviderSpec:
    name: str
    label: str
    protocol: str  # "anthropic" | "gemini" | "openai"
    default_base_url: str
    default_fast_model: str
    default_strong_model: str
    api_key_env: str
    budget_env: str
    requires_key: bool
    billing_kind: str  # "paid" | "free_tier" | "local"


PROVIDERS: dict[str, ProviderSpec] = {
    "anthropic": ProviderSpec(
        name="anthropic", label="Anthropic", protocol="anthropic",
        default_base_url="https://api.anthropic.com",
        default_fast_model="claude-haiku-4-5", default_strong_model="claude-sonnet-4-5",
        api_key_env="ANTHROPIC_API_KEY", budget_env="ANTHROPIC_BUDGET_USD",
        requires_key=True, billing_kind="paid",
    ),
    "gemini": ProviderSpec(
        name="gemini", label="Gemini", protocol="gemini",
        default_base_url="https://generativelanguage.googleapis.com",
        default_fast_model="gemini-2.5-flash", default_strong_model="gemini-2.5-pro",
        api_key_env="GEMINI_API_KEY", budget_env="GEMINI_BUDGET_USD",
        requires_key=True, billing_kind="free_tier",
    ),
    "openai": ProviderSpec(
        name="openai", label="OpenAI", protocol="openai",
        default_base_url="https://api.openai.com/v1",
        default_fast_model="gpt-4o-mini", default_strong_model="gpt-4o",
        api_key_env="OPENAI_API_KEY", budget_env="OPENAI_BUDGET_USD",
        requires_key=True, billing_kind="paid",
    ),
    "openrouter": ProviderSpec(
        name="openrouter", label="OpenRouter", protocol="openai",
        default_base_url="https://openrouter.ai/api/v1",
        default_fast_model="google/gemini-2.5-flash", default_strong_model="anthropic/claude-sonnet-4.5",
        api_key_env="OPENROUTER_API_KEY", budget_env="OPENROUTER_BUDGET_USD",
        requires_key=True, billing_kind="paid",
    ),
    "groq": ProviderSpec(
        name="groq", label="Groq", protocol="openai",
        default_base_url="https://api.groq.com/openai/v1",
        default_fast_model="llama-3.1-8b-instant", default_strong_model="llama-3.3-70b-versatile",
        api_key_env="GROQ_API_KEY", budget_env="GROQ_BUDGET_USD",
        requires_key=True, billing_kind="free_tier",
    ),
    "ollama": ProviderSpec(
        name="ollama", label="Ollama", protocol="openai",
        default_base_url="http://localhost:11434/v1",
        default_fast_model="llama3.2", default_strong_model="qwen2.5:14b",
        api_key_env="", budget_env="",
        requires_key=False, billing_kind="local",
    ),
    "custom": ProviderSpec(
        name="custom", label="Custom", protocol="openai",
        default_base_url="",
        default_fast_model="gpt-4o-mini", default_strong_model="gpt-4o",
        api_key_env="AI_API_KEY", budget_env="CUSTOM_BUDGET_USD",
        requires_key=True, billing_kind="paid",
    ),
}

PROVIDER_ORDER: tuple[str, ...] = ("anthropic", "gemini", "openai", "openrouter", "groq", "ollama", "custom")
AUTO_DETECT_ORDER: tuple[tuple[str, str], ...] = (
    ("ANTHROPIC_API_KEY", "anthropic"),
    ("GEMINI_API_KEY", "gemini"),
    ("OPENAI_API_KEY", "openai"),
    ("OPENROUTER_API_KEY", "openrouter"),
    ("GROQ_API_KEY", "groq"),
)
ALL_SECRET_ENV_KEYS: tuple[str, ...] = (
    "ANTHROPIC_API_KEY", "GEMINI_API_KEY", "OPENAI_API_KEY", "OPENROUTER_API_KEY", "GROQ_API_KEY", "AI_API_KEY",
)

# Indicative USD pricing per 1M tokens: (input_per_1m, output_per_1m); checked in order (most specific first).
MODEL_PRICING_TABLE: tuple[tuple[str, tuple[float, float]], ...] = (
    ("gpt-4o-mini", (0.15, 0.60)),
    ("gpt-4.1-mini", (0.40, 1.60)),
    ("gpt-4.1-nano", (0.10, 0.40)),
    ("gpt-4.1", (2.00, 8.00)),
    ("gpt-4o", (2.50, 10.00)),
    ("o4-mini", (1.10, 4.40)),
    ("o3-mini", (1.10, 4.40)),
    ("gemini-2.5-flash-lite", (0.10, 0.40)),
    ("gemini-2.5-flash", (0.15, 0.60)),
    ("gemini-2.0-flash-lite", (0.075, 0.30)),
    ("gemini-2.0-flash", (0.10, 0.40)),
    ("gemini-2.5-pro", (1.25, 10.00)),
    ("gemini-1.5-pro", (1.25, 5.00)),
    ("gemini-1.5-flash", (0.075, 0.30)),
    ("llama-3.1-8b", (0.05, 0.08)),
    ("llama-3.3-70b", (0.59, 0.79)),
    ("deepseek-chat", (0.27, 1.10)),
    ("deepseek-r1", (0.55, 2.19)),
    ("haiku", (1.00, 5.00)),
    ("sonnet", (3.00, 15.00)),
    ("opus", (15.00, 75.00)),
)


@dataclass(frozen=True)
class BudgetPolicy:
    provider: str
    mode: str  # "local" | "free_tier" | "usd_capped" | "usd_unlimited"
    budget_usd: float | None
    daily_limit: int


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


# --- provider selection & overrides -----------------------------------------------------------

def active_provider() -> str:
    """Return active provider: explicit AI_PROVIDER -> auto-detected from *_API_KEY -> 'anthropic'."""
    explicit = core_config.env("AI_PROVIDER").lower()
    if explicit in PROVIDERS:
        return explicit
    for env_key, provider_name in AUTO_DETECT_ORDER:
        if core_config.env(env_key):
            return provider_name
    return "anthropic"


def set_provider(provider_name: str) -> None:
    """Persist AI_PROVIDER=<preset> in .env."""
    cleaned = provider_name.strip().lower()
    if cleaned not in PROVIDERS:
        raise ValueError(f"Unknown AI provider: {provider_name!r}")
    core_config.set_env_var("AI_PROVIDER", cleaned)


def provider_spec(provider_name: str | None = None) -> ProviderSpec:
    name = (provider_name or active_provider()).strip().lower()
    return PROVIDERS.get(name, PROVIDERS["anthropic"])


def api_key(provider_name: str | None = None) -> str:
    """Resolve API key from dedicated <PROVIDER>_API_KEY or shared AI_API_KEY (empty allowed for ollama)."""
    spec = provider_spec(provider_name)
    if spec.name == "ollama":
        return core_config.env("OLLAMA_API_KEY")
    if spec.api_key_env and (dedicated := core_config.env(spec.api_key_env)):
        return dedicated
    return core_config.env("AI_API_KEY")


def missing_key_env(provider_name: str | None = None) -> str:
    """Return the missing .env variable name for the provider, or '' when configured / not required."""
    spec = provider_spec(provider_name)
    if not spec.requires_key or api_key(spec.name):
        return ""
    return spec.api_key_env or "AI_API_KEY"


def base_url(provider_name: str | None = None) -> str:
    """Resolve base URL: <PROVIDER>_BASE_URL -> AI_BASE_URL -> preset default."""
    spec = provider_spec(provider_name)
    prefix = spec.name.upper()
    url = core_config.env(f"{prefix}_BASE_URL") or core_config.env("AI_BASE_URL") or spec.default_base_url
    return url.rstrip("/")


def normalize_tier(tier: str) -> str:
    """Normalize legacy/user tier labels ('haiku'/'fast'/'light' -> 'light', 'sonnet'/'strong' -> 'strong')."""
    lowered = (tier or "").strip().lower()
    if lowered in ("strong", "sonnet", "pro", "accurate"):
        return "strong"
    return "light"


def model_light(provider_name: str | None = None) -> str:
    spec = provider_spec(provider_name)
    prefix = spec.name.upper()
    return (
        core_config.env(f"{prefix}_FAST_MODEL")
        or core_config.env("AI_FAST_MODEL")
        or core_config.env("AI_MODEL_LIGHT")
        or spec.default_fast_model
    )


def model_strong(provider_name: str | None = None) -> str:
    spec = provider_spec(provider_name)
    prefix = spec.name.upper()
    return (
        core_config.env(f"{prefix}_STRONG_MODEL")
        or core_config.env("AI_STRONG_MODEL")
        or core_config.env("AI_MODEL_STRONG")
        or spec.default_strong_model
    )


def model_for_tier(tier: str, provider_name: str | None = None) -> str:
    return model_strong(provider_name) if normalize_tier(tier) == "strong" else model_light(provider_name)


def model_pricing(model_name: str, provider_name: str | None = None) -> tuple[float, float] | None:
    """Return (input_usd_per_1m, output_usd_per_1m), (0, 0) for Ollama, or None if unknown."""
    if provider_name == "ollama" or (provider_name is None and active_provider() == "ollama"):
        return (0.0, 0.0)
    lowered = (model_name or "").lower()
    for needle, prices in MODEL_PRICING_TABLE:
        if needle in lowered:
            return prices
    return None


# --- course filtering -------------------------------------------------------------------------

_JSON_LIST_UNSAFE_RE = re.compile(r'[,#$"\\\n\r]')


def _parse_course_list(key: str) -> list[str]:
    raw = core_config.env(key)
    if not raw:
        return []
    if raw.startswith("["):
        try:
            parsed = json.loads(raw)
        except ValueError:
            parsed = None
        if isinstance(parsed, list):
            return [str(part).strip() for part in parsed if str(part).strip()]
    return [part.strip() for part in raw.split(",") if part.strip()]


def _format_course_list(items: list[str]) -> str:
    cleaned = [item.strip() for item in items if item and item.strip()]
    if not cleaned:
        return ""
    if any(item.startswith("[") or _JSON_LIST_UNSAFE_RE.search(item) for item in cleaned):
        return json.dumps(cleaned, ensure_ascii=False).replace("#", "\\u0023").replace("$", "\\u0024")
    return ", ".join(cleaned)


def course_whitelist() -> list[str]:
    return _parse_course_list("AI_COURSE_WHITELIST")


def course_blacklist() -> list[str]:
    return _parse_course_list("AI_COURSE_BLACKLIST")


def is_none_selected() -> bool:
    """True when the user explicitly deselected every course for AI."""
    return course_whitelist() == [NONE_SENTINEL]


def select_courses(course_names: list[str]) -> None:
    """Allow only the given courses for AI (or none if the list is empty)."""
    cleaned = [name.strip() for name in course_names if name and name.strip() and name.strip() != NONE_SENTINEL]
    if not cleaned:
        deselect_all_courses()
        return
    core_config.set_env_var("AI_COURSE_WHITELIST", _format_course_list(cleaned))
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
                core_config.set_env_var("AI_COURSE_WHITELIST", _format_course_list(new_wl))
            else:
                deselect_all_courses()
        else:
            new_wl = [*wl, target]
            new_bl = [c for c in bl if normalize_for_matching(c) != norm_target]
            core_config.set_env_var("AI_COURSE_WHITELIST", _format_course_list(new_wl))
            if len(new_bl) != len(bl):
                core_config.set_env_var("AI_COURSE_BLACKLIST", _format_course_list(new_bl))
        return

    if any(normalize_for_matching(c) == norm_target for c in bl):
        new_bl = [c for c in bl if normalize_for_matching(c) != norm_target]
    else:
        new_bl = [*bl, target]
    core_config.set_env_var("AI_COURSE_BLACKLIST", _format_course_list(new_bl))


def reset_course_filters() -> None:
    """Clear both AI course whitelist and blacklist (all active courses allowed)."""
    core_config.set_env_var("AI_COURSE_WHITELIST", "")
    core_config.set_env_var("AI_COURSE_BLACKLIST", "")


# --- budgets & limits -------------------------------------------------------------------------

def _parse_non_negative_float(raw: str) -> float | None:
    if not raw:
        return None
    try:
        return max(0.0, float(raw))
    except ValueError:
        return None


def daily_limit() -> int:
    return max(0, core_config.env_int("AI_DAILY_LIMIT", 0))


def budget_usd(provider_name: str | None = None) -> float:
    """Legacy/global USD budget getter (returns provider-specific USD budget or AI_BUDGET_USD default)."""
    spec = provider_spec(provider_name)
    if spec.budget_env:
        per_provider = _parse_non_negative_float(core_config.env(spec.budget_env))
        if per_provider is not None:
            return per_provider
    parsed = _parse_non_negative_float(core_config.env("AI_BUDGET_USD"))
    return DEFAULT_BUDGET_USD if parsed is None else parsed


def budget_policy(provider_name: str | None = None) -> BudgetPolicy:
    """Resolve effective budget & daily-limit policy for the given (or active) provider."""
    spec = provider_spec(provider_name)
    dlimit = daily_limit()

    if spec.billing_kind == "local":
        return BudgetPolicy(provider=spec.name, mode="local", budget_usd=None, daily_limit=dlimit)

    per_provider = _parse_non_negative_float(core_config.env(spec.budget_env)) if spec.budget_env else None
    if spec.billing_kind == "free_tier":
        if per_provider is not None and per_provider > 0:
            return BudgetPolicy(provider=spec.name, mode="usd_capped", budget_usd=per_provider, daily_limit=dlimit)
        return BudgetPolicy(provider=spec.name, mode="free_tier", budget_usd=None, daily_limit=dlimit)

    # Paid providers (anthropic, openai, openrouter, custom): per-provider overrides AI_BUDGET_USD (default 3.50)
    limit = per_provider
    if limit is None:
        raw_global = _parse_non_negative_float(core_config.env("AI_BUDGET_USD"))
        limit = DEFAULT_BUDGET_USD if raw_global is None else raw_global
    if limit <= 0:
        return BudgetPolicy(provider=spec.name, mode="usd_unlimited", budget_usd=None, daily_limit=dlimit)
    return BudgetPolicy(provider=spec.name, mode="usd_capped", budget_usd=limit, daily_limit=dlimit)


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


def db_path() -> Path:
    return core_config.AI_DB_FILE
