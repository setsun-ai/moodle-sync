"""Stage 0 orchestration: dry-run scanning and local discovery without mutating originals or calling API."""

import re
from dataclasses import dataclass
from pathlib import Path

from . import classifier, config as ai_config, db as ai_db, extractors, filters

COPY_SUFFIX_RE = re.compile(r"\s+\(\d+\)$")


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
