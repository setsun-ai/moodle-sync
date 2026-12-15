"""Provider-agnostic LLM client interface, Claude Messages API adapter, and SQLite budget guard."""

from dataclasses import dataclass
from typing import Protocol

import requests

from .. import notify as notify_mod
from . import classifier, config as ai_config, db as ai_db

ANTHROPIC_API_URL = "https://api.anthropic.com/v1/messages"
ANTHROPIC_VERSION = "2023-06-01"


class LLMError(RuntimeError):
    """Base error for LLM provider failures (all secrets redacted)."""


class MissingAPIKeyError(LLMError):
    """Raised when the configured LLM provider API key is missing."""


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


@dataclass(frozen=True)
class LLMResponse:
    text: str
    usage: LLMUsage
    stop_reason: str = ""


class LLMClient(Protocol):
    """Thin provider interface: swap ClaudeClient for any other provider without touching orchestration."""

    def complete(self, request: LLMRequest) -> LLMResponse: ...


def redact_secrets(text: str) -> str:
    """Redact API keys and notification tokens before logging or displaying errors."""
    redacted = notify_mod._redact(text)
    key = ai_config.api_key()
    if key:
        redacted = redacted.replace(key, "***")
    return redacted


class ClaudeClient:
    """Thin HTTP adapter for Anthropic Messages API using `requests` (zero extra SDK dependencies)."""

    def __init__(self, api_key: str | None = None, api_url: str = ANTHROPIC_API_URL, timeout: int = 120):
        self._explicit_key = api_key
        self.api_url = api_url
        self.timeout = timeout

    def _get_key(self) -> str:
        key = (self._explicit_key if self._explicit_key is not None else ai_config.api_key()).strip()
        if not key:
            raise MissingAPIKeyError("ANTHROPIC_API_KEY is not set in environment / .env.")
        return key

    def complete(self, request: LLMRequest) -> LLMResponse:
        key = self._get_key()
        headers = {
            "x-api-key": key,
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
        try:
            resp = requests.post(self.api_url, headers=headers, json=body, timeout=self.timeout)
        except requests.RequestException as e:
            raise LLMError(f"Claude API request failed: {redact_secrets(str(e))}") from None

        if resp.status_code != 200:
            snippet = redact_secrets(getattr(resp, "text", "")[:300])
            raise LLMError(f"Claude API HTTP {resp.status_code}: {snippet}")

        try:
            data = resp.json()
        except ValueError as e:
            raise LLMError(f"Claude API returned invalid JSON: {e}") from None

        blocks = data.get("content") or []
        text_parts = [b.get("text", "") for b in blocks if isinstance(b, dict) and b.get("type") == "text"]
        text = "\n".join(p for p in text_parts if p).strip()
        if not text:
            raise LLMError("Claude API returned an empty text response.")

        raw_usage = data.get("usage") or {}
        in_tok = int(raw_usage.get("input_tokens") or 0)
        out_tok = int(raw_usage.get("output_tokens") or 0)
        used_model = str(data.get("model") or request.model)
        cost = classifier.estimate_cost_usd(in_tok, out_tok, used_model)

        return LLMResponse(
            text=text,
            usage=LLMUsage(input_tokens=in_tok, output_tokens=out_tok, model=used_model, cost_usd=cost),
            stop_reason=str(data.get("stop_reason") or ""),
        )


class BudgetGuardedClient:
    """Enforces the hard USD budget limit before calling any LLMClient and records actual usage in SQLite."""

    def __init__(self, client: LLMClient, database: ai_db.AIDatabase):
        self.client = client
        self.db = database

    def check_budget(self, estimated_cost_usd: float) -> tuple[float, float]:
        spent = self.db.total_spent_usd()
        limit = ai_config.budget_usd()
        if spent >= limit or (spent + max(0.0, estimated_cost_usd)) > limit:
            raise BudgetExceededError(spent_usd=spent, limit_usd=limit, estimated_usd=estimated_cost_usd)
        return spent, limit

    def complete(
        self,
        request: LLMRequest,
        *,
        job_id: int | None = None,
        estimated_cost_usd: float | None = None,
    ) -> LLMResponse:
        if estimated_cost_usd is None:
            est_in = classifier.estimate_tokens(request.system + "\n" + request.user, prompt_overhead=0)
            estimated_cost_usd = classifier.estimate_cost_usd(est_in, request.max_tokens // 2, request.model)

        self.check_budget(estimated_cost_usd)
        response = self.client.complete(request)
        self.db.record_usage(
            job_id=job_id,
            model=response.usage.model,
            input_tokens=response.usage.input_tokens,
            output_tokens=response.usage.output_tokens,
            cost_usd=response.usage.cost_usd,
        )
        return response
