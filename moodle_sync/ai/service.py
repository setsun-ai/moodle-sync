"""Orchestration for local Stage 0 discovery, dry-run (local + KEEP_LOCAL=0), idempotent LLM execution, and .ai.md delivery."""

import json
import os
import re
import shutil
import tempfile
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from .. import config as core_config, files as files_mod, state as state_mod, storage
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
    status: str  # "done" | "already_processed" | "oversized" | "budget_blocked" | "failed" | "not_found"
    job: ai_db.JobRecord | None = None
    output_path: Path | None = None
    output_rel_path: str = ""
    markdown_content: str = ""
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


def dry_run_metadata(
    rel_paths: list[str],
    *,
    existing_db_path: Path | None = None,
) -> list[DryRunItem]:
    """
    Metadata-only dry-run for KEEP_LOCAL=0 setups (from state.json or rclone lsf):
    evaluates course whitelist/blacklist, auto-skip rules, and tracked DB paths WITHOUT
    downloading any files, mutating DB, or calling Telegram/LLM APIs.
    """
    whitelist = ai_config.course_whitelist()
    blacklist = ai_config.course_blacklist()

    known_rel_paths: set[str] = set()
    db_file = existing_db_path or ai_config.db_path()
    if db_file.exists():
        database = ai_db.AIDatabase(db_file)
        for job in database.list_jobs(limit=100_000):
            if job.rel_path:
                known_rel_paths.add(job.rel_path.casefold())

    ordered = sorted(
        {p.strip("/") for p in rel_paths if p and p.strip("/")},
        key=lambda p: (bool(COPY_SUFFIX_RE.search(Path(p).stem)), p),
    )
    items: list[DryRunItem] = []
    for rel in ordered:
        virtual_path = Path(rel)
        course = files_mod.course_of_path(rel)
        skip_reason = filters.check_auto_skip(virtual_path, course)
        if skip_reason is not None:
            items.append(DryRunItem(path=virtual_path, course_name=course, action="auto_skip", reason=skip_reason))
            continue
        allowed, course_reason = filters.course_allowed(course, whitelist, blacklist)
        if not allowed:
            items.append(DryRunItem(path=virtual_path, course_name=course, action="course_filtered", reason=course_reason))
            continue
        if rel.casefold() in known_rel_paths:
            items.append(DryRunItem(path=virtual_path, course_name=course, action="already_tracked", reason="in_ai_db"))
            continue
        items.append(DryRunItem(
            path=virtual_path, course_name=course, action="candidate", reason="metadata_only (not downloaded)",
        ))
    return items


def format_dry_run_report(items: list[DryRunItem], *, source_label: str = "") -> str:
    """Format a human-readable summary table for CLI --dry-run."""
    if not items:
        return "AI dry-run: no files found."
    header = (
        f"=== AI dry-run (metadata-only from {source_label}, zero downloads / zero API calls) ==="
        if source_label
        else "=== AI dry-run (local Stage 0, zero API/Telegram calls) ==="
    )
    lines = [header]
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
    if source_label:
        lines.append(f"Summary: {summary_parts}")
    else:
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


def ingest_new_files(
    paths: list[Path],
    *,
    download_root: Path | None = None,
    db: ai_db.AIDatabase | None = None,
    file_ids: dict[Path, str] | None = None,
) -> IngestResult:
    """
    Stage 0 ingestion for newly downloaded files:
    - Applies hard exclusions, auto-skip rules, course whitelist/blacklist, and SHA-256 dedup.
    - Caches extracted pages & sibling tabular context in SQLite so KEEP_LOCAL=0 works seamlessly.
    - Stores only real candidates as PROPOSED jobs in SQLite. Never calls Telegram or LLM API.
    """
    database = db or ai_db.AIDatabase()
    root = download_root if download_root is not None else core_config.download_dir()
    whitelist = ai_config.course_whitelist()
    blacklist = ai_config.course_blacklist()
    id_map = {Path(k).resolve(): v for k, v in (file_ids or {}).items()}
    result = IngestResult()

    for raw_path in paths:
        path = Path(raw_path)
        if not path.is_file():
            continue
        resolved = path.resolve()
        rel_path = _relative_posix(resolved, root)
        course = filters.infer_course_name(resolved, root)

        skip_reason = filters.check_auto_skip(resolved, course)
        if skip_reason is not None:
            result.auto_skipped += 1
            continue

        allowed, _ = filters.course_allowed(course, whitelist, blacklist)
        if not allowed:
            result.course_filtered += 1
            continue

        digest = filters.sha256_file(resolved)
        if database.get_by_sha256(digest) is not None:
            result.duplicates += 1
            continue

        try:
            doc = extractors.extract_document(resolved)
        except extractors.ExtractionError as e:
            result.errors.append(f"{path.name}: {e}")
            continue

        cls = classifier.classify_document(doc, course)
        job, is_new = database.upsert_discovered(
            sha256=digest,
            source_path=str(resolved),
            rel_path=rel_path,
            moodle_file_id=id_map.get(resolved, ""),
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
            cached_file_type=doc.file_type,
            cached_pages=doc.pages,
            cached_tabular_context=doc.tabular_context,
        )
        if is_new:
            result.proposed.append(job)
        else:
            result.duplicates += 1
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
    page_count = len(pages)
    char_count = sum(len(p) for p in pages)
    density = (char_count / page_count) if page_count else 0.0
    threshold = ai_config.low_text_threshold()
    low_text = file_type in ("pdf", "pptx") and page_count > 0 and density < threshold
    warnings = ["low_text"] if low_text else []
    if job.cached_tabular_context:
        warnings.append("has_sibling_tables")

    if file_type == "pdf":
        text = "\n\n".join(f"--- Page {i} ---\n{p}" for i, p in enumerate(pages, 1) if p).strip()
    elif file_type == "pptx":
        text = "\n\n".join(f"--- Slide {i} ---\n{p}" for i, p in enumerate(pages, 1) if p).strip()
    else:
        text = "\n\n".join(p for p in pages if p).strip()

    return extractors.ExtractedDocument(
        path=source_hint,
        file_type=file_type,
        pages=[str(p) for p in pages],
        text=text,
        page_count=page_count,
        char_count=char_count,
        text_density=density,
        low_text_warning=low_text,
        warnings=warnings,
        tabular_context=job.cached_tabular_context,
    )


def load_document_for_job(job: ai_db.JobRecord, *, download_root: Path | None = None) -> extractors.ExtractedDocument:
    """
    Load the document for an AI job safely across both KEEP_LOCAL=1 and KEEP_LOCAL=0:
    1. Use SQLite cached pages + tabular context if available (zero disk / zero rclone).
    2. Check local disk at the current relocated path (from state.json via moodle_file_id) or source_path.
    3. Fallback to temporary `rclone copyto` from cloud storage (mirrors interactive.local_file).
    """
    root = download_root if download_root is not None else core_config.download_dir()
    current_rel = resolve_current_rel_path(job, root)
    relocated_local = (root / current_rel) if current_rel else None
    source_hint = relocated_local or Path(job.source_path)

    cached = _doc_from_cache(job, source_hint)
    if cached is not None:
        return cached

    for candidate in (relocated_local, Path(job.source_path)):
        if candidate is not None and candidate.is_file():
            doc = extractors.extract_document(candidate)
            if not doc.tabular_context and job.cached_tabular_context:
                return extractors.ExtractedDocument(
                    path=doc.path, file_type=doc.file_type, pages=doc.pages, text=doc.text,
                    page_count=doc.page_count, char_count=doc.char_count, text_density=doc.text_density,
                    low_text_warning=doc.low_text_warning, warnings=doc.warnings,
                    tabular_context=job.cached_tabular_context,
                )
            return doc

    if current_rel and core_config.rclone_remote():
        tmp_dir = Path(tempfile.mkdtemp(prefix="moodle-sync-ai-"))
        try:
            dest = tmp_dir / Path(current_rel).name
            if storage.rclone("copyto", storage.target(current_rel), str(dest), quiet=True) == 0 and dest.is_file():
                doc = extractors.extract_document(dest, include_tabular=False)
                return extractors.ExtractedDocument(
                    path=source_hint,
                    file_type=doc.file_type,
                    pages=doc.pages,
                    text=doc.text,
                    page_count=doc.page_count,
                    char_count=doc.char_count,
                    text_density=doc.text_density,
                    low_text_warning=doc.low_text_warning,
                    warnings=doc.warnings,
                    tabular_context=job.cached_tabular_context,
                )
        finally:
            shutil.rmtree(tmp_dir, ignore_errors=True)

    raise extractors.ExtractionError(f"Source file missing locally and in cloud: {job.filename}")


def output_path_for_job(
    source_path: Path,
    *,
    download_root: Path | None = None,
    mode: classifier.AnalysisMode = classifier.AnalysisMode.NOTES,
    sha256: str = "",
    db: ai_db.AIDatabase | None = None,
    current_rel_path: str = "",
) -> tuple[Path, str]:
    """
    Compute (absolute_path, relative_posix_path) for .ai.md inside <course_dir>/ai-notes/.
    Detects collisions via ai_state.db (works even after KEEP_LOCAL=0 deletes local copies)
    and local disk, never overwriting another file's note or any original Moodle file.
    """
    root = download_root if download_root is not None else core_config.download_dir()
    effective_source = (root / current_rel_path) if current_rel_path else source_path
    course_dir = filters.course_root_dir(effective_source, root)
    notes_dir = course_dir / ai_config.notes_dir_name()
    suffix = ".options.ai.md" if mode == classifier.AnalysisMode.OPTIONS else ".ai.md"

    candidate = notes_dir / f"{effective_source.stem}{suffix}"
    rel_out = _relative_posix(candidate, root)

    collision = False
    if db is not None and rel_out and db.has_output_rel_path(rel_out, exclude_sha256=sha256):
        collision = True
    elif candidate.exists() and sha256:
        try:
            existing_head = candidate.read_text(encoding="utf-8", errors="ignore")[:500]
            if sha256[:12] not in existing_head:
                collision = True
        except OSError:
            pass

    if collision and sha256:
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
    """
    Write .ai.md atomically to <course_dir>/ai-notes/ and, when requested (bot / ai poll),
    immediately upload it to cloud via storage.rclone and remove local copy if KEEP_LOCAL=0.
    Returns True if uploaded to cloud.
    """
    _write_markdown_atomic(out_path, content)
    if not upload_to_cloud or not out_rel_path:
        return False
    usable, _ = storage.status()
    if not usable:
        return False
    rc = storage.rclone("copyto", str(out_path), storage.target(out_rel_path), quiet=True)
    if rc == 0:
        if not core_config.keep_local():
            out_path.unlink(missing_ok=True)
            root = download_root if download_root is not None else core_config.download_dir()
            _prune_empty_parents(out_path, root)
        return True
    return False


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
    write_output: bool = True,
    upload_to_cloud: bool = False,
) -> ExecutionResult:
    """
    Execute an approved AI job idempotently:
    1. Load document via SQLite cache -> local disk (relocated) -> rclone copyto fallback.
    2. Enforce size safety fuse (block oversized files until page_range narrows them).
    3. Atomically claim job in SQLite so duplicate triggers never double-call API.
    4. Enforce hard USD budget via BudgetGuardedClient and record actual usage.
    5. Compute collision-safe output path via SQLite, optionally write & upload, and clear cache.
    """
    database = db or ai_db.AIDatabase()
    root = download_root if download_root is not None else core_config.download_dir()
    job = database.get_job(job_id)
    if job is None:
        return ExecutionResult(status="not_found", error=f"Job #{job_id} not found.")

    try:
        doc = load_document_for_job(job, download_root=root)
        if job.page_range:
            doc = extractors.slice_document_pages(doc, job.page_range)
    except (extractors.ExtractionError, ValueError) as e:
        return ExecutionResult(status="failed", job=job, error=str(e))

    current_rel = resolve_current_rel_path(job, root)
    effective_course = files_mod.course_of_path(current_rel) if current_rel else job.course_name
    cls = classifier.classify_document(doc, effective_course)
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
                course_name=effective_course,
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
    out_path, out_rel_path = output_path_for_job(
        Path(job.source_path),
        download_root=root,
        mode=mode,
        sha256=job.sha256,
        db=database,
        current_rel_path=current_rel,
    )

    if write_output:
        persist_and_upload_output(
            out_path, out_rel_path, full_md, download_root=root, upload_to_cloud=upload_to_cloud,
        )

    # Keep cached text only between Step 1 (options) and Step 2 (workflow); otherwise purge immediately.
    keep_cache = mode == classifier.AnalysisMode.OPTIONS
    database.mark_done(job.id, str(out_path), output_rel_path=out_rel_path, keep_cache=keep_cache)

    tldr = tuple(prompts.extract_tldr(combined_body, max_bullets=5))
    return ExecutionResult(
        status="done",
        job=database.get_job(job.id),
        output_path=out_path,
        output_rel_path=out_rel_path,
        markdown_content=full_md,
        tldr=tldr,
        model=used_model,
        input_tokens=total_in,
        output_tokens=total_out,
        cost_usd=total_cost,
        spent_usd=database.total_spent_usd(),
        budget_usd=ai_config.budget_usd(),
    )
