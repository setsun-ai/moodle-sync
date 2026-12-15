"""Pure document classification, size safety fuse, and local token/cost estimation."""

import math
import re
from dataclasses import dataclass
from enum import Enum

from ..textutil import normalize_for_matching
from . import config as ai_config
from .extractors import ExtractedDocument

CHARS_PER_TOKEN = 3.5  # Polish + technical/code content heuristic
PROMPT_OVERHEAD_TOKENS = 450
MANY_TASKS_THRESHOLD = 9


class AnalysisMode(str, Enum):
    NOTES = "notes"
    WORKFLOW = "workflow"
    OPTIONS = "options"
    SOLUTIONS = "solutions"
    ENGLISH = "english"
    NOTEBOOK_MAP = "notebook_map"


MODE_DEFAULT_TIER: dict[AnalysisMode, str] = {
    AnalysisMode.NOTES: "light",
    AnalysisMode.ENGLISH: "light",
    AnalysisMode.NOTEBOOK_MAP: "light",
    AnalysisMode.OPTIONS: "light",
    AnalysisMode.WORKFLOW: "strong",
    AnalysisMode.SOLUTIONS: "strong",
}

ESTIMATED_OUTPUT_TOKENS: dict[AnalysisMode, int] = {
    AnalysisMode.NOTES: 1200,
    AnalysisMode.WORKFLOW: 1500,
    AnalysisMode.OPTIONS: 900,
    AnalysisMode.SOLUTIONS: 1800,
    AnalysisMode.ENGLISH: 1200,
    AnalysisMode.NOTEBOOK_MAP: 1100,
}

ENGLISH_COURSE_OR_NAME_RE = re.compile(
    r"(?:^|[^a-z0-9])(sv|role[\s_-]?cards?|angielsk\w*|english|lektorat|worksheet|vocabulary|grammar|cloze|gap[\s_-]?fill)(?:$|[^a-z0-9])"
)
ENGLISH_CONTENT_RE = re.compile(
    r"(?:complete the gaps|choose a,\s*b,\s*c|role card|match the words|c1 vocabulary|fill in the blanks|use of english)"
)

PROBLEM_NAME_RE = re.compile(
    r"(?:^|[^a-z0-9])(zestaw[\s_-]?zadan|lista[\s_-]?zadan|zadania|problem[\s_-]?set|homework|kolokw\w*|egzamin|pytania[\s_-]?otwarte|exercises?)(?:$|[^a-z0-9])"
)
WORKFLOW_RE = re.compile(
    r"(?:^|[^a-z0-9])(projekt\w*|project|brief|instrukcj\w*|laborator\w*|lab\d*|sprawozdani\w*|etapy[\s_-]?realizacji|pytanie[\s_-]?badawcze|artefakty|deliverables)(?:$|[^a-z0-9])"
)
LECTURE_RE = re.compile(
    r"(?:^|[^a-z0-9])(wyklad\w*|lecture\w*|slajd\w*|slides?)(?:$|[^a-z0-9])"
)

TASK_ITEM_RE = re.compile(
    r"(?m)^\s*(?:zad(?:anie|\.)?\s*\d+|problem\s*\d+|exercise\s*\d+|pytanie\s*\d+|task\s*\d+|\d+\s*[.)]\s+\S)",
    re.IGNORECASE,
)
TOPIC_OPTION_RE = re.compile(r"(?im)^\s*(?:temat|topic|projekt|wariant|opcja)\s*(?:nr\.?\s*)?\d+\b")
MULTI_TOPIC_CUE_RE = re.compile(
    r"(?:wybierz\s+jeden|do\s+wyboru|tematy\s+projekt|choose\s+one\s+topic|select\s+one\s+of\s+the\s+following)"
)


@dataclass(frozen=True)
class ClassificationResult:
    mode: AnalysisMode
    default_model_tier: str
    has_multiple_topics: bool
    estimated_task_count: int
    oversized: bool
    warnings: tuple[str, ...]
    est_input_tokens: int
    est_output_tokens: int
    est_cost_light: float
    est_cost_strong: float


def estimate_tokens(text: str, prompt_overhead: int = PROMPT_OVERHEAD_TOKENS) -> int:
    """Estimate input tokens locally (~3.5 chars/token for Polish & technical text)."""
    return math.ceil(len(text) / CHARS_PER_TOKEN) + prompt_overhead


def estimate_cost_usd_optional(
    input_tokens: int, output_tokens: int, model_name: str, provider_name: str | None = None,
) -> float | None:
    """Compute estimated USD cost, or None when the model is not in the pricing table."""
    prices = ai_config.model_pricing(model_name, provider_name=provider_name)
    if prices is None:
        return None
    in_price, out_price = prices
    return (input_tokens * in_price + output_tokens * out_price) / 1_000_000.0


def estimate_cost_usd(
    input_tokens: int, output_tokens: int, model_name: str, provider_name: str | None = None,
) -> float:
    """Compute estimated USD cost from token counts and model pricing (0.0 if unknown)."""
    cost = estimate_cost_usd_optional(input_tokens, output_tokens, model_name, provider_name=provider_name)
    return 0.0 if cost is None else cost


def count_tasks(text: str) -> int:
    return len(TASK_ITEM_RE.findall(text))


def detect_multi_topic_brief(text: str) -> bool:
    norm = normalize_for_matching(text)
    if len(TOPIC_OPTION_RE.findall(text)) >= 2:
        return True
    return bool(MULTI_TOPIC_CUE_RE.search(norm))


def _detect_mode(doc: ExtractedDocument, course_name: str, task_count: int) -> AnalysisMode:
    if doc.file_type in ("ipynb", "py"):
        return AnalysisMode.NOTEBOOK_MAP

    meta_norm = normalize_for_matching(f"{course_name} {doc.path.parent.name} {doc.path.stem}")
    sample_norm = normalize_for_matching(doc.text[:4000])

    if ENGLISH_COURSE_OR_NAME_RE.search(meta_norm) or ENGLISH_CONTENT_RE.search(sample_norm):
        return AnalysisMode.ENGLISH

    if doc.file_type == "pptx":
        return AnalysisMode.NOTES

    if PROBLEM_NAME_RE.search(meta_norm) or (task_count >= 4 and not LECTURE_RE.search(meta_norm)):
        return AnalysisMode.SOLUTIONS

    if WORKFLOW_RE.search(meta_norm) or (
        WORKFLOW_RE.search(sample_norm) and not LECTURE_RE.search(meta_norm)
    ):
        return AnalysisMode.WORKFLOW

    return AnalysisMode.NOTES


def _collect_warnings(
    base_warnings: list[str], mode: AnalysisMode, oversized: bool, task_count: int, multi_topic: bool,
) -> tuple[str, ...]:
    warnings = list(base_warnings)
    for flag, label in (
        (oversized, "oversized"),
        (mode == AnalysisMode.SOLUTIONS and task_count >= MANY_TASKS_THRESHOLD, "many_tasks"),
        (multi_topic, "multi_topic"),
    ):
        if flag and label not in warnings:
            warnings.append(label)
    return tuple(warnings)


def classify_document(
    doc: ExtractedDocument,
    course_name: str = "",
    *,
    max_pages: int | None = None,
    max_chars: int | None = None,
    light_model: str | None = None,
    strong_model: str | None = None,
) -> ClassificationResult:
    """Classify an extracted document, evaluate warnings/fuse, and estimate Haiku vs Sonnet cost."""
    page_limit = ai_config.max_pages() if max_pages is None else max_pages
    char_limit = ai_config.max_chars() if max_chars is None else max_chars
    m_light = ai_config.model_light() if light_model is None else light_model
    m_strong = ai_config.model_strong() if strong_model is None else strong_model

    task_count = count_tasks(doc.text)
    mode = _detect_mode(doc, course_name, task_count)
    multi_topic = mode == AnalysisMode.WORKFLOW and detect_multi_topic_brief(doc.text)
    oversized = (doc.file_type in ("pdf", "pptx") and doc.page_count > page_limit) or (doc.char_count > char_limit)
    warnings = _collect_warnings(doc.warnings, mode, oversized, task_count, multi_topic)

    full_input = doc.text + ("\n\n" + doc.tabular_context if doc.tabular_context else "")
    est_in = estimate_tokens(full_input)
    est_out = ESTIMATED_OUTPUT_TOKENS[mode]
    return ClassificationResult(
        mode=mode,
        default_model_tier=MODE_DEFAULT_TIER[mode],
        has_multiple_topics=multi_topic,
        estimated_task_count=task_count,
        oversized=oversized,
        warnings=warnings,
        est_input_tokens=est_in,
        est_output_tokens=est_out,
        est_cost_light=estimate_cost_usd(est_in, est_out, m_light),
        est_cost_strong=estimate_cost_usd(est_in, est_out, m_strong),
    )
