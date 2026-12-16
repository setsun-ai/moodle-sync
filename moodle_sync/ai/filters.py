"""Pure Stage 0 filtering functions: hard exclusions, auto-skip sieve, course filtering, and SHA-256."""

import hashlib
import re
from pathlib import Path

from .. import files as files_mod, studyplan
from ..textutil import normalize_for_matching
from . import config as ai_config

CATEGORY_DIRS = frozenset(
    normalize_for_matching(name)
    for lang_map in files_mod.FOLDER_NAMES.values()
    for name in lang_map.values()
)

SUPPORTED_EXTENSIONS = frozenset({".pdf", ".pptx", ".ipynb", ".py"})

ARCHIVE_EXTENSIONS = frozenset({".zip", ".rar", ".7z", ".tar", ".gz", ".bz2", ".xz", ".tgz"})
TABULAR_EXTENSIONS = frozenset({".csv", ".tsv", ".xlsx", ".xls", ".parquet"})
DOCX_EXTENSIONS = frozenset({".docx", ".doc", ".odt", ".rtf"})
MEDIA_EXTENSIONS = frozenset({
    ".mp3", ".mp4", ".mkv", ".avi", ".mov", ".wav", ".m4a", ".ogg", ".webm", ".flac", ".aac", ".wmv",
    ".png", ".jpg", ".jpeg", ".gif", ".bmp", ".svg", ".webp", ".heic", ".ico",
})

EXCLUDED_DIRS = frozenset({
    "nagrania", "recordings", "wyslane zadania", "submitted work",
    "karty przedmiotow", "subject cards",
    ".idea", ".git", "__pycache__", ".venv", "venv", "node_modules", ".ipynb_checkpoints",
})

SYLLABUS_PATTERN = re.compile(
    r"(?:^|[^a-z0-9])(sylabus|syllabus|karta[\s_-]+przedmiotu|subject[\s_-]+card|ects)(?:$|[^a-z0-9])"
)

# Draft / final / student-submitted file markers in stem (avoid skipping "final_exam" or "egzamin_koncowy").
DRAFT_OR_FINAL_PATTERN = re.compile(
    r"(?:^|[_\-\s.])(roboczy|robocze|robocza|draft|wip|koncowy|koncowe|koncowa|final|oddane|moje[_\-\s]rozwiazanie)(?:$|[_\-\s.])"
)
FINAL_EXAM_EXCEPTION = re.compile(r"(?:final[\s_-]+exam|egzamin[\s_-]+koncow)")


def sha256_file(path: Path) -> str:
    """Compute SHA-256 hex digest of a file using streaming reads."""
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        while chunk := fh.read(65_536):
            digest.update(chunk)
    return digest.hexdigest()


def is_ai_artifact(path: Path) -> bool:
    """Hard exclusion for ai-notes/ directory and *.ai.md files (prevents infinite loops)."""
    notes_dir = ai_config.notes_dir_name().casefold()
    parts_lower = {p.casefold() for p in path.parts}
    if "ai-notes" in parts_lower or notes_dir in parts_lower:
        return True
    return path.name.casefold().endswith(".ai.md")


_ROMAN_SUFFIX_RE = re.compile(r"(?:^|\s)[ivx]+$")


def _course_entry_matches(entry: str, normalized_course: str) -> bool:
    needle = normalize_for_matching(entry)
    if not needle:
        return False
    if _ROMAN_SUFFIX_RE.search(needle):
        return re.search(rf"{re.escape(needle)}(?![a-z0-9])", normalized_course) is not None
    return needle in normalized_course


def course_allowed(course_name: str, whitelist: list[str], blacklist: list[str]) -> tuple[bool, str]:
    """Check whether a course passes blacklist (priority) and whitelist filters."""
    if whitelist == [ai_config.NONE_SENTINEL]:
        return False, "course_not_whitelisted"
    normalized = normalize_for_matching(course_name)
    for entry in blacklist:
        if _course_entry_matches(entry, normalized):
            return False, "course_blacklisted"
    if whitelist:
        effective = [entry for entry in whitelist if entry.strip() and entry.strip() != ai_config.NONE_SENTINEL]
        if any(_course_entry_matches(entry, normalized) for entry in effective):
            return True, ""
        return False, "course_not_whitelisted"
    return True, ""


def check_auto_skip(path: Path, course_name: str = "") -> str | None:
    """Return an auto-skip reason string if the file should be silently ignored, else None."""
    if is_ai_artifact(path):
        return "ai_output"

    for part in path.parent.parts:
        norm_part = normalize_for_matching(part)
        if part.casefold() in EXCLUDED_DIRS or norm_part in EXCLUDED_DIRS:
            return "excluded_dir"

    norm_name = normalize_for_matching(path.name)
    if SYLLABUS_PATTERN.search(norm_name):
        return "syllabus"

    ext = path.suffix.lower()
    if ext in ARCHIVE_EXTENSIONS:
        return "archive"
    if ext in TABULAR_EXTENSIONS:
        return "tabular_data"
    if ext in DOCX_EXTENSIONS:
        return "docx_template"
    if ext in MEDIA_EXTENSIONS:
        return "media"
    if ext not in SUPPORTED_EXTENSIONS:
        return "unsupported_ext"

    norm_stem = normalize_for_matching(path.stem)
    if DRAFT_OR_FINAL_PATTERN.search(norm_stem) and not FINAL_EXAM_EXCEPTION.search(norm_stem):
        return "draft_or_final"

    return None


def _course_from_relative_parts(parts: tuple[str, ...]) -> str:
    """Derive course name from path parts relative to a scan/download root (excludes filename)."""
    if len(parts) < 2:
        return "General"
    if len(parts) >= 3 and studyplan.is_semester_folder(parts[0]):
        return parts[1]
    return parts[0]


def infer_course_name(path: Path | str, download_root: Path | None = None) -> str:
    """
    Single source of truth for deriving course name from a local path or relative POSIX path
    (used for --dir, DOWNLOAD_DIR, state.json, and rclone lsf).

    - Relative path (e.g. from state.json / rclone) or path inside `download_root`:
      <Semester N>/<Course>/.../<file> -> <Course>
      <Course>/.../<file>              -> <Course> (first segment under root)
      <file> (flat folder)             -> "General"
    - Absolute path outside `download_root` (or when `download_root` is None):
      immediate parent folder, stepping above standard Moodle category folders (e.g. Cwiczenia/Lectures).
    """
    p = Path(path)
    if not p.is_absolute():
        parts = tuple(part for part in p.parts if part and part != ".")
        return _course_from_relative_parts(parts)

    resolved = p.resolve()
    if download_root is not None:
        try:
            rel = resolved.relative_to(download_root.resolve())
            return _course_from_relative_parts(rel.parts)
        except ValueError:
            pass

    dirs = [part for part in resolved.parent.parts if part and part != resolved.anchor]
    if len(dirs) >= 2 and normalize_for_matching(dirs[-1]) in CATEGORY_DIRS:
        return dirs[-2]
    if dirs:
        return dirs[-1]
    return "General"


def course_root_dir(path: Path, download_root: Path | None = None) -> Path:
    """Locate the course folder for storing ai-notes/<stem>.ai.md."""
    resolved = path.resolve()
    if download_root is not None:
        root = download_root.resolve()
        try:
            rel = resolved.relative_to(root)
            parts = rel.parts
            if len(parts) >= 2:
                # Handle optional Semester N prefix
                from .. import studyplan

                if len(parts) >= 3 and studyplan.is_semester_folder(parts[0]):
                    return root / parts[0] / parts[1]
                return root / parts[0]
        except ValueError:
            pass
    return resolved.parent
