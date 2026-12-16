"""
The interactive part of the Telegram bot: buttons, files and short conversations.

    /menu    /start        everything below as tiles: one message, tapping edits it in place
    /courses /kursy        a course -> its sections -> what's in them (links to Drive / Moodle);
                           hidden courses (🙈, courseprefs.py) wait in their own list, a course is hidden there
    /today   /dzis [N]     what appeared in your courses today (N days ago, "wczoraj", "12.10")
                           both also on OTHER_SITES (sites.py)
    a file                 submit it to an assignment (MOODLE_ACTIONS=1)
    /forum                 start a discussion in a forum (MOODLE_ACTIONS=1)
    /attendance /obecnosc  mark attendance; or send the link / a photo of the QR code (MOODLE_ACTIONS=1)
    /pause /pauza          pause or resume the sync of this site and of OTHER_SITES (pause.py)
    /search /szukaj WORDS  downloaded files whose course or name has all the words, with ⬇️ buttons
    /settings /ustawienia  notification kinds, quiet hours and reminders - here and on OTHER_SITES (.env)
                           📘 per course: what each course may send you and put into the calendar (courseprefs.py)
    🔕 under an announcement or a grade: mute that kind for that course with one tap
    ⬇️ under "new materials" the bot sends the file itself (TELEGRAM_FILE_BUTTONS=0 hides the buttons)

Nothing that changes Moodle happens without a "✅" tap on a summary of exactly
what will be sent. Only TELEGRAM_CHAT_ID is served (telegram_bot.py checks it).
"""

import html
import re
import shutil
import subprocess
import tempfile
from datetime import datetime
from pathlib import Path

import requests

from . import (
    __version__,
    assignments,
    attendance,
    calendar_sync,
    config,
    coursebrowse,
    courseprefs,
    moodle,
    notify,
    pause,
    sites,
    state as state_mod,
    storage,
    studyplan,
)
from .i18n import t
from .textutil import clean_text, normalize_for_matching, sanitize_component

LIMIT = 3900
STATE: dict = {}  # the bot serves one chat, so one conversation state
# Opened with /menu: every reply gets "↩️ Menu" until another command is typed, so the menu never has
# to be sent again.
MENU = {"open": False}


def esc(text) -> str:
    return html.escape(str(text))


def trim(text: str) -> str:
    return text if len(text) <= LIMIT else text[:LIMIT].rsplit("\n", 1)[0] + "\n…"


# --- Telegram ------------------------------------------------------------------------------

def api(method: str, **params) -> dict:
    resp = requests.post(f"{notify.telegram_api()}/{method}", json=params, timeout=60)
    data = resp.json()
    if not data.get("ok"):
        print(f"[telegram] {method}: {data.get('description', resp.status_code)}")
        return {}
    return data.get("result") or {}


kb = notify.keyboard


def with_menu(rows: list | None) -> list:
    """The rows plus "↩️ Menu" while the menu is open (unless they already lead there)."""
    rows = list(rows or [])
    if MENU["open"] and not any(data == "h" for row in rows for _, data in row):
        rows.append([(t("ui_hub_back"), "h")])
    return rows


def send(chat: str, text: str, rows: list | None = None) -> int | None:
    params = {"chat_id": chat, "text": trim(text), "parse_mode": "HTML", "disable_web_page_preview": True}
    rows = with_menu(rows)
    if rows:
        params["reply_markup"] = kb(rows)
    return api("sendMessage", **params).get("message_id")


def edit(chat: str, message_id: int, text: str, rows: list | None = None) -> None:
    params = {"chat_id": chat, "message_id": message_id, "text": trim(text), "parse_mode": "HTML",
              "disable_web_page_preview": True, "reply_markup": kb(with_menu(rows))}
    api("editMessageText", **params)


def download(file_id: str) -> bytes:
    info = api("getFile", file_id=file_id)
    url = f"{notify.telegram_api().replace('/bot', '/file/bot', 1)}/{info['file_path']}"
    resp = requests.get(url, timeout=120)
    resp.raise_for_status()
    return resp.content


def actions_enabled() -> bool:
    return config.env_bool("MOODLE_ACTIONS", False)


def fail(chat: str, error: Exception) -> None:
    text = moodle.redact(notify._redact(str(error)))
    private = config.env("MOODLE_PRIVATE_TOKEN")
    if private:
        text = text.replace(private, "***")
    send(chat, "❌ " + esc(text[:500]))


# --- commands ------------------------------------------------------------------------------

COMMANDS = {"courses": "courses", "kursy": "courses", "today": "today", "dzis": "today", "dziś": "today",
            "forum": "forum", "attendance": "attendance", "obecnosc": "attendance", "obecność": "attendance",
            "submit": "submit", "oddaj": "submit", "electives": "electives", "obieralne": "electives",
            "cleanup": "cleanup", "porzadki": "cleanup", "porządki": "cleanup", "assign": "assign",
            "przypisz": "assign", "card": "card", "karta": "card", "errors": "errors", "bledy": "errors",
            "błędy": "errors", "sync": "sync", "pause": "pause", "pauza": "pause", "search": "search",
            "szukaj": "search", "settings": "settings", "ustawienia": "settings", "menu": "menu", "start": "menu",
            "ai": "ai"}


def _handle_ai_command(chat: str, args: list[str]) -> None:
    from .ai import config as ai_config

    if args:
        sub = args[0].strip().lower()
        if sub in ("on", "enable", "1", "start"):
            ai_config.set_enabled(True)
        elif sub in ("off", "disable", "0", "stop"):
            ai_config.set_enabled(False)
    show_ai_menu(chat)


def _ai_folder_label(course: dict, cfg: dict, plan_subject: str | None = None) -> str:
    from .files import course_folder

    raw = course_folder({"course_name": course["fullname"], "plan_subject": plan_subject}, cfg)
    return sanitize_component(raw, "Course", config.moodle_content_language())


def _ai_course_entries(
    courses: list[dict], cfg: dict, st: dict,
) -> tuple[list[tuple[int | None, str]], list[dict] | None]:
    """Resolve Moodle courses to (semester_number, on-disk folder name) pairs matching files.relative_path()."""
    if not (studyplan.plan_url() or studyplan.study_start()):
        return [(None, _ai_folder_label(c, cfg)) for c in courses], None
    try:
        plan = studyplan.load_plan(st) if studyplan.plan_url() else None
    except RuntimeError:
        plan = None
    assigned = studyplan.assign_courses(courses, plan, cfg, st)
    try:
        splits = studyplan.course_splits(courses, plan, st, cfg) if plan else {}
    except (KeyError, RuntimeError):
        splits = {}
    entries: list[tuple[int | None, str]] = []
    for c in courses:
        if c["id"] in splits:
            for sem_num, _sem_folder, subj_folder in splits[c["id"]]:
                entries.append((sem_num, _ai_folder_label(c, cfg, subj_folder)))
        else:
            info = assigned.get(c["id"]) or {}
            subj = studyplan.subject_folder(info.get("key"), info["subject"], st) if info.get("subject") else None
            entries.append((info.get("semester"), _ai_folder_label(c, cfg, subj)))
    return entries, plan


def _ai_moodle_course_names() -> list[str]:
    try:
        cfg = config.load_courses_config()
        active = courseprefs.active(moodle.my_courses())
        entries, _ = _ai_course_entries(active, cfg, state_mod.load())
        return [label for _, label in entries]
    except Exception:
        return []


def _ai_current_semester_courses() -> list[str]:
    """Resolve active, observed course folder names for the current semester (matching files.py layout)."""
    import time as time_mod

    from .ai import filters as ai_filters

    cfg = config.load_courses_config()
    try:
        active = courseprefs.active(moodle.my_courses())
    except Exception:
        active = []

    if active:
        off = courseprefs.muted(active, cfg)
        observed = [c for c in active if courseprefs.allows(off, c["id"], "files")] or active
        st = state_mod.load()
        entries, plan = _ai_course_entries(observed, cfg, st)
        if studyplan.plan_url() or studyplan.study_start():
            cur_sem = studyplan.semester_by_term(studyplan.term_of(time_mod.time()), plan, studyplan.study_start())
            if cur_sem is None:
                sems = [sem for sem, _ in entries if sem]
                cur_sem = max(sems) if sems else None
            if cur_sem is not None:
                in_sem = [label for sem, label in entries if sem == cur_sem]
                if in_sem:
                    return sorted(set(in_sem), key=str.casefold)
        return sorted({label for _, label in entries}, key=str.casefold)

    # Offline fallback: inspect Semester N folders in state.json
    by_sem: dict[int, set[str]] = {}
    for entry in state_mod.load().get("downloaded", {}).values():
        path = entry.get("path") if isinstance(entry, dict) else ""
        if not path:
            continue
        first = path.split("/", 1)[0]
        m = re.search(r"\d+", first) if studyplan.is_semester_folder(first) else None
        sem_num = int(m.group(0)) if m else 0
        label = ai_filters.infer_course_name(path)
        if label != "General":
            by_sem.setdefault(sem_num, set()).add(label)
    if not by_sem:
        return []
    top_sem = max(by_sem)
    return sorted(by_sem[top_sem], key=str.casefold)


def _ai_known_courses() -> list[str]:
    """Collect active course names for the AI filter screen, falling back safely if Moodle is unavailable."""
    from .ai import config as ai_config, db as ai_db, filters as ai_filters

    candidates = list(_ai_moodle_course_names())
    candidates += [
        ai_filters.infer_course_name(e["path"])
        for e in state_mod.load().get("downloaded", {}).values()
        if isinstance(e, dict) and e.get("path")
    ]
    if config.AI_DB_FILE.exists():
        candidates += [job.course_name for job in ai_db.AIDatabase().list_jobs(limit=200) if job.course_name]
    candidates += [*ai_config.course_whitelist(), *ai_config.course_blacklist()]
    unique: dict[str, str] = {}
    for label in candidates:
        if label and label not in ("General", ai_config.NONE_SENTINEL):
            unique.setdefault(label.casefold(), label)
    return sorted(unique.values(), key=str.casefold)


def show_ai_menu(chat: str, message_id: int | None = None) -> None:
    """Interactive AI submenu: status, budget, API key warning, ON/OFF toggle, and courses filter."""
    from .ai import telegram as ai_tg

    text, rows = ai_tg.build_menu_screen()
    (edit(chat, message_id, text, rows) if message_id else send(chat, text, rows))


def show_ai_courses(chat: str, message_id: int) -> None:
    """Interactive per-course AI inclusion/exclusion screen (edits the same message)."""
    from .ai import telegram as ai_tg

    courses = _ai_known_courses()
    STATE["ai_courses"] = courses
    text, rows = ai_tg.build_courses_screen(courses)
    edit(chat, message_id, text, rows)


def show_ai_providers(chat: str, message_id: int) -> None:
    """Interactive AI provider preset selector (edits the same message)."""
    from .ai import telegram as ai_tg

    text, rows = ai_tg.build_providers_screen()
    edit(chat, message_id, text, rows)


def handle_ai_menu_callback(chat: str, message_id: int, rest: str) -> None:
    """Handle `aim:*` navigation and toggles inside the AI submenu."""
    from .ai import config as ai_config

    if rest == "home":
        show_ai_menu(chat, message_id)
    elif rest == "tog":
        ai_config.set_enabled(not ai_config.is_enabled())
        show_ai_menu(chat, message_id)
    elif rest == "prv":
        show_ai_providers(chat, message_id)
    elif rest.startswith("ps:"):
        provider_name = rest.partition(":")[2]
        if provider_name in ai_config.PROVIDERS:
            ai_config.set_provider(provider_name)
            show_ai_menu(chat, message_id)
        else:
            edit(chat, message_id, t("ui_expired"))
    elif rest == "crs":
        show_ai_courses(chat, message_id)
    elif rest in ("call", "crst"):
        ai_config.reset_course_filters()
        show_ai_courses(chat, message_id)
    elif rest == "csem":
        ai_config.select_courses(_ai_current_semester_courses())
        show_ai_courses(chat, message_id)
    elif rest == "cnone":
        ai_config.deselect_all_courses()
        show_ai_courses(chat, message_id)
    elif rest.startswith("ct:"):
        idx_str = rest.partition(":")[2]
        courses = STATE.get("ai_courses") or _ai_known_courses()
        if idx_str.isdigit() and int(idx_str) < len(courses):
            ai_config.toggle_course_filter(courses[int(idx_str)])
            show_ai_courses(chat, message_id)
        else:
            edit(chat, message_id, t("ui_expired"))
    else:
        edit(chat, message_id, t("ui_expired"))


def handle_command(command: str, args: list[str], chat: str) -> bool:
    """True when the command is ours (the caller then sends nothing itself)."""
    kind = COMMANDS.get(command)
    MENU["open"] = kind == "menu"  # any other typed command closes it
    if kind is None:
        return False
    STATE.clear()
    try:
        {"courses": show_courses, "today": lambda c: show_day(c, parse_day(args)),
         "forum": start_forum, "attendance": start_attendance, "submit": explain_submit,
         "electives": show_electives, "cleanup": show_cleanup, "assign": show_assign, "card": show_cards,
         "errors": show_errors, "sync": show_sync, "pause": show_pause,
         "search": lambda c: search_files(c, args), "settings": show_settings, "menu": show_hub,
         "ai": lambda c: _handle_ai_command(c, args)}[kind](chat)
    except Exception as e:  # a command must never crash the bot
        fail(chat, e)
    return True


def parse_day(args: list[str]) -> int:
    """"" -> 0, "wczoraj"/"yesterday" -> 1, "3" -> 3 days ago, "12.10" -> that date."""
    if not args:
        return 0
    arg = args[0].lower()
    if arg in ("wczoraj", "yesterday"):
        return 1
    if arg.isdigit():
        return min(int(arg), 365)
    m = re.fullmatch(r"(\d{1,2})\.(\d{1,2})(?:\.(\d{4}))?", arg)
    if m:
        today = datetime.now()
        day = datetime(int(m.group(3) or today.year), int(m.group(2)), int(m.group(1)))
        return max(0, (today.date() - day.date()).days)
    return 0


# --- course preview ------------------------------------------------------------------------

def course_rows(courses: list[dict], site: int = 0, prefix: str = "") -> list:
    from .files import course_display_name

    cfg = config.load_courses_config()
    return [[(prefix + course_display_name(c["fullname"], cfg), f"c:{course_ref(site, c['id'])}")] for c in courses]


def course_ref(site: int, course_id: int) -> str:
    """A course in a button: "12" on this site, "12@1" on the first of OTHER_SITES (course ids repeat)."""
    return f"{course_id}@{site}" if site else str(course_id)


def parse_ref(ref: str):
    course, _, site = ref.partition("@")
    return sites.sites()[int(site or 0)], int(course)


def split_hidden(i: int, prefix: str) -> list:
    """[(hidden?, button row)] of one site's courses."""
    courses = moodle.my_courses()
    saved = courseprefs.load()
    return [(courseprefs.is_hidden(c, saved), row) for c, row in zip(courses, course_rows(courses, i, prefix),
                                                                      strict=True)]


def show_courses(chat: str, message_id: int | None = None, note: str = "") -> None:
    """The courses you follow; the hidden ones behind one 🙈 button."""
    found, notes = sites.each(lambda i, prefix: split_hidden(i, prefix))
    rows = [row for hidden, row in found if not hidden]
    n_hidden = sum(1 for hidden, _ in found if hidden)
    if n_hidden:
        rows.append([(t("ui_hidden_button", n=n_hidden), "ch")])
    text = "\n\n".join([*([note] if note else []), t("ui_courses"), *notes])
    (edit(chat, message_id, text, rows) if message_id else send(chat, text, rows))


def show_hidden_courses(chat: str, message_id: int) -> None:
    found, notes = sites.each(lambda i, prefix: split_hidden(i, prefix))
    rows = [[("🙈 " + text, data)] for hidden, [(text, data)] in found if hidden]
    edit(chat, message_id, "\n\n".join([t("ui_hidden_title"), *notes]), rows + [[(t("ui_back"), "cl")]])


def hide_in_moodle(course_id: int, hidden: bool) -> None:
    """Moodle's own "Hide from the dashboard" (a user preference, the same the Moodle app sets)."""
    pref = {"preferences[0][type]": f"block_myoverview_hidden_course_{course_id}"}
    if hidden:
        pref["preferences[0][value]"] = "1"  # no value = the preference is removed = shown again
    moodle.call("core_user_update_user_preferences", **pref)


def set_course_hidden(chat: str, message_id: int, ref: str, hidden: bool) -> None:
    """Hide or show a course in the bot - and with MOODLE_ACTIONS=1 on Moodle's dashboard too."""
    site, course_id = parse_ref(ref)
    note = ""
    with sites.use(site):
        course = find_course(course_id)
        if actions_enabled():
            try:
                hide_in_moodle(course_id, hidden)
                course = {**course, "hidden": hidden}  # Moodle says so now: nothing to remember here
            except (moodle.MoodleError, requests.RequestException) as e:
                note = "\n" + t("ui_hide_moodle_failed", error=esc(moodle.redact(str(e))[:200]))
        courseprefs.set_hidden(course, hidden)
        name = course_name(course_id)
    edit(chat, message_id, "⏳ " + t("ui_cal_applying"))
    applied = apply_calendar(site)  # a hidden course leaves the calendar too
    note += "\n" + applied if applied else ""
    show_courses(chat, message_id, note=t("ui_hidden_done" if hidden else "ui_shown_done", course=esc(name)) + note)


def course_name(course_id: int) -> str:
    from .files import course_display_name

    course = next((c for c in moodle.my_courses() if c["id"] == course_id), {"fullname": str(course_id)})
    return course_display_name(course["fullname"], config.load_courses_config())


def show_sections(chat: str, message_id: int, ref: str) -> None:
    site, course_id = parse_ref(ref)
    with sites.use(site):
        sections = coursebrowse.course_sections(course_id)
        lang = config.moodle_content_language()
        rows = [[(clean_text(s.get("name", ""), lang) or "—", f"s:{ref}:{i}")] for i, s in enumerate(sections[:40])]
        name = course_name(course_id)
        hidden = courseprefs.is_hidden(find_course(course_id))
    rows.append([(t("ui_cp_open"), f"cp:{ref}:c"),
                 (t("ui_show") if hidden else t("ui_hide"), f"hd:{ref}:{0 if hidden else 1}")])
    rows.append([(t("ui_back"), "ch" if hidden else "cl")])
    edit(chat, message_id, f"{'🙈' if hidden else '📘'} <b>{esc(name)}</b>\n" + t("ui_sections"), rows)


def show_section(chat: str, message_id: int, ref: str, index: int) -> None:
    site, course_id = parse_ref(ref)
    with sites.use(site):
        sections = coursebrowse.course_sections(course_id)
        index = max(0, min(index, len(sections) - 1))
        text = coursebrowse.render_section(course_name(course_id), sections[index], coursebrowse.downloaded_paths(),
                                           coursebrowse.drive_links())
    nav = []
    if index > 0:
        nav.append(("◀", f"s:{ref}:{index - 1}"))
    nav.append((t("ui_back"), f"c:{ref}"))
    if index < len(sections) - 1:
        nav.append(("▶", f"s:{ref}:{index + 1}"))
    edit(chat, message_id, text, [nav])


def show_day(chat: str, offset: int, message_id: int | None = None) -> None:
    from .files import course_display_name

    start, end, day = coursebrowse.day_bounds(offset)

    def collect(i, prefix):
        cfg = config.load_courses_config()
        contents = [(prefix + course_display_name(c["fullname"], cfg), moodle.course_contents(c["id"]))
                    for c in courseprefs.active(moodle.my_courses())]
        return coursebrowse.render_day(contents, start, end, coursebrowse.downloaded_paths(),
                                       coursebrowse.drive_links())

    blocks, notes = sites.each(collect)
    title = t("ui_day", day=day.strftime("%d.%m.%Y"))
    text = title + "\n\n" + ("\n\n".join(blocks) if blocks else t("ui_day_empty"))
    text += "".join("\n\n" + note for note in notes)
    nav = [("◀", f"d:{offset + 1}")] + ([("▶", f"d:{offset - 1}")] if offset > 0 else [])
    (edit(chat, message_id, text, [nav]) if message_id else send(chat, text, [nav]))


# --- submitting assignments -------------------------------------------------------------------

def explain_submit(chat: str) -> None:
    send(chat, t("ui_submit_help") if actions_enabled() else t("ui_actions_off"))


def on_document(msg: dict, chat: str) -> None:
    doc = msg["document"]
    if not actions_enabled():
        send(chat, t("ui_actions_off"))
        return
    STATE["file"] = {"id": doc["file_id"], "name": doc.get("file_name") or "file", "size": doc.get("file_size", 0)}
    if STATE.get("await") == "submit_file" and STATE.get("assign"):  # a corrected file for the chosen assignment
        check_and_confirm(chat, STATE["assign"])
        return
    assigns = assignments.open_assignments(moodle.my_courses())
    STATE["assigns"] = assigns
    if not assigns:
        send(chat, t("ui_no_assignments"))
        return
    rows = [[(f"{a['course']}: {clean_text(a['name'])}"
              + (f" ({datetime.fromtimestamp(a['duedate']):%d.%m})" if a.get("duedate") else ""), f"sa:{i}")]
            for i, a in enumerate(assigns[:15])]
    rows.append([(t("ui_cancel"), "x")])
    send(chat, t("ui_pick_assignment", file=esc(STATE["file"]["name"])), rows)


def check_and_confirm(chat: str, assign: dict) -> None:
    STATE["assign"] = assign
    f = STATE["file"]
    problems = assignments.check_file(assign, f["name"], f["size"])
    req = assignments.requirements(assign)
    if problems:
        parts = []
        if "nofiles" in problems:
            send(chat, t("ui_assign_nofiles"))
            return
        if "type" in problems:
            parts.append(t("ui_need_types", types=esc(assignments.types_text(assign))))
        if "size" in problems:
            parts.append(t("ui_need_size", size=assignments.human_size(req["max_bytes"])))
        STATE["await"] = "submit_file"
        send(chat, "⚠️ " + "\n".join(parts) + "\n" + t("ui_send_again"), [[(t("ui_cancel"), "x")]])
        return
    status = assignments.submission_status(assign["id"])
    if not status["can_edit"]:
        send(chat, t("ui_assign_locked"))
        return
    name = assignments.target_name(assign, assign["course"], f["name"])
    STATE["target"] = name
    lines = [t("ui_submit_confirm"), "",
             f"📎 <b>{esc(clean_text(assign['name']))}</b> – {esc(assign['course'])}"]
    if assign.get("duedate"):
        lines.append(t("ui_due", when=datetime.fromtimestamp(assign["duedate"]).strftime("%d.%m %H:%M")))
    lines.append(f"📄 {esc(name)} ({assignments.human_size(f['size'])})")
    if status["files"]:
        lines.append(t("ui_replaces", files=esc(", ".join(status["files"]))))
    STATE["await"] = None
    send(chat, "\n".join(lines), [[(t("ui_send"), "sok"), (t("ui_cancel"), "x")]])


def do_submit(chat: str, message_id: int) -> None:
    assign, f = STATE.get("assign"), STATE.get("file")
    if not assign or not f:
        edit(chat, message_id, t("ui_expired"))
        return
    edit(chat, message_id, t("ui_sending"))
    assignments.save(assign, STATE["target"], download(f["id"]))
    lines = [t("ui_submitted", name=esc(STATE["target"]))]
    rows = []
    if assign.get("submissiondrafts"):  # the teacher wants an explicit "submit for grading"
        lines.append(t("ui_draft_note"))
        rows = [[(t("ui_submit_grading"), "sg"), (t("ui_later"), "x")]]
    edit(chat, message_id, "\n".join(lines), rows)


def do_submit_grading(chat: str, message_id: int) -> None:
    assign = STATE.get("assign")
    if not assign:
        edit(chat, message_id, t("ui_expired"))
        return
    assignments.submit_for_grading(assign)
    edit(chat, message_id, t("ui_graded_sent"))
    STATE.clear()


# --- forum posts ---------------------------------------------------------------------------------

def start_forum(chat: str) -> None:
    if not actions_enabled():
        send(chat, t("ui_actions_off"))
        return
    rows = [[(text, data.replace("c:", "fc:"))] for [(text, data)] in course_rows(moodle.my_courses())]
    send(chat, t("ui_forum_course"), rows)


def show_forums(chat: str, message_id: int, course_id: int) -> None:
    forums = moodle.call("mod_forum_get_forums_by_courses", **{"courseids[0]": course_id}) or []
    STATE["forums"] = {f["id"]: f for f in forums}
    rows = [[(clean_text(f["name"]), f"ff:{f['id']}")] for f in forums]
    edit(chat, message_id, t("ui_forum_pick") if forums else t("ui_forum_none"), rows + [[(t("ui_cancel"), "x")]])


def pick_forum(chat: str, message_id: int, forum_id: int) -> None:
    allowed = moodle.call("mod_forum_can_add_discussion", forumid=forum_id)
    if not (allowed or {}).get("status"):
        edit(chat, message_id, t("ui_forum_denied"))
        return
    STATE["forum"], STATE["await"] = forum_id, "forum_subject"
    edit(chat, message_id, t("ui_forum_subject"), [[(t("ui_cancel"), "x")]])


def post_forum(chat: str, message_id: int) -> None:
    if not STATE.get("forum") or not STATE.get("subject") or not STATE.get("message"):
        edit(chat, message_id, t("ui_expired"))
        return
    body = "<p>" + esc(STATE["message"]).replace("\n", "<br>") + "</p>"
    moodle.call("mod_forum_add_discussion", forumid=STATE["forum"], subject=STATE["subject"], message=body)
    edit(chat, message_id, t("ui_forum_posted"))
    STATE.clear()


# --- attendance ------------------------------------------------------------------------------------

def links_only() -> bool:
    """Without MOODLE_ACTIONS or the private token the bot only opens attendance pages for you."""
    return not (actions_enabled() and config.env("MOODLE_PRIVATE_TOKEN"))


def start_attendance(chat: str) -> None:
    if links_only():  # the activities of your courses, one tap from Telegram
        modules = attendance.attendance_modules(courseprefs.active(moodle.my_courses()))
        rows = [[(f"✋ {m['course']}: {m['name']}", m["url"])] for m in modules[:20]]
        send(chat, t("ui_att_open_pick") if rows else t("ui_att_no_modules"), rows)
        return
    send(chat, t("ui_att_searching"))
    sessions = attendance.today_sessions(courseprefs.active(moodle.my_courses()))
    STATE["sessions"] = sessions
    if not sessions:
        send(chat, t("ui_att_none"))
        return
    rows = [[(f"{s['course']}: {s['label']}"[:60], f"at:{i}")] for i, s in enumerate(sessions[:15])]
    send(chat, t("ui_att_pick"), rows + [[(t("ui_cancel"), "x")]])


def open_attendance(chat: str, url: str, qrpass: str = "") -> None:
    if links_only():  # a page you open yourself: logged in as usual, the QR password already in the link
        send(chat, t("ui_att_open_link"), [[(t("ui_att_open"), url)]])
        return
    try:
        form, message, _final = attendance.open_session(url)
    except attendance.NotAvailable as e:
        send(chat, not_available(e))
        return
    if form is None:  # e.g. a QR link that marked attendance on its own, or an error page
        send(chat, "✋ " + esc(message or t("ui_att_no_form")))
        return
    STATE.clear()
    STATE.update(form=form, qrpass=qrpass)
    default = attendance.default_status(form["statuses"])
    ordered = sorted(form["statuses"], key=lambda s: s[0] != default)
    rows = [[(("✅ " if v == default else "") + label, f"as:{v}")] for v, label in ordered]
    send(chat, t("ui_att_status") + (f"\n<i>{esc(message)}</i>" if message else ""), rows + [[(t("ui_cancel"), "x")]])


def choose_status(chat: str, message_id: int, value: str) -> None:
    form = STATE.get("form")
    if not form:
        edit(chat, message_id, t("ui_expired"))
        return
    STATE["status"] = value
    if form["password"] and not STATE.get("qrpass"):
        STATE["await"] = "att_password"
        edit(chat, message_id, t("ui_att_password"), [[(t("ui_cancel"), "x")]])
        return
    confirm_attendance(chat, message_id)


def confirm_attendance(chat: str, message_id: int | None) -> None:
    form = STATE["form"]
    label = dict(form["statuses"]).get(STATE["status"], STATE["status"])
    text = t("ui_att_confirm", status=esc(label))
    rows = [[(t("ui_send"), "ao"), (t("ui_cancel"), "x")]]
    (edit(chat, message_id, text, rows) if message_id else send(chat, text, rows))


def do_attendance(chat: str, message_id: int) -> None:
    form = STATE.get("form")
    if not form or "status" not in STATE:
        edit(chat, message_id, t("ui_expired"))
        return
    ok, message = attendance.submit(form, STATE["status"], STATE.get("qrpass") or STATE.get("password", ""))
    edit(chat, message_id, ("✅ " if ok else "❌ ") + esc(message or t("ui_att_done" if ok else "ui_att_failed")))
    STATE.clear()


def decode_qr(data: bytes) -> str | None:
    """Text of a QR code in a photo (zbarimg from zbar-tools); None if none was found."""
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "qr.jpg"
        path.write_bytes(data)
        out = subprocess.run(["zbarimg", "--raw", "-q", str(path)], capture_output=True, text=True, timeout=30)
    return out.stdout.strip().splitlines()[0] if out.stdout.strip() else None


def on_photo(msg: dict, chat: str) -> None:
    photo = max(msg["photo"], key=lambda p: p.get("file_size", 0))
    try:
        text = decode_qr(download(photo["file_id"]))
    except FileNotFoundError:
        send(chat, t("ui_qr_no_tool"))
        return
    link = attendance.parse_link(text or "")
    if not link:
        send(chat, t("ui_qr_none"))
        return
    open_attendance(chat, link["url"], link["qrpass"])


# --- elective subjects -------------------------------------------------------------------------

def save_state(chat: str, change) -> bool:
    """Apply change(state) under the sync lock (a running sync would overwrite state.json)."""
    from .runner import SingleInstance

    with SingleInstance() as lock:
        if not lock.acquired:
            send(chat, "⏳ " + esc(t("bot_sync_busy")))
            return False
        state = state_mod.load()
        change(state)
        state_mod.save(state)
    return True


PAGE = 20  # options per page of a module


def show_electives(chat: str, message_id: int | None = None, note: str = "") -> None:
    """
    One message: the list of elective modules with what you picked (✅) or not yet (❓).
    Tapping a module turns the same message into its options; ↩️ comes back here.
    """
    if not studyplan.plan_url():
        send(chat, t("plan_none"))
        return
    state = state_mod.load()
    plan = studyplan.load_plan(state)
    modules = studyplan.elective_modules(plan, moodle.my_courses(), config.load_courses_config(), state)
    if not modules:
        send(chat, t("ui_el_none"))
        return
    STATE["el_modules"] = modules
    STATE["el_sel"] = {i: set(m["chosen"] or m["matched"]) for i, m in enumerate(modules)}
    STATE["el_page"] = {}
    rows = []
    for i, m in enumerate(modules):
        picked = picked_names(i)
        mark = "✅" if picked else "❓"
        label = f"{mark} S{m['semester']}: {studyplan.readable(m['module'])}"
        if picked:
            label += " – " + ", ".join(picked)
        rows.append([(label, f"elm:{i}")])
    text = (note + "\n\n" if note else "") + t("ui_el_overview")
    (edit(chat, message_id, text, rows) if message_id else send(chat, text, rows))


def picked_names(i: int) -> list[str]:
    m, selected = STATE["el_modules"][i], STATE["el_sel"][i]
    names = [f"{n}. {studyplan.readable(o['name'])}" for n, o in enumerate(m["options"], 1) if o["id"] in selected]
    if studyplan.EXTERNAL in selected:
        names.append("🌐")
    return names


def elective_text(m: dict, page: int = 0) -> str:
    lines = [t("ui_el_module", semester=esc(studyplan.semester_folder(m["semester"])),
               module=esc(studyplan.readable(m["module"])))]
    for n, option in enumerate(m["options"][page * PAGE:(page + 1) * PAGE], page * PAGE + 1):
        name = esc(studyplan.readable(option["name"]))
        lines.append(f'{n}. <a href="{esc(studyplan.card_url(option["card"]))}">{name}</a> 📄' if option["card"]
                     else f"{n}. {name}")
    return "\n".join(lines)


def elective_rows(i: int) -> list:
    m, selected = STATE["el_modules"][i], STATE["el_sel"][i]
    page = STATE.setdefault("el_page", {}).get(i, 0)
    first = page * PAGE
    rows = [[(("☑️ " if o["id"] in selected else "⬜ ") + f"{n}. " + studyplan.readable(o["name"]), f"elt:{i}:{n - 1}")]
            for n, o in enumerate(m["options"][first:first + PAGE], first + 1)]
    pages = (len(m["options"]) - 1) // PAGE + 1
    if pages > 1:
        nav = [("◀", f"elp:{i}:{page - 1}")] if page > 0 else []
        nav.append((f"{page + 1}/{pages}", f"elp:{i}:{page}"))
        if page < pages - 1:
            nav.append(("▶", f"elp:{i}:{page + 1}"))
        rows.append(nav)
    external = studyplan.EXTERNAL in selected
    rows.append([(("☑️ " if external else "⬜ ") + t("ui_el_external"), f"elx:{i}")])
    rows.append([(t("ui_el_save"), f"els:{i}"), (t("ui_map_rename"), f"elr:{i}")])
    return rows + [[(t("ui_back"), "elb")]]


def show_module(chat: str, message_id: int, i: int, page: int | None = None) -> None:
    if page is not None:
        STATE.setdefault("el_page", {})[i] = max(0, page)
    edit(chat, message_id, elective_text(STATE["el_modules"][i], STATE["el_page"].get(i, 0)), elective_rows(i))


def rename_module(chat: str, message_id: int, i: int) -> None:
    """Folder name of a whole module - e.g. the course you take at another university."""
    m = STATE["el_modules"][i]
    key = m["key"] + "|"  # the module as a subject (studyplan.module_entry)
    STATE["await"], STATE["rename_key"] = "folder_name", key
    current = studyplan.subject_folder(key, m["module"], state_mod.load())
    edit(chat, message_id, t("ui_map_rename_prompt", current=esc(current)), [[(t("ui_cancel"), "x")]])


def toggle_elective(chat: str, message_id: int, i: int, option: str) -> None:
    STATE["el_sel"][i] ^= {option}
    show_module(chat, message_id, i)


def save_elective(chat: str, message_id: int, i: int) -> None:
    m, selected = STATE["el_modules"][i], sorted(STATE["el_sel"][i])
    if not save_state(chat, lambda state: state.setdefault("electives", {}).__setitem__(m["key"], selected)):
        return
    chosen = ", ".join(picked_names(i)) or "—"
    show_electives(chat, message_id, note=t("ui_el_saved", subjects=esc(chosen)))


def course_facts(course: dict, state: dict) -> str:
    """What tells two courses with the same name apart: when it started and how many files it has."""
    started = datetime.fromtimestamp(course["startdate"]).strftime("%m.%Y") if course.get("startdate") else "?"
    prefix = f"{course['id']}:"
    n = sum(1 for e in state.get("downloaded", {}).values() if e.get("path") and str(e.get("key", "")).startswith(prefix))
    return t("ui_map_facts", start=started, n=n)


def targets_text(course_id: int, assigned: dict, state: dict, plan: list) -> str:
    chosen = (state.get("course_map") or {}).get(str(course_id))
    keys = chosen if isinstance(chosen, list) else None
    if keys:
        parts = []
        for key in keys:
            found = studyplan.find_by_key(plan, key)
            if found:
                parts.append(f"{studyplan.semester_folder(found[0]['number'])}/"
                             f"{studyplan.subject_folder(key, found[1]['name'], state)}")
        return " + ".join(parts) or "—"
    a = assigned[course_id]
    if not a["subject"]:
        return "—"
    where = studyplan.semester_folder(a["semester"]) + "/" if a["semester"] else ""
    return where + studyplan.subject_folder(a["key"], a["subject"], state)


def show_assign(chat: str, message_id: int | None = None) -> None:
    """Every Moodle course with where its files go; tap one to change it."""
    from .files import course_display_name

    if not studyplan.plan_url():
        send(chat, t("plan_none"))
        return
    state = state_mod.load()
    plan = studyplan.load_plan(state)
    cfg = config.load_courses_config()
    courses = moodle.my_courses()
    assigned = studyplan.assign_courses(courses, plan, cfg, state)
    lines, rows = [t("ui_map_title")], []
    for n, c in enumerate(courses, 1):
        a = assigned[c["id"]]
        mark = "✋" if a["manual"] else ("✓" if a["subject"] else "❓")
        name = course_display_name(c["fullname"], cfg)
        lines.append(f"{n}. {mark} <b>{esc(name)}</b> ({course_facts(c, state)})\n    → "
                     f"{esc(targets_text(c['id'], assigned, state, plan))}")
        rows.append([(f"{n}. {mark} {name}", f"mc:{c['id']}")])
    text = "\n".join(lines)
    (edit(chat, message_id, text, rows) if message_id else send(chat, text, rows))


def assign_semesters(chat: str, message_id: int, course_id: int, add: bool = False) -> None:
    state = state_mod.load()
    plan = studyplan.load_plan(state)
    course = next((c for c in moodle.my_courses() if c["id"] == course_id), {"id": course_id})
    kind = "mas" if add else "ms"
    rows = [[(studyplan.semester_folder(sem["number"]), f"{kind}:{course_id}:{sem['number']}") for sem in plan]]
    if not add:
        rows += [[(t("ui_map_add"), f"ma:{course_id}"), (t("ui_map_rename"), f"mf:{course_id}")],
                 [(t("ui_map_auto"), f"mr:{course_id}"), (t("ui_map_none"), f"mn:{course_id}")]]
    rows.append([(t("ui_back"), "ml")])
    text = t("ui_map_pick_sem_add" if add else "ui_map_pick_sem", course=esc(course_name(course_id)))
    edit(chat, message_id, f"{text}\n<i>{course_facts(course, state)}</i>", rows)


def assign_subjects(chat: str, message_id: int, course_id: int, number: int, add: bool = False) -> None:
    plan = studyplan.load_plan(state_mod.load())
    sem = next(x for x in plan if x["number"] == number)
    options, seen_modules = [], set()
    for subject in sem["subjects"]:
        if subject["elective"]:
            if subject["module"] not in seen_modules:  # the module itself, e.g. for a course from elsewhere
                seen_modules.add(subject["module"])
                options.append(("🎓 " + studyplan.readable(subject["module"]),
                                studyplan.subject_key(sem, studyplan.module_entry(subject))))
            label = "   ↳ " + studyplan.readable(subject["name"]) + (f" #{subject['card']}" if subject["card"] else "")
        else:
            label = studyplan.readable(subject["name"])
        options.append((label, studyplan.subject_key(sem, subject)))
    STATE["map_opts"] = [key for _, key in options]
    kind = "mka" if add else "mk"
    rows = [[(label, f"{kind}:{course_id}:{i}")] for i, (label, _) in enumerate(options[:60])]
    rows.append([(t("ui_back"), f"mc:{course_id}")])
    edit(chat, message_id, t("ui_map_pick_subject", course=esc(course_name(course_id)),
                             semester=esc(studyplan.semester_folder(number))), rows)


def save_assignment(chat: str, message_id: int, course_id: int, value: str | None, add: bool = False) -> None:
    def change(state):
        mapping = state.setdefault("course_map", {})
        current = mapping.get(str(course_id))
        if value is None:
            mapping.pop(str(course_id), None)
        elif add and current and current != "none":  # one course for several semesters
            keys = current if isinstance(current, list) else [current]
            mapping[str(course_id)] = keys + [value] if value not in keys else keys
        else:
            mapping[str(course_id)] = value

    if save_state(chat, change):
        show_assign(chat, message_id)
        send(chat, t("ui_map_saved"))


def ask_folder_name(chat: str, message_id: int, course_id: int) -> None:
    state = state_mod.load()
    plan = studyplan.load_plan(state)
    a = studyplan.assign_courses([{"id": course_id, "fullname": course_name(course_id)}], plan,
                                 config.load_courses_config(), state)[course_id]
    chosen = (state.get("course_map") or {}).get(str(course_id))
    key = chosen[0] if isinstance(chosen, list) else a["key"]
    if not key:
        edit(chat, message_id, t("ui_map_rename_first"), [[(t("ui_back"), f"mc:{course_id}")]])
        return
    STATE["await"], STATE["rename_key"] = "folder_name", key
    current = studyplan.subject_folder(key, (studyplan.find_by_key(plan, key) or ({}, {"name": "?"}))[1]["name"], state)
    edit(chat, message_id, t("ui_map_rename_prompt", current=esc(current)), [[(t("ui_cancel"), "x")]])


# --- your own subject card links (subjects outside the catalogue) ------------------------------------

def show_cards(chat: str) -> None:
    if not studyplan.plan_url():
        send(chat, t("plan_none"))
        return
    state = state_mod.load()
    plan = studyplan.load_plan(state)
    needed = studyplan.cards_needed(plan, moodle.my_courses(), config.load_courses_config(), state)
    if not needed:
        send(chat, t("ui_card_none"))
        return
    STATE["card_keys"] = [key for key, _, _ in needed]
    custom = state.get("custom_cards") or {}
    rows = [[(("🔗 " if key in custom else "📄✗ ") + label, f"ck:{i}")] for i, (key, label, _) in enumerate(needed[:30])]
    send(chat, t("ui_card_pick"), rows + [[(t("ui_cancel"), "x")]])


def ask_card_link(chat: str, message_id: int, index: int) -> None:
    STATE["await"], STATE["card_key"] = "card_link", STATE["card_keys"][index]
    edit(chat, message_id, t("ui_card_prompt"), [[(t("ui_cancel"), "x")]])


def save_card_link(chat: str, url: str) -> None:
    key = STATE.pop("card_key", None)
    if not key or not re.match(r"https?://", url):
        send(chat, t("ui_card_bad"))
        return
    if url.strip() == "-":
        save_state(chat, lambda state: (state.get("custom_cards") or {}).pop(key, None))
        send(chat, t("ui_card_removed"))
        return
    resp = requests.get(url, timeout=30, headers=studyplan.HEADERS)
    resp.raise_for_status()
    if resp.content.startswith(b"%PDF"):
        ext = ".pdf"
    elif "html" in resp.headers.get("Content-Type", ""):
        ext = ".html"
    else:
        send(chat, t("ui_card_bad"))
        return
    if save_state(chat, lambda state: state.setdefault("custom_cards", {}).__setitem__(key, {"url": url, "ext": ext})):
        send(chat, t("ui_card_saved", kind=ext[1:].upper(), size=assignments.human_size(len(resp.content))))


# --- the last errors in full -------------------------------------------------------------------

def error_lines(state: dict, prefix: str = "", tail: int = 1500) -> list[str]:
    run = state.get("last_run") or {}
    when = datetime.fromtimestamp(run["end"]).strftime("%d.%m %H:%M") if run.get("end") else "?"
    lines = [(f"<b>{esc(prefix.removesuffix(' · '))}</b> · " if prefix else "") + t("ui_err_title", when=when)]
    lines += [f"{'✅' if code == 0 else '⏭' if code == 2 else '❌'} {esc(name)}: {esc(result)}"
              for name, result, code in run.get("steps", [])]
    errors = state.get("last_errors") or {}
    for name, output in errors.items():
        lines += ["", f"<b>{esc(name)}</b>", f"<pre>{esc(output[-tail:])}</pre>"]
    if not errors:
        lines += ["", t("ui_err_none")]
    return lines


def show_errors(chat: str) -> None:
    """The last run step by step - here and on OTHER_SITES (shorter output, so it all fits)."""
    blocks, notes = sites.each(lambda i, prefix: [error_lines(state_mod.load(), prefix, 1500 if not i else 700)])
    send(chat, "\n\n".join(["\n".join(lines) for lines in blocks] + notes))


# --- old copies left next to moved files -----------------------------------------------------------

def show_cleanup(chat: str) -> None:
    send(chat, t("ui_cu_searching"))
    found = storage.find_stale()
    STATE["cleanup"] = found
    local, remote, dups = found["local"], found["remote"] or [], found.get("duplicates", [])
    moved, missing = found.get("misplaced", []), found.get("missing", [])
    if not local and not remote and not dups and not moved and not missing:
        send(chat, t("ui_cu_none"))
        return
    lines = [t("ui_cu_found", local=len(local), remote=len(remote) if found["remote"] is not None else "–")]
    if dups:
        lines.append(t("ui_cu_duplicates", n=len(dups)))
        lines += [f"• 📁 {esc(p)}" for p in dups[:8]]
    if moved or missing:
        lines.append(t("ui_cu_misplaced", moved=len(moved), missing=len(missing)))
        lines += [f"• {esc(m['from'])} → {esc(m['to'])}" for m in moved[:6]]
    lines += [f"• {esc(p)}" for p in (remote or local)[:8]]
    total = len(local) + len(remote) + len(dups) + len(moved) + len(missing)
    send(chat, "\n".join(lines), [[(t("ui_cu_fix", n=total), "cu!"), (t("ui_cancel"), "x")]])


def show_sync(chat: str) -> None:
    rows = [[(t("ui_sync_all"), "sy*"), (t("ui_sync_pick"), "syl")]]
    n_hidden = len(moodle.my_courses()) - len(courseprefs.active(moodle.my_courses()))
    if n_hidden:  # never synced by the timer: fetch their files once, on request
        rows.append([(t("ui_sync_hidden", n=n_hidden), "syh")])
    send(chat, t("ui_sync_title"), rows + [[(t("ui_cancel"), "x")]])


def pick_sync_course(chat: str, message_id: int) -> None:
    from .files import course_display_name

    cfg = config.load_courses_config()
    saved = courseprefs.load()
    courses = sorted(moodle.my_courses(), key=lambda c: (courseprefs.is_hidden(c, saved),  # hidden ones last
                                                         course_display_name(c["fullname"], cfg).casefold()))
    STATE["sync_names"] = {c["id"]: course_display_name(c["fullname"], cfg) for c in courses}
    rows = [[(("🙈 " if courseprefs.is_hidden(c, saved) else "") + STATE["sync_names"][c["id"]], f"syc:{c['id']}")]
            for c in courses]
    edit(chat, message_id, t("ui_sync_pick_title"), rows + [[(t("ui_cancel"), "x")]])


def run_sync(chat: str, message_id: int, course_ids: list[int] | None, name: str = "") -> None:
    """Everything (like the timer), or some courses: their files, then the upload of what's new."""
    from .runner import SingleInstance

    if course_ids is None:
        from .telegram_bot import cmd_sync

        edit(chat, message_id, "⏳ " + esc(t("bot_sync_started")))
        edit(chat, message_id, cmd_sync(chat, announce=False))
        return
    if not course_ids:
        edit(chat, message_id, t("ui_expired"))
        return
    name = name or (STATE.get("sync_names") or {}).get(course_ids[0], str(course_ids[0]))
    with SingleInstance() as lock:  # not next to a scheduled sync
        if not lock.acquired:
            edit(chat, message_id, "⏳ " + esc(t("bot_sync_busy")))
            return
        edit(chat, message_id, t("ui_sync_course_started", course=esc(name)))
        dl = cli("download", *[arg for cid in course_ids for arg in ("--course", str(cid))])
        from . import ai
        from .ai import config as ai_config

        if ai_config.is_enabled():
            try:
                ai.run_sync_step(poll_telegram=False)
            except Exception as e:
                print(f"[ai] single-course sync step failed: {notify._redact(str(e))}")
        steps = [dl, cli("upload")]
    ok = all(p.returncode == 0 for p in steps)
    tail = "\n".join(line for line in steps[0].stdout.strip().splitlines()[-6:])
    edit(chat, message_id, ("✅ " if ok else "❌ ") + t("ui_sync_course_done", course=esc(name))
         + (f"\n<pre>{esc(tail)}</pre>" if tail else ""))


# --- pausing a site ------------------------------------------------------------------------------

def pause_text(until: float) -> str:
    return t("ui_pause_until", when=f"{datetime.fromtimestamp(until):%d.%m %H:%M}") if until else \
        t("ui_pause_indefinitely")


def show_pause(chat: str, message_id: int | None = None) -> None:
    lines, rows = [t("ui_pause_title")], []
    for i, site in enumerate(sites.sites()):
        name = sites.label(site)
        if not site.is_dir():
            lines.append(t("ui_pause_missing", site=esc(site)))
            continue
        until = pause.paused_until(site)
        if until is None:
            lines.append(t("ui_pause_running", site=esc(name)))
            rows.append([(t("ui_pause_day", site=name), f"pz:{i}:1"), (t("ui_pause_week"), f"pz:{i}:7"),
                         (t("ui_pause_indefinitely"), f"pz:{i}:0")])
        else:
            lines.append(t("ui_pause_paused", site=esc(name), when=pause_text(until)))
            rows.append([(t("ui_pause_resume", site=name), f"pr:{i}")])
    text = "\n".join(lines)
    (edit(chat, message_id, text, rows) if message_id else send(chat, text, rows))


def set_pause(chat: str, message_id: int, index: int, days: int | None) -> None:
    """days None = resume."""
    site = sites.sites()[index]
    if days is None:
        pause.resume(site)
    else:
        pause.pause(site, days)
    show_pause(chat, message_id)


# --- notification settings (.env) ----------------------------------------------------------------

SETTING_KINDS = ["FILES", "REMINDERS", "DEADLINES", "ANNOUNCEMENTS", "GRADES", "SUMMARY", "ERRORS"]
QUIET_CHOICES = ["", "22-7", "23-7", "0-7"]
REMIND_CHOICES = ["24,3", "48,24,3", "24", "3", "0"]


def next_choice(choices: list[str], current: str) -> str:
    current = current.replace(" ", "")
    return choices[(choices.index(current) + 1) % len(choices)] if current in choices else choices[0]


def show_settings(chat: str, message_id: int | None = None, index: int = 0) -> None:
    """One site's notification settings: a tap toggles or moves to the next choice and saves .env."""
    all_sites = sites.sites()
    site = all_sites[index]
    with sites.use(site):
        on = {kind: config.env_bool(f"NOTIFY_{kind}", True) for kind in SETTING_KINDS}
        quiet, remind = config.env("QUIET_HOURS"), config.env("REMIND_HOURS", "24,3")
        autosend = config.env_bool("AUTOSEND_FILES", False)
    toggles = [(("✅ " if on[kind] else "🔕 ") + t(f"ui_set_{kind.lower()}"), f"stt:{index}:{kind}")
               for kind in SETTING_KINDS]
    rows = [toggles[i:i + 2] for i in range(0, len(toggles), 2)]
    rows.append([(t("ui_set_quiet", value=quiet or t("ui_set_off")), f"stq:{index}")])
    rows.append([(t("ui_set_remind", value=remind if remind not in ("", "0") else t("ui_set_off")), f"str:{index}")])
    rows.append([(t("ui_set_autosend_all" if autosend else "ui_set_autosend_some"), f"sta:{index}")])
    if len(all_sites) > 1:
        rows.append([(("• " if i == index else "") + sites.label(s), f"sts:{i}") for i, s in enumerate(all_sites)
                     if s.is_dir()])
    rows.append([(t("ui_cp_list_button"), "stc"), (t("ui_hub_back"), "h")])
    text = t("ui_set_title", site=esc(sites.label(site)))
    (edit(chat, message_id, text, rows) if message_id else send(chat, text, rows))


def change_setting(chat: str, message_id: int, index: int, action: str, kind: str = "") -> None:
    with sites.use(sites.sites()[index]):
        if action == "toggle" and kind in SETTING_KINDS:
            key = f"NOTIFY_{kind}"
            config.set_env_var(key, "0" if config.env_bool(key, True) else "1")
        elif action == "quiet":
            config.set_env_var("QUIET_HOURS", next_choice(QUIET_CHOICES, config.env("QUIET_HOURS")))
        elif action == "remind":
            config.set_env_var("REMIND_HOURS", next_choice(REMIND_CHOICES, config.env("REMIND_HOURS", "24,3")))
        elif action == "autosend":
            config.set_env_var("AUTOSEND_FILES", "0" if config.env_bool("AUTOSEND_FILES", False) else "1")
    show_settings(chat, message_id, index)


# --- per-course settings (courseprefs.py) ---------------------------------------------------------

LOUD_KINDS = [kind for kind in courseprefs.KINDS if kind not in courseprefs.OFF_BY_DEFAULT]


def course_icon(off: set) -> str:
    quiet = off & set(LOUD_KINDS)  # 📨 off is the default, not "muted"
    return "🔕" if len(quiet) == len(LOUD_KINDS) else "🔉" if quiet else "🔔"


def show_course_prefs_list(chat: str, message_id: int | None = None) -> None:
    """Every course of every site with how much of it is muted; tap one to change it."""
    from .files import course_display_name

    def collect(i, prefix):
        cfg = config.load_courses_config()
        courses = courseprefs.active(moodle.my_courses())  # a hidden course has nothing to set
        off = courseprefs.muted(courses, cfg)
        return [[(f"{course_icon(off.get(c['id'], set()))} {prefix}{course_display_name(c['fullname'], cfg)}",
                  f"cp:{course_ref(i, c['id'])}:s")] for c in courses]

    rows, notes = sites.each(collect)
    rows.append([(t("ui_back"), "sts:0")])
    text = "\n\n".join([t("ui_cp_list"), *notes])
    (edit(chat, message_id, text, rows) if message_id else send(chat, text, rows))


def find_course(course_id: int) -> dict:
    """The course as Moodle lists it (its full name decides courses.json -> "mute"); a course you left: its id."""
    return next((c for c in moodle.my_courses() if c["id"] == course_id), {"id": course_id, "fullname": ""})


def show_course_prefs(chat: str, message_id: int, ref: str, origin: str, note: str = "") -> None:
    """One course: a toggle per kind (courseprefs.KINDS). origin "c" = opened from /courses, "s" = from the list."""
    site, course_id = parse_ref(ref)
    with sites.use(site):
        course = find_course(course_id)
        off = courseprefs.muted([course]).get(course_id, set())
        hidden = courseprefs.is_hidden(course)
        name = course_name(course_id)
        everywhere = courseprefs.globally_off()
    toggles = [(("🔕 " if kind in off else "✅ ") + t(f"ui_cp_{kind}"), f"cpt:{ref}:{origin}:{kind}")
               for kind in courseprefs.KINDS]
    rows = [toggles[i:i + 2] for i in range(0, len(toggles), 2)]
    all_off = set(LOUD_KINDS) <= off
    rows.append([(t("ui_cp_all_on" if all_off else "ui_cp_all_off"), f"cpa:{ref}:{origin}:{0 if all_off else 1}")])
    rows.append([(t("ui_back"), f"c:{ref}" if origin == "c" else "stc")])
    text = (note + "\n\n" if note else "") + t("ui_cp_title", course=esc(name))
    if hidden:
        text += "\n\n" + t("ui_cp_hidden_note")
    if everywhere:
        text += "\n\n" + t("ui_cp_global_off", kinds=esc(", ".join(t(f"ui_cp_{k}") for k in courseprefs.KINDS
                                                                    if k in everywhere)))
    edit(chat, message_id, text, rows)


def switch_course_prefs(chat: str, message_id: int, ref: str, origin: str, kinds: list[str], on: bool | None) -> None:
    """on None = flip the one kind; True/False = set every kind given."""
    site, course_id = parse_ref(ref)
    with sites.use(site):
        course = find_course(course_id)
        if on is None:
            on = kinds[0] in courseprefs.muted([course]).get(course_id, set())
        courseprefs.switch(course, kinds, on)
    note = ""
    if {"calendar", "classes"} & set(kinds):
        edit(chat, message_id, "⏳ " + t("ui_cal_applying"))
        note = apply_calendar(site)
    show_course_prefs(chat, message_id, ref, origin, note)


def quick_mute(chat: str, course_id: int, key: str, kind: str) -> None:
    """🔕 under a notification - the notification may come from another site (OTHER_SITES)."""
    index = next((i for i, site in enumerate(sites.sites()) if courseprefs.site_key(site) == key), None)
    if index is None or kind not in courseprefs.KINDS:
        send(chat, t("ui_expired"))
        return
    with sites.use(sites.sites()[index]):
        courseprefs.switch(find_course(course_id), [kind], False)
        name = course_name(course_id)
    send(chat, t("ui_cp_muted", kind=esc(t(f"ui_cp_{kind}")), course=esc(name)),
         [[(t("ui_cp_open"), f"cp:{course_ref(index, course_id)}:s")]])


# --- /menu: everything as tiles ------------------------------------------------------------------

HUB = {  # group -> rows of tiles; a tile that is itself a key here opens that group
    "": [["deadlines", "new", "grades"], ["courses", "today", "search"], ["submit", "forum", "attendance"],
         ["studies", "settings", "service", "ai"]],
    "studies": [["plan", "electives"], ["assign", "card"]],
    "service": [["status", "errors"], ["sync", "pause"], ["cleanup", "update"]],
}


def hub_tiles(group: str) -> list:
    hidden = set()
    if not actions_enabled():
        hidden |= {"submit", "forum"}  # they'd only explain how to switch MOODLE_ACTIONS on (/help lists them)
    if not studyplan.plan_url():
        hidden.add("studies")
    rows = [[(t(f"ui_hub_{name}"), f"hg:{name}" if name in HUB else f"h:{name}") for name in row if name not in hidden]
            for row in HUB[group]]
    if group:
        rows.append([(t("ui_hub_back"), "h")])
    return rows


def show_hub(chat: str, message_id: int | None = None, group: str = "") -> None:
    group = group if group in HUB else ""
    text = t(f"ui_hub_{group}_title" if group else "ui_hub_title")
    rows = hub_tiles(group)
    (edit(chat, message_id, text, rows) if message_id else send(chat, text, rows))


def hub_action(chat: str, message_id: int, name: str) -> None:
    """A tile: answers replace the menu (with ↩️ back), screens open in it, conversations start below it."""
    from . import telegram_bot

    answers = {"deadlines": telegram_bot.cmd_deadlines, "new": telegram_bot.cmd_new, "grades": telegram_bot.cmd_grades,
               "status": telegram_bot.cmd_status, "plan": telegram_bot.cmd_plan}
    screens = {"courses": show_courses, "today": lambda c, m: show_day(c, 0, m), "settings": show_settings,
               "pause": show_pause, "electives": show_electives, "assign": show_assign, "ai": show_ai_menu}
    conversations = {"submit": explain_submit, "forum": start_forum, "attendance": start_attendance,
                     "card": show_cards, "errors": show_errors, "sync": show_sync, "cleanup": show_cleanup}
    STATE.clear()
    if name in answers:
        edit(chat, message_id, "⏳")
        edit(chat, message_id, answers[name](chat), [[(t("ui_hub_back"), "h")]])
    elif name in screens:
        screens[name](chat, message_id)
    elif name in conversations:
        conversations[name](chat)
    elif name == "search":
        STATE["await"] = "search"
        edit(chat, message_id, t("ui_hub_search_prompt"), [[(t("ui_hub_back"), "h")]])
    elif name == "update":  # installs code and restarts the bot: never on a single tap
        edit(chat, message_id, t("ui_hub_update_title", version=__version__),
             [[(t("ui_hub_update_install"), "upd!")], [(t("ui_hub_update_rollback"), "rbk!")],
              [(t("ui_hub_back"), "hg:service")]])
    else:
        edit(chat, message_id, t("ui_expired"))


def cli(*args: str, site: Path | None = None):
    """python -m moodle_sync ...; site: run it against another site's data folder (OTHER_SITES)."""
    import os
    import subprocess
    import sys

    env = {**os.environ, "MOODLE_SYNC_DATA_DIR": str(site)} if site and site != config.DATA_DIR else None
    return subprocess.run([sys.executable, "-m", "moodle_sync", *args], cwd=config.PROJECT_DIR, env=env,
                          capture_output=True, text=True, encoding="utf-8", errors="replace")


def apply_calendar(site: Path) -> str:
    """A course left or joined the calendar: sync that site's Google calendar now, not at the next timer run.
    Returns a line for the screen ("" without a Google calendar)."""
    from .runner import SingleInstance

    with sites.use(site):
        if not calendar_sync.status()[0]:
            return ""
        with SingleInstance() as lock:  # the lock of that site
            if not lock.acquired:
                return t("ui_cal_later")
            proc = cli("calendar", site=site)
    if proc.returncode == 0:
        return t("ui_cal_applied")
    return t("ui_cal_failed") + f"\n<pre>{esc(moodle.redact(proc.stdout[-300:]))}</pre>"


def do_cleanup(chat: str, message_id: int) -> None:
    from .runner import SingleInstance

    found = STATE.pop("cleanup", None)
    if not found:
        edit(chat, message_id, t("ui_expired"))
        return
    with SingleInstance() as lock:
        if not lock.acquired:
            edit(chat, message_id, "⏳ " + esc(t("bot_sync_busy")))
            return
        edit(chat, message_id, t("ui_cu_working"))
        n, ok = storage.remove_stale(found)
    edit(chat, message_id, t("ui_cu_done", n=n) + ("" if ok else "\n" + t("cleanup_failed")))


# --- "download" buttons under the new-files notification ------------------------------------------

TELEGRAM_UPLOAD_MB = notify.TELEGRAM_UPLOAD_MB


def local_file(path: str) -> tuple[Path | None, str | None]:
    """(file to send, temporary folder to remove afterwards): the local copy, or one fetched from the cloud."""
    root = config.download_dir()
    src = (root / path).resolve()
    if not src.is_relative_to(root):  # the path comes from state.json, but never leave DOWNLOAD_DIR
        return None, None
    if src.is_file():
        return src, None
    if not config.rclone_remote():
        return None, None
    tmp = tempfile.mkdtemp(prefix="moodle-sync-")
    dest = Path(tmp) / src.name
    if storage.rclone("copyto", storage.target(path), str(dest), quiet=True) == 0 and dest.is_file():
        return dest, tmp
    shutil.rmtree(tmp, ignore_errors=True)
    return None, None


def send_document(chat: str, path: Path, caption: str) -> bool:
    return notify.send_telegram_document(path, caption, chat)


def send_downloaded(chat: str, path: str, prefix: str = "") -> None:
    from .files import course_of_path

    name = path.rsplit("/", 1)[-1]
    api("sendChatAction", chat_id=chat, action="upload_document")
    src, tmp = local_file(path)
    try:
        if src is None:
            send(chat, t("ui_dl_missing", name=esc(name)))
        elif src.stat().st_size > TELEGRAM_UPLOAD_MB * 1024 * 1024:
            link = coursebrowse.drive_links().get(path.casefold())
            send(chat, t("ui_dl_too_big", name=esc(name), mb=src.stat().st_size / 1024 / 1024),
                 [[(t("ui_dl_open_drive"), link)]] if link else None)
        elif not send_document(chat, src, f"📘 {esc(prefix + course_of_path(path))}"):
            send(chat, t("ui_dl_failed", name=esc(name)))
    finally:
        if tmp:
            shutil.rmtree(tmp, ignore_errors=True)


def send_new_files(chat: str, token: str, batch: bool) -> None:
    """
    dl:<file> - one file, dla:<batch> - every file of one notification (files.download_buttons).
    The button may come from another site's notification (OTHER_SITES): every site is searched.
    """
    from .files import find_by_token

    def collect(i, prefix):
        state = state_mod.load()
        downloaded = state.get("downloaded", {})
        ids = state.get("file_batches", {}).get(token, []) if batch else [find_by_token(token, downloaded)]
        return [(i, prefix, path) for path in ((downloaded.get(fid) or {}).get("path") for fid in ids if fid)
                if path]

    found, notes = sites.each(collect)
    if not found:
        send(chat, "\n\n".join([t("ui_dl_gone"), *notes]))
    for i, prefix, path in found:
        with sites.use(sites.sites()[i]):
            send_downloaded(chat, path, prefix)


SEARCH_SHOWN, SEARCH_BUTTONS = 15, 8


def search_files(chat: str, args: list[str]) -> None:
    from .files import course_of_path, file_token

    words = [normalize_for_matching(w) for w in args if w.strip()]
    if not words:
        send(chat, t("ui_search_help"))
        return

    def collect(i, prefix):
        newest = {}  # path -> entry: older revisions of a file point to the same path
        for fid, e in state_mod.load().get("downloaded", {}).items():
            path = e.get("path")
            if path and all(w in normalize_for_matching(path) for w in words):
                if path not in newest or e.get("ts", 0) > newest[path][0]:
                    newest[path] = (e.get("ts", 0), fid)
        return [(ts, prefix + course_of_path(path), path.rsplit("/", 1)[-1], file_token(fid))
                for path, (ts, fid) in newest.items()]

    found, notes = sites.each(collect)
    query = esc(" ".join(args))
    if not found:
        send(chat, "\n\n".join([t("ui_search_none", query=query), *notes]))
        return
    found.sort(key=lambda item: item[0], reverse=True)  # newest first
    lines = [t("ui_search_found", n=len(found), query=query)]
    lines += [f"• <b>{esc(course)}</b>: {esc(name)}" for _, course, name, _ in found[:SEARCH_SHOWN]]
    if len(found) > SEARCH_SHOWN:
        lines.append(f"… (+{len(found) - SEARCH_SHOWN})")
    rows = [[("⬇️ " + name, f"dl:{token}")] for _, _, name, token in found[:SEARCH_BUTTONS]]
    send(chat, "\n".join(lines + notes), rows)


# --- text replies and buttons ------------------------------------------------------------------

def on_text(msg: dict, chat: str) -> bool:
    """Free text: an AI card reply, an attendance link, or the answer the bot is waiting for. True if handled."""
    if msg.get("reply_to_message"):
        from .ai import telegram as ai_tg

        if ai_tg.handle_reply(msg, chat):
            return True
    text = msg["text"].strip()
    link = attendance.parse_link(text)
    if link:
        open_attendance(chat, link["url"], link["qrpass"])
        return True
    waiting = STATE.get("await")
    if waiting == "forum_subject":
        STATE["subject"], STATE["await"] = text[:200], "forum_message"
        send(chat, t("ui_forum_message"), [[(t("ui_cancel"), "x")]])
    elif waiting == "forum_message":
        STATE["message"], STATE["await"] = text, None
        preview = f"<b>{esc(STATE['subject'])}</b>\n{esc(text)}"
        send(chat, t("ui_forum_preview") + "\n\n" + preview, [[(t("ui_send"), "fp"), (t("ui_cancel"), "x")]])
    elif waiting == "folder_name":
        key = STATE.pop("rename_key", None)
        STATE["await"] = None

        def change(state):
            names = state.setdefault("folder_names", {})
            if text in (".", "-"):
                names.pop(key, None)
            else:
                names[key] = text[:80]

        if key and save_state(chat, change):
            send(chat, t("ui_map_saved"))
    elif waiting == "card_link":
        STATE["await"] = None
        save_card_link(chat, text)
    elif waiting == "search":
        STATE["await"] = None
        search_files(chat, text.split())
    elif waiting == "att_password":
        try:  # the password doesn't stay in the chat
            api("deleteMessage", chat_id=chat, message_id=msg["message_id"])
        except requests.RequestException:
            pass
        STATE["password"], STATE["await"] = text, None
        confirm_attendance(chat, None)
    else:
        return False
    return True


def on_callback(cq: dict, chat: str) -> None:
    data = cq.get("data", "")
    message_id = cq.get("message", {}).get("message_id")
    try:
        api("answerCallbackQuery", callback_query_id=cq["id"])
    except requests.RequestException:
        pass
    kind, _, rest = data.partition(":")
    try:
        if kind == "ai":
            from .ai import telegram as ai_tg

            ai_tg.handle_callback(cq, chat, answer_callback=False)
            return
        if kind == "aim":
            handle_ai_menu_callback(chat, message_id, rest)
            return
        if data == "x":
            STATE.clear()
            edit(chat, message_id, t("ui_cancelled"))
        elif data == "cl":
            show_courses(chat, message_id)
        elif data == "ch":
            show_hidden_courses(chat, message_id)
        elif kind == "hd":
            ref, hide = rest.rsplit(":", 1)
            set_course_hidden(chat, message_id, ref, hide == "1")
        elif data == "sy*":
            run_sync(chat, message_id, None)
        elif data == "syl":
            pick_sync_course(chat, message_id)
        elif kind == "syc":
            run_sync(chat, message_id, [int(rest)])
        elif data == "syh":
            hidden = [c["id"] for c in moodle.my_courses() if courseprefs.is_hidden(c)]
            run_sync(chat, message_id, hidden, t("ui_sync_hidden_name", n=len(hidden)))
        elif kind == "c":
            show_sections(chat, message_id, rest)
        elif kind == "s":
            ref, index = rest.rsplit(":", 1)
            show_section(chat, message_id, ref, int(index))
        elif kind == "d":
            show_day(chat, max(0, int(rest)), message_id)
        elif kind == "sa" and STATE.get("assigns") and STATE.get("file"):
            check_and_confirm(chat, STATE["assigns"][int(rest)])
        elif data == "sok":
            do_submit(chat, message_id)
        elif data == "sg":
            do_submit_grading(chat, message_id)
        elif kind == "fc":
            show_forums(chat, message_id, int(rest))
        elif kind == "ff":
            pick_forum(chat, message_id, int(rest))
        elif data == "fp":
            post_forum(chat, message_id)
        elif kind == "at" and STATE.get("sessions"):
            session = STATE["sessions"][int(rest)]
            open_attendance(chat, session["url"])
        elif kind == "as":
            choose_status(chat, message_id, rest)
        elif data == "ao":
            do_attendance(chat, message_id)
        elif kind == "elt" and STATE.get("el_modules"):
            i, j = (int(x) for x in rest.split(":"))
            toggle_elective(chat, message_id, i, STATE["el_modules"][i]["options"][j]["id"])
        elif kind == "elx" and STATE.get("el_modules"):
            toggle_elective(chat, message_id, int(rest), studyplan.EXTERNAL)
        elif kind == "elr" and STATE.get("el_modules"):
            rename_module(chat, message_id, int(rest))
        elif kind == "elm" and STATE.get("el_modules"):
            show_module(chat, message_id, int(rest))
        elif kind == "elp" and STATE.get("el_modules"):
            i, page = rest.split(":")
            show_module(chat, message_id, int(i), int(page))
        elif data == "elb":
            show_electives(chat, message_id)
        elif data == "ml":
            show_assign(chat, message_id)
        elif kind == "mc":
            assign_semesters(chat, message_id, int(rest))
        elif kind == "ma":
            assign_semesters(chat, message_id, int(rest), add=True)
        elif kind in ("ms", "mas"):
            course, number = rest.split(":")
            assign_subjects(chat, message_id, int(course), int(number), add=kind == "mas")
        elif kind in ("mk", "mka") and STATE.get("map_opts"):
            course, index = rest.split(":")
            save_assignment(chat, message_id, int(course), STATE["map_opts"][int(index)], add=kind == "mka")
        elif kind == "mf":
            ask_folder_name(chat, message_id, int(rest))
        elif kind == "ck" and STATE.get("card_keys"):
            ask_card_link(chat, message_id, int(rest))
        elif kind == "mr":
            save_assignment(chat, message_id, int(rest), None)
        elif kind == "mn":
            save_assignment(chat, message_id, int(rest), "none")
        elif kind == "els" and STATE.get("el_modules"):
            save_elective(chat, message_id, int(rest))
        elif data == "cu!":
            do_cleanup(chat, message_id)
        elif kind == "sts":
            show_settings(chat, message_id, int(rest))
        elif kind == "stt":
            index, setting = rest.split(":")
            change_setting(chat, message_id, int(index), "toggle", setting)
        elif kind == "stq":
            change_setting(chat, message_id, int(rest), "quiet")
        elif kind == "str":
            change_setting(chat, message_id, int(rest), "remind")
        elif kind == "sta":
            change_setting(chat, message_id, int(rest), "autosend")
        elif kind == "pz":
            index, days = rest.split(":")
            set_pause(chat, message_id, int(index), int(days))
        elif kind == "pr":
            set_pause(chat, message_id, int(rest), None)
        elif kind in ("dl", "dla"):
            send_new_files(chat, rest, batch=kind == "dla")
        elif data == "h":
            STATE.clear()
            MENU["open"] = True
            show_hub(chat, message_id)
        elif data in ("upd!", "rbk!"):
            from . import telegram_bot

            edit(chat, message_id, "⏳")  # then the bot process restarts (telegram_bot.run)
            edit(chat, message_id, (telegram_bot.cmd_update if data == "upd!" else telegram_bot.cmd_rollback)(chat))
        elif kind == "hg":
            show_hub(chat, message_id, rest)
        elif kind == "h":
            hub_action(chat, message_id, rest)
        elif data == "stc":
            show_course_prefs_list(chat, message_id)
        elif kind == "cp":
            ref, origin = rest.rsplit(":", 1)
            show_course_prefs(chat, message_id, ref, origin)
        elif kind == "cpt":
            ref, origin, pref = rest.split(":")
            if pref in courseprefs.KINDS:
                switch_course_prefs(chat, message_id, ref, origin, [pref], None)
        elif kind == "cpa":
            ref, origin, mute = rest.split(":")
            # "everything on" leaves 📨 alone: whole files in the chat only when you ask for them
            switch_course_prefs(chat, message_id, ref, origin, LOUD_KINDS if mute == "0" else courseprefs.KINDS,
                                mute == "0")
        elif kind == "cpq":
            course, key, pref = rest.split(":")
            quick_mute(chat, int(course), key, pref)
        else:
            edit(chat, message_id, t("ui_expired"))
    except attendance.NotAvailable as e:
        send(chat, not_available(e))
    except Exception as e:  # a button must never crash the bot
        fail(chat, e)


def not_available(e: Exception) -> str:
    return t("ui_att_autologin_wait") if str(e) == "autologin_wait" else t("ui_att_no_private")
