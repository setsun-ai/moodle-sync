"""Multi-provider LLM client interface, 3 pure-requests HTTP adapters (Anthropic, Gemini, OpenAI-compatible), and budget/limit guard."""

from dataclasses import dataclass
from typing import Protocol

import requests

from .. import config as core_config, notify as notify_mod
from . import classifier, config as ai_config, db as ai_db

ANTHROPIC_API_URL = "https://api.anthropic.com/v1/messages"
ANTHROPIC_VERSION = "2023-06-01"


class LLMError(RuntimeError):
    """Base error for LLM provider failures (all secrets redacted)."""


class MissingAPIKeyError(LLMError):
    """Raised when the configured LLM provider API key is missing."""


class RateLimitError(LLMError):
    """Raised on HTTP 429 rate-limit / quota responses (card remains clickable for retry)."""


class DailyLimitExceededError(LLMError):
    """Raised when the per-provider daily call limit (AI_DAILY_LIMIT) is reached."""

    def __init__(self, used_today: int, limit_today: int, provider: str):
        self.used_today = used_today
        self.limit_today = limit_today
        self.provider = provider
        super().__init__(f"AI daily limit reached for {provider}: {used_today} / {limit_today} calls today.")


class BudgetExceededError(LLMError):
    """Raised when an API call would exceed the hard USD budget limit."""

    def __init__(self, spent_usd: float, limit_usd: float, estimated_usd: float):
        self.spent_usd = spent_usd
        self.limit_usd = limit_usd
        self.estimated_usd = estimated_usd
        super().__init__(
            f"AI budget limit reached: spent ${spent_usd:.4f} / ${limit_usd:.2f} "
            f"(estimated call: ${estimated_usd:.4f})."
        )


@dataclass(frozen=True)
class LLMRequest:
    model: str
    system: str
    user: str
    max_tokens: int = 2000
    temperature: float = 0.2


@dataclass(frozen=True)
class LLMUsage:
    input_tokens: int
    output_tokens: int
    model: str
    cost_usd: float
    provider: str = "anthropic"
    cost_known: bool = True


@dataclass(frozen=True)
class LLMResponse:
    text: str
    usage: LLMUsage
    stop_reason: str = ""


class LLMClient(Protocol):
    """Thin provider interface: swap any adapter without touching orchestration."""

    def complete(self, request: LLMRequest) -> LLMResponse: ...


def redact_secrets(text: str) -> str:
    """Redact all configured AI API keys and notification tokens before logging or displaying errors."""
    redacted = notify_mod._redact(text)
    for env_key in ai_config.ALL_SECRET_ENV_KEYS:
        secret = core_config.env(env_key)
        if secret:
            redacted = redacted.replace(secret, "***")
    return redacted


def _check_http_status(resp, provider_label: str) -> dict:
    if resp.status_code == 429:
        snippet = redact_secrets(getattr(resp, "text", "")[:200])
        raise RateLimitError(f"{provider_label} HTTP 429 (rate limit): {snippet}")
    if resp.status_code != 200:
        snippet = redact_secrets(getattr(resp, "text", "")[:300])
        raise LLMError(f"{provider_label} HTTP {resp.status_code}: {snippet}")
    try:
        return resp.json()
    except ValueError as e:
        raise LLMError(f"{provider_label} returned invalid JSON: {e}") from None


def _build_usage(in_tok: int, out_tok: int, model: str, provider: str) -> LLMUsage:
    est = classifier.estimate_cost_usd_optional(in_tok, out_tok, model, provider_name=provider)
    return LLMUsage(
        input_tokens=in_tok,
        output_tokens=out_tok,
        model=model,
        cost_usd=0.0 if est is None else est,
        provider=provider,
        cost_known=est is not None,
    )


def _post_json(url: str, headers: dict, body: dict, timeout: int, provider_label: str):
    try:
        return requests.post(url, headers=headers, json=body, timeout=timeout)
    except requests.RequestException as e:
        raise LLMError(f"{provider_label} request failed: {redact_secrets(str(e))}") from None


# --- Adapter 1: Anthropic Messages API (/v1/messages) -----------------------------------------

def _parse_claude_response(resp, fallback_model: str) -> LLMResponse:
    data = _check_http_status(resp, "Claude API")
    blocks = data.get("content") or []
    text = "\n".join(b.get("text", "") for b in blocks if isinstance(b, dict) and b.get("type") == "text").strip()
    if not text:
        raise LLMError("Claude API returned an empty text response.")
    raw_usage = data.get("usage") or {}
    in_tok, out_tok = int(raw_usage.get("input_tokens") or 0), int(raw_usage.get("output_tokens") or 0)
    used_model = str(data.get("model") or fallback_model)
    return LLMResponse(
        text=text,
        usage=_build_usage(in_tok, out_tok, used_model, "anthropic"),
        stop_reason=str(data.get("stop_reason") or ""),
    )


class ClaudeClient:
    """Thin HTTP adapter for Anthropic Messages API using `requests`."""

    provider_name = "anthropic"

    def __init__(self, api_key: str | None = None, api_url: str | None = None, timeout: int = 120):
        self._explicit_key = api_key
        self._explicit_url = api_url
        self.timeout = timeout

    def _get_key(self) -> str:
        key = (self._explicit_key if self._explicit_key is not None else ai_config.api_key("anthropic")).strip()
        if not key:
            raise MissingAPIKeyError("ANTHROPIC_API_KEY is not set in environment / .env.")
        return key

    def _endpoint(self) -> str:
        if self._explicit_url:
            return self._explicit_url
        base = ai_config.base_url("anthropic")
        return base if base.endswith("/messages") else f"{base}/v1/messages"

    def complete(self, request: LLMRequest) -> LLMResponse:
        headers = {
            "x-api-key": self._get_key(),
            "anthropic-version": ANTHROPIC_VERSION,
            "content-type": "application/json",
        }
        body = {
            "model": request.model,
            "max_tokens": int(request.max_tokens),
            "temperature": float(request.temperature),
            "system": request.system,
            "messages": [{"role": "user", "content": request.user}],
        }
        resp = _post_json(self._endpoint(), headers, body, self.timeout, "Claude API")
        return _parse_claude_response(resp, request.model)


# --- Adapter 2: Google Gemini API (x-goog-api-key header, never ?key= in URL) -----------------

def _parse_gemini_response(resp, fallback_model: str) -> LLMResponse:
    data = _check_http_status(resp, "Gemini API")
    candidates = data.get("candidates") or []
    parts = ((candidates[0].get("content") or {}).get("parts") or []) if candidates else []
    text = "\n".join(p.get("text", "") for p in parts if isinstance(p, dict) and p.get("text")).strip()
    if not text:
        raise LLMError("Gemini API returned an empty text response.")
    meta = data.get("usageMetadata") or {}
    in_tok = int(meta.get("promptTokenCount") or 0)
    out_tok = int(meta.get("candidatesTokenCount") or 0)
    finish = str(candidates[0].get("finishReason") or "") if candidates else ""
    return LLMResponse(
        text=text,
        usage=_build_usage(in_tok, out_tok, fallback_model, "gemini"),
        stop_reason=finish,
    )


class GeminiClient:
    """Thin HTTP adapter for Google Gemini generateContent API using `x-goog-api-key` header."""

    provider_name = "gemini"

    def __init__(self, api_key: str | None = None, base_url: str | None = None, timeout: int = 120):
        self._explicit_key = api_key
        self._explicit_base = base_url
        self.timeout = timeout

    def _get_key(self) -> str:
        key = (self._explicit_key if self._explicit_key is not None else ai_config.api_key("gemini")).strip()
        if not key:
            raise MissingAPIKeyError("GEMINI_API_KEY is not set in environment / .env.")
        return key

    def complete(self, request: LLMRequest) -> LLMResponse:
        base = (self._explicit_base or ai_config.base_url("gemini")).rstrip("/")
        url = f"{base}/v1beta/models/{request.model}:generateContent"
        headers = {"x-goog-api-key": self._get_key(), "content-type": "application/json"}
        body = {
            "systemInstruction": {"parts": [{"text": request.system}]},
            "contents": [{"role": "user", "parts": [{"text": request.user}]}],
            "generationConfig": {
                "maxOutputTokens": int(request.max_tokens),
                "temperature": float(request.temperature),
            },
        }
        resp = _post_json(url, headers, body, self.timeout, "Gemini API")
        return _parse_gemini_response(resp, request.model)


# --- Adapter 3: OpenAI-compatible (/chat/completions) for OpenAI/OpenRouter/Groq/Ollama/Custom -

def _parse_openai_response(resp, fallback_model: str, provider_name: str) -> LLMResponse:
    data = _check_http_status(resp, f"{provider_name} API")
    choices = data.get("choices") or []
    message = (choices[0].get("message") or {}) if choices else {}
    content = message.get("content")
    if isinstance(content, list):
        text = "\n".join(p.get("text", "") for p in content if isinstance(p, dict)).strip()
    else:
        text = str(content or "").strip()
    if not text:
        raise LLMError(f"{provider_name} API returned an empty text response.")
    raw_usage = data.get("usage") or {}
    in_tok = int(raw_usage.get("prompt_tokens") or 0)
    out_tok = int(raw_usage.get("completion_tokens") or 0)
    used_model = str(data.get("model") or fallback_model)
    finish = str(choices[0].get("finish_reason") or "") if choices else ""
    return LLMResponse(
        text=text,
        usage=_build_usage(in_tok, out_tok, used_model, provider_name),
        stop_reason=finish,
    )


class OpenAICompatibleClient:
    """Shared HTTP adapter for OpenAI, OpenRouter, Groq, Ollama, and custom /chat/completions endpoints."""

    def __init__(
        self,
        provider_name: str = "openai",
        api_key: str | None = None,
        base_url: str | None = None,
        timeout: int = 120,
    ):
        self.provider_name = provider_name
        self._explicit_key = api_key
        self._explicit_base = base_url
        self.timeout = timeout

    def _get_key(self) -> str:
        spec = ai_config.provider_spec(self.provider_name)
        key = (self._explicit_key if self._explicit_key is not None else ai_config.api_key(self.provider_name)).strip()
        if spec.requires_key and not key:
            missing = spec.api_key_env or "AI_API_KEY"
            raise MissingAPIKeyError(f"{missing} is not set in environment / .env.")
        return key

    def _endpoint(self) -> str:
        base = (self._explicit_base or ai_config.base_url(self.provider_name)).rstrip("/")
        if not base:
            raise LLMError(f"AI_BASE_URL is not configured for provider '{self.provider_name}'.")
        return base if base.endswith("/chat/completions") else f"{base}/chat/completions"

    def complete(self, request: LLMRequest) -> LLMResponse:
        headers = {"content-type": "application/json"}
        key = self._get_key()
        if key:
            headers["Authorization"] = f"Bearer {key}"
        body = {
            "model": request.model,
            "max_tokens": int(request.max_tokens),
            "temperature": float(request.temperature),
            "messages": [
                {"role": "system", "content": request.system},
                {"role": "user", "content": request.user},
            ],
        }
        resp = _post_json(self._endpoint(), headers, body, self.timeout, f"{self.provider_name} API")
        return _parse_openai_response(resp, request.model, self.provider_name)


def create_client(provider_name: str | None = None) -> LLMClient:
    """Build the matching HTTP adapter for the active (or specified) provider preset."""
    spec = ai_config.provider_spec(provider_name)
    if spec.protocol == "anthropic":
        return ClaudeClient()
    if spec.protocol == "gemini":
        return GeminiClient()
    return OpenAICompatibleClient(provider_name=spec.name)


# --- Budget & Daily Limit Guard ---------------------------------------------------------------

class BudgetGuardedClient:
    """Enforces per-provider USD budget & AI_DAILY_LIMIT before calling any LLMClient and logs usage in SQLite."""

    def __init__(self, client: LLMClient, database: ai_db.AIDatabase, *, provider: str | None = None):
        self.client = client
        self.db = database
        self.provider = provider or getattr(client, "provider_name", None) or ai_config.active_provider()

    def check_limits(self, estimated_cost_usd: float | None) -> ai_config.BudgetPolicy:
        policy = ai_config.budget_policy(self.provider)
        if policy.daily_limit > 0:
            used_today = self.db.daily_call_count(self.provider)
            if used_today >= policy.daily_limit:
                raise DailyLimitExceededError(used_today, policy.daily_limit, self.provider)
        if policy.mode == "usd_capped" and policy.budget_usd is not None:
            spent = self.db.total_spent_usd(provider=self.provider)
            est = max(0.0, estimated_cost_usd) if estimated_cost_usd is not None else 0.0
            if spent >= policy.budget_usd or (estimated_cost_usd is not None and spent + est > policy.budget_usd):
                raise BudgetExceededError(spent_usd=spent, limit_usd=policy.budget_usd, estimated_usd=est)
        return policy

    def complete(
        self,
        request: LLMRequest,
        *,
        job_id: int | None = None,
        estimated_cost_usd: float | None = None,
    ) -> LLMResponse:
        if estimated_cost_usd is None:
            est_in = classifier.estimate_tokens(request.system + "\n" + request.user, prompt_overhead=0)
            estimated_cost_usd = classifier.estimate_cost_usd_optional(
                est_in, request.max_tokens // 2, request.model, provider_name=self.provider,
            )

        policy = self.check_limits(estimated_cost_usd)
        response = self.client.complete(request)
        recorded_cost = 0.0 if policy.mode == "local" else response.usage.cost_usd
        self.db.record_usage(
            job_id=job_id,
            model=response.usage.model,
            input_tokens=response.usage.input_tokens,
            output_tokens=response.usage.output_tokens,
            cost_usd=recorded_cost,
            provider=self.provider,
        )
        return response
