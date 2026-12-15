"""Pure prompt builders in 'light transparent' style for all 5 modes (+ 2-step options) and TL;DR extraction."""

import re
from dataclasses import dataclass

from .classifier import AnalysisMode
from .extractors import ExtractedDocument

BASE_SYSTEM_PROMPT = """Jesteś zwięzłym, konkretnym asystentem nauki na studiach.
Pisz po polsku (chyba że tryb dotyczy języka angielskiego — wtedy odpowiedzi po angielsku, krótkie wyjaśnienia mogą być po polsku).
Styl: **light transparent**:
- Zawsze wyjaśniaj: CO robimy, DLACZEGO to działa, SKĄD wynika oraz jakie są OGRANICZENIA i PUŁAPKI.
- Bez zbędnego lania wody i bez ciężkiego LaTeX-a (zwykły czytelny Markdown, proste wzory inline bez narzutu bloków LaTeX).
- KAŻDĄ odpowiedź rozpocznij dokładnie od sekcji `## TL;DR` z maksymalnie 5 krótkimi punktami (`- ...`), które samodzielnie podsumowują najważniejsze wnioski.
- Nie zgaduj brakujących danych, niewidocznych wykresów ani nieistniejącej treści."""

MODE_INSTRUCTIONS: dict[AnalysisMode, tuple[str, int]] = {
    AnalysisMode.NOTES: (
        """Tryb: **Notatki z wykładu / slajdów**.
Struktura odpowiedzi:
1. `## TL;DR` (dokładnie 5 krótkich punktów)
2. `## Rdzeń tematu` — najważniejsze idee w konkretnych punktach
3. `## Kluczowe pojęcia i wzory` — definicje i wzory z intuicją skąd wynikają
4. `## Dlaczego to działa i jakie ma ograniczenia` — założenia, kiedy metoda zawodzi, typowe pułapki
5. `## 5 pytań kontrolnych na zaliczenie` — z jednozdaniową wskazówką odpowiedzi""",
        2000,
    ),
    AnalysisMode.WORKFLOW: (
        """Tryb: **Workflow projektu / laboratorium**.
Struktura odpowiedzi:
1. `## TL;DR` (dokładnie 5 krótkich punktów)
2. `## Cel i pytanie badawcze` — co dokładnie trzeba wykazać lub zbudować
3. `## Wymagane artefakty do oddania` — konkretna checklista plików/elementów
4. `## Kroki realizacji (dane → pipeline → walidacja)` — zwięzłe notatki ze zrozumieniem: co robimy na każdym etapie i dlaczego
5. `## Pułapki metodologiczne` — typowe błędy (wyciek danych, zła metryka, brak baseline'u itp.) i jak ich uniknąć""",
        2400,
    ),
    AnalysisMode.OPTIONS: (
        """Tryb: **Spis opcji (krok 1 z 2 — wybór tematu projektu)**.
Dokument zawiera kilka tematów projektowych do wyboru. NIE pisz jeszcze pełnego workflow.
Struktura odpowiedzi:
1. `## TL;DR` (dokładnie 5 krótkich punktów)
2. `## Tabela porównawcza tematów` — zwięzła tabela Markdown: Nr | Temat | Dane i metoda | Ryzyko / trudność | Dla kogo najlepszy
3. `## Rekomendacja` — krótka podpowiedź wyboru oraz informacja, że po wskazaniu numeru tematu (Reply) można wygenerować pełny Workflow""",
        1400,
    ),
    AnalysisMode.SOLUTIONS: (
        """Tryb: **Rozwiązania zadań z tokiem rozumowania**.
Struktura odpowiedzi:
1. `## TL;DR` (dokładnie 5 krótkich punktów)
2. `## Rozwiązania` — dla każdego zadania osobna podsekcja:
   - **Pułapka / założenia**: na czym można się pomylić
   - **Procedura i obliczenia**: zwięzłe kroki bez zbędnego rozpisania
   - **Wynik**: krótka jednoznaczna odpowiedź""",
        3000,
    ),
    AnalysisMode.ENGLISH: (
        """Tryb: **Ćwiczenia / Ściąga z angielskiego**.
TWARDA REGUŁA: Jeśli którekolwiek zadanie wymaga nagrania audio, wideo albo niewidocznego wykresu/obrazka, NIE ZGADUJ — wpisz dokładnie adnotację: `[BRAK ŹRÓDŁA: wymaga audio/wideo/wykresu — nie zgaduję]`.
Struktura odpowiedzi:
1. `## TL;DR` (dokładnie 5 krótkich punktów)
2. `## Rozwiązania zadań (ABCD, luki, dopasowania, gramatyka, słownictwo)` — poprawna odpowiedź + bardzo krótkie uzasadnienie (dlaczego ta forma/słowo)
3. `## Pytania dyskusyjne / Role cards` — dla każdego tematu 2–3 gotowe argumenty i zestaw słownictwa C1 (jeśli występują w tekście)""",
        2200,
    ),
    AnalysisMode.NOTEBOOK_MAP: (
        """Tryb: **Mapa notebooka / szablonu kodu**.
Struktura odpowiedzi:
1. `## TL;DR` (dokładnie 5 krótkich punktów)
2. `## Co już jest zaimplementowane` — mapa istniejących sekcji/funkcji
3. `## Miejsca do uzupełnienia (TODO)` — lista brakujących fragmentów i jak je uzupełnić (co i dlaczego)
4. `## Wymagane wejścia, dane i biblioteki` — pliki, zmienne, paczki
5. `## Jak zweryfikować poprawność wyniku` — szybkie sanity-checki, kształty tensorów/tabel, typowe błędy""",
        2000,
    ),
}

TASK_BOUNDARY_RE = re.compile(
    r"(?m)(?=^\s*(?:zad(?:anie|\.)?\s*\d+|problem\s*\d+|exercise\s*\d+|pytanie\s*\d+|task\s*\d+))",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class PromptPayload:
    system: str
    user: str
    max_output_tokens: int


def build_prompt(
    mode: AnalysisMode,
    doc: ExtractedDocument,
    *,
    course_name: str = "",
    custom_instruction: str = "",
    page_range: str = "",
    chunk_note: str = "",
    override_text: str | None = None,
) -> PromptPayload:
    """Build deterministic system + user prompts for a single LLM call."""
    mode_instructions, max_tokens = MODE_INSTRUCTIONS[mode]
    system = f"{BASE_SYSTEM_PROMPT}\n\n{mode_instructions}"

    meta_lines = [
        f"Kurs: {course_name or 'nieznany'}",
        f"Plik: {doc.path.name} ({doc.file_type.upper()}, stron/sekcji: {doc.page_count})",
    ]
    if page_range:
        meta_lines.append(f"Wybrany zakres stron: {page_range}")
    if chunk_note:
        meta_lines.append(f"Część zestawu: {chunk_note}")
    if doc.low_text_warning:
        meta_lines.append(
            "UWAGA: Plik ma bardzo niską warstwę tekstową (prawdopodobny skan lub slajdy obrazkowe). "
            "Opieraj się wyłącznie na widocznym tekście i wyraźnie zaznacz braki."
        )

    sections = ["\n".join(meta_lines)]
    if custom_instruction.strip():
        sections.append(f"Dodatkowa instrukcja użytkownika (priorytetowa):\n{custom_instruction.strip()}")
    if doc.tabular_context.strip():
        sections.append(
            "Metryczka plików tabelarycznych leżących w tym samym folderze (kontekst danych):\n"
            f"{doc.tabular_context.strip()}"
        )
    content = doc.text if override_text is None else override_text
    sections.append(f"--- TREŚĆ DOKUMENTU ---\n{content}")

    return PromptPayload(
        system=system,
        user="\n\n".join(sections),
        max_output_tokens=max_tokens,
    )


def split_task_chunks(text: str, max_tasks_per_chunk: int = 8) -> list[tuple[str, str]]:
    """Split a long problem set into chunks of at most `max_tasks_per_chunk` tasks."""
    parts = [p.strip() for p in TASK_BOUNDARY_RE.split(text) if p.strip()]
    if len(parts) <= max_tasks_per_chunk:
        return [("całość", text)]

    # Keep any preamble before the first numbered task attached to chunk 1.
    first_is_preamble = not bool(TASK_BOUNDARY_RE.match(parts[0]))
    preamble = parts.pop(0) if first_is_preamble else ""

    chunks: list[tuple[str, str]] = []
    for start in range(0, len(parts), max_tasks_per_chunk):
        group = parts[start : start + max_tasks_per_chunk]
        body = "\n\n".join(group)
        if start == 0 and preamble:
            body = f"{preamble}\n\n{body}"
        end_idx = start + len(group)
        chunks.append((f"zadania {start + 1}-{end_idx}", body))
    return chunks


BULLET_LINE_RE = re.compile(r"^(?:[-*•]|\d+[.)])\s+(.+)$")


def _extract_tldr_section(lines: list[str], max_bullets: int) -> list[str]:
    in_tldr = False
    bullets: list[str] = []
    for line in lines:
        stripped = line.strip()
        if re.match(r"^#{1,3}\s*TL;?DR\b", stripped, re.IGNORECASE):
            in_tldr = True
            continue
        if not in_tldr:
            continue
        if stripped.startswith("#"):
            break
        match = BULLET_LINE_RE.match(stripped)
        if match:
            bullets.append(match.group(1).strip())
            if len(bullets) >= max_bullets:
                break
    return bullets


def _fallback_bullets(lines: list[str], max_bullets: int) -> list[str]:
    fallback: list[str] = []
    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith(("#", "```")):
            continue
        match = BULLET_LINE_RE.match(stripped)
        fallback.append(match.group(1).strip() if match else stripped)
        if len(fallback) >= max_bullets:
            break
    return fallback


def extract_tldr(markdown: str, max_bullets: int = 5) -> list[str]:
    """Extract up to `max_bullets` concise TL;DR items from generated Markdown."""
    lines = markdown.splitlines()
    return _extract_tldr_section(lines, max_bullets) or _fallback_bullets(lines, max_bullets)
