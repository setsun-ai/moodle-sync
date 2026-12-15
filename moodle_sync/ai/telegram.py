"""Telegram Human-in-the-Loop layer: proposal cards, <=64B buttons, Reply refinement, polling, and .ai.md delivery."""

import html
import json
import re
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path

import requests

from .. import config as core_config, notify
from . import classifier, config as ai_config, db as ai_db, extractors, llm, service

MODE_LABELS: dict[str, str] = {
    "notes": "Notatki",
    "workflow": "Workflow",
    "options": "Spis opcji",
    "solutions": "Rozwiązania zadań",
    "english": "Angielski / Ściąga",
    "notebook_map": "Mapa notebooka",
}

ACTION_TO_MODE: dict[str, classifier.AnalysisMode] = {
    "n": classifier.AnalysisMode.NOTES,
    "w": classifier.AnalysisMode.WORKFLOW,
    "s": classifier.AnalysisMode.SOLUTIONS,
    "o": classifier.AnalysisMode.OPTIONS,
    "e": classifier.AnalysisMode.ENGLISH,
    "m": classifier.AnalysisMode.NOTEBOOK_MAP,
}

WARNING_TEXTS: dict[str, str] = {
    "low_text": "⚠️ Niska warstwa tekstowa (prawdopodobny skan / slajdy obrazkowe)",
    "oversized": "🛑 Duży plik — przekracza limit! Odpowiedz (Reply) z zakresem stron (np. 'tylko strony 12-25') lub Pomiń",
    "many_tasks": "📚 Dużo zadań (>8) — podzielę na paczki albo odpowiedz (Reply) np. 'tylko zadania 1-8'",
    "multi_topic": "🔀 Kilka tematów do wyboru — zacznij od 'Tylko spis opcji', potem Reply z numerem tematu",
    "has_sibling_tables": "📊 Wykryto pliki tabelaryczne w folderze (dokleję ich metryczkę jako kontekst)",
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


def format_batch_summary(result: service.IngestResult) -> str:
    """Grouped anti-spam summary sent once before individual candidate cards."""
    n = len(result.proposed)
    lines = [f"🤖 <b>AI: {n} nowych materiałów gotowych do analizy</b>"]
    skipped_parts = []
    if result.auto_skipped:
        skipped_parts.append(f"auto-skip: {result.auto_skipped}")
    if result.duplicates:
        skipped_parts.append(f"duplikaty SHA-256: {result.duplicates}")
    if result.course_filtered:
        skipped_parts.append(f"odfiltrowane kursy: {result.course_filtered}")
    if skipped_parts:
        lines.append(f"<i>Pominięto lokalnie ({', '.join(skipped_parts)})</i>")
    for job in result.proposed[:10]:
        lines.append(f"• <b>{_esc(job.course_name)}</b>: {_esc(job.filename)}")
    if n > 10:
        lines.append(f"… (+{n - 10})")
    return "\n".join(lines)


def format_proposal_card(job: ai_db.JobRecord) -> str:
    """Format an HTML proposal card with file metadata, token/cost estimates, and warnings."""
    mode_label = MODE_LABELS.get(job.detected_mode, job.detected_mode)
    light_mark = " ✓" if job.selected_model == "light" else ""
    strong_mark = " ✓" if job.selected_model == "strong" else ""
    lines = [
        f"🧠 <b>Propozycja AI #{job.id}</b>",
        f"📄 <b>{_esc(job.filename)}</b>",
        f"📘 Kurs: {_esc(job.course_name)}",
        f"🏷 Typ: <b>{_esc(mode_label)}</b> · Stron/sekcji: <b>{job.page_count}</b> · ~<b>{job.est_input_tokens:,}</b> tok.",
        f"💵 Szac. koszt: Haiku ~${job.est_cost_light:.4f}{light_mark} | Sonnet ~${job.est_cost_strong:.4f}{strong_mark}",
    ]
    for w in job.warnings:
        if w in WARNING_TEXTS:
            lines.append(WARNING_TEXTS[w])
    if job.page_range:
        lines.append(f"📌 Zakres stron: <code>{_esc(job.page_range)}</code>")
    if job.custom_instruction:
        lines.append(f"💬 Doprecyzowanie: <i>{_esc(job.custom_instruction[:200])}</i>")
    lines.append("<i>Wskazówka: odpowiedz (Reply) na tę wiadomość, aby doprecyzować (np. zakres stron lub zadania).</i>")
    return "\n".join(lines)


def proposal_buttons(job: ai_db.JobRecord) -> list[list[tuple[str, str]]]:
    """Build compact inline keyboard buttons (every callback_data strictly <= 64 bytes)."""
    jid = job.id
    row1: list[tuple[str, str]] = [("📝 Notatki", f"ai:n:{jid}"), ("🧭 Workflow", f"ai:w:{jid}")]
    row2: list[tuple[str, str]] = [("🧮 Rozwiąż zadania", f"ai:s:{jid}"), ("📋 Tylko spis opcji", f"ai:o:{jid}")]

    # Show specialized mode button prominently when detected
    extra_row: list[tuple[str, str]] = []
    if job.detected_mode == classifier.AnalysisMode.ENGLISH.value:
        extra_row.append(("🇬🇧 Ćwiczenia / Ściąga", f"ai:e:{jid}"))
    elif job.detected_mode == classifier.AnalysisMode.NOTEBOOK_MAP.value:
        extra_row.append(("📓 Mapa notebooka", f"ai:m:{jid}"))

    light_lbl = "✓ ⚡ Haiku" if job.selected_model == "light" else "⚡ Haiku"
    strong_lbl = "✓ 🧠 Sonnet" if job.selected_model == "strong" else "🧠 Sonnet"
    model_row = [(light_lbl, f"ai:ml:{jid}"), (strong_lbl, f"ai:ms:{jid}"), ("⏭ Pomiń", f"ai:k:{jid}")]

    rows: list[list[tuple[str, str]]] = []
    if extra_row:
        rows.append(extra_row)
    rows.extend([row1, row2, model_row])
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


def format_status(db: ai_db.AIDatabase) -> str:
    """Build HTML summary for /ai status."""
    enabled = ai_config.is_enabled()
    summary = db.usage_summary()
    spent = summary["spent_usd"]
    budget = ai_config.budget_usd()
    remaining = max(0.0, budget - spent)
    counts = summary["jobs_by_status"]
    wl = ", ".join(ai_config.course_whitelist()) or "wszystkie"
    bl = ", ".join(ai_config.course_blacklist()) or "brak"
    lines = [
        f"🤖 <b>Moduł AI: {'WŁĄCZONY ✅' if enabled else 'WYŁĄCZONY ⏸'}</b>",
        f"💵 Budżet: <b>${spent:.4f}</b> / ${budget:.2f} (zostało ~${remaining:.4f})",
        f"📊 Wywołania API: {summary['calls']} ({summary['input_tokens']:,} in / {summary['output_tokens']:,} out)",
        f"📁 Zadania: oczekujące={counts.get('proposed', 0)}, gotowe={counts.get('done', 0)}, pominięte={counts.get('skipped', 0)}",
        f"🎯 Whitelist: {_esc(wl)} | Blacklist: {_esc(bl)}",
        "<i>Komendy: /ai on · /ai off · /ai status</i>",
    ]
    return "\n".join(lines)


def handle_command(args: list[str], chat_id: str, *, db: ai_db.AIDatabase | None = None) -> str:
    """Handle `/ai [on|off|status]` command, persisting toggle to .env."""
    database = db or ai_db.AIDatabase()
    sub = args[0].strip().lower() if args else "status"
    if sub in ("on", "enable", "1", "start"):
        ai_config.set_enabled(True)
        return "✅ <b>Moduł AI włączony</b> (<code>AI_ENABLED=1</code>).\n" + format_status(database)
    if sub in ("off", "disable", "0", "stop"):
        ai_config.set_enabled(False)
        return "⏸ <b>Moduł AI wyłączony</b> (<code>AI_ENABLED=0</code>). Zero kart i zero wywołań API."
    return format_status(database)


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
        notify.send_telegram_html_id(f"ℹ️ To zadanie ({_esc(filename)}) zostało już przetworzone lub trwa.", chat_id=chat_id)
        return
    if res.status == "oversized":
        notify.send_telegram_html_id(f"🛑 <b>{_esc(filename)}</b>\n{_esc(res.error)}", chat_id=chat_id)
        return
    if res.status == "budget_blocked":
        notify.send_telegram_html_id(
            f"💸 <b>Przekroczono limit budżetu AI!</b>\n"
            f"Wydano: <b>${res.spent_usd:.4f}</b> / ${res.budget_usd:.2f}.\n"
            f"Wywołanie dla <b>{_esc(filename)}</b> zostało zatrzymane.",
            chat_id=chat_id,
        )
        return
    if res.status != "done" or res.output_path is None:
        notify.send_telegram_html_id(f"❌ Błąd analizy <b>{_esc(filename)}</b>: {_esc(res.error)}", chat_id=chat_id)
        return

    mode_label = MODE_LABELS.get(mode.value, mode.value)
    remaining = max(0.0, res.budget_usd - res.spent_usd)
    tldr_lines = "\n".join(f"• {_esc(b)}" for b in res.tldr) if res.tldr else "• (szczegóły w załączniku .ai.md)"
    msg_lines = [
        f"✅ <b>{_esc(mode_label)}: {_esc(filename)}</b>",
        f"📘 {_esc(course)} · <code>{_esc(res.model)}</code>",
        "",
        "<b>TL;DR:</b>",
        tldr_lines,
        "",
        f"💵 Koszt: ~${res.cost_usd:.4f} ({res.input_tokens:,} in / {res.output_tokens:,} out) · "
        f"Budżet: ${res.spent_usd:.4f}/${res.budget_usd:.2f} (zostało ${remaining:.4f})",
    ]
    buttons = None
    if mode == classifier.AnalysisMode.OPTIONS and job is not None:
        msg_lines.append("<i>Odpowiedz (Reply) numerem tematu na kartę propozycji, a potem kliknij Workflow.</i>")
        buttons = [[("🧭 Generuj pełny Workflow", f"ai:w2:{job.id}")]]

    mid = notify.send_telegram_html_id("\n".join(msg_lines), chat_id=chat_id, buttons=buttons)
    if mode == classifier.AnalysisMode.OPTIONS and job is not None and db is not None and mid and mid > 0:
        db.set_telegram_message_id(job.id, mid)

    # Send attachment FIRST from a safe temp directory outside DOWNLOAD_DIR (immune to concurrent rclone move).
    caption = f"📎 <b>{_esc(course)}</b> — {_esc(res.output_path.name)}"
    tmp_dir = Path(tempfile.mkdtemp(prefix="moodle-sync-ai-send-"))
    try:
        tmp_doc = tmp_dir / res.output_path.name
        tmp_doc.write_text(res.markdown_content, encoding="utf-8", newline="\n")
        notify.send_telegram_document(tmp_doc, caption, chat_id=chat_id)
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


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

    cq_id = callback_query.get("id")
    if answer_callback and cq_id:
        _tg_post("answerCallbackQuery", callback_query_id=cq_id)

    parts = data.split(":")
    if len(parts) != 3 or not parts[2].isdigit():
        return True
    action, job_id = parts[1], int(parts[2])
    database = db or ai_db.AIDatabase()
    job = database.get_job(job_id)
    message_id = (callback_query.get("message") or {}).get("message_id")

    if job is None:
        notify.send_telegram_html_id(f"⚠️ Nie znaleziono zadania AI #{job_id}.", chat_id=chat_id)
        return True

    if action in ("ml", "ms"):
        tier = "light" if action == "ml" else "strong"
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
        return True

    if action == "k":
        database.mark_skipped(job.id, "user_skipped")
        if message_id:
            _tg_post(
                "editMessageText",
                chat_id=chat_id,
                message_id=message_id,
                text=f"⏭ Pominięto: <b>{_esc(job.filename)}</b>",
                parse_mode="HTML",
            )
        return True

    allow_rerun = False
    if action == "w2":
        mode = classifier.AnalysisMode.WORKFLOW
        allow_rerun = True
    elif action in ACTION_TO_MODE:
        mode = ACTION_TO_MODE[action]
        allow_rerun = job.selected_mode == classifier.AnalysisMode.OPTIONS.value and mode == classifier.AnalysisMode.WORKFLOW
    else:
        return True

    res = service.execute_job(
        job.id,
        mode,
        db=database,
        client=client,
        allow_rerun_from_done=allow_rerun,
        write_output=False,
    )
    _send_result_to_telegram(res, chat_id, mode, db=database)
    if res.status == "done" and res.output_path is not None:
        service.persist_and_upload_output(
            res.output_path,
            res.output_rel_path,
            res.markdown_content,
            upload_to_cloud=upload_to_cloud,
        )
    return True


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

    page_count = job.page_count
    char_count = job.char_count
    est_in = job.est_input_tokens
    cost_light = job.est_cost_light
    cost_strong = job.est_cost_strong
    warnings = list(job.warnings)

    try:
        doc = service.load_document_for_job(job)
        effective_range = parsed.page_range or job.page_range
        if effective_range:
            doc = extractors.slice_document_pages(doc, effective_range)
        cls = classifier.classify_document(doc, job.course_name)
        page_count = doc.page_count
        char_count = doc.char_count
        est_in = cls.est_input_tokens
        cost_light = cls.est_cost_light
        cost_strong = cls.est_cost_strong
        warnings = list(cls.warnings)
    except (extractors.ExtractionError, ValueError) as e:
        notify.send_telegram_html_id(f"⚠️ Niepoprawny zakres / błąd odczytu: {_esc(e)}", chat_id=chat_id)
        return True

    updated = database.update_refinement(
        job.id,
        page_range=parsed.page_range if parsed.page_range else job.page_range,
        custom_instruction=parsed.custom_instruction,
        page_count=page_count,
        char_count=char_count,
        est_input_tokens=est_in,
        est_cost_light=cost_light,
        est_cost_strong=cost_strong,
        warnings=warnings,
    )
    if updated is not None:
        mid = notify.send_telegram_html_id(
            "✏️ <b>Zaktualizowano parametry analizy</b>\n\n" + format_proposal_card(updated),
            chat_id=chat_id,
            buttons=proposal_buttons(updated),
        )
        if mid and mid > 0:
            database.set_telegram_message_id(updated.id, mid)
    return True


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
        uid = int(update["update_id"])
        database.set_meta("telegram_offset", str(uid + 1))

        cq = update.get("callback_query")
        if cq:
            cq_chat = str((cq.get("message") or {}).get("chat", {}).get("id", ""))
            if cq_chat == chat_id and handle_callback(cq, chat_id, db=database, client=client, upload_to_cloud=upload_to_cloud):
                processed += 1
            continue

        msg = update.get("message") or {}
        if str(msg.get("chat", {}).get("id", "")) != chat_id:
            continue
        text = str(msg.get("text") or "").strip()
        if not text:
            continue

        if text.startswith("/ai"):
            parts = text.split()
            reply_html = handle_command(parts[1:], chat_id, db=database)
            notify.send_telegram_html_id(reply_html, chat_id=chat_id)
            processed += 1
        elif handle_reply(msg, chat_id, db=database):
            processed += 1

    return processed
