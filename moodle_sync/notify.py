"""
Notifications - sent to EVERY configured channel (all optional, combine freely):

    Telegram   TELEGRAM_BOT_TOKEN + TELEGRAM_CHAT_ID   (also supports commands - see telegram_bot.py)
    Discord    DISCORD_WEBHOOK_URL                     (channel webhook, notifications only)
    ntfy       NTFY_TOPIC [+ NTFY_SERVER]              (push app, no account needed)
    e-mail     SMTP_HOST, SMTP_USER, SMTP_PASSWORD [+ SMTP_PORT, EMAIL_TO, EMAIL_FROM]

Each kind can be switched off: NOTIFY_FILES, NOTIFY_DEADLINES, NOTIFY_REMINDERS,
NOTIFY_ANNOUNCEMENTS, NOTIFY_GRADES, NOTIFY_ERRORS, NOTIFY_SUMMARY (=0).
NOTIFY_LABEL=1 puts [SITE_LABEL] in front of every title (two sites in one chat).
QUIET_HOURS=23-7: in those hours notifications still arrive at once, but without a sound
(Telegram: silent message, ntfy: low priority).

A notification failure must never break the sync - errors are only printed.
Setup guide: docs/*/notifications.md
"""

import html
import re
import smtplib
import ssl
from datetime import datetime
from email.message import EmailMessage

import requests

from . import config

KIND_EMOJI = {
    "files": "📚", "deadlines": "📅", "reminders": "⏰", "announcements": "📢", "grades": "🎓",
    "errors": "🚨", "summary": "✅", "test": "🔔",
}
KIND_TAGS = {  # ntfy shows these as emoji
    "files": "books", "deadlines": "date", "reminders": "alarm_clock", "announcements": "loudspeaker",
    "grades": "mortar_board", "errors": "rotating_light", "summary": "white_check_mark", "test": "bell",
}
TELEGRAM_LIMIT = 4096
TELEGRAM_UPLOAD_MB = 50  # the most a bot may send
DISCORD_LIMIT = 2000


def telegram_api() -> str:
    return f"https://api.telegram.org/bot{config.env('TELEGRAM_BOT_TOKEN')}"


def _redact(text: str) -> str:
    for key in (
        "TELEGRAM_BOT_TOKEN", "DISCORD_WEBHOOK_URL", "SMTP_PASSWORD", "HEALTHCHECK_URL",
        "ANTHROPIC_API_KEY", "GEMINI_API_KEY", "OPENAI_API_KEY", "OPENROUTER_API_KEY", "GROQ_API_KEY", "AI_API_KEY",
    ):
        secret = config.env(key)
        if secret:
            text = text.replace(secret, "***")
    return text


def quiet_now(now: datetime | None = None) -> bool:
    """Inside QUIET_HOURS ("23-7", "22:30-6:45"; empty = never)?"""
    m = re.fullmatch(r"(\d{1,2})(?::(\d{2}))?\s*-\s*(\d{1,2})(?::(\d{2}))?", config.env("QUIET_HOURS"))
    if not m:
        return False
    start, end = int(m[1]) * 60 + int(m[2] or 0), int(m[3]) * 60 + int(m[4] or 0)
    now = now or datetime.now()
    minute = now.hour * 60 + now.minute
    return start <= minute < end if start <= end else minute >= start or minute < end


def channels() -> list[str]:
    """Names of the configured channels."""
    out = []
    if config.env("TELEGRAM_BOT_TOKEN") and config.env("TELEGRAM_CHAT_ID"):
        out.append("telegram")
    if config.env("DISCORD_WEBHOOK_URL"):
        out.append("discord")
    if config.env("NTFY_TOPIC"):
        out.append("ntfy")
    if config.env("SMTP_HOST") and config.env("SMTP_USER"):
        out.append("email")
    return out


# --- channels ------------------------------------------------------------------------------

TG_ROW_CHARS = 42  # a row of buttons on a ~390 pt phone fits this many characters; n buttons share it equally


def label_width(text: str) -> int:
    """Width of a button text in characters: emoji and symbols take two, variation selectors and ZWJ none."""
    return sum(0 if ch in "\ufe0f\u200d" else 2 if ord(ch) >= 0x2300 else 1 for ch in text)


def fits(text: str, n: int) -> bool:
    return label_width(text) <= TG_ROW_CHARS // n - 2


def shorten(text: str, n: int = 1) -> str:
    """Too long for its tile: cut the middle, keep the start (icon, name) and the end (e.g. a count)."""
    if fits(text, n):
        return text
    left = right = len(text) // 2
    while left > 0 or right < len(text):
        if left > len(text) - right:
            left -= 1
        else:
            right += 1
        short = text[:left].rstrip() + "…" + text[right:].lstrip()
        if fits(short, n):
            return short
    return "…"


def fit_rows(rows: list) -> list:
    """A row that doesn't fit on a phone is split into more rows (same order); a single button too long is shortened."""
    out = []
    for row in rows:
        line: list = []
        for button in row:
            if line and not all(fits(text, len(line) + 1) for text, _ in line + [button]):
                out.append(line)
                line = []
            line.append(button)
        if line:
            out.append(line)
    return [[(shorten(text, len(row)), data) for text, data in row] for row in out]


def keyboard(rows: list) -> dict:
    """Rows of (text, callback data) - or (text, https://...) for a button that opens a page - fitted to a phone."""
    return {"inline_keyboard": [[{"text": text, "url": data} if data.startswith("http")
                                 else {"text": text, "callback_data": data[:64]} for text, data in row]
                                for row in fit_rows(rows)]}


def send_telegram_html_id(text: str, chat_id: str | None = None, buttons: list | None = None,
                          silent: bool = False) -> int | None:
    """Send ready HTML (parse_mode=HTML), optionally with buttons. Returns message_id on success, else None."""
    chat_id = chat_id or config.env("TELEGRAM_CHAT_ID")
    if not (config.env("TELEGRAM_BOT_TOKEN") and chat_id):
        return None
    if len(text) > TELEGRAM_LIMIT:
        text = text[: TELEGRAM_LIMIT - 20] + "\n…"
    extra = {"reply_markup": keyboard(buttons)} if buttons else {}
    if silent:
        extra["disable_notification"] = True
    try:
        resp = requests.post(f"{telegram_api()}/sendMessage", timeout=15, json={
            "chat_id": chat_id, "text": text, "parse_mode": "HTML", "disable_web_page_preview": True, **extra,
        })
        if resp.status_code == 400 and "parse" in resp.text:
            # HTML broken (e.g. cut inside a tag or &entity;): deliver it as plain text rather than not at all
            plain = html.unescape(re.sub(r"<[^>]*>?", "", text))
            resp = requests.post(f"{telegram_api()}/sendMessage", timeout=15, json={
                "chat_id": chat_id, "text": plain, "disable_web_page_preview": True, **extra,
            })
        if resp.status_code != 200:
            print(f"[telegram] HTTP {resp.status_code} {resp.text[:200]}")
            return None
        try:
            body = resp.json()
            if isinstance(body, dict) and isinstance(body.get("result"), dict):
                mid = body["result"].get("message_id")
                if mid is not None:
                    return int(mid)
        except (ValueError, TypeError, AttributeError):
            pass
        return 0
    except requests.RequestException as e:
        print(f"[telegram] {_redact(str(e))}")
        return None


def send_telegram_html(text: str, chat_id: str | None = None, buttons: list | None = None,
                       silent: bool = False) -> bool:
    """Send ready HTML (parse_mode=HTML), optionally with buttons (see keyboard). Returns True on success."""
    return send_telegram_html_id(text, chat_id=chat_id, buttons=buttons, silent=silent) is not None


def send_telegram_document(path, caption: str, chat_id: str | None = None, silent: bool = False) -> bool:
    """Send a file as a document (caption is HTML). The sync uses it too (autosend), so it lives here."""
    chat_id = chat_id or config.env("TELEGRAM_CHAT_ID")
    if not (config.env("TELEGRAM_BOT_TOKEN") and chat_id):
        return False
    data = {"chat_id": chat_id, "caption": caption[:1000], "parse_mode": "HTML"}
    if silent:
        data["disable_notification"] = True
    try:
        with open(path, "rb") as fh:
            resp = requests.post(f"{telegram_api()}/sendDocument", timeout=300, data=data,
                                 files={"document": (path.name, fh)})
    except requests.RequestException as e:
        print(f"[telegram] sendDocument: {_redact(str(e))}")
        return False
    ok = resp.status_code == 200 and resp.json().get("ok")
    if not ok:
        print(f"[telegram] sendDocument: HTTP {resp.status_code} {resp.text[:200]}")
    return bool(ok)


def _send_discord(title: str, message: str, emoji: str) -> bool:
    text = f"{emoji} **{title}**\n{message}".strip()
    if len(text) > DISCORD_LIMIT:
        text = text[: DISCORD_LIMIT - 2] + "\n…"
    try:
        # allowed_mentions: forum posts may contain @everyone - never ping anyone.
        resp = requests.post(config.env("DISCORD_WEBHOOK_URL"), timeout=15,
                             json={"content": text, "allowed_mentions": {"parse": []}})
        if resp.status_code >= 300:
            print(f"[discord] HTTP {resp.status_code} {resp.text[:200]}")
            return False
        return True
    except requests.RequestException as e:
        print(f"[discord] {_redact(str(e))}")
        return False


def _send_ntfy(title: str, message: str, kind: str, urgent: bool, silent: bool = False) -> bool:
    # JSON publishing, because HTTP headers (Title:) don't like non-ASCII letters.
    payload = {
        "topic": config.env("NTFY_TOPIC"), "title": title, "message": message[:3900] or title,
        "tags": [KIND_TAGS.get(kind, "bell")], "priority": 2 if silent else 4 if urgent else 3,
    }
    try:
        requests.post(config.env("NTFY_SERVER", "https://ntfy.sh").rstrip("/"), json=payload,
                      timeout=10).raise_for_status()
        return True
    except requests.RequestException as e:
        print(f"[ntfy] {e}")
        return False


def _send_email(title: str, message: str) -> bool:
    user = config.env("SMTP_USER")
    msg = EmailMessage()
    msg["Subject"] = f"[moodle-sync] {title}"
    msg["From"] = config.env("EMAIL_FROM", user)
    msg["To"] = config.env("EMAIL_TO", user)
    msg.set_content(message or title)
    host, port = config.env("SMTP_HOST"), config.env_int("SMTP_PORT", 587)
    try:
        if port == 465:
            server = smtplib.SMTP_SSL(host, port, context=ssl.create_default_context(), timeout=20)
        else:
            server = smtplib.SMTP(host, port, timeout=20)
            server.starttls(context=ssl.create_default_context())
        with server:
            server.login(user, config.env("SMTP_PASSWORD"))
            server.send_message(msg)
        return True
    except (smtplib.SMTPException, OSError) as e:
        print(f"[email] {_redact(str(e))}")
        return False


# --- public API ------------------------------------------------------------------------------

def notify(kind: str, title: str, message: str = "", urgent: bool = False, buttons: list | None = None) -> None:
    """Send a notification of the given kind to all configured channels.

    buttons (rows of (text, callback data)) are added only in Telegram: the bot process answers them.
    """
    if kind != "test" and not config.env_bool(f"NOTIFY_{kind.upper()}", True):
        return
    if config.env_bool("NOTIFY_LABEL", False):
        title = f"[{config.site_label()}] {title}"
    emoji = KIND_EMOJI.get(kind, "🔔")
    silent = quiet_now()
    for channel in channels():
        if channel == "telegram":
            text = f"{emoji} <b>{html.escape(title)}</b>"
            if message:
                text += "\n" + html.escape(message)
            send_telegram_html(text, buttons=buttons, silent=silent)
        elif channel == "discord":
            _send_discord(title, message, emoji)
        elif channel == "ntfy":
            _send_ntfy(title, message, kind, urgent, silent)
        elif channel == "email":
            _send_email(title, message)


def bullet_list(lines: list[str], limit: int = 12) -> str:
    shown = [f"• {line}" for line in lines[:limit]]
    if len(lines) > limit:
        shown.append(f"… (+{len(lines) - limit})")
    return "\n".join(shown)
