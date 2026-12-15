"""Orchestration for local Stage 0 discovery, dry-run (local + KEEP_LOCAL=0), idempotent LLM execution, and .ai.md delivery."""

import json
import os
import re
import shutil
import tempfile
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from .. import config as core_config, state as state_mod, storage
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
    action: str  # "propose" | "candidate" | "auto_skip" | "duplicate" | "already_tracked" | "course_filtered" | "error"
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
    status: str  # "done" | "already_processed" | "oversized" | "budget_blocked" | "daily_limit_blocked" | "rate_limited" | "failed" | "not_found"
    job: ai_db.JobRecord | None = None
    output_path: Path | None = None
    output_rel_path: str = ""
    markdown_content: str = ""
    tldr: tuple[str, ...] = ()
    provider: str = ""
    model: str = ""
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0
    cost_known: bool = True
    spent_usd: float = 0.0
    budget_usd: float = 0.0
    daily_used: int = 0
    daily_limit: int = 0
    error: str = ""


def _known_db_hashes(existing_db_path: Path | None) -> set[str]:
    db_file = existing_db_path or ai_config.db_path()
    if not db_file.exists():
        return set()
    return {job.sha256 for job in ai_db.AIDatabase(db_file).list_jobs(limit=100_000)}


def _known_db_rel_paths(existing_db_path: Path | None) -> set[str]:
    db_file = existing_db_path or ai_config.db_path()
    if not db_file.exists():
        return set()
    return {job.rel_path.casefold() for job in ai_db.AIDatabase(db_file).list_jobs(limit=100_000) if job.rel_path}


def _evaluate_dry_run_file(
    path: Path, download_root: Path | None, whitelist: list[str], blacklist: list[str],
    known_hashes: set[str], seen_in_batch: set[str],
) -> DryRunItem:
    course = filters.infer_course_name(path, download_root)
    if (skip_reason := filters.check_auto_skip(path, course)) is not None:
        return DryRunItem(path=path, course_name=course, action="auto_skip", reason=skip_reason)
    allowed, course_reason = filters.course_allowed(course, whitelist, blacklist)
    if not allowed:
        return DryRunItem(path=path, course_name=course, action="course_filtered", reason=course_reason)
    digest = filters.sha256_file(path)
    if digest in known_hashes or digest in seen_in_batch:
        return DryRunItem(path=path, course_name=course, action="duplicate", reason="sha256_duplicate", sha256=digest)
    seen_in_batch.add(digest)
    try:
        doc = extractors.extract_document(path)
    except extractors.ExtractionError as e:
        return DryRunItem(path=path, course_name=course, action="error", reason=str(e), sha256=digest)
    cls = classifier.classify_document(doc, course)
    return DryRunItem(path=path, course_name=course, action="propose", sha256=digest, doc=doc, classification=cls)


def dry_run_files(
    paths: list[Path],
    *,
    download_root: Path | None = None,
    existing_db_path: Path | None = None,
) -> list[DryRunItem]:
    """Run local Stage 0 with ZERO Telegram calls, ZERO API calls, and ZERO DB writes."""
    whitelist, blacklist = ai_config.course_whitelist(), ai_config.course_blacklist()
    known_hashes = _known_db_hashes(existing_db_path)
    seen_in_batch: set[str] = set()
    return [
        _evaluate_dry_run_file(Path(raw), download_root, whitelist, blacklist, known_hashes, seen_in_batch)
        for raw in paths
        if Path(raw).is_file()
    ]


def _evaluate_metadata_path(
    rel: str, whitelist: list[str], blacklist: list[str], known_rel_paths: set[str],
) -> DryRunItem:
    virtual_path = Path(rel)
    course = filters.infer_course_name(rel)
    if (skip_reason := filters.check_auto_skip(virtual_path, course)) is not None:
        return DryRunItem(path=virtual_path, course_name=course, action="auto_skip", reason=skip_reason)
    allowed, course_reason = filters.course_allowed(course, whitelist, blacklist)
    if not allowed:
        return DryRunItem(path=virtual_path, course_name=course, action="course_filtered", reason=course_reason)
    if rel.casefold() in known_rel_paths:
        return DryRunItem(path=virtual_path, course_name=course, action="already_tracked", reason="in_ai_db")
    return DryRunItem(path=virtual_path, course_name=course, action="candidate", reason="metadata_only (not downloaded)")


def dry_run_metadata(rel_paths: list[str], *, existing_db_path: Path | None = None) -> list[DryRunItem]:
    """Metadata-only dry-run for KEEP_LOCAL=0 setups (state.json or rclone lsf): zero downloads / zero API calls."""
    whitelist, blacklist = ai_config.course_whitelist(), ai_config.course_blacklist()
    known_rel_paths = _known_db_rel_paths(existing_db_path)
    ordered = sorted(
        {p.strip("/") for p in rel_paths if p and p.strip("/")},
        key=lambda p: (bool(COPY_SUFFIX_RE.search(Path(p).stem)), p),
    )
    return [_evaluate_metadata_path(rel, whitelist, blacklist, known_rel_paths) for rel in ordered]


def _format_dry_run_line(item: DryRunItem) -> str:
    if item.action == "propose" and item.classification and item.doc:
        cls = item.classification
        warn_str = f" [! {', '.join(cls.warnings)}]" if cls.warnings else ""
        return (
            f"  [PROPOSE] {item.course_name} / {item.path.name} "
            f"| mode={cls.mode.value} ({cls.default_model_tier}) "
            f"| pages={item.doc.page_count} | ~{cls.est_input_tokens} tok "
            f"| Haiku ~${cls.est_cost_light:.4f} / Sonnet ~${cls.est_cost_strong:.4f}{warn_str}"
        )
    return f"  [{item.action.upper()}] {item.course_name} / {item.path.name} ({item.reason})"


def format_dry_run_report(items: list[DryRunItem], *, source_label: str = "") -> str:
    """Format a human-readable summary table for CLI --dry-run."""
    if not items:
        return "AI dry-run: no files found."
    header = (
        f"=== AI dry-run (metadata-only from {source_label}, zero downloads / zero API calls) ==="
        if source_label
        else "=== AI dry-run (local Stage 0, zero API/Telegram calls) ==="
    )
    counts: dict[str, int] = {}
    for item in items:
        counts[item.action] = counts.get(item.action, 0) + 1
    lines = [header, *(_format_dry_run_line(item) for item in items)]
    summary_parts = ", ".join(f"{k}={v}" for k, v in sorted(counts.items()))
    if source_label:
        lines.append(f"Summary: {summary_parts}")
    else:
        total_light = sum(i.classification.est_cost_light for i in items if i.classification)
        total_strong = sum(i.classification.est_cost_strong for i in items if i.classification)
        lines.append(
            f"Summary: {summary_parts} | Est. total if all approved: "
            f"Haiku ~${total_light:.4f} / Sonnet ~${total_strong:.4f}"
        )
    return "\n".join(lines)


def _relative_posix(path: Path, download_root: Path | None) -> str:
    if download_root is None:
        return ""
    try:
        return path.resolve().relative_to(download_root.resolve()).as_posix()
    except ValueError:
        return ""


def _ingest_one_file(
    resolved: Path, root: Path | None, database: ai_db.AIDatabase,
    whitelist: list[str], blacklist: list[str], file_id: str, result: IngestResult,
) -> None:
    course = filters.infer_course_name(resolved, root)
    if filters.check_auto_skip(resolved, course) is not None:
        result.auto_skipped += 1
        return
    if not filters.course_allowed(course, whitelist, blacklist)[0]:
        result.course_filtered += 1
        return
    digest = filters.sha256_file(resolved)
    if database.get_by_sha256(digest) is not None:
        result.duplicates += 1
        return
    try:
        doc = extractors.extract_document(resolved)
    except extractors.ExtractionError as e:
        result.errors.append(f"{resolved.name}: {e}")
        return

    cls = classifier.classify_document(doc, course)
    job, is_new = database.upsert_discovered(
        sha256=digest, source_path=str(resolved), rel_path=_relative_posix(resolved, root),
        moodle_file_id=file_id, course_name=course, filename=resolved.name,
        status=ai_db.JobStatus.PROPOSED, detected_mode=cls.mode.value, selected_model=cls.default_model_tier,
        page_count=doc.page_count, char_count=doc.char_count, text_density=doc.text_density,
        est_input_tokens=cls.est_input_tokens, est_cost_light=cls.est_cost_light, est_cost_strong=cls.est_cost_strong,
        warnings=cls.warnings, cached_file_type=doc.file_type, cached_pages=doc.pages,
        cached_tabular_context=doc.tabular_context,
    )
    if is_new:
        result.proposed.append(job)
    else:
        result.duplicates += 1


def ingest_new_files(
    paths: list[Path],
    *,
    download_root: Path | None = None,
    db: ai_db.AIDatabase | None = None,
    file_ids: dict[Path, str] | None = None,
) -> IngestResult:
    """Stage 0 ingestion for newly downloaded files: sieve, SHA-256 dedup, cache text/tables in SQLite."""
    database = db or ai_db.AIDatabase()
    root = download_root if download_root is not None else core_config.download_dir()
    whitelist, blacklist = ai_config.course_whitelist(), ai_config.course_blacklist()
    id_map = {Path(k).resolve(): v for k, v in (file_ids or {}).items()}
    result = IngestResult()
    for raw_path in paths:
        path = Path(raw_path)
        if path.is_file():
            resolved = path.resolve()
            _ingest_one_file(resolved, root, database, whitelist, blacklist, id_map.get(resolved, ""), result)
    return result


def resolve_current_rel_path(job: ai_db.JobRecord, download_root: Path | None = None) -> str:
    """Resolve the file's current relative path under DOWNLOAD_DIR, following files.relocate() via state.json."""
    if job.moodle_file_id:
        entry = state_mod.load().get("downloaded", {}).get(job.moodle_file_id)
        if isinstance(entry, dict) and entry.get("path"):
            return str(entry["path"])
    if job.rel_path:
        return job.rel_path
    root = download_root if download_root is not None else core_config.download_dir()
    return _relative_posix(Path(job.source_path), root)


def _doc_from_cache(job: ai_db.JobRecord, source_hint: Path) -> extractors.ExtractedDocument | None:
    if not job.cached_pages_json:
        return None
    try:
        pages = json.loads(job.cached_pages_json)
    except ValueError:
        return None
    if not isinstance(pages, list):
        return None
    file_type = job.cached_file_type or source_hint.suffix.lstrip(".").lower() or "pdf"
    return extractors.build_document(
        source_hint, file_type, [str(p) for p in pages], tabular_context=job.cached_tabular_context,
    )


def _attach_fallback_tabular(doc: extractors.ExtractedDocument, cached_tabular: str) -> extractors.ExtractedDocument:
    if doc.tabular_context or not cached_tabular:
        return doc
    return extractors.build_document(
        doc.path, doc.file_type, doc.pages, tabular_context=cached_tabular, page_count_override=doc.page_count,
    )


def _load_via_rclone(current_rel: str, source_hint: Path, cached_tabular: str) -> extractors.ExtractedDocument | None:
    if not (current_rel and core_config.rclone_remote()):
        return None
    tmp_dir = Path(tempfile.mkdtemp(prefix="moodle-sync-ai-"))
    try:
        dest = tmp_dir / Path(current_rel).name
        if storage.rclone("copyto", storage.target(current_rel), str(dest), quiet=True) != 0 or not dest.is_file():
            return None
        doc = extractors.extract_document(dest, include_tabular=False)
        return extractors.build_document(
            source_hint, doc.file_type, doc.pages, tabular_context=cached_tabular, page_count_override=doc.page_count,
        )
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


def load_document_for_job(job: ai_db.JobRecord, *, download_root: Path | None = None) -> extractors.ExtractedDocument:
    """Load document via SQLite cache -> local disk (relocated) -> rclone copyto fallback."""
    root = download_root if download_root is not None else core_config.download_dir()
    current_rel = resolve_current_rel_path(job, root)
    relocated_local = (root / current_rel) if current_rel else None
    source_hint = relocated_local or Path(job.source_path)

    if (cached := _doc_from_cache(job, source_hint)) is not None:
        return cached
    for candidate in (relocated_local, Path(job.source_path)):
        if candidate is not None and candidate.is_file():
            return _attach_fallback_tabular(extractors.extract_document(candidate), job.cached_tabular_context)
    if (cloud_doc := _load_via_rclone(current_rel, source_hint, job.cached_tabular_context)) is not None:
        return cloud_doc
    raise extractors.ExtractionError(f"Source file missing locally and in cloud: {job.filename}")


def _has_output_collision(candidate: Path, rel_out: str, sha256: str, db: ai_db.AIDatabase | None) -> bool:
    if db is not None and rel_out and db.has_output_rel_path(rel_out, exclude_sha256=sha256):
        return True
    if not (candidate.exists() and sha256):
        return False
    try:
        return sha256[:12] not in candidate.read_text(encoding="utf-8", errors="ignore")[:500]
    except OSError:
        return False


def output_path_for_job(
    source_path: Path,
    *,
    download_root: Path | None = None,
    mode: classifier.AnalysisMode = classifier.AnalysisMode.NOTES,
    sha256: str = "",
    db: ai_db.AIDatabase | None = None,
    current_rel_path: str = "",
) -> tuple[Path, str]:
    """Compute collision-safe (absolute_path, relative_posix_path) for .ai.md inside <course_dir>/ai-notes/."""
    root = download_root if download_root is not None else core_config.download_dir()
    effective_source = (root / current_rel_path) if current_rel_path else source_path
    notes_dir = filters.course_root_dir(effective_source, root) / ai_config.notes_dir_name()
    suffix = ".options.ai.md" if mode == classifier.AnalysisMode.OPTIONS else ".ai.md"

    candidate = notes_dir / f"{effective_source.stem}{suffix}"
    rel_out = _relative_posix(candidate, root)
    if sha256 and _has_output_collision(candidate, rel_out, sha256, db):
        candidate = notes_dir / f"{effective_source.stem}-{sha256[:6]}{suffix}"
        rel_out = _relative_posix(candidate, root)
    return candidate, rel_out


def _write_markdown_atomic(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".part")
    tmp.write_text(content, encoding="utf-8", newline="\n")
    os.replace(tmp, path)


def _prune_empty_parents(path: Path, stop_at: Path) -> None:
    stop_resolved = stop_at.resolve()
    cur = path.parent.resolve()
    while cur != stop_resolved and cur.is_relative_to(stop_resolved):
        try:
            cur.rmdir()
        except OSError:
            break
        cur = cur.parent


def persist_and_upload_output(
    out_path: Path,
    out_rel_path: str,
    content: str,
    *,
    download_root: Path | None = None,
    upload_to_cloud: bool = False,
) -> bool:
    """Write .ai.md atomically and, when requested, upload via storage.rclone + delete local copy if KEEP_LOCAL=0."""
    _write_markdown_atomic(out_path, content)
    if not (upload_to_cloud and out_rel_path and storage.status()[0]):
        return False
    if storage.rclone("copyto", str(out_path), storage.target(out_rel_path), quiet=True) != 0:
        return False
    if not core_config.keep_local():
        out_path.unlink(missing_ok=True)
        root = download_root if download_root is not None else core_config.download_dir()
        _prune_empty_parents(out_path, root)
    return True


def _render_output_markdown(
    *, job: ai_db.JobRecord, mode: classifier.AnalysisMode, model: str,
    body: str, input_tokens: int, output_tokens: int, cost_usd: float,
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


def _run_llm_chunks(
    guarded: llm.BudgetGuardedClient, mode: classifier.AnalysisMode, doc: extractors.ExtractedDocument,
    job: ai_db.JobRecord, course: str, model_name: str, cls: classifier.ClassificationResult,
) -> tuple[str, int, int, float, str, bool]:
    use_chunks = (
        mode == classifier.AnalysisMode.SOLUTIONS
        and cls.estimated_task_count > 8
        and not CUSTOM_SUBSET_CUE_RE.search(job.custom_instruction)
    )
    chunks = prompts.split_task_chunks(doc.text, max_tasks_per_chunk=8) if use_chunks else [("", doc.text)]
    est_total = classifier.estimate_cost_usd_optional(
        cls.est_input_tokens, cls.est_output_tokens, model_name, provider_name=guarded.provider,
    )

    total_in = total_out = 0
    total_cost = 0.0
    used_model = model_name
    all_cost_known = True
    parts: list[str] = []
    for idx, (label, chunk_text) in enumerate(chunks, 1):
        chunk_note = f"{label} (paczka {idx}/{len(chunks)})" if len(chunks) > 1 else ""
        payload = prompts.build_prompt(
            mode, doc, course_name=course, custom_instruction=job.custom_instruction,
            page_range=job.page_range, chunk_note=chunk_note, override_text=chunk_text,
        )
        chunk_est = None if est_total is None else (est_total / len(chunks))
        response = guarded.complete(
            llm.LLMRequest(model=model_name, system=payload.system, user=payload.user, max_tokens=payload.max_output_tokens),
            job_id=job.id, estimated_cost_usd=chunk_est,
        )
        total_in += response.usage.input_tokens
        total_out += response.usage.output_tokens
        total_cost += response.usage.cost_usd
        all_cost_known = all_cost_known and response.usage.cost_known
        used_model = response.usage.model
        parts.append(f"## Paczka {idx}: {label}\n\n{response.text}" if len(chunks) > 1 else response.text)
    return "\n\n---\n\n".join(parts), total_in, total_out, total_cost, used_model, all_cost_known


def _oversized_error(doc: extractors.ExtractedDocument) -> str:
    return (
        f"Plik przekracza bezpiecznik rozmiaru ({doc.page_count} str., {doc.char_count} zn.; "
        f"limit: {ai_config.max_pages()} str. / {ai_config.max_chars()} zn.). "
        "Odpowiedz (Reply) na kartę podając zakres stron (np. 'tylko strony 12-25') lub kliknij Pomiń."
    )


def _prepare_job_context(
    job: ai_db.JobRecord, root: Path,
) -> tuple[extractors.ExtractedDocument, str, str, classifier.ClassificationResult] | ExecutionResult:
    try:
        doc = load_document_for_job(job, download_root=root)
        if job.page_range:
            doc = extractors.slice_document_pages(doc, job.page_range)
    except (extractors.ExtractionError, ValueError) as e:
        return ExecutionResult(status="failed", job=job, error=str(e))
    current_rel = resolve_current_rel_path(job, root)
    effective_course = filters.infer_course_name(current_rel) if current_rel else job.course_name
    cls = classifier.classify_document(doc, effective_course)
    if cls.oversized:
        return ExecutionResult(status="oversized", job=job, error=_oversized_error(doc))
    return doc, current_rel, effective_course, cls


def execute_job(
    job_id: int,
    mode: classifier.AnalysisMode,
    *,
    db: ai_db.AIDatabase | None = None,
    client: llm.LLMClient | None = None,
    download_root: Path | None = None,
    allow_rerun_from_done: bool = False,
    write_output: bool = True,
    upload_to_cloud: bool = False,
) -> ExecutionResult:
    """Execute an approved AI job idempotently with safety fuse, budget guard, and collision-safe output."""
    database = db or ai_db.AIDatabase()
    root = download_root if download_root is not None else core_config.download_dir()
    job = database.get_job(job_id)
    if job is None:
        return ExecutionResult(status="not_found", error=f"Job #{job_id} not found.")

    prepared = _prepare_job_context(job, root)
    if isinstance(prepared, ExecutionResult):
        return prepared
    doc, current_rel, effective_course, cls = prepared

    if not database.claim_for_processing(job.id, mode.value, allow_rerun_from_done=allow_rerun_from_done):
        return ExecutionResult(status="already_processed", job=database.get_job(job.id))

    resolved_client = client or llm.create_client()
    provider_name = getattr(resolved_client, "provider_name", None) or ai_config.active_provider()
    guarded = llm.BudgetGuardedClient(resolved_client, database, provider=provider_name)
    model_name = ai_config.model_for_tier(job.selected_model, provider_name)
    try:
        body, total_in, total_out, total_cost, used_model, cost_known = _run_llm_chunks(
            guarded, mode, doc, job, effective_course, model_name, cls,
        )
    except llm.RateLimitError as e:
        database.release_to_proposed(job.id)
        return ExecutionResult(status="rate_limited", job=database.get_job(job.id), provider=provider_name, error=str(e))
    except llm.DailyLimitExceededError as e:
        database.release_to_proposed(job.id)
        return ExecutionResult(
            status="daily_limit_blocked", job=database.get_job(job.id), provider=provider_name,
            daily_used=e.used_today, daily_limit=e.limit_today, error=str(e),
        )
    except llm.BudgetExceededError as e:
        database.mark_budget_blocked(job.id, str(e))
        return ExecutionResult(
            status="budget_blocked", job=database.get_job(job.id), provider=provider_name,
            spent_usd=e.spent_usd, budget_usd=e.limit_usd, error=str(e),
        )
    except llm.LLMError as e:
        safe_err = llm.redact_secrets(str(e))
        database.mark_failed(job.id, safe_err)
        return ExecutionResult(status="failed", job=database.get_job(job.id), provider=provider_name, error=safe_err)

    full_md = _render_output_markdown(
        job=job, mode=mode, model=used_model, body=body,
        input_tokens=total_in, output_tokens=total_out, cost_usd=total_cost,
    )
    out_path, out_rel_path = output_path_for_job(
        Path(job.source_path), download_root=root, mode=mode,
        sha256=job.sha256, db=database, current_rel_path=current_rel,
    )
    if write_output:
        persist_and_upload_output(out_path, out_rel_path, full_md, download_root=root, upload_to_cloud=upload_to_cloud)
    database.mark_done(job.id, str(out_path), output_rel_path=out_rel_path, keep_cache=(mode == classifier.AnalysisMode.OPTIONS))
    policy = ai_config.budget_policy(provider_name)
    return ExecutionResult(
        status="done", job=database.get_job(job.id), output_path=out_path, output_rel_path=out_rel_path,
        markdown_content=full_md, tldr=tuple(prompts.extract_tldr(body, max_bullets=5)),
        provider=provider_name, model=used_model, input_tokens=total_in, output_tokens=total_out,
        cost_usd=total_cost, cost_known=cost_known,
        spent_usd=database.total_spent_usd(provider=provider_name),
        budget_usd=policy.budget_usd or 0.0,
        daily_used=database.daily_call_count(provider_name),
        daily_limit=policy.daily_limit,
    )
