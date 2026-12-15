# Implementation Log — Optional AI Analysis Module (Claude API + Telegram HITL)

## Analiza repozytorium `moodle-sync`

- **Konfiguracja** (`moodle_sync/config.py`, `.env`, `.env.example`): ustawienia czytane dynamicznie przez funkcje (`env`, `env_int`, `env_bool`) i zapisywane bezpiecznie przez `set_env_var`. Dane per-site zarządzane przez `use_data_dir()` i `DATA_PATHS` (współpraca z `sites.py` i izolacją w `tests/conftest.py`).
- **Struktura pobranych plików** (`moodle_sync/files.py`): `<DOWNLOAD_DIR>/[<Semester N>/]<Course>/<Category>/[<folder>/]<file>`, stan w `state.json`. Funkcja `files.run()` pobiera nowe pliki, zapisuje do `state["downloaded"]` i wysyła powiadomienia.
- **Powiadomienia i Telegram** (`moodle_sync/notify.py`, `moodle_sync/telegram_bot.py`, `moodle_sync/interactive.py`):
  - Istnieje pełna obsługa Telegrama przez `requests` (`send_telegram_html`, `send_telegram_document`, `getUpdates`, `keyboard` z limitem 64B callback_data).
  - Redakcja sekretów realizowana w `notify._redact()`, `moodle.redact()`, `runner.redact()`, `__main__.SECRET_WORDS` i testowana w `tests/test_secret_redaction.py`.
- **Orkiestracja** (`moodle_sync/runner.py`): niezależne kroki (`STEPS`) zwracające `0` (OK), `1` (błąd), `2` (pominięto/nieskonfigurowane).
- **Testy i linter**: `pytest` (756 testów, <1s) i `ruff` (`pyproject.toml`: Python >=3.10, line-length 120, reguły `E,F,W,I,B,UP`). `tests/test_notify_i18n_config.py` pilnuje spójności kluczy i18n (`pl` i `en`).

## Plan architektury

Nowy, opcjonalny podpakiet `moodle_sync/ai/` odizolowany od rdzenia (domyślnie `AI_ENABLED=0` — zero zmian w zachowaniu bez jawnego włączenia):

1. `moodle_sync/ai/config.py`: konfiguracja AI z `.env` (`AI_ENABLED`, `AI_COURSE_WHITELIST`, `AI_COURSE_BLACKLIST`, `AI_BUDGET_USD`, `AI_MAX_PAGES`, `AI_MAX_CHARS`, `AI_LOW_TEXT_THRESHOLD`, `AI_MODEL_LIGHT`, `AI_MODEL_STRONG`, `AI_NOTES_DIR`, `ANTHROPIC_API_KEY`, cennik modeli).
2. `moodle_sync/ai/db.py`: lokalna baza SQLite (`ai_state.db` w `DATA_DIR`):
   - `files`: deduplikacja po `sha256` (UNIQUE), statusy z `CHECK` constraintem (`auto_skipped`, `proposed`, `processing`, `done`, `skipped`, `failed`, `budget_blocked`), metadane, ostrzeżenia, zakres stron, `custom_instruction`, `telegram_message_id`, wybrany model i tryb, ścieżka wyjściowa `.ai.md`.
   - `api_usage`: rejestr rzeczywistego zużycia tokenów (`input_tokens`, `output_tokens`, `cost_usd`, `model`, `job_id`, `created_at`).
   - `meta`: stan pollingu (`last_update_id`, itp.).
   - Atomowe, idempotentne przejścia stanów (`claim_for_processing` używające warunkowego `UPDATE ... WHERE status IN (...)`) uniemożliwiające podwójne wywołanie API.
3. `moodle_sync/ai/filters.py`: czyste funkcje Etapu 0 — twarde wykluczenie `ai-notes/` i `*.ai.md`, reguły auto-skip (sylabusy/karty przedmiotu, archiwa, samodzielne dane tabelaryczne, szablony DOCX, audio/wideo, katalogi `Nagrania`/`Wyslane zadania`/`.idea`, pliki robocze/końcowe), filtr whitelist/blacklist kursów, liczenie SHA-256.
4. `moodle_sync/ai/extractors.py`: lokalne ekstraktory:
   - PDF (`pypdf` + fallback `pdftotext`) z ekstrakcją per-strona, obsługą zakresu stron, gęstością znaków/stronę i ostrzeżeniem skanu (`< 120` znaków/str.),
   - PPTX (`python-pptx` + fallback stdlib ZIP/XML),
   - IPYNB (parsowanie JSON, wycięcie ciężkich `outputs`/base64, opcjonalne skrócone teksty/błędy <=500 znaków, zachowanie `markdown` i `code`),
   - PY (kod źródłowy),
   - metryczka tabelaryczna sidecar (CSV, TSV, XLSX z tego samego katalogu: kolumny, wymiary, 3 przykładowe wiersze).
5. `moodle_sync/ai/classifier.py`: klasyfikacja do 5 trybów (`notes`, `workflow`, `solutions`, `english`, `notebook_map` + dwustopniowy `options` dla briefów wielotematowych), wykrywanie liczby zadań (>8–10) i bezpiecznika rozmiaru (>40 stron lub >80k znaków), lokalna estymacja tokenów (`znaki / 3.5`) i kosztu (Haiku vs Sonnet).
6. `moodle_sync/ai/prompts.py`: 5 szablonów promptów (+ `options`) w zwięzłym stylu "light transparent" (z twardą regułą `[BRAK ŹRÓDŁA]` dla angielskiego i sekcją `## TL;DR`), wstawianie metryczki tabelarycznej i doprecyzowania z Reply, parser sekcji TL;DR.
7. `moodle_sync/ai/llm.py`: cienki interfejs `LLMClient` (Protocol/ABC) + adapter `ClaudeClient` (`requests` na Anthropic Messages API, bez ciężkiego SDK), `BudgetGuard` sprawdzający limit USD przed każdym wywołaniem, zapis `usage` do SQLite, redakcja `ANTHROPIC_API_KEY`.
8. `moodle_sync/ai/telegram.py` i `moodle_sync/ai/service.py`: grupowanie kart propozycji (anty-spam), kompaktowe przyciski inline (`ai:<akcja>:<id>`, daleko poniżej 64B), obsługa Reply (zakres stron, numery zadań, instrukcja, wybór tematu), polling `getUpdates` na żądanie i przy syncu, zwrot TL;DR + załącznik `.ai.md` + zapis w `<katalog_kursu>/ai-notes/<nazwa>.ai.md`.
9. Integracja: `files.py` (zapis listy nowo pobranych plików bieżącego przebiegu), `runner.py` (`step_ai`), `__main__.py` (komenda `ai` + flagi `--ai`/`--no-ai`, `--dry-run`), `telegram_bot.py` & `interactive.py` (`/ai on|off|status`, callbacki `ai:*`, odpowiedzi Reply), redakcja sekretów.

---

## Przebieg prac

### Etap 0 — Analiza (zakończony)
- Środowisko testowe `.venv` przygotowane (`pytest`, `ruff`, `pypdf`, `python-pptx`, `openpyxl`).
- Bazowe testy: 756 passed, `ruff check .` — 0 błędów.

### Etap 1 — Lokalny Etap 0: konfiguracja, SQLite, SHA-256, ekstraktory, klasyfikator i dry-run (zakończony)
- Dodano konfigurację AI (`moodle_sync/ai/config.py`) z domyślnym `AI_ENABLED=0`, whitelist/blacklist kursów, budżetem (`AI_BUDGET_USD=3.50`), limitami stron/znaków (`40` / `80 000`) i progiem niskiej warstwy tekstowej (`120` zn./str.).
- Dodano bazę SQLite (`moodle_sync/ai/db.py`) z ograniczeniami `CHECK` na statusy i wybrane modele, deduplikacją po `UNIQUE(sha256)`, atomowym przejęciem zadania (`claim_for_processing`) oraz tabelą `api_usage`.
- Dodano czyste reguły filtrowania (`moodle_sync/ai/filters.py`): twarde wykluczenie `ai-notes/` i `*.ai.md`, auto-skip (sylabusy, archiwa, samodzielne dane tabelaryczne, DOCX, media, katalogi `Nagrania`/`Wyslane zadania`/`.idea`, pliki robocze/końcowe), filtr kursów z normalizacją polskich znaków.
- Dodano lokalne ekstraktory (`moodle_sync/ai/extractors.py`): PDF (`pypdf` + fallback `pdftotext` + wycinanie zakresów stron), PPTX (`python-pptx` + fallback stdlib ZIP/XML), IPYNB (wycięcie ciężkich `outputs`/base64, zachowanie `markdown`/`code` i krótkich komunikatów <=500 zn.), PY oraz metryczkę tabelaryczną sidecar (CSV/TSV/XLSX: kolumny, wymiary, 3 przykładowe wiersze).
- Dodano klasyfikator 5 trybów + detekcję wielu tematów projektowych, długich zestawów zadań (>8–10), bezpiecznik rozmiaru i estymator tokenów (`znaki / 3.5`) oraz kosztu Haiku vs Sonnet (`moodle_sync/ai/classifier.py`).
- Dodano tryb `dry_run_files` (`moodle_sync/ai/service.py`) działający lokalnie bez sieci i bez zapisów do bazy; podczas sortowania katalogu pliki kanoniczne mają priorytet przed kopiami `(2)`.
- Weryfikacja: `.venv/bin/python -m pytest -q` -> **798 passed** (+42 nowe testy), `.venv/bin/ruff check .` -> **0 błędów**.

### Etap 2 — Adapter LLM (Claude API), bezpiecznik budżetowy i 5 szablonów promptów (zakończony)
- Dodano czyste szablony promptów w stylu „light transparent” (`moodle_sync/ai/prompts.py`) dla wszystkich 5 trybów (`notes`, `workflow`, `solutions`, `english`, `notebook_map`) oraz trybu dwustopniowego `options` (spis opcji projektu). Każdy prompt wymusza zwięzłą sekcję `## TL;DR`, wstrzykuje metryczkę tabelaryczną sidecar, ostrzeżenie o niskiej warstwie tekstowej i doprecyzowanie z Reply; dla angielskiego wymuszona twarda reguła `[BRAK ŹRÓDŁA]`.
- Dodano podział długich zestawów zadań na paczki (`split_task_chunks`) oraz parser sekcji TL;DR (`extract_tldr`).
- Dodano cienki interfejs dostawcy `LLMClient` (Protocol), adapter `ClaudeClient` oparty na `requests` (Anthropic Messages API, brak ciężkiego SDK) oraz `BudgetGuardedClient` (`moodle_sync/ai/llm.py`) sprawdzający twardy limit `AI_BUDGET_USD` przed każdym wywołaniem i zapisujący rzeczywisty `usage` w SQLite.
- Rozszerzono redakcję sekretów o `ANTHROPIC_API_KEY` (`notify._redact`, `__main__.SECRET_WORDS`, `llm.redact_secrets`, `tests/test_secret_redaction.py`).
- Weryfikacja: `.venv/bin/python -m pytest -q` -> **811 passed** (+13 nowych testów), `.venv/bin/ruff check .` -> **0 błędów**.

### Etap 3 — Warstwa Telegrama (HITL) i integracja z `moodle-sync` (zakończony)
- Dodano `moodle_sync/ai/telegram.py`:
  - Grupowanie anty-spamowe (`format_batch_summary`, `send_proposals`): najpierw odfiltrowanie auto-skip/duplikatów/kursów, przy >1 kandydacie jedno zbiorcze podsumowanie + karty propozycji (przy 0 kandydatach zero wiadomości).
  - Karty propozycji z nazwą pliku, kursem, typem, liczbą stron, estymacją tokenów i kosztu Haiku vs Sonnet, ostrzeżeniami (skan, duży plik, wiele zadań, wiele tematów, wykryte tabele).
  - Kompaktowe przyciski inline `ai:<akcja>:<id>` (<= 16 bajtów, bezpiecznie poniżej limitu 64B Telegrama): `Notatki`, `Workflow`, `Rozwiąż zadania`, `Tylko spis opcji`, tryby specjalistyczne (`Ćwiczenia / Ściąga`, `Mapa notebooka`), przełącznik modelu `Haiku`/`Sonnet` i `Pomiń`.
  - Obsługa Reply na kartę bota (parsowanie zakresu stron typu `tylko strony 12-25`, numerów zadań, wyboru tematu, własnych instrukcji) z ponowną estymacją i odblokowaniem bezpiecznika rozmiaru po zawężeniu zakresu stron.
  - Tryb dwustopniowy `options` -> Reply z numerem tematu bezpośrednio na wynik opcji -> `Workflow` (`ai:w2:<id>`).
  - Polling `getUpdates` (`poll_updates`) z zapisem `telegram_offset` w SQLite po każdej aktualizacji (działanie bez serwera 24/7 + pełna idempotencja).
  - Zwrot wyniku: TL;DR (do 5 punktów) + rzeczywisty koszt i pozostały budżet w wiadomości Telegrama, załącznik `.ai.md` przez `sendDocument` oraz atomowy zapis lokalny w `<katalog_kursu>/ai-notes/<nazwa>.ai.md` (z tempem `.part` kompatybilnym z `--exclude *.part` rclone'a; zero modyfikacji oryginałów).
- Zintegrowano moduł z `moodle-sync`:
  - `moodle_sync/files.py`: zapisywanie listy nowo pobranych ścieżek bieżącego przebiegu (`state["last_downloaded_paths"]`) — brak skanowania całego dysku i brak pętli nieskończonej.
  - `moodle_sync/runner.py`: opcjonalny krok `step_ai` (zaraz po `step_files`, przed `step_storage` aby działał również z `KEEP_LOCAL=0`), zwraca `2` gdy `AI_ENABLED=0`; obsługa flag `--ai` / `--no-ai`.
  - `moodle_sync/__main__.py`: podkomenda `ai <status|on|off|scan|poll>` z `--dry-run` i `--timeout`, oraz flagi `--ai` / `--no-ai` dla `run`.
  - `moodle_sync/interactive.py`: obsługa `/ai [on|off|status]`, callbacków `ai:*` (bez podwójnego `answerCallbackQuery`) i Reply na karty AI w działającym bocie 24/7.
  - `moodle_sync/notify.py`, `moodle_sync/i18n.py`, `.env.example`: `send_telegram_html_id`, tłumaczenia `step_ai` (`pl`/`en`), dokumentacja zmiennych `AI_*`.
- Weryfikacja: `.venv/bin/python -m pytest -q` -> **822 passed** (+66 nowych testów łącznie w Etapach 1–3), `.venv/bin/ruff check .` -> **0 błędów**.

### Poprawki spójności cyklu życia pliku (`KEEP_LOCAL=0`, `relocate`, `rclone`, kolejka, dry-run, backup SQLite) — zakończone
- **Cache tekstu i metryczek w `ai_state.db` + fallback `rclone copyto` po `relocate()`** ([db.py](file:///home/nekki/Github/tools/moodle-sync/moodle_sync/ai/db.py), [service.py](file:///home/nekki/Github/tools/moodle-sync/moodle_sync/ai/service.py)):
  - Dodano kolumny `rel_path`, `moodle_file_id`, `output_rel_path`, `cached_file_type`, `cached_pages_json`, `cached_tabular_context` z automatyczną migracją istniejącej bazy (`_migrate_schema`).
  - `ingest_new_files()` buforuje strony i metryczkę tabelaryczną z Etapu 0, więc przy `KEEP_LOCAL=0` działają zarówno przyciski zatwierdzenia, jak i `Reply` (zakres stron / zdejmowanie flagi `oversized`).
  - `mark_done()` i `mark_skipped()` natychmiast czyszczą `cached_pages_json` i `cached_tabular_context` (z wyjątkiem kroku 1 `options`, gdzie cache zostaje do kroku 2 `workflow`), żeby nie pompować rozmiaru bazy i backupu.
  - `load_document_for_job()` przed fallbackiem `storage.rclone("copyto", ...)` sprawdza aktualny `rel_path` po `moodle_file_id` w `state.json` (obsługa wcześniejszego `files.relocate()`).
- **Bezpieczna wysyłka załącznika `.ai.md`, kolizje przez SQLite i natychmiastowy upload na Drive** ([service.py](file:///home/nekki/Github/tools/moodle-sync/moodle_sync/ai/service.py), [telegram.py](file:///home/nekki/Github/tools/moodle-sync/moodle_sync/ai/telegram.py)):
  - Załącznik `.ai.md` wysyłany jest na Telegrama najpierw z bezpiecznego katalogu tymczasowego poza `DOWNLOAD_DIR` (zero wyścigu z równoległym `rclone move`).
  - Kolizje nazw wykrywane są w `ai_state.db` (`has_output_rel_path`), więc działają także po usunięciu lokalnej kopii przy `KEEP_LOCAL=0`.
  - Przy wywołaniu z `telegram_bot.py` lub `ai poll` (`upload_to_cloud=True`) plik `.ai.md` jest od razu wysyłany na Drive przez `storage.rclone("copyto", ...)` i usuwany lokalnie, gdy `KEEP_LOCAL=0`.
- **Bezpieczna kolejka nowych plików** ([files.py](file:///home/nekki/Github/tools/moodle-sync/moodle_sync/files.py), [config.py](file:///home/nekki/Github/tools/moodle-sync/moodle_sync/ai/config.py), [runner.py](file:///home/nekki/Github/tools/moodle-sync/moodle_sync/runner.py)):
  - `files.run()` dopisuje wpisy do `state["ai_pending_files"]` po każdym pobranym pliku tylko gdy moduł AI jest włączony (z obsługą kontekstowego `override_enabled` dla `run --ai` / `--no-ai`) i nie zeruje kolejki przy przebiegu z 0 nowych plików.
  - `set_enabled(True)` (`/ai on` / `ai on`) czyści stare zaległe wpisy kolejki, żeby włączenie po przerwie nie zalało Telegrama.
- **Dry-run przy `KEEP_LOCAL=0`** ([__init__.py](file:///home/nekki/Github/tools/moodle-sync/moodle_sync/ai/__init__.py), [__main__.py](file:///home/nekki/Github/tools/moodle-sync/moodle_sync/__main__.py)):
  - `ai scan --dry-run` (z opcjonalnym `--dir PATH`) przy pustym `DOWNLOAD_DIR` analizuje listę ze `state.json`, a jeśli ta też pusta — z `storage.remote_files()` (`rclone lsf`), raportując filtr kursów i auto-skip bez pobierania plików i bez wywołań API.
- **Spójny backup i restore `ai_state.db`** ([storage.py](file:///home/nekki/Github/tools/moodle-sync/moodle_sync/storage.py)):
  - `backup_state()` robi spójną migawkę SQLite (`Connection.backup`) i wysyła `ai_state.db` obok JSON-ów; `restore()` weryfikuje ją przez `PRAGMA quick_check`.
- Weryfikacja: `.venv/bin/python -m pytest -q` -> **829 passed** (+7 nowych testów w `tests/test_ai_lifecycle.py`), `.venv/bin/ruff check .` -> **0 błędów**.

### Naprawa buga wyznaczania nazwy kursu dla `--dir` i ujednolicenie logiki — zakończona
- **Przyczyna źródłowa**: `_dry_run_scan()` i `run_cli("scan")` w [__init__.py](file:///home/nekki/Github/tools/moodle-sync/moodle_sync/ai/__init__.py) przekazywały `download_root=core_config.download_dir()` zamiast faktycznego katalogu przekazanego przez `--dir`, przez co pliki spoza `DOWNLOAD_DIR` wpadały w fallback `parts[-3]` w `infer_course_name()` i brały nazwę katalogu nadrzędnego (np. `test_ai`) zamiast podfolderu kursu (`angielski`). Ponadto `service.py` w dwóch miejscach wywoływał bezpośrednio `files_mod.course_of_path()`, który dla płaskich plików zwracał nazwę pliku jako nazwę kursu.
- **Zmiany**:
  - Ujednolicono wyznaczanie nazwy kursu w jednej czystej funkcji `filters.infer_course_name(path, download_root)` ([filters.py](file:///home/nekki/Github/tools/moodle-sync/moodle_sync/ai/filters.py)) obsługującej `--dir`, `DOWNLOAD_DIR`, ścieżki względne ze `state.json` i `rclone lsf`, prefiksy semestrów (`Semester N`/`Semestr N`) oraz czytelny fallback `"General"` dla plików leżących bezpośrednio w katalogu głównym.
  - Dodano `_scan_root_for(target)` w [__init__.py](file:///home/nekki/Github/tools/moodle-sync/moodle_sync/ai/__init__.py) i usunięto bezpośrednie wywołania `files_mod.course_of_path()` w [service.py](file:///home/nekki/Github/tools/moodle-sync/moodle_sync/ai/service.py).
  - Dodano testy regresyjne `TestCourseNameInference` w [test_ai_lifecycle.py](file:///home/nekki/Github/tools/moodle-sync/tests/test_ai_lifecycle.py).
- **Weryfikacja**: `.venv/bin/python -m pytest -q` -> **833 passed**, `.venv/bin/ruff check .` -> **0 błędów**.
