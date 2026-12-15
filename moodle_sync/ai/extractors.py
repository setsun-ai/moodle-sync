"""Local free extractors: PDF, PPTX, IPYNB, PY, page slicing, and sibling CSV/TSV/XLSX context."""

import csv
import json
import re
import subprocess
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass
from pathlib import Path

from . import config as ai_config

MAX_TABULAR_SAMPLE_ROWS = 3
MAX_TABULAR_FILES = 5
MAX_CELL_PREVIEW_CHARS = 48
MAX_TABULAR_ROWS_SCANNED = 50_000


class ExtractionError(RuntimeError):
    """Raised when a local file cannot be parsed or read."""


@dataclass(frozen=True)
class ExtractedDocument:
    path: Path
    file_type: str
    pages: list[str]
    text: str
    page_count: int
    char_count: int
    text_density: float
    low_text_warning: bool
    warnings: list[str]
    tabular_context: str = ""


def parse_page_range(spec: str, total_pages: int) -> list[int]:
    """Parse 1-indexed page ranges like '12-25', '1,3,5-8', 'tylko strony 12-25' into sorted unique page numbers."""
    if total_pages <= 0:
        return []
    tokens = re.findall(r"\d+\s*[-–]\s*\d+|\d+", spec)
    if not tokens:
        raise ValueError(f"Could not parse page range from: {spec!r}")
    selected: set[int] = set()
    for token in tokens:
        if "-" in token or "–" in token:
            a_str, b_str = re.split(r"[-–]", token, maxsplit=1)
            start, end = int(a_str.strip()), int(b_str.strip())
            if start > end:
                start, end = end, start
            for p in range(max(1, start), min(total_pages, end) + 1):
                selected.add(p)
        else:
            p = int(token.strip())
            if 1 <= p <= total_pages:
                selected.add(p)
    result = sorted(selected)
    if not result:
        raise ValueError(f"Page range {spec!r} is outside 1..{total_pages}")
    return result


def slice_document_pages(doc: ExtractedDocument, page_range: str) -> ExtractedDocument:
    """Return a new ExtractedDocument restricted to the selected 1-indexed pages."""
    indices = parse_page_range(page_range, len(doc.pages))
    sliced_pages = [doc.pages[i - 1] for i in indices]
    text = "\n\n".join(f"--- Page {i} ---\n{doc.pages[i - 1]}" for i in indices).strip()
    char_count = sum(len(p) for p in sliced_pages)
    page_count = len(sliced_pages)
    density = (char_count / page_count) if page_count else 0.0
    threshold = ai_config.low_text_threshold()
    low_text = doc.file_type in ("pdf", "pptx") and page_count > 0 and density < threshold
    warnings = [w for w in doc.warnings if w != "low_text"]
    if low_text:
        warnings.append("low_text")
    return ExtractedDocument(
        path=doc.path,
        file_type=doc.file_type,
        pages=sliced_pages,
        text=text,
        page_count=page_count,
        char_count=char_count,
        text_density=density,
        low_text_warning=low_text,
        warnings=warnings,
        tabular_context=doc.tabular_context,
    )


def _extract_pdf_pypdf(path: Path) -> list[str]:
    from pypdf import PdfReader

    reader = PdfReader(str(path))
    pages: list[str] = []
    for page in reader.pages:
        raw = page.extract_text() or ""
        pages.append(raw.strip())
    return pages


def _extract_pdf_pdftotext(path: Path) -> list[str]:
    proc = subprocess.run(
        ["pdftotext", str(path), "-"],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30,
    )
    if proc.returncode != 0:
        raise ExtractionError(f"pdftotext failed on {path.name}: {proc.stderr.strip()}")
    pages = [p.strip() for p in proc.stdout.split("\x0c")]
    if pages and not pages[-1]:
        pages.pop()
    return pages


def extract_pdf(path: Path, low_text_threshold: int | None = None) -> ExtractedDocument:
    threshold = ai_config.low_text_threshold() if low_text_threshold is None else low_text_threshold
    try:
        pages = _extract_pdf_pypdf(path)
    except ImportError:
        try:
            pages = _extract_pdf_pdftotext(path)
        except (OSError, subprocess.SubprocessError) as e:
            raise ExtractionError(f"No PDF extractor available (install pypdf): {e}") from e
    except Exception as e:
        raise ExtractionError(f"Failed to read PDF {path.name}: {e}") from e

    page_count = len(pages)
    char_count = sum(len(p) for p in pages)
    density = (char_count / page_count) if page_count else 0.0
    low_text = page_count > 0 and density < threshold
    warnings = ["low_text"] if low_text else []
    text = "\n\n".join(f"--- Page {i} ---\n{p}" for i, p in enumerate(pages, 1) if p).strip()
    return ExtractedDocument(
        path=path,
        file_type="pdf",
        pages=pages,
        text=text,
        page_count=page_count,
        char_count=char_count,
        text_density=density,
        low_text_warning=low_text,
        warnings=warnings,
    )


def _extract_pptx_xml_pages(path: Path) -> list[str]:
    """Pure-stdlib PPTX text extractor (fallback if python-pptx is not installed)."""
    pages: list[str] = []
    with zipfile.ZipFile(path) as zf:
        slide_names = sorted(
            (n for n in zf.namelist() if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)),
            key=lambda n: int(re.search(r"(\d+)\.xml$", n).group(1)),
        )
        for name in slide_names:
            root = ET.fromstring(zf.read(name))
            texts = [el.text.strip() for el in root.iter() if el.tag.endswith("}t") and el.text and el.text.strip()]
            pages.append("\n".join(texts))
    return pages


def _extract_pptx_library(path: Path) -> list[str]:
    from pptx import Presentation

    prs = Presentation(str(path))
    pages: list[str] = []
    for slide in prs.slides:
        chunks: list[str] = []
        for shape in slide.shapes:
            if shape.has_text_frame:
                txt = shape.text_frame.text.strip()
                if txt:
                    chunks.append(txt)
            if shape.has_table:
                for row in shape.table.rows:
                    cells = [c.text.strip() for c in row.cells]
                    if any(cells):
                        chunks.append(" | ".join(cells))
        if slide.has_notes_slide and slide.notes_slide.notes_text_frame:
            notes = slide.notes_slide.notes_text_frame.text.strip()
            if notes:
                chunks.append(f"[Notes] {notes}")
        pages.append("\n".join(chunks))
    return pages


def extract_pptx(path: Path, low_text_threshold: int | None = None) -> ExtractedDocument:
    threshold = ai_config.low_text_threshold() if low_text_threshold is None else low_text_threshold
    try:
        pages = _extract_pptx_library(path)
    except ImportError:
        try:
            pages = _extract_pptx_xml_pages(path)
        except (zipfile.BadZipFile, ET.ParseError, OSError) as e:
            raise ExtractionError(f"Failed to read PPTX {path.name}: {e}") from e
    except Exception as e:
        raise ExtractionError(f"Failed to read PPTX {path.name}: {e}") from e

    page_count = len(pages)
    char_count = sum(len(p) for p in pages)
    density = (char_count / page_count) if page_count else 0.0
    low_text = page_count > 0 and density < threshold
    warnings = ["low_text"] if low_text else []
    text = "\n\n".join(f"--- Slide {i} ---\n{p}" for i, p in enumerate(pages, 1) if p).strip()
    return ExtractedDocument(
        path=path,
        file_type="pptx",
        pages=pages,
        text=text,
        page_count=page_count,
        char_count=char_count,
        text_density=density,
        low_text_warning=low_text,
        warnings=warnings,
    )


def _join_source(source) -> str:
    if isinstance(source, list):
        return "".join(str(line) for line in source)
    return str(source or "")


def _compact_notebook_outputs(outputs: list, max_chars: int) -> str:
    """Keep only short plain-text stdout/stderr or error summaries; drop all images/HTML/base64 blobs."""
    if max_chars <= 0 or not outputs:
        return ""
    snippets: list[str] = []
    remaining = max_chars
    for out in outputs:
        if not isinstance(out, dict) or remaining <= 0:
            continue
        otype = out.get("output_type", "")
        piece = ""
        if otype == "stream":
            piece = _join_source(out.get("text", "")).strip()
        elif otype == "error":
            ename = str(out.get("ename", "Error"))
            evalue = str(out.get("evalue", ""))
            piece = f"{ename}: {evalue}".strip()
        elif otype in ("execute_result", "display_data"):
            data = out.get("data") or {}
            # Explicitly ignore image/*, text/html, application/* blobs (often huge base64).
            if isinstance(data, dict) and "text/plain" in data:
                plain = _join_source(data["text/plain"]).strip()
                if plain and not plain.startswith("<Figure") and "base64" not in plain.lower():
                    piece = plain
        if piece:
            clipped = piece[:remaining]
            snippets.append(clipped)
            remaining -= len(clipped)
    return "\n".join(snippets)


def extract_ipynb(path: Path, max_output_chars: int = 500) -> ExtractedDocument:
    try:
        nb = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise ExtractionError(f"Failed to parse IPYNB {path.name}: {e}") from e
    if not isinstance(nb, dict) or not isinstance(nb.get("cells"), list):
        raise ExtractionError(f"Invalid notebook JSON structure in {path.name}")

    blocks: list[str] = []
    for idx, cell in enumerate(nb["cells"], 1):
        if not isinstance(cell, dict):
            continue
        ctype = cell.get("cell_type", "")
        if ctype not in ("markdown", "code"):
            continue
        src = _join_source(cell.get("source", "")).strip()
        if not src:
            continue
        header = f"### [Cell {idx}: {ctype}]"
        if ctype == "code":
            block = f"{header}\n```python\n{src}\n```"
            compact_out = _compact_notebook_outputs(cell.get("outputs") or [], max_output_chars)
            if compact_out:
                block += f"\n# Output (truncated):\n{compact_out}"
        else:
            block = f"{header}\n{src}"
        blocks.append(block)

    text = "\n\n".join(blocks).strip()
    char_count = len(text)
    page_count = max(1, len(blocks))
    return ExtractedDocument(
        path=path,
        file_type="ipynb",
        pages=blocks or [""],
        text=text,
        page_count=page_count,
        char_count=char_count,
        text_density=char_count / page_count if page_count else 0.0,
        low_text_warning=False,
        warnings=[],
    )


def extract_py(path: Path) -> ExtractedDocument:
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError as e:
        raise ExtractionError(f"Failed to read Python file {path.name}: {e}") from e
    lines = text.splitlines()
    page_count = max(1, (len(lines) + 59) // 60)
    return ExtractedDocument(
        path=path,
        file_type="py",
        pages=[text],
        text=text,
        page_count=page_count,
        char_count=len(text),
        text_density=len(text) / page_count if page_count else 0.0,
        low_text_warning=False,
        warnings=[],
    )


def _preview_cell(val) -> str:
    s = "" if val is None else str(val).replace("\n", " ").strip()
    return s if len(s) <= MAX_CELL_PREVIEW_CHARS else s[: MAX_CELL_PREVIEW_CHARS - 1] + "…"


def _summarize_delimited(path: Path, delimiter: str, max_sample_rows: int) -> str | None:
    try:
        with open(path, encoding="utf-8-sig", errors="replace", newline="") as fh:
            reader = csv.reader(fh, delimiter=delimiter)
            header = next(reader, None)
            if not header:
                return None
            cols = [_preview_cell(c) for c in header[:30]]
            samples: list[list[str]] = []
            row_count = 0
            truncated_count = False
            for row in reader:
                row_count += 1
                if len(samples) < max_sample_rows:
                    samples.append([_preview_cell(c) for c in row[:30]])
                if row_count >= MAX_TABULAR_ROWS_SCANNED:
                    truncated_count = True
                    break
    except (OSError, csv.Error):
        return None
    rows_label = f"{row_count}+" if truncated_count else str(row_count)
    lines = [
        f"- **{path.name}** ({rows_label}x{len(header)}): kolumny: {', '.join(cols)}",
    ]
    for idx, sample in enumerate(samples, 1):
        lines.append(f"  - wiersz {idx}: {', '.join(sample)}")
    return "\n".join(lines)


def _summarize_xlsx(path: Path, max_sample_rows: int) -> str | None:
    try:
        import openpyxl
    except ImportError:
        return None
    try:
        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    except Exception:
        return None
    try:
        ws = wb.active
        if ws is None:
            return None
        it = ws.iter_rows(values_only=True)
        header = next(it, None)
        if not header:
            return None
        cols = [_preview_cell(c) for c in header[:30]]
        samples: list[list[str]] = []
        row_count = 0
        truncated_count = False
        for row in it:
            if not any(v is not None for v in row):
                continue
            row_count += 1
            if len(samples) < max_sample_rows:
                samples.append([_preview_cell(c) for c in row[:30]])
            if row_count >= MAX_TABULAR_ROWS_SCANNED:
                truncated_count = True
                break
    finally:
        wb.close()
    rows_label = f"{row_count}+" if truncated_count else str(row_count)
    lines = [
        f"- **{path.name}** ({rows_label}x{len(header)}): kolumny: {', '.join(cols)}",
    ]
    for idx, sample in enumerate(samples, 1):
        lines.append(f"  - wiersz {idx}: {', '.join(sample)}")
    return "\n".join(lines)


def extract_sibling_tabular_context(
    path: Path,
    max_files: int = MAX_TABULAR_FILES,
    max_sample_rows: int = MAX_TABULAR_SAMPLE_ROWS,
) -> str:
    """Summarize CSV, TSV, and XLSX files in the same folder as `path` (non-recursive)."""
    folder = path.parent
    if not folder.is_dir():
        return ""
    candidates = sorted(
        p for p in folder.iterdir()
        if p.is_file() and p.suffix.lower() in {".csv", ".tsv", ".xlsx"}
    )[:max_files]
    parts: list[str] = []
    for tbl in candidates:
        ext = tbl.suffix.lower()
        summary = (
            _summarize_delimited(tbl, ",", max_sample_rows) if ext == ".csv"
            else _summarize_delimited(tbl, "\t", max_sample_rows) if ext == ".tsv"
            else _summarize_xlsx(tbl, max_sample_rows)
        )
        if summary:
            parts.append(summary)
    return "\n".join(parts)


def extract_document(path: Path, low_text_threshold: int | None = None, include_tabular: bool = True) -> ExtractedDocument:
    """Extract text, page metrics, warnings, and optional sibling tabular context."""
    ext = path.suffix.lower()
    if ext == ".pdf":
        doc = extract_pdf(path, low_text_threshold=low_text_threshold)
    elif ext == ".pptx":
        doc = extract_pptx(path, low_text_threshold=low_text_threshold)
    elif ext == ".ipynb":
        doc = extract_ipynb(path)
    elif ext == ".py":
        doc = extract_py(path)
    else:
        raise ExtractionError(f"Unsupported file type: {ext}")

    tabular = extract_sibling_tabular_context(path) if include_tabular else ""
    warnings = list(doc.warnings)
    if tabular and "has_sibling_tables" not in warnings:
        warnings.append("has_sibling_tables")
    return ExtractedDocument(
        path=doc.path,
        file_type=doc.file_type,
        pages=doc.pages,
        text=doc.text,
        page_count=doc.page_count,
        char_count=doc.char_count,
        text_density=doc.text_density,
        low_text_warning=doc.low_text_warning,
        warnings=warnings,
        tabular_context=tabular,
    )
