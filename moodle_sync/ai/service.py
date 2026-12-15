"""Orchestration for local Stage 0 discovery, dry-run, idempotent LLM execution, and .ai.md writing."""

import os
import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from .. import config as core_config
from . import classifier, config as ai_config, db as ai_db, extractors, filters, llm, prompts

COPY_SUFFIX_RE = re.compile(r"\s+\(\d+\)$")
CUSTOM_SUBSET_CUE_RE = re.compile(r"\b(?:zadani\w*|zad\.|task|problem|nr|numery)\s*\d", re.IGNORECASE)


def collect_scan_paths(root: Path) -> list[Path]:
    """Collect files under `root` (or a single file), ordering canonical names before '(2)' copies."""
    target = Path(root)
    if target.is_file():
        return [target]
    if not target.is_dir():
        return []
    return sorted(
        (p for p in target.rglob("*") if p.is_file()),
        key=lambda p: (bool(COPY_SUFFIX_RE.search(p.stem)), p.as_posix()),
    )


@dataclass(frozen=True)
class DryRunItem:
    path: Path
    course_name: str
    action: str  # "propose" | "auto_skip" | "duplicate" | "course_filtered" | "error"
    reason: str = ""
    sha256: str = ""
    doc: extractors.ExtractedDocument | None = None
    classification: classifier.ClassificationResult | None = None


@dataclass
class IngestResult:
    proposed: list[ai_db.JobRecord] = field(default_factory=list)
    auto_skipped: int = 0
    duplicates: int = 0
    course_filtered: int = 0
    errors: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class ExecutionResult:
    status: str  # "done" | "already_processed" | "oversized" | "budget_blocked" | "failed" | "not_found"
    job: ai_db.JobRecord | None = None
    output_path: Path | None = None
    tldr: tuple[str, ...] = ()
    model: str = ""
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0
    spent_usd: float = 0.0
    budget_usd: float = 0.0
    error: str = ""


def dry_run_files(
    paths: list[Path],
    *,
    download_root: Path | None = None,
    existing_db_path: Path | None = None,
) -> list[DryRunItem]:
    """
    Run Stage 0 (course filter, auto-skip, SHA-256 dedup, extraction, classification, cost estimation)
    locally with ZERO Telegram calls, ZERO API calls, and ZERO DB writes.
    """
    whitelist = ai_config.course_whitelist()
    blacklist = ai_config.course_blacklist()

    known_hashes: set[str] = set()
    db_file = existing_db_path or ai_config.db_path()
    if db_file.exists():
        database = ai_db.AIDatabase(db_file)
        for job in database.list_jobs(limit=100_000):
            known_hashes.add(job.sha256)

    seen_in_batch: set[str] = set()
    items: list[DryRunItem] = []
    for raw_path in paths:
        path = Path(raw_path)
        if not path.is_file():
            continue
        course = filters.infer_course_name(path, download_root)

        skip_reason = filters.check_auto_skip(path, course)
        if skip_reason is not None:
            items.append(DryRunItem(path=path, course_name=course, action="auto_skip", reason=skip_reason))
            continue

        allowed, course_reason = filters.course_allowed(course, whitelist, blacklist)
        if not allowed:
            items.append(DryRunItem(path=path, course_name=course, action="course_filtered", reason=course_reason))
            continue

        digest = filters.sha256_file(path)
        if digest in known_hashes or digest in seen_in_batch:
            items.append(DryRunItem(
                path=path, course_name=course, action="duplicate", reason="sha256_duplicate", sha256=digest,
            ))
            continue
        seen_in_batch.add(digest)

        try:
            doc = extractors.extract_document(path)
        except extractors.ExtractionError as e:
            items.append(DryRunItem(
                path=path, course_name=course, action="error", reason=str(e), sha256=digest,
            ))
            continue

        cls = classifier.classify_document(doc, course)
        items.append(DryRunItem(
            path=path, course_name=course, action="propose", sha256=digest, doc=doc, classification=cls,
        ))
    return items


def format_dry_run_report(items: list[DryRunItem]) -> str:
    """Format a human-readable summary table for CLI --dry-run."""
    if not items:
        return "AI dry-run: no files found."
    lines = ["=== AI dry-run (local Stage 0, zero API/Telegram calls) ==="]
    total_light = 0.0
    total_strong = 0.0
    counts: dict[str, int] = {}
    for item in items:
        counts[item.action] = counts.get(item.action, 0) + 1
        if item.action == "propose" and item.classification and item.doc:
            cls = item.classification
            total_light += cls.est_cost_light
            total_strong += cls.est_cost_strong
            warn_str = f" [! {', '.join(cls.warnings)}]" if cls.warnings else ""
            lines.append(
                f"  [PROPOSE] {item.course_name} / {item.path.name} "
                f"| mode={cls.mode.value} ({cls.default_model_tier}) "
                f"| pages={item.doc.page_count} | ~{cls.est_input_tokens} tok "
                f"| Haiku ~${cls.est_cost_light:.4f} / Sonnet ~${cls.est_cost_strong:.4f}{warn_str}"
            )
        else:
            lines.append(f"  [{item.action.upper()}] {item.course_name} / {item.path.name} ({item.reason})")
    summary_parts = ", ".join(f"{k}={v}" for k, v in sorted(counts.items()))
    lines.append(
        f"Summary: {summary_parts} | Est. total if all approved: "
        f"Haiku ~${total_light:.4f} / Sonnet ~${total_strong:.4f}"
    )
    return "\n".join(lines)


def ingest_new_files(
    paths: list[Path],
    *,
    download_root: Path | None = None,
    db: ai_db.AIDatabase | None = None,
) -> IngestResult:
    """
    Stage 0 ingestion for newly downloaded files:
    - Applies hard exclusions, auto-skip rules, course whitelist/blacklist, and SHA-256 dedup.
    - Stores only real candidates as PROPOSED jobs in SQLite. Never calls Telegram or LLM API.
    """
    database = db or ai_db.AIDatabase()
    root = download_root if download_root is not None else core_config.download_dir()
    whitelist = ai_config.course_whitelist()
    blacklist = ai_config.course_blacklist()
    result = IngestResult()

    for raw_path in paths:
        path = Path(raw_path)
        if not path.is_file():
            continue
        course = filters.infer_course_name(path, root)

        skip_reason = filters.check_auto_skip(path, course)
        if skip_reason is not None:
            result.auto_skipped += 1
            continue

        allowed, _ = filters.course_allowed(course, whitelist, blacklist)
        if not allowed:
            result.course_filtered += 1
            continue

        digest = filters.sha256_file(path)
        if database.get_by_sha256(digest) is not None:
            result.duplicates += 1
            continue

        try:
            doc = extractors.extract_document(path)
        except extractors.ExtractionError as e:
            result.errors.append(f"{path.name}: {e}")
            continue

        cls = classifier.classify_document(doc, course)
        job, is_new = database.upsert_discovered(
            sha256=digest,
            source_path=str(path.resolve()),
            course_name=course,
            filename=path.name,
            status=ai_db.JobStatus.PROPOSED,
            detected_mode=cls.mode.value,
            selected_model=cls.default_model_tier,
            page_count=doc.page_count,
            char_count=doc.char_count,
            text_density=doc.text_density,
            est_input_tokens=cls.est_input_tokens,
            est_cost_light=cls.est_cost_light,
            est_cost_strong=cls.est_cost_strong,
            warnings=cls.warnings,
        )
        if is_new:
            result.proposed.append(job)
        else:
            result.duplicates += 1
    return result


def output_path_for_job(
    source_path: Path,
    *,
    download_root: Path | None = None,
    mode: classifier.AnalysisMode = classifier.AnalysisMode.NOTES,
    sha256: str = "",
) -> Path:
    """
    Compute the .ai.md output path inside <course_dir>/ai-notes/.
    Never touches or overwrites the original Moodle file.
    """
    root = download_root if download_root is not None else core_config.download_dir()
    course_dir = filters.course_root_dir(source_path, root)
    notes_dir = course_dir / ai_config.notes_dir_name()
    suffix = ".options.ai.md" if mode == classifier.AnalysisMode.OPTIONS else ".ai.md"
    candidate = notes_dir / f"{source_path.stem}{suffix}"
    if candidate.exists() and sha256:
        try:
            existing_head = candidate.read_text(encoding="utf-8", errors="ignore")[:500]
            if sha256[:12] not in existing_head:
                candidate = notes_dir / f"{source_path.stem}-{sha256[:6]}{suffix}"
        except OSError:
            pass
    return candidate


def _write_markdown_atomic(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".part")
    tmp.write_text(content, encoding="utf-8", newline="\n")
    os.replace(tmp, path)


def _render_output_markdown(
    *,
    job: ai_db.JobRecord,
    mode: classifier.AnalysisMode,
    model: str,
    body: str,
    input_tokens: int,
    output_tokens: int,
    cost_usd: float,
) -> str:
    header_lines = [
        f"<!-- moodle-sync-ai | sha256:{job.sha256[:12]} | mode:{mode.value} | model:{model} -->",
        f"# {job.filename} — {mode.value}",
        "",
        f"> Kurs: **{job.course_name}** · Model: `{model}` · "
        f"Tokeny: {input_tokens} in / {output_tokens} out (~${cost_usd:.4f}) · "
        f"Wygenerowano: {datetime.now():%Y-%m-%d %H:%M}",
    ]
    if job.page_range:
        header_lines.append(f"> Zakres stron: `{job.page_range}`")
    if job.custom_instruction:
        header_lines.append(f"> Instrukcja: {job.custom_instruction}")
    header_lines.append("")
    return "\n".join(header_lines) + body.strip() + "\n"


def execute_job(
    job_id: int,
    mode: classifier.AnalysisMode,
    *,
    db: ai_db.AIDatabase | None = None,
    client: llm.LLMClient | None = None,
    download_root: Path | None = None,
    allow_rerun_from_done: bool = False,
) -> ExecutionResult:
    """
    Execute an approved AI job idempotently:
    1. Validate source file & size safety fuse (block oversized files until page_range narrows them).
    2. Atomically claim job in SQLite so duplicate triggers never double-call API.
    3. Enforce hard USD budget via BudgetGuardedClient and record actual usage.
    4. Save output atomically to <course_dir>/ai-notes/<stem>.ai.md (never mutates original).
    """
    database = db or ai_db.AIDatabase()
    job = database.get_job(job_id)
    if job is None:
        return ExecutionResult(status="not_found", error=f"Job #{job_id} not found.")

    source = Path(job.source_path)
    if not source.is_file():
        return ExecutionResult(status="failed", job=job, error=f"Source file missing: {source.name}")

    try:
        doc = extractors.extract_document(source)
        if job.page_range:
            doc = extractors.slice_document_pages(doc, job.page_range)
    except (extractors.ExtractionError, ValueError) as e:
        return ExecutionResult(status="failed", job=job, error=str(e))

    cls = classifier.classify_document(doc, job.course_name)
    if cls.oversized:
        return ExecutionResult(
            status="oversized",
            job=job,
            error=(
                f"Plik przekracza bezpiecznik rozmiaru ({doc.page_count} str., {doc.char_count} zn.; "
                f"limit: {ai_config.max_pages()} str. / {ai_config.max_chars()} zn.). "
                "Odpowiedz (Reply) na kartę podając zakres stron (np. 'tylko strony 12-25') lub kliknij Pomiń."
            ),
        )

    if not database.claim_for_processing(job.id, mode.value, allow_rerun_from_done=allow_rerun_from_done):
        return ExecutionResult(status="already_processed", job=database.get_job(job.id))

    model_name = ai_config.model_for_tier(job.selected_model)
    guarded = llm.BudgetGuardedClient(client or llm.ClaudeClient(), database)
    est_cost = cls.est_cost_strong if job.selected_model == "strong" else cls.est_cost_light

    # Auto-chunk long problem sets (>8 tasks) unless the user narrowed task numbers in Reply.
    use_chunks = (
        mode == classifier.AnalysisMode.SOLUTIONS
        and cls.estimated_task_count > 8
        and not CUSTOM_SUBSET_CUE_RE.search(job.custom_instruction)
    )
    chunks = prompts.split_task_chunks(doc.text, max_tasks_per_chunk=8) if use_chunks else [("", doc.text)]

    total_in = 0
    total_out = 0
    total_cost = 0.0
    used_model = model_name
    parts: list[str] = []

    try:
        for idx, (label, chunk_text) in enumerate(chunks, 1):
            chunk_note = f"{label} (paczka {idx}/{len(chunks)})" if len(chunks) > 1 else ""
            payload = prompts.build_prompt(
                mode,
                doc,
                course_name=job.course_name,
                custom_instruction=job.custom_instruction,
                page_range=job.page_range,
                chunk_note=chunk_note,
                override_text=chunk_text,
            )
            chunk_est = est_cost / len(chunks)
            response = guarded.complete(
                llm.LLMRequest(
                    model=model_name,
                    system=payload.system,
                    user=payload.user,
                    max_tokens=payload.max_output_tokens,
                ),
                job_id=job.id,
                estimated_cost_usd=chunk_est,
            )
            total_in += response.usage.input_tokens
            total_out += response.usage.output_tokens
            total_cost += response.usage.cost_usd
            used_model = response.usage.model
            parts.append(f"## Paczka {idx}: {label}\n\n{response.text}" if len(chunks) > 1 else response.text)
    except llm.BudgetExceededError as e:
        database.mark_budget_blocked(job.id, str(e))
        return ExecutionResult(
            status="budget_blocked",
            job=database.get_job(job.id),
            spent_usd=e.spent_usd,
            budget_usd=e.limit_usd,
            error=str(e),
        )
    except llm.LLMError as e:
        safe_err = llm.redact_secrets(str(e))
        database.mark_failed(job.id, safe_err)
        return ExecutionResult(status="failed", job=database.get_job(job.id), error=safe_err)

    combined_body = "\n\n---\n\n".join(parts)
    full_md = _render_output_markdown(
        job=job,
        mode=mode,
        model=used_model,
        body=combined_body,
        input_tokens=total_in,
        output_tokens=total_out,
        cost_usd=total_cost,
    )
    out_path = output_path_for_job(source, download_root=download_root, mode=mode, sha256=job.sha256)
    _write_markdown_atomic(out_path, full_md)
    database.mark_done(job.id, str(out_path))

    tldr = tuple(prompts.extract_tldr(combined_body, max_bullets=5))
    return ExecutionResult(
        status="done",
        job=database.get_job(job.id),
        output_path=out_path,
        tldr=tldr,
        model=used_model,
        input_tokens=total_in,
        output_tokens=total_out,
        cost_usd=total_cost,
        spent_usd=database.total_spent_usd(),
        budget_usd=ai_config.budget_usd(),
    )
