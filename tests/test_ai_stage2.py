"""Stage 2 tests: light-transparent prompts, task chunking, TL;DR extraction, Claude adapter, budget guard, redaction."""

from pathlib import Path

import pytest
import requests

from moodle_sync.ai import classifier, db as ai_db, extractors, llm, prompts


def _doc(tmp_path: Path, name: str = "lec.pdf", text: str = "Sample study content.", **kwargs) -> extractors.ExtractedDocument:
    defaults = dict(
        path=tmp_path / name,
        file_type="pdf",
        pages=[text],
        text=text,
        page_count=1,
        char_count=len(text),
        text_density=float(len(text)),
        low_text_warning=False,
        warnings=[],
        tabular_context="",
    )
    defaults.update(kwargs)
    return extractors.ExtractedDocument(**defaults)


class TestPrompts:
    @pytest.mark.parametrize("mode, expected_phrases", [
        (classifier.AnalysisMode.NOTES, ["Rdzeń tematu", "ograniczenia", "5 pytań"]),
        (classifier.AnalysisMode.WORKFLOW, ["pytanie badawcze", "artefakty", "walidacja", "pułap"]),
        (classifier.AnalysisMode.OPTIONS, ["Tabela porównawcza", "temat"]),
        (classifier.AnalysisMode.SOLUTIONS, ["pułap", "procedur"]),
        (classifier.AnalysisMode.ENGLISH, ["BRAK ŹRÓDŁA", "C1", "ABCD"]),
        (classifier.AnalysisMode.NOTEBOOK_MAP, ["TODO", "biblioteki", "zweryfikować"]),
    ])
    def test_all_modes_build_light_transparent_prompts(self, tmp_path, mode, expected_phrases):
        doc = _doc(tmp_path, text="Treść wykładu i materiału ze studiów.")
        payload = prompts.build_prompt(mode, doc, course_name="Uczenie maszynowe")
        combined = (payload.system + "\n" + payload.user).lower()
        assert "tl;dr" in combined
        assert "light transparent" in combined or "dlaczego" in combined
        for phrase in expected_phrases:
            assert phrase.lower() in combined
        assert "Treść wykładu i materiału ze studiów." in payload.user

    def test_prompt_injects_tabular_context_custom_instruction_and_scan_warning(self, tmp_path):
        doc = _doc(
            tmp_path,
            text="Minimalny tekst ze skanu",
            low_text_warning=True,
            warnings=["low_text"],
            tabular_context="- **sales.csv** (100x3): kolumny: id, region, revenue",
        )
        payload = prompts.build_prompt(
            classifier.AnalysisMode.WORKFLOW,
            doc,
            course_name="Analiza danych",
            custom_instruction="Skup się na walidacji krzyżowej i temacie 2",
            page_range="3-8",
        )
        assert "sales.csv" in payload.user
        assert "Skup się na walidacji krzyżowej i temacie 2" in payload.user
        assert "3-8" in payload.user
        assert "nisk" in payload.user.lower() and "skan" in payload.user.lower()

    def test_split_task_chunks_for_long_problem_sets(self):
        long_text = "\n\n".join(
            f"Zadanie {i}. Rozwiąż równanie różniczkowe numer {i} i podaj warunki brzegowe."
            for i in range(1, 15)
        )
        chunks = prompts.split_task_chunks(long_text, max_tasks_per_chunk=6)
        assert len(chunks) == 3
        assert "Zadanie 1." in chunks[0][1] and "Zadanie 6." in chunks[0][1]
        assert "Zadanie 7." in chunks[1][1] and "Zadanie 12." in chunks[1][1]
        assert "Zadanie 13." in chunks[2][1] and "Zadanie 14." in chunks[2][1]

    def test_extract_tldr_parses_five_bullets(self):
        md = (
            "# Notatki\n\n"
            "## TL;DR\n"
            "- Punkt pierwszy\n"
            "- Punkt drugi\n"
            "- Punkt trzeci\n"
            "- Punkt czwarty\n"
            "- Punkt piąty\n"
            "- Punkt szósty (nadmiarowy)\n\n"
            "## Rdzeń tematu\n"
            "- Coś innego\n"
        )
        bullets = prompts.extract_tldr(md, max_bullets=5)
        assert bullets == [
            "Punkt pierwszy", "Punkt drugi", "Punkt trzeci", "Punkt czwarty", "Punkt piąty",
        ]


class FakeClient:
    """Custom provider adapter demonstrating easy provider swap without touching core."""

    def __init__(self, reply: str = "## TL;DR\n- Ok", in_tok: int = 500, out_tok: int = 200):
        self.reply = reply
        self.in_tok = in_tok
        self.out_tok = out_tok
        self.calls: list[llm.LLMRequest] = []

    def complete(self, request: llm.LLMRequest) -> llm.LLMResponse:
        self.calls.append(request)
        cost = classifier.estimate_cost_usd(self.in_tok, self.out_tok, request.model)
        return llm.LLMResponse(
            text=self.reply,
            usage=llm.LLMUsage(
                input_tokens=self.in_tok,
                output_tokens=self.out_tok,
                model=request.model,
                cost_usd=cost,
            ),
            stop_reason="end_turn",
        )


class TestClaudeAdapterAndBudgetGuard:
    def test_claude_client_calls_anthropic_messages_api_and_parses_usage(self, monkeypatch):
        monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-secret-key-999")
        captured = {}

        class FakeResp:
            status_code = 200

            def json(self):
                return {
                    "content": [{"type": "text", "text": "## TL;DR\n- Gotowe notatki"}],
                    "model": "claude-haiku-4-5",
                    "stop_reason": "end_turn",
                    "usage": {"input_tokens": 1200, "output_tokens": 300},
                }

        def fake_post(url, headers=None, json=None, timeout=None):
            captured["url"] = url
            captured["headers"] = headers
            captured["json"] = json
            return FakeResp()

        monkeypatch.setattr(llm.requests, "post", fake_post)
        client = llm.ClaudeClient()
        resp = client.complete(llm.LLMRequest(
            model="claude-haiku-4-5", system="Be concise", user="Explain PCA", max_tokens=1500,
        ))
        assert captured["url"] == "https://api.anthropic.com/v1/messages"
        assert captured["headers"]["x-api-key"] == "sk-ant-secret-key-999"
        assert captured["headers"]["anthropic-version"] == "2023-06-01"
        assert resp.text == "## TL;DR\n- Gotowe notatki"
        assert resp.usage.input_tokens == 1200
        assert resp.usage.output_tokens == 300
        # 1200 * $1/1M + 300 * $5/1M = 0.0012 + 0.0015 = 0.0027
        assert resp.usage.cost_usd == pytest.approx(0.0027)

    def test_claude_client_never_leaks_api_key_in_errors(self, monkeypatch):
        secret = "sk-ant-very-secret-token-12345"
        monkeypatch.setenv("ANTHROPIC_API_KEY", secret)

        def broken_post(url, **kwargs):
            raise requests.ConnectionError(f"Failed calling {url} with key={secret}")

        monkeypatch.setattr(llm.requests, "post", broken_post)
        client = llm.ClaudeClient()
        with pytest.raises(llm.LLMError) as exc_info:
            client.complete(llm.LLMRequest(model="claude-haiku-4-5", system="s", user="u"))
        assert secret not in str(exc_info.value)
        assert "***" in str(exc_info.value)

    def test_claude_client_requires_api_key(self):
        client = llm.ClaudeClient()
        with pytest.raises(llm.MissingAPIKeyError):
            client.complete(llm.LLMRequest(model="claude-haiku-4-5", system="s", user="u"))

    def test_budget_guard_records_usage_and_blocks_when_limit_exceeded(self, tmp_path, monkeypatch):
        monkeypatch.setenv("AI_BUDGET_USD", "0.02")
        database = ai_db.AIDatabase(tmp_path / "ai.db")
        job, _ = database.upsert_discovered(
            sha256="b1", source_path="/tmp/a.pdf", course_name="ML", filename="a.pdf",
            status=ai_db.JobStatus.PROPOSED, detected_mode="notes", selected_model="light",
        )
        fake = FakeClient(in_tok=1000, out_tok=500)  # Haiku cost = $0.0035
        guarded = llm.BudgetGuardedClient(fake, database)

        resp = guarded.complete(
            llm.LLMRequest(model="claude-haiku-4-5", system="s", user="short text", max_tokens=1000),
            job_id=job.id,
            estimated_cost_usd=0.0035,
        )
        assert resp.usage.cost_usd == pytest.approx(0.0035)
        assert database.total_spent_usd() == pytest.approx(0.0035)
        assert len(fake.calls) == 1

        # Push spend over the $0.02 budget -> next call MUST be blocked BEFORE calling fake client
        database.record_usage(job.id, "claude-sonnet-4-5", 1000, 1000, 0.018)
        with pytest.raises(llm.BudgetExceededError) as exc_info:
            guarded.complete(
                llm.LLMRequest(model="claude-haiku-4-5", system="s", user="another", max_tokens=1000),
                job_id=job.id,
                estimated_cost_usd=0.002,
            )
        assert exc_info.value.spent_usd >= 0.02
        assert exc_info.value.limit_usd == pytest.approx(0.02)
        assert len(fake.calls) == 1  # underlying LLM client was NEVER called
