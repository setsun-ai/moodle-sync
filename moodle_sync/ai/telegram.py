"""Telegram Human-in-the-Loop layer: AI menu UI, proposal cards, <=64B buttons, Reply refinement, polling, and .ai.md delivery."""

import html
import json
import re
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path

import requests

from .. import config as core_config, notify
from ..i18n import t
from . import classifier, config as ai_config, db as ai_db, extractors, filters, llm, service

ACTION_TO_MODE: dict[str, classifier.AnalysisMode] = {
    "n": classifier.AnalysisMode.NOTES,
    "w": classifier.AnalysisMode.WORKFLOW,
    "s": classifier.AnalysisMode.SOLUTIONS,
    "o": classifier.AnalysisMode.OPTIONS,
    "e": classifier.AnalysisMode.ENGLISH,
    "m": classifier.AnalysisMode.NOTEBOOK_MAP,
}

# Match page ranges in Reply messages: "tylko strony 12-25", "str. 1-10", "pages 3-6", "s. 4, 8-12"
PAGE_RANGE_CUE_RE = re.compile(
    r"(?:tylko\s+)?(?:strony|strona|str\.?|pages?|p\.?|s\.)\s*(\d+(?:\s*[-–]\s*\d+)?(?:\s*,\s*\d+(?:\s*[-–]\s*\d+)?)*)",
    re.IGNORECASE,
)
BARE_RANGE_RE = re.compile(r"^\s*(\d+\s*[-–]\s*\d+)\s*$")


@dataclass(frozen=True)
class ParsedReply:
    page_range: str
    custom_instruction: str


def _esc(text) -> str:
    return html.escape(str(text))


def _mode_label(mode: str) -> str:
    key = f"ai_mode_{mode}"
    translated = t(key)
    return mode if translated == key else translated


def _tg_post(method: str, **params) -> dict:
    try:
        resp = requests.post(f"{notify.telegram_api()}/{method}", json=params, timeout=30)
        data = resp.json()
        if not data.get("ok"):
            print(f"[ai-telegram] {method}: {data.get('description', resp.status_code)}")
            return {}
        return data.get("result") or {}
    except (requests.RequestException, ValueError) as e:
        print(f"[ai-telegram] {method}: {llm.redact_secrets(str(e))}")
        return {}


def parse_reply_instruction(text: str) -> ParsedReply:
    """Extract optional page range and full custom instruction from a user's Reply message."""
    cleaned = text.strip()
    m = PAGE_RANGE_CUE_RE.search(cleaned)
    if m:
        page_range = re.sub(r"\s+", "", m.group(1)).replace("–", "-")
        return ParsedReply(page_range=page_range, custom_instruction=cleaned)
    bare = BARE_RANGE_RE.match(cleaned)
    if bare:
        page_range = re.sub(r"\s+", "", bare.group(1)).replace("–", "-")
        return ParsedReply(page_range=page_range, custom_instruction=cleaned)
    return ParsedReply(page_range="", custom_instruction=cleaned)


# --- AI menu screens (shared by interactive.py and standalone polling) -----------------------

def _filter_summary_lines() -> list[str]:
    if ai_config.is_none_selected():
        return [t("ui_ai_filter_none")]
    wl = ai_config.course_whitelist()
    bl = ai_config.course_blacklist()
    lines: list[str] = []
    if wl:
        lines.append(t("ui_ai_filter_wl", courses=_esc(", ".join(wl))))
    if bl:
        lines.append(t("ui_ai_filter_bl", courses=_esc(", ".join(bl))))
    return lines or [t("ui_ai_filter_all")]


def _budget_menu_lines(policy: ai_config.BudgetPolicy, summary: dict) -> list[str]:
    spent = summary["spent_usd"]
    daily = summary["daily_calls"]
    lines: list[str] = []
    if policy.mode == "local":
        lines.append(t("ui_ai_mode_local"))
    elif policy.mode == "free_tier":
        lines.append(t("ui_ai_mode_free"))
        lines.append(
            t("ui_ai_daily_capped", used=daily, limit=policy.daily_limit)
            if policy.daily_limit > 0
            else t("ui_ai_daily_open", used=daily)
        )
    elif policy.mode == "usd_unlimited":
        lines.append(t("ui_ai_budget_unlimited", spent=spent))
        if policy.daily_limit > 0:
            lines.append(t("ui_ai_daily_capped", used=daily, limit=policy.daily_limit))
    else:
        budget = policy.budget_usd or 0.0
        lines.append(t("ui_ai_budget", spent=spent, budget=budget, remaining=max(0.0, budget - spent)))
        if policy.daily_limit > 0:
            lines.append(t("ui_ai_daily_capped", used=daily, limit=policy.daily_limit))
    return lines


def build_menu_screen(db: ai_db.AIDatabase | None = None) -> tuple[str, list[list[tuple[str, str]]]]:
    """Build (HTML text, inline rows) for the interactive AI submenu screen."""
    database = db or ai_db.AIDatabase()
    enabled = ai_config.is_enabled()
    spec = ai_config.provider_spec()
    policy = ai_config.budget_policy(spec.name)
    summary = database.usage_summary(provider=spec.name)
    counts = summary["jobs_by_status"]

    lines = [
        t("ui_ai_title"),
        t("ui_ai_status_on" if enabled else "ui_ai_status_off"),
        t("ui_ai_provider", provider=_esc(spec.label)),
        t("ui_ai_models", fast=_esc(ai_config.model_light(spec.name)), strong=_esc(ai_config.model_strong(spec.name))),
    ]
    if missing_env := ai_config.missing_key_env(spec.name):
        lines.append(t("ui_ai_no_key", env_key=_esc(missing_env)))
    lines.extend(_budget_menu_lines(policy, summary))
    lines.extend([
        t("ui_ai_calls", provider=_esc(spec.label), calls=summary["calls"],
          in_tok=summary["input_tokens"], out_tok=summary["output_tokens"]),
        t("ui_ai_jobs", pending=counts.get("proposed", 0), done=counts.get("done", 0), skipped=counts.get("skipped", 0)),
        *_filter_summary_lines(),
    ])
    rows: list[list[tuple[str, str]]] = [
        [(t("ui_ai_btn_on" if enabled else "ui_ai_btn_off"), "aim:tog"), (t("ui_ai_btn_provider"), "aim:prv")],
        [(t("ui_ai_btn_courses"), "aim:crs"), (t("ui_hub_back"), "h")],
    ]
    return "\n".join(lines), rows


def _provider_icon(name: str, active: str) -> str:
    if name == active:
        return "✅"
    spec = ai_config.PROVIDERS[name]
    if not spec.requires_key:
        return "🏠"
    return "🔑" if ai_config.api_key(name) else "⚪"


def build_providers_screen() -> tuple[str, list[list[tuple[str, str]]]]:
    """Build (HTML text, inline rows) for switching AI_PROVIDER in .env."""
    active = ai_config.active_provider()
    tiles = [
        (f"{_provider_icon(name, active)} {ai_config.PROVIDERS[name].label}", f"aim:ps:{name}")
        for name in ai_config.PROVIDER_ORDER
    ]
    rows = [tiles[i : i + 2] for i in range(0, len(tiles), 2)]
    rows.append([(t("ui_back"), "aim:home")])
    return t("ui_ai_providers_title"), rows


def build_courses_screen(course_names: list[str]) -> tuple[str, list[list[tuple[str, str]]]]:
    """
    Build (HTML text, inline rows) for toggling which courses AI analyzes.
    Full course names are listed numbered in the message body so nothing is ever truncated,
    paired with equal-width compact numbered buttons (4 per row) and 3 bulk QoL actions.
    """
    wl = ai_config.course_whitelist()
    bl = ai_config.course_blacklist()
    lines = [t("ui_ai_courses_title"), *_filter_summary_lines()]
    rows: list[list[tuple[str, str]]] = []
    if not course_names:
        lines.append("\n" + t("ui_ai_courses_empty"))
    else:
        lines.append("")
        tiles: list[tuple[str, str]] = []
        for idx, name in enumerate(course_names):
            allowed, _ = filters.course_allowed(name, wl, bl)
            icon = "✅" if allowed else "🔕"
            num = idx + 1
            lines.append(f"{num}. {icon} {_esc(name)}")
            tiles.append((f"{icon} {num}", f"aim:ct:{idx}"))
        for start in range(0, len(tiles), 4):
            rows.append(tiles[start : start + 4])
    rows.append([(t("ui_ai_courses_all"), "aim:call"), (t("ui_ai_courses_current"), "aim:csem")])
    rows.append([(t("ui_ai_courses_none"), "aim:cnone"), (t("ui_back"), "aim:home")])
    return "\n".join(lines), rows


def format_status(db: ai_db.AIDatabase) -> str:
    """HTML status text (convenience wrapper over build_menu_screen)."""
    text, _ = build_menu_screen(db)
    return text


def handle_command(args: list[str], chat_id: str, *, db: ai_db.AIDatabase | None = None) -> str:
    """Handle `/ai [on|off|status]` command, persisting toggle to .env."""
    database = db or ai_db.AIDatabase()
    sub = args[0].strip().lower() if args else "status"
    if sub in ("on", "enable", "1", "start"):
        ai_config.set_enabled(True)
    elif sub in ("off", "disable", "0", "stop"):
        ai_config.set_enabled(False)
    return format_status(database)


# --- Proposal cards & batching ---------------------------------------------------------------

def format_batch_summary(result: service.IngestResult) -> str:
    """Grouped anti-spam summary sent once before individual candidate cards."""
    n = len(result.proposed)
    lines = [t("ai_batch_header", n=n)]
    skipped_parts = []
    if result.auto_skipped:
        skipped_parts.append(f"auto-skip: {result.auto_skipped}")
    if result.duplicates:
        skipped_parts.append(f"SHA-256: {result.duplicates}")
    if result.course_filtered:
        skipped_parts.append(f"kursy/courses: {result.course_filtered}")
    if skipped_parts:
        lines.append(t("ai_batch_skipped", details=", ".join(skipped_parts)))
    for job in result.proposed[:10]:
        lines.append(f"• <b>{_esc(job.course_name)}</b>: {_esc(job.filename)}")
    if n > 10:
        lines.append(f"… (+{n - 10})")
    return "\n".join(lines)


def _fmt_tok_k(tokens: int) -> str:
    return f"{tokens / 1000:.1f}k" if tokens >= 1000 else str(tokens)


def _card_cost_lines(job: ai_db.JobRecord) -> list[str]:
    spec = ai_config.provider_spec()
    policy = ai_config.budget_policy(spec.name)
    tier = ai_config.normalize_tier(job.selected_model)
    active_model = ai_config.model_for_tier(tier, spec.name)
    tok_k = _fmt_tok_k(job.est_input_tokens)

    if policy.mode == "local":
        return [t("ai_card_local", tok_k=tok_k, model=_esc(active_model))]
    if policy.mode == "free_tier":
        return [t("ai_card_free", tok_k=tok_k, model=_esc(active_model))]

    est_out = classifier.ESTIMATED_OUTPUT_TOKENS.get(
        classifier.AnalysisMode(job.detected_mode), 1200,
    ) if job.detected_mode in {m.value for m in classifier.AnalysisMode} else 1200
    fast_cost = classifier.estimate_cost_usd_optional(
        job.est_input_tokens, est_out, ai_config.model_light(spec.name), provider_name=spec.name,
    )
    strong_cost = classifier.estimate_cost_usd_optional(
        job.est_input_tokens, est_out, ai_config.model_strong(spec.name), provider_name=spec.name,
    )
    active_cost = strong_cost if tier == "strong" else fast_cost
    if active_cost is None or (fast_cost is None and strong_cost is None):
        return [
            t("ai_card_model", provider=_esc(spec.label), model=_esc(active_model)),
            t("ai_card_cost_unknown", model=_esc(active_model), tok_k=tok_k),
        ]
    light_mark = " ✓" if tier == "light" else ""
    strong_mark = " ✓" if tier == "strong" else ""
    fast_str = f"~${fast_cost:.4f}" if fast_cost is not None else "?"
    strong_str = f"~${strong_cost:.4f}" if strong_cost is not None else "?"
    return [
        t("ai_card_model", provider=_esc(spec.label), model=_esc(active_model)),
        t("ai_card_cost", light=fast_str, light_mark=light_mark, strong=strong_str, strong_mark=strong_mark),
    ]


def format_proposal_card(job: ai_db.JobRecord) -> str:
    """Format an HTML proposal card with file metadata, active provider/model cost, and warnings."""
    lines = [
        t("ai_card_title", id=job.id),
        f"📄 <b>{_esc(job.filename)}</b>",
        t("ai_card_course", course=_esc(job.course_name)),
        t("ai_card_meta", mode=_esc(_mode_label(job.detected_mode)), pages=job.page_count, tokens=job.est_input_tokens),
        *_card_cost_lines(job),
    ]
    for warn in job.warnings:
        key = f"ai_warn_{warn}"
        msg = t(key)
        if msg != key:
            lines.append(msg)
    if job.page_range:
        lines.append(t("ai_card_range", range=_esc(job.page_range)))
    if job.custom_instruction:
        lines.append(t("ai_card_instr", text=_esc(job.custom_instruction[:200])))
    lines.append(t("ai_card_reply_hint"))
    return "\n".join(lines)


def proposal_buttons(job: ai_db.JobRecord) -> list[list[tuple[str, str]]]:
    """Build compact inline keyboard buttons (every callback_data strictly <= 64 bytes)."""
    jid = job.id
    rows: list[list[tuple[str, str]]] = []
    if job.detected_mode == classifier.AnalysisMode.ENGLISH.value:
        rows.append([(t("ai_btn_english"), f"ai:e:{jid}")])
    elif job.detected_mode == classifier.AnalysisMode.NOTEBOOK_MAP.value:
        rows.append([(t("ai_btn_notebook"), f"ai:m:{jid}")])

    rows.append([(t("ai_btn_notes"), f"ai:n:{jid}"), (t("ai_btn_workflow"), f"ai:w:{jid}")])
    rows.append([(t("ai_btn_solutions"), f"ai:s:{jid}"), (t("ai_btn_options"), f"ai:o:{jid}")])

    tier = ai_config.normalize_tier(job.selected_model)
    fast_lbl = t("ai_btn_fast_active" if tier == "light" else "ai_btn_fast")
    strong_lbl = t("ai_btn_strong_active" if tier == "strong" else "ai_btn_strong")
    rows.append([(fast_lbl, f"ai:ml:{jid}"), (strong_lbl, f"ai:ms:{jid}"), (t("ai_btn_skip"), f"ai:k:{jid}")])
    return rows


def send_proposals(
    result: service.IngestResult,
    *,
    db: ai_db.AIDatabase,
    chat_id: str | None = None,
) -> int:
    """Send grouped header (if >1) + proposal cards for candidate jobs only. Returns count sent."""
    if not result.proposed:
        return 0
    silent = notify.quiet_now()
    if len(result.proposed) > 1:
        notify.send_telegram_html_id(format_batch_summary(result), chat_id=chat_id, silent=silent)

    sent = 0
    for job in result.proposed:
        mid = notify.send_telegram_html_id(
            format_proposal_card(job),
            chat_id=chat_id,
            buttons=proposal_buttons(job),
            silent=silent,
        )
        if mid is not None:
            if mid > 0:
                db.set_telegram_message_id(job.id, mid)
            sent += 1
    return sent


# --- Result delivery & callbacks -------------------------------------------------------------

def _send_attachment_from_temp(filename: str, content: str, caption: str, chat_id: str) -> None:
    tmp_dir = Path(tempfile.mkdtemp(prefix="moodle-sync-ai-send-"))
    try:
        tmp_doc = tmp_dir / filename
        tmp_doc.write_text(content, encoding="utf-8", newline="\n")
        notify.send_telegram_document(tmp_doc, caption, chat_id=chat_id)
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


def _format_done_cost_line(res: service.ExecutionResult) -> str:
    policy = ai_config.budget_policy(res.provider or None)
    if policy.mode == "local":
        return t("ai_res_cost_local", in_tok=res.input_tokens, out_tok=res.output_tokens)
    if policy.mode == "free_tier":
        return t("ai_res_cost_free", in_tok=res.input_tokens, out_tok=res.output_tokens)
    if not res.cost_known:
        return t("ai_res_cost_unknown", in_tok=res.input_tokens, out_tok=res.output_tokens)
    if policy.mode == "usd_unlimited":
        return t("ai_res_cost_unlimited", cost=res.cost_usd, in_tok=res.input_tokens, out_tok=res.output_tokens, spent=res.spent_usd)
    remaining = max(0.0, res.budget_usd - res.spent_usd)
    return t("ai_res_cost", cost=res.cost_usd, in_tok=res.input_tokens, out_tok=res.output_tokens,
             spent=res.spent_usd, budget=res.budget_usd, remaining=remaining)


def _format_done_message(res: service.ExecutionResult, mode: classifier.AnalysisMode) -> tuple[str, list | None]:
    job = res.job
    filename = job.filename if job else "?"
    course = job.course_name if job else "?"
    tldr_lines = "\n".join(f"• {_esc(b)}" for b in res.tldr) if res.tldr else "• (.ai.md)"
    lines = [
        f"✅ <b>{_esc(_mode_label(mode.value))}: {_esc(filename)}</b>",
        f"📘 {_esc(course)} · <code>{_esc(res.model)}</code>",
        "",
        "<b>TL;DR:</b>",
        tldr_lines,
        "",
        _format_done_cost_line(res),
    ]
    buttons = None
    if mode == classifier.AnalysisMode.OPTIONS and job is not None:
        lines.append(t("ai_res_options_hint"))
        buttons = [[(t("ai_btn_full_workflow"), f"ai:w2:{job.id}")]]
    return "\n".join(lines), buttons


def _send_result_to_telegram(
    res: service.ExecutionResult,
    chat_id: str,
    mode: classifier.AnalysisMode,
    *,
    db: ai_db.AIDatabase | None = None,
) -> None:
    job = res.job
    filename = job.filename if job else "?"
    course = job.course_name if job else "?"

    if res.status == "already_processed":
        notify.send_telegram_html_id(t("ai_res_already", name=_esc(filename)), chat_id=chat_id)
        return
    if res.status == "rate_limited":
        notify.send_telegram_html_id(t("ai_res_rate_limit", name=_esc(filename)), chat_id=chat_id)
        return
    if res.status == "daily_limit_blocked":
        spec = ai_config.provider_spec(res.provider or None)
        notify.send_telegram_html_id(
            t("ai_res_daily_limit", used=res.daily_used, limit=res.daily_limit, provider=_esc(spec.label)),
            chat_id=chat_id,
        )
        return
    if res.status == "oversized":
        notify.send_telegram_html_id(f"🛑 <b>{_esc(filename)}</b>\n{_esc(res.error)}", chat_id=chat_id)
        return
    if res.status == "budget_blocked":
        notify.send_telegram_html_id(
            t("ai_res_budget", spent=res.spent_usd, budget=res.budget_usd, name=_esc(filename)), chat_id=chat_id,
        )
        return
    if res.status != "done" or res.output_path is None:
        notify.send_telegram_html_id(t("ai_res_error", name=_esc(filename), error=_esc(res.error)), chat_id=chat_id)
        return

    text, buttons = _format_done_message(res, mode)
    mid = notify.send_telegram_html_id(text, chat_id=chat_id, buttons=buttons)
    if mode == classifier.AnalysisMode.OPTIONS and job is not None and db is not None and mid and mid > 0:
        db.set_telegram_message_id(job.id, mid)

    caption = f"📎 <b>{_esc(course)}</b> — {_esc(res.output_path.name)}"
    _send_attachment_from_temp(res.output_path.name, res.markdown_content, caption, chat_id)


def _switch_model_callback(
    database: ai_db.AIDatabase, job: ai_db.JobRecord, tier: str, chat_id: str, message_id: int | None,
) -> None:
    database.set_selected_model(job.id, tier)
    updated = database.get_job(job.id)
    if updated and message_id:
        _tg_post(
            "editMessageText",
            chat_id=chat_id,
            message_id=message_id,
            text=format_proposal_card(updated),
            parse_mode="HTML",
            disable_web_page_preview=True,
            reply_markup=notify.keyboard(proposal_buttons(updated)),
        )


def _skip_job_callback(database: ai_db.AIDatabase, job: ai_db.JobRecord, chat_id: str, message_id: int | None) -> None:
    database.mark_skipped(job.id, "user_skipped")
    if message_id:
        _tg_post(
            "editMessageText",
            chat_id=chat_id,
            message_id=message_id,
            text=t("ai_res_skipped", name=_esc(job.filename)),
            parse_mode="HTML",
        )


def _resolve_execution_mode(action: str, job: ai_db.JobRecord) -> tuple[classifier.AnalysisMode, bool] | None:
    if action == "w2":
        return classifier.AnalysisMode.WORKFLOW, True
    if action in ACTION_TO_MODE:
        mode = ACTION_TO_MODE[action]
        allow_rerun = job.selected_mode == classifier.AnalysisMode.OPTIONS.value and mode == classifier.AnalysisMode.WORKFLOW
        return mode, allow_rerun
    return None


def _parse_job_callback(data: str) -> tuple[str, int] | None:
    parts = data.split(":")
    if len(parts) == 3 and parts[0] == "ai" and parts[2].isdigit():
        return parts[1], int(parts[2])
    return None


def _execute_job_callback(
    database: ai_db.AIDatabase, job: ai_db.JobRecord, action: str,
    chat_id: str, client: llm.LLMClient | None, upload_to_cloud: bool,
) -> None:
    resolved = _resolve_execution_mode(action, job)
    if resolved is None:
        return
    mode, allow_rerun = resolved
    res = service.execute_job(
        job.id, mode, db=database, client=client, allow_rerun_from_done=allow_rerun, write_output=False,
    )
    _send_result_to_telegram(res, chat_id, mode, db=database)
    if res.status == "done" and res.output_path is not None:
        service.persist_and_upload_output(
            res.output_path, res.output_rel_path, res.markdown_content, upload_to_cloud=upload_to_cloud,
        )


def handle_callback(
    callback_query: dict,
    chat_id: str,
    *,
    db: ai_db.AIDatabase | None = None,
    client: llm.LLMClient | None = None,
    answer_callback: bool = True,
    upload_to_cloud: bool = True,
) -> bool:
    """Handle `ai:<action>:<job_id>` inline button callback. Returns True if handled."""
    data = str(callback_query.get("data") or "")
    if not data.startswith("ai:"):
        return False
    if answer_callback and (cq_id := callback_query.get("id")):
        _tg_post("answerCallbackQuery", callback_query_id=cq_id)
    parsed = _parse_job_callback(data)
    if parsed is None:
        return True
    action, job_id = parsed
    database = db or ai_db.AIDatabase()
    job = database.get_job(job_id)
    if job is None:
        notify.send_telegram_html_id(t("ai_res_not_found", id=job_id), chat_id=chat_id)
        return True
    message_id = (callback_query.get("message") or {}).get("message_id")
    if action in ("ml", "ms", "fast", "strong", "haiku", "sonnet"):
        tier = "light" if action in ("ml", "fast", "haiku") else "strong"
        _switch_model_callback(database, job, tier, chat_id, message_id)
    elif action == "k":
        _skip_job_callback(database, job, chat_id, message_id)
    else:
        _execute_job_callback(database, job, action, chat_id, client, upload_to_cloud)
    return True


def _recompute_refinement(
    job: ai_db.JobRecord, parsed: ParsedReply,
) -> tuple[extractors.ExtractedDocument, classifier.ClassificationResult]:
    doc = service.load_document_for_job(job)
    effective_range = parsed.page_range or job.page_range
    if effective_range:
        doc = extractors.slice_document_pages(doc, effective_range)
    return doc, classifier.classify_document(doc, job.course_name)


def handle_reply(msg: dict, chat_id: str, *, db: ai_db.AIDatabase | None = None) -> bool:
    """Handle a Telegram Reply to an AI proposal card (page range, task subset, custom instruction)."""
    reply_to = msg.get("reply_to_message")
    if not isinstance(reply_to, dict) or not reply_to.get("message_id"):
        return False
    database = db or ai_db.AIDatabase()
    job = database.get_by_telegram_message_id(int(reply_to["message_id"]))
    if job is None:
        return False
    text = str(msg.get("text") or "").strip()
    if not text:
        return True
    parsed = parse_reply_instruction(text)
    try:
        doc, cls = _recompute_refinement(job, parsed)
    except (extractors.ExtractionError, ValueError) as e:
        notify.send_telegram_html_id(t("ai_reply_bad_range", error=_esc(e)), chat_id=chat_id)
        return True

    updated = database.update_refinement(
        job.id,
        page_range=parsed.page_range or job.page_range,
        custom_instruction=parsed.custom_instruction,
        page_count=doc.page_count, char_count=doc.char_count,
        est_input_tokens=cls.est_input_tokens, est_cost_light=cls.est_cost_light,
        est_cost_strong=cls.est_cost_strong, warnings=list(cls.warnings),
    )
    if updated is not None:
        mid = notify.send_telegram_html_id(
            t("ai_reply_updated") + "\n\n" + format_proposal_card(updated),
            chat_id=chat_id, buttons=proposal_buttons(updated),
        )
        if mid and mid > 0:
            database.set_telegram_message_id(updated.id, mid)
    return True


def _dispatch_update(
    update: dict, chat_id: str, database: ai_db.AIDatabase, client: llm.LLMClient | None, upload_to_cloud: bool,
) -> bool:
    cq = update.get("callback_query")
    if cq:
        cq_chat = str((cq.get("message") or {}).get("chat", {}).get("id", ""))
        return cq_chat == chat_id and handle_callback(
            cq, chat_id, db=database, client=client, upload_to_cloud=upload_to_cloud,
        )

    msg = update.get("message") or {}
    if str(msg.get("chat", {}).get("id", "")) != chat_id:
        return False
    text = str(msg.get("text") or "").strip()
    if not text:
        return False
    if text.startswith("/ai"):
        parts = text.split()
        reply_html = handle_command(parts[1:], chat_id, db=database)
        _, rows = build_menu_screen(database)
        notify.send_telegram_html_id(reply_html, chat_id=chat_id, buttons=rows)
        return True
    return handle_reply(msg, chat_id, db=database)


def poll_updates(
    *,
    db: ai_db.AIDatabase | None = None,
    client: llm.LLMClient | None = None,
    timeout: int = 0,
    upload_to_cloud: bool = True,
) -> int:
    """
    On-demand / sync-time polling via Telegram getUpdates (no 24/7 server required).
    Persists `telegram_offset` in SQLite after every update for idempotency.
    """
    chat_id = core_config.env("TELEGRAM_CHAT_ID")
    if not (core_config.env("TELEGRAM_BOT_TOKEN") and chat_id):
        return 0

    database = db or ai_db.AIDatabase()
    saved_offset = database.get_meta("telegram_offset")
    params: dict = {
        "timeout": max(0, int(timeout)),
        "allowed_updates": json.dumps(["message", "callback_query"]),
    }
    if saved_offset.isdigit():
        params["offset"] = int(saved_offset)

    try:
        resp = requests.get(f"{notify.telegram_api()}/getUpdates", params=params, timeout=max(15, timeout + 15))
        resp.raise_for_status()
        updates = resp.json().get("result", [])
    except (requests.RequestException, ValueError) as e:
        print(f"[ai-telegram] poll failed: {llm.redact_secrets(str(e))}")
        return 0

    processed = 0
    for update in updates:
        database.set_meta("telegram_offset", str(int(update["update_id"]) + 1))
        if _dispatch_update(update, chat_id, database, client, upload_to_cloud):
            processed += 1
    return processed
