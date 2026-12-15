"""Part 1 TDD tests: multi-provider presets, auto-detection, secret redaction, and 3 HTTP adapters (requests only)."""

import pytest
import requests

from moodle_sync import notify
from moodle_sync.ai import config as ai_config, llm


class TestProviderPresetsAndAutoDetect:
    def test_auto_detects_provider_in_priority_order_with_backwards_compat(self, monkeypatch):
        # Default fallback with no keys -> anthropic
        assert ai_config.active_provider() == "anthropic"
        assert ai_config.missing_key_env() == "ANTHROPIC_API_KEY"

        # Single key detection
        monkeypatch.setenv("GROQ_API_KEY", "gsk_1")
        assert ai_config.active_provider() == "groq"
        monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-1")
        assert ai_config.active_provider() == "openrouter"
        monkeypatch.setenv("OPENAI_API_KEY", "sk-oa-1")
        assert ai_config.active_provider() == "openai"
        monkeypatch.setenv("GEMINI_API_KEY", "AIza-1")
        assert ai_config.active_provider() == "gemini"
        monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-1")
        assert ai_config.active_provider() == "anthropic"

        # Explicit AI_PROVIDER overrides auto-detection
        monkeypatch.setenv("AI_PROVIDER", "gemini")
        assert ai_config.active_provider() == "gemini"

    def test_shared_ai_api_key_and_ollama_no_key_required(self, monkeypatch):
        monkeypatch.setenv("AI_PROVIDER", "openai")
        monkeypatch.setenv("AI_API_KEY", "shared-secret")
        assert ai_config.api_key() == "shared-secret"
        assert ai_config.missing_key_env() == ""

        monkeypatch.setenv("AI_PROVIDER", "ollama")
        monkeypatch.delenv("AI_API_KEY", raising=False)
        assert ai_config.missing_key_env() == ""  # Ollama requires no key

    def test_per_provider_and_global_model_and_base_url_overrides(self, monkeypatch):
        monkeypatch.setenv("AI_PROVIDER", "gemini")
        assert "flash" in ai_config.model_light().lower()
        assert "pro" in ai_config.model_strong().lower()

        monkeypatch.setenv("AI_FAST_MODEL", "custom-fast")
        assert ai_config.model_light() == "custom-fast"
        monkeypatch.setenv("GEMINI_FAST_MODEL", "gemini-2.0-flash-lite")
        assert ai_config.model_light() == "gemini-2.0-flash-lite"  # per-provider wins over global

        monkeypatch.setenv("AI_PROVIDER", "ollama")
        assert "11434" in ai_config.base_url()
        monkeypatch.setenv("OLLAMA_BASE_URL", "http://192.168.1.10:11434/v1")
        assert ai_config.base_url() == "http://192.168.1.10:11434/v1"

    def test_all_provider_api_keys_are_redacted(self, monkeypatch):
        secrets = {
            "ANTHROPIC_API_KEY": "sk-ant-secret-111",
            "GEMINI_API_KEY": "AIza-secret-222",
            "OPENAI_API_KEY": "sk-openai-secret-333",
            "OPENROUTER_API_KEY": "sk-or-secret-444",
            "GROQ_API_KEY": "gsk-secret-555",
            "AI_API_KEY": "shared-secret-666",
        }
        for k, v in secrets.items():
            monkeypatch.setenv(k, v)
        raw = " | ".join(secrets.values())
        redacted_llm = llm.redact_secrets(raw)
        redacted_notify = notify._redact(raw)
        for v in secrets.values():
            assert v not in redacted_llm
            assert v not in redacted_notify


class TestThreeHttpAdapters:
    def test_gemini_adapter_uses_header_not_query_param_and_parses_usage(self, monkeypatch):
        monkeypatch.setenv("AI_PROVIDER", "gemini")
        monkeypatch.setenv("GEMINI_API_KEY", "AIza-super-secret")
        captured = {}

        class FakeResp:
            status_code = 200

            def json(self):
                return {
                    "candidates": [{"content": {"parts": [{"text": "## TL;DR\n- Gemini works"}]}, "finishReason": "STOP"}],
                    "usageMetadata": {"promptTokenCount": 900, "candidatesTokenCount": 250},
                }

        def fake_post(url, headers=None, json=None, timeout=None):
            captured["url"] = url
            captured["headers"] = headers
            captured["json"] = json
            return FakeResp()

        monkeypatch.setattr(llm.requests, "post", fake_post)
        client = llm.create_client("gemini")
        resp = client.complete(llm.LLMRequest(model="gemini-2.5-flash", system="Be concise", user="Explain SVM", max_tokens=1200))

        # Key MUST be in header x-goog-api-key, NEVER in URL query string!
        assert "?key=" not in captured["url"]
        assert "AIza-super-secret" not in captured["url"]
        assert captured["url"].endswith("/v1beta/models/gemini-2.5-flash:generateContent")
        assert captured["headers"]["x-goog-api-key"] == "AIza-super-secret"
        assert captured["json"]["systemInstruction"]["parts"][0]["text"] == "Be concise"
        assert captured["json"]["contents"][0]["parts"][0]["text"] == "Explain SVM"
        assert resp.text == "## TL;DR\n- Gemini works"
        assert resp.usage.input_tokens == 900
        assert resp.usage.output_tokens == 250
        assert resp.usage.provider == "gemini"

    def test_openai_compatible_adapter_works_for_openai_openrouter_groq_and_ollama(self, monkeypatch):
        captured_calls = []

        class FakeResp:
            status_code = 200

            def json(self):
                return {
                    "model": "gpt-4o-mini",
                    "choices": [{"message": {"content": "## TL;DR\n- OpenAI compatible"}, "finish_reason": "stop"}],
                    "usage": {"prompt_tokens": 600, "completion_tokens": 180},
                }

        def fake_post(url, headers=None, json=None, timeout=None):
            captured_calls.append((url, headers, json))
            return FakeResp()

        monkeypatch.setattr(llm.requests, "post", fake_post)

        # OpenAI with Bearer token
        monkeypatch.setenv("AI_PROVIDER", "openai")
        monkeypatch.setenv("OPENAI_API_KEY", "sk-oa-secret")
        resp = llm.create_client("openai").complete(llm.LLMRequest(model="gpt-4o-mini", system="Sys", user="Usr"))
        assert captured_calls[-1][0] == "https://api.openai.com/v1/chat/completions"
        assert captured_calls[-1][1]["Authorization"] == "Bearer sk-oa-secret"
        assert resp.usage.input_tokens == 600 and resp.usage.output_tokens == 180 and resp.usage.provider == "openai"

        # OpenRouter
        monkeypatch.setenv("AI_PROVIDER", "openrouter")
        monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-secret")
        llm.create_client("openrouter").complete(llm.LLMRequest(model="google/gemini-2.5-flash", system="Sys", user="Usr"))
        assert captured_calls[-1][0] == "https://openrouter.ai/api/v1/chat/completions"
        assert captured_calls[-1][1]["Authorization"] == "Bearer sk-or-secret"

        # Ollama without any API key (no Authorization header, cost = 0.0)
        monkeypatch.setenv("AI_PROVIDER", "ollama")
        resp_ol = llm.create_client("ollama").complete(llm.LLMRequest(model="llama3.2", system="Sys", user="Usr"))
        assert captured_calls[-1][0] == "http://localhost:11434/v1/chat/completions"
        assert "Authorization" not in captured_calls[-1][1]
        assert resp_ol.usage.cost_usd == 0.0 and resp_ol.usage.provider == "ollama"

    @pytest.mark.parametrize("provider, env_key", [
        ("anthropic", "ANTHROPIC_API_KEY"),
        ("gemini", "GEMINI_API_KEY"),
        ("openai", "OPENAI_API_KEY"),
    ])
    def test_http_429_raises_rate_limit_error_and_timeout_raises_redacted_llm_error(self, monkeypatch, provider, env_key):
        monkeypatch.setenv("AI_PROVIDER", provider)
        monkeypatch.setenv(env_key, "secret-token-xyz")

        class Resp429:
            status_code = 429
            text = "Rate limit exceeded for key secret-token-xyz"

        monkeypatch.setattr(llm.requests, "post", lambda *a, **k: Resp429())
        client = llm.create_client(provider)
        with pytest.raises(llm.RateLimitError) as exc_429:
            client.complete(llm.LLMRequest(model="test-model", system="s", user="u"))
        assert "secret-token-xyz" not in str(exc_429.value)

        def timeout_post(*a, **k):
            raise requests.ReadTimeout("timed out with secret-token-xyz")

        monkeypatch.setattr(llm.requests, "post", timeout_post)
        with pytest.raises(llm.LLMError) as exc_to:
            client.complete(llm.LLMRequest(model="test-model", system="s", user="u"))
        assert "secret-token-xyz" not in str(exc_to.value)


class TestProviderSQLiteAndBudgets:
    def test_sqlite_migration_adds_provider_column_and_backfills_anthropic(self, tmp_path):
        import sqlite3

        from moodle_sync.ai import db as ai_db

        # Create a legacy pre-1.15 ai_state.db without api_usage.provider
        db_file = tmp_path / "legacy.db"
        conn = sqlite3.connect(db_file)
        conn.executescript("""
            CREATE TABLE jobs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                sha256 TEXT NOT NULL UNIQUE,
                source_path TEXT NOT NULL,
                course_name TEXT NOT NULL,
                filename TEXT NOT NULL,
                status TEXT NOT NULL,
                created_at REAL NOT NULL,
                updated_at REAL NOT NULL
            );
            CREATE TABLE api_usage (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                job_id INTEGER,
                model TEXT NOT NULL,
                input_tokens INTEGER NOT NULL,
                output_tokens INTEGER NOT NULL,
                cost_usd REAL NOT NULL,
                created_at REAL NOT NULL
            );
            INSERT INTO api_usage(job_id, model, input_tokens, output_tokens, cost_usd, created_at)
            VALUES (NULL, 'claude-haiku-4-5', 1000, 500, 0.25, 1700000000);
        """)
        conn.commit()
        conn.close()

        database = ai_db.AIDatabase(db_file)
        assert database.total_spent_usd(provider="anthropic") == pytest.approx(0.25)
        assert database.total_spent_usd(provider="openai") == pytest.approx(0.0)

        database.record_usage(None, "gpt-4o-mini", 1000, 500, 0.10, provider="openai")
        assert database.total_spent_usd(provider="anthropic") == pytest.approx(0.25)
        assert database.total_spent_usd(provider="openai") == pytest.approx(0.10)

    def test_budget_policy_rules_for_paid_free_tier_local_and_unlimited(self, monkeypatch):
        monkeypatch.setenv("AI_BUDGET_USD", "3.72")

        # Anthropic inherits AI_BUDGET_USD=3.72
        p_ant = ai_config.budget_policy("anthropic")
        assert p_ant.mode == "usd_capped" and p_ant.budget_usd == pytest.approx(3.72)

        # Per-provider budget overrides AI_BUDGET_USD
        monkeypatch.setenv("OPENAI_BUDGET_USD", "5.00")
        p_oa = ai_config.budget_policy("openai")
        assert p_oa.mode == "usd_capped" and p_oa.budget_usd == pytest.approx(5.00)

        # Paid provider with budget=0 -> unlimited
        monkeypatch.setenv("OPENROUTER_BUDGET_USD", "0")
        p_or = ai_config.budget_policy("openrouter")
        assert p_or.mode == "usd_unlimited" and p_or.budget_usd is None

        # Ollama is ALWAYS local/free even when AI_BUDGET_USD is set
        p_ol = ai_config.budget_policy("ollama")
        assert p_ol.mode == "local" and p_ol.budget_usd is None

        # Gemini & Groq default to free_tier (ignoring AI_BUDGET_USD) until explicit *_BUDGET_USD > 0
        p_gem = ai_config.budget_policy("gemini")
        assert p_gem.mode == "free_tier" and p_gem.budget_usd is None
        p_grq = ai_config.budget_policy("groq")
        assert p_grq.mode == "free_tier" and p_grq.budget_usd is None

        monkeypatch.setenv("GEMINI_BUDGET_USD", "2.00")
        p_gem_paid = ai_config.budget_policy("gemini")
        assert p_gem_paid.mode == "usd_capped" and p_gem_paid.budget_usd == pytest.approx(2.00)

    def test_daily_limit_unknown_model_and_paid_zero_budget_enforcement(self, tmp_path, monkeypatch):
        from moodle_sync.ai import db as ai_db

        database = ai_db.AIDatabase(tmp_path / "ai.db")

        class DummyClient:
            provider_name = "gemini"

            def __init__(self):
                self.calls = 0

            def complete(self, req):
                self.calls += 1
                return llm.LLMResponse(
                    text="## TL;DR\n- Ok",
                    usage=llm.LLMUsage(input_tokens=400, output_tokens=100, model=req.model, cost_usd=0.0,
                                       provider="gemini", cost_known=False),
                )

        # Gemini free tier + AI_DAILY_LIMIT=2 + unknown custom model name -> NOT blocked by unknown cost, blocked on 3rd call today
        monkeypatch.setenv("AI_BUDGET_USD", "0.0001")  # must be ignored by Gemini free tier
        monkeypatch.setenv("AI_DAILY_LIMIT", "2")
        client = DummyClient()
        guarded = llm.BudgetGuardedClient(client, database, provider="gemini")
        req = llm.LLMRequest(model="my-brand-new-unknown-model", system="s", user="u")
        guarded.complete(req)
        guarded.complete(req)
        assert database.daily_call_count("gemini") == 2
        with pytest.raises(llm.DailyLimitExceededError) as exc:
            guarded.complete(req)
        assert exc.value.used_today == 2 and exc.value.limit_today == 2
        assert client.calls == 2

        # Paid provider with budget=0 never blocks by USD
        monkeypatch.setenv("AI_DAILY_LIMIT", "0")
        monkeypatch.setenv("OPENAI_BUDGET_USD", "0")
        oa_client = DummyClient()
        oa_client.provider_name = "openai"
        guarded_oa = llm.BudgetGuardedClient(oa_client, database, provider="openai")
        database.record_usage(None, "gpt-4o", 100_000, 50_000, 99.0, provider="openai")
        guarded_oa.complete(llm.LLMRequest(model="gpt-4o", system="s", user="u"))
        assert oa_client.calls == 1

    def test_http_429_keeps_job_proposed_so_user_can_retry_later(self, tmp_path, monkeypatch):
        from moodle_sync.ai import classifier, db as ai_db, service

        dl = tmp_path / "downloads"
        py_file = dl / "ML" / "Labs" / "starter.py"
        py_file.parent.mkdir(parents=True)
        py_file.write_text("# TODO: implement gradient descent\ndef train(x, y):\n    pass\n", encoding="utf-8")

        database = ai_db.AIDatabase(tmp_path / "ai.db")
        ingest = service.ingest_new_files([py_file], download_root=dl, db=database)
        job = ingest.proposed[0]

        class FlakyClient:
            provider_name = "gemini"

            def __init__(self):
                self.attempt = 0

            def complete(self, req):
                self.attempt += 1
                if self.attempt == 1:
                    raise llm.RateLimitError("Gemini HTTP 429")
                return llm.LLMResponse(
                    text="## TL;DR\n- Udało się za drugim razem",
                    usage=llm.LLMUsage(300, 100, req.model, 0.0, provider="gemini", cost_known=True),
                )

        flaky = FlakyClient()
        res1 = service.execute_job(job.id, classifier.AnalysisMode.NOTEBOOK_MAP, db=database, client=flaky, download_root=dl)
        assert res1.status == "rate_limited"
        # Job stays PROPOSED (NOT failed/skipped) and cache stays intact!
        after_429 = database.get_job(job.id)
        assert after_429.status == ai_db.JobStatus.PROPOSED
        assert after_429.cached_pages_json != ""

        # Clicking again later succeeds cleanly!
        res2 = service.execute_job(job.id, classifier.AnalysisMode.NOTEBOOK_MAP, db=database, client=flaky, download_root=dl)
        assert res2.status == "done"
        assert database.get_job(job.id).status == ai_db.JobStatus.DONE
