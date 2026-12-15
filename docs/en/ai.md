# AI Study Assistant

🇵🇱 [Wersja polska](../pl/ai.md) · [← README](../../README.md)

The AI study assistant is **optional and off by default** (`AI_ENABLED=0`). When you turn it on, newly downloaded course materials go through a free local Stage 0 sieve (SHA-256 deduplication, auto-skip for junk files, local text extraction, token and cost estimation) and appear as interactive proposal cards in Telegram. **Nothing is sent to an AI model until you tap a button on a specific card.**

Interactive proposal cards and the `/menu` → **🧠 AI** submenu work in Telegram (just like the rest of the interactive bot). You can also control, dry-run, and poll the module from the command line (`python -m moodle_sync ai ...`).

## Quick configuration (`.env`)

Pick one provider and paste its 2–3 lines into `.env`. If `AI_PROVIDER` is omitted, moodle-sync auto-detects it from the configured key (`ANTHROPIC_API_KEY` → `GEMINI_API_KEY` → `OPENAI_API_KEY` → `OPENROUTER_API_KEY` → `GROQ_API_KEY`). No extra Python SDKs are required — every adapter uses `requests`.

```env
# Google Gemini (free tier by default; add GEMINI_BUDGET_USD>0 for a paid cap)
GEMINI_API_KEY=AIza...
AI_DAILY_LIMIT=20

# Anthropic (Claude)
ANTHROPIC_API_KEY=sk-ant-...
AI_BUDGET_USD=3.50

# OpenAI
OPENAI_API_KEY=sk-...
OPENAI_BUDGET_USD=5.00

# OpenRouter
OPENROUTER_API_KEY=sk-or-...
OPENROUTER_BUDGET_USD=5.00

# Groq (free tier by default; add GROQ_BUDGET_USD>0 for a paid cap)
GROQ_API_KEY=gsk_...
AI_DAILY_LIMIT=30

# Ollama (local & free — no API key required)
AI_PROVIDER=ollama
OLLAMA_BASE_URL=http://localhost:11434/v1
OLLAMA_FAST_MODEL=llama3.2
```

For any other OpenAI-compatible server, set `AI_PROVIDER=custom`, `AI_BASE_URL=...`, and `AI_API_KEY=...`. You can override the fast/strong model pair per provider (`GEMINI_FAST_MODEL`, `OPENAI_STRONG_MODEL`, `OLLAMA_STRONG_MODEL`, …) or globally (`AI_FAST_MODEL`, `AI_STRONG_MODEL`).

> **Optional extractors:** PDF (`pdftotext`), PPTX (pure-stdlib ZIP/XML), IPYNB, PY, CSV, and TSV work out of the box. For native Python PDF/PPTX extraction and `.xlsx` table previews, optionally install: `pip install ".[ai]"` (`pypdf`, `python-pptx`, `openpyxl`).

## Budgets, daily limits, and rate limits

Usage is stored per provider in `ai_state.db` (backed up and restored alongside `state.json`), so spending on one provider never mixes with another.

| Provider type | Default mode | How limits work |
|---|---|---|
| **Ollama** | Local · free | Always `$0.00`, ignores `AI_BUDGET_USD`, no key needed |
| **Gemini, Groq** | Free tier | Ignores `AI_BUDGET_USD` unless you explicitly set `GEMINI_BUDGET_USD>0` / `GROQ_BUDGET_USD>0`; shows daily counter (`📊 Today: X / Y`) |
| **Anthropic, OpenAI, OpenRouter, Custom** | USD budget | Uses `<PROVIDER>_BUDGET_USD`, falling back to `AI_BUDGET_USD` (default `3.50`). Setting `0` disables the USD cap and shows `(unlimited)` |

- **Daily cap (`AI_DAILY_LIMIT`):** optional per-provider daily call limit for the current local day (`0` = unlimited).
- **Unknown models:** models outside the built-in pricing table are never blocked; token counts are shown as `(cost unknown)`.
- **HTTP 429 (rate limit):** returns a clear message in Telegram without marking the card failed or skipped, so you can tap it again later or switch providers under **🔌 Provider ▸**.

## Telegram UI & proposal cards

Open **`/menu` → 🧠 AI** (or type `/ai`) to toggle AI on/off, check your provider's budget or daily usage, switch providers (**🔌 Provider ▸**), and pick which courses are analysed (**📘 Courses ▸** with *All*, *This term*, and *Clear all*).

Each candidate document arrives as a compact proposal card:

```text
🧠 AI Proposal #7
📄 lecture_03.pdf
📘 Course: Machine Learning
🏷 Type: Notes · Pages/sections: 18 · ~3,800 tok.
🔌 Anthropic · model: claude-haiku-4-5
💵 Est. cost: ⚡ ~$0.0098 ✓ | 🧠 ~$0.0294
Reply to this message to narrow scope (e.g. page range or task numbers).

[ 📝 Notes ]  [ 🧭 Workflow ]
[ 🧮 Solve ]  [ 📋 Options ]
[ ✓ Fast ]    [ 🧠 Strong ]  [ ⏭ Skip ]
```

- **5 "light transparent" modes:** Notes (lectures/slides), Workflow (project/lab briefs, with a 2-step Options table for multi-topic briefs), Solutions (auto-chunked for >8 tasks), English Exercises (never guesses unseen audio/video/charts), and Notebook Map (IPYNB/PY with base64 outputs stripped).
- **Reply refinement:** reply to any proposal card with e.g. `pages 12-25`, `tasks 1-8`, or `topic 2` before tapping a button to recalculate tokens/cost and narrow oversized files (`AI_MAX_PAGES=40`, `AI_MAX_CHARS=80000`).
- **Output:** original files are never modified. Results arrive in Telegram as a 5-bullet TL;DR plus the full `.ai.md` attachment, saved to `<course>/ai-notes/<name>.ai.md` (and uploaded immediately to cloud storage when `KEEP_LOCAL=0`).

## CLI commands

| Command | What it does |
|---|---|
| `python -m moodle_sync ai status` | Show toggle, active provider, models, budget/daily counter, and job counts |
| `python -m moodle_sync ai on` / `off` | Persist `AI_ENABLED=1` / `0` in `.env` (clears stale queue when turning on) |
| `python -m moodle_sync ai scan --dry-run [--dir PATH]` | Local Stage 0 sieve & cost estimate with zero network/API calls (falls back to `state.json` / `rclone lsf` when `DOWNLOAD_DIR` is empty) |
| `python -m moodle_sync ai poll [--timeout N]` | Process pending Telegram button taps and replies without a 24/7 bot |
| `python -m moodle_sync run --ai` / `--no-ai` | Force AI on or off for a single sync run |

## Privacy & API keys

- **Keys stay in `.env`:** API keys are read exclusively from `.env` / environment variables (never entered via Telegram chat, never logged, and never backed up to the cloud). Gemini uses the `x-goog-api-key` header (never `?key=` in URLs).
- **Explicit approval only:** detection, deduplication, extraction, and cost estimation run locally. Text is sent to an external provider only after you tap an approval button on a specific card — or never leaves your machine when using local **Ollama**.
- **University rules:** check your university's policy before sending copyrighted course materials to third-party AI APIs (→ [Responsible use](responsible-use.md)).
