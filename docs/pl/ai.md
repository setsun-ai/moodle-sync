# Asystent AI do materiałów

🇬🇧 [English version](../en/ai.md) · [← README](../../README.pl.md)

Asystent AI jest **opcjonalny i domyślnie wyłączony** (`AI_ENABLED=0`). Po włączeniu nowo pobrane materiały ze studiów przechodzą lokalnie za darmo przez Etap 0 (deduplikacja SHA-256, auto-skip śmieci, ekstrakcja tekstu, szacowanie tokenów i kosztu) i trafiają na Telegrama jako interaktywne karty propozycji. **Żaden tekst nie trafia do modelu AI bez Twojego kliknięcia na konkretnej karcie.**

Interaktywne karty zatwierdzania (HITL) i podmenu `/menu` → **🧠 AI** działają w Telegramie (tak jak reszta interaktywnego bota). Moduł działa również z wiersza poleceń (`python -m moodle_sync ai ...`).

## Szybka konfiguracja (`.env`)

Wybierz dostawcę i wklej 2–3 linijki do `.env`. Jeśli nie ustawisz `AI_PROVIDER`, moodle-sync sam rozpozna dostawcę po obecnym kluczu (`ANTHROPIC_API_KEY` → `GEMINI_API_KEY` → `OPENAI_API_KEY` → `OPENROUTER_API_KEY` → `GROQ_API_KEY`). Nie trzeba instalować żadnych zewnętrznych SDK — wszystkie adaptery używają wyłącznie `requests`.

```env
# Google Gemini (domyślnie darmowy tier; wpisz GEMINI_BUDGET_USD>0 dla limitu kwotowego)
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

# Groq (domyślnie darmowy tier; wpisz GROQ_BUDGET_USD>0 dla limitu kwotowego)
GROQ_API_KEY=gsk_...
AI_DAILY_LIMIT=30

# Ollama (lokalnie za darmo — klucz API nie jest wymagany)
AI_PROVIDER=ollama
OLLAMA_BASE_URL=http://localhost:11434/v1
OLLAMA_FAST_MODEL=llama3.2
```

Dla dowolnego innego serwera zgodnego z OpenAI ustaw `AI_PROVIDER=custom`, `AI_BASE_URL=...` i `AI_API_KEY=...`. Parę modeli (szybki / dokładny) możesz nadpisać per dostawca (`GEMINI_FAST_MODEL`, `OPENAI_STRONG_MODEL`, `OLLAMA_STRONG_MODEL`…) albo globalnie (`AI_FAST_MODEL`, `AI_STRONG_MODEL`).

> **Opcjonalne ekstraktory:** PDF (`pdftotext`), PPTX (czysty stdlib ZIP/XML), IPYNB, PY, CSV i TSV działają od razu. Dla natywnej ekstrakcji PDF/PPTX w Pythonie oraz metryczek `.xlsx` możesz opcjonalnie doinstalować: `pip install ".[ai]"` (`pypdf`, `python-pptx`, `openpyxl`).

## Budżet, limity dzienne i błędy HTTP 429

Zużycie tokenów zapisuje się w `ai_state.db` z podziałem na dostawcę (z kopią zapasową i `restore` obok `state.json`), więc wydatki z jednego dostawcy nie mieszają się z innymi.

| Typ dostawcy | Domyślny tryb | Jak działają limity |
|---|---|---|
| **Ollama** | Lokalny · darmowy | Zawsze `$0.00`, ignoruje `AI_BUDGET_USD`, bez klucza API |
| **Gemini, Groq** | Darmowy tier | Ignoruje `AI_BUDGET_USD`, dopóki jawnie nie podasz `GEMINI_BUDGET_USD>0` / `GROQ_BUDGET_USD>0`; pokazuje licznik dzienny (`📊 Dziś: X / Y`) |
| **Anthropic, OpenAI, OpenRouter, Custom** | Budżet USD | Czyta `<DOSTAWCA>_BUDGET_USD`, z fallbackiem do `AI_BUDGET_USD` (domyślnie `3.50`). Wartość `0` wyłącza blokadę kwotową i pokazuje `(bez limitu)` |

- **Limit dzienny (`AI_DAILY_LIMIT`):** opcjonalny limit liczby zapytań dziennie dla aktywnego dostawcy (`0` = bez limitu).
- **Nieznane modele:** modele spoza wbudowanej tabeli stawek nie są blokowane — pokazywana jest liczba tokenów z oznaczeniem `(koszt nieznany)`.
- **HTTP 429 (limit zapytań):** bot wyświetla czytelny komunikat bez oznaczania karty jako zepsutej czy pominiętej, więc możesz kliknąć ją później albo zmienić dostawcę w **🔌 Dostawca ▸**.

## Menu w Telegramie i karty propozycji

Otwórz **`/menu` → 🧠 AI** (albo wpisz `/ai`), aby przełączać AI WŁ/WYŁ, podejrzeć budżet lub licznik dzienny, zmienić dostawcę (**🔌 Dostawca ▸**) i wybrać kursy (**📘 Kursy AI ▸** z akcjami *Wszystkie*, *Ten semestr*, *Odznacz*).

Każdy zakwalifikowany dokument przychodzi jako zwięzła karta propozycji:

```text
🧠 Propozycja AI #7
📄 wyklad_03.pdf
📘 Kurs: Uczenie maszynowe
🏷 Typ: Notatki · Stron/sekcji: 18 · ~3,800 tok.
🔌 Anthropic · model: claude-haiku-4-5
💵 Szac. koszt: ⚡ ~$0.0098 ✓ | 🧠 ~$0.0294
Odpowiedz (Reply) na tę wiadomość, aby doprecyzować (np. zakres stron lub zadania).

[ 📝 Notatki ]  [ 🧭 Workflow ]
[ 🧮 Rozwiąż ]  [ 📋 Spis opcji ]
[ ✓ Szybki ]    [ 🧠 Dokładny ]  [ ⏭ Pomiń ]
```

- **5 trybów w stylu „light transparent”:** Notatki (wykłady/slajdy), Workflow (briefy projektowe/laby + dwustopniowy Spis opcji dla wielu tematów), Rozwiązania zadań (dzielone na paczki powyżej 8 zadań), Ćwiczenia z angielskiego (nie zgaduje brakującego audio/wideo/wykresów) oraz Mapa notebooka (IPYNB/PY z wyciętymi obrazkami base64).
- **Doprecyzowanie przez Reply:** odpowiedz na kartę np. `tylko strony 12-25`, `tylko zadania 1-8` albo `temat 2` przed kliknięciem przycisku, aby przeliczyć tokeny/koszt i zawęzić zbyt duży plik (`AI_MAX_PAGES=40`, `AI_MAX_CHARS=80000`).
- **Wynik:** oryginały nigdy nie są modyfikowane. Na Telegrama wraca TL;DR (5 punktów) + pełny plik `.ai.md` jako załącznik, zapisany w `<kurs>/ai-notes/<nazwa>.ai.md` (i od razu wysłany do chmury przy `KEEP_LOCAL=0`).

## Komendy CLI

| Komenda | Co robi |
|---|---|
| `python -m moodle_sync ai status` | Stan przełącznika, aktywny dostawca, modele, budżet/licznik dzienny i liczba kart |
| `python -m moodle_sync ai on` / `off` | Zapisuje `AI_ENABLED=1` / `0` w `.env` (przy włączeniu czyści starą kolejkę) |
| `python -m moodle_sync ai scan --dry-run [--dir ŚCIEŻKA]` | Lokalny Etap 0 i wycena kosztów bez sieci i bez wywołań API (przy pustym `DOWNLOAD_DIR` czyta `state.json` / `rclone lsf`) |
| `python -m moodle_sync ai poll [--timeout N]` | Odbiera kliknięcia i odpowiedzi z Telegrama bez bota 24/7 |
| `python -m moodle_sync run --ai` / `--no-ai` | Jednorazowo wymusza włączenie lub wyłączenie AI w synchronizacji |

## Prywatność i klucze API

- **Klucze tylko w `.env`:** klucze API czytane są wyłącznie z `.env` / zmiennych środowiskowych (nie wpisuje się ich przez czat Telegrama, nie trafiają do logów ani do kopii w chmurze). Gemini wysyła klucz wyłącznie w nagłówku `x-goog-api-key` (nigdy w URL `?key=`).
- **Nic bez Twojej zgody:** detekcja, deduplikacja, ekstrakcja tekstu i wycena kosztu dzieją się lokalnie. Do zewnętrznego dostawcy trafia wyłącznie treść pliku, który sam zatwierdzisz przyciskiem — a przy lokalnej **Ollamie** dane w ogóle nie opuszczają Twojego komputera.
- **Zasady uczelni:** zanim wyślesz materiały objęte prawem autorskim do zewnętrznego API, sprawdź regulamin swojej uczelni (→ [Zasady korzystania](responsible-use.md)).
