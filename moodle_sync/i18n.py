"""
Translations of everything the user sees: console output, notifications,
bot replies and the setup wizard. LANGUAGE=pl|en in .env.

Adding a language = adding a third entry to every message (a test checks
that all keys used in the code exist in every language).
"""

from . import config

WEEKDAYS = {
    "pl": ["pon", "wt", "śr", "czw", "pt", "sob", "nd"],
    "en": ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
}

MESSAGES: dict[str, dict[str, str]] = {
    # --- general ---
    "error": {"pl": "BŁĄD: {error}", "en": "ERROR: {error}"},
    "dry_run_note": {"pl": "(--dry-run: niczego nie zmieniono)", "en": "(--dry-run: nothing was changed)"},
    "summary": {"pl": "podsumowanie", "en": "summary"},
    "result_skipped": {"pl": "pominięto (nieskonfigurowane)", "en": "skipped (not configured)"},
    "result_error": {"pl": "BŁĄD (kod {code})", "en": "ERROR (code {code})"},
    "run_busy": {"pl": "Inne uruchomienie jeszcze trwa - kończę.", "en": "Another run is still in progress - exiting."},
    "step_files": {"pl": "Pobieranie plików", "en": "Downloading files"},
    "step_ai": {"pl": "Analiza AI (propozycje)", "en": "AI analysis (proposals)"},
    "step_storage": {"pl": "Wysyłka do chmury", "en": "Upload to cloud"},
    "step_calendar": {"pl": "Kalendarz", "en": "Calendar"},
    "step_watch": {"pl": "Ogłoszenia i oceny", "en": "Announcements and grades"},
    "step_syllabus": {"pl": "Karty przedmiotów", "en": "Subject cards"},
    "restore_exists": {"pl": "{name}: już jest, zostawiam (nadpisanie: restore --force)",
                       "en": "{name}: already there, kept (to replace it: restore --force)"},
    "restore_missing": {"pl": "{name}: brak w kopii ({source})", "en": "{name}: not in the backup ({source})"},
    "restore_invalid": {"pl": "{name}: kopia jest uszkodzona (to nie JSON), nie przywracam",
                        "en": "{name}: the backup is damaged (not JSON), not restored"},
    "restore_done": {"pl": "{name}: przywrócono", "en": "{name}: restored"},
    "restore_state_files": {"pl": "Stan zna {n} pobranych plików - nie zostaną pobrane ani ogłoszone drugi raz.",
                            "en": "The state knows {n} downloaded files - they won't be downloaded or announced again."},
    "disk_low_title": {"pl": "Kończy się miejsce na dysku", "en": "Running out of disk space"},
    "disk_low_body": {"pl": "Wolne: {free:.1f} GB z {total:.0f} GB. Gdy miejsca zabraknie, pobieranie stanie.",
                      "en": "Free: {free:.1f} GB of {total:.0f} GB. When it runs out, downloads stop."},
    "disk_low_keep_local": {"pl": " Pliki są już w chmurze, więc możesz trzymać je tylko tam: "
                                  "python -m moodle_sync set KEEP_LOCAL 0",
                            "en": " Your files are in the cloud already, so you can keep them only there: "
                                  "python -m moodle_sync set KEEP_LOCAL 0"},
    "ui_set_title": {"pl": "⚙️ <b>Powiadomienia · {site}</b>\nKliknij, żeby włączyć 🔔 albo wyciszyć 🔕. Zmiany działają "
                           "od najbliższej synchronizacji.",
                     "en": "⚙️ <b>Notifications · {site}</b>\nTap to switch on 🔔 or mute 🔕. Changes apply from the "
                           "next sync."},
    "ui_set_files": {"pl": "Materiały", "en": "Materials"},
    "ui_set_reminders": {"pl": "Przypomnienia", "en": "Reminders"},
    "ui_set_deadlines": {"pl": "Zmiany terminów", "en": "Deadline changes"},
    "ui_set_announcements": {"pl": "Ogłoszenia", "en": "Announcements"},
    "ui_set_grades": {"pl": "Oceny", "en": "Grades"},
    "ui_set_summary": {"pl": "Podsumowanie", "en": "Weekly summary"},
    "ui_set_errors": {"pl": "Błędy", "en": "Errors"},
    "ui_set_quiet": {"pl": "🌙 Cisza nocna: {value} ▸", "en": "🌙 Quiet hours: {value} ▸"},
    "ui_set_remind": {"pl": "⏰ Przypomnienia (h przed terminem): {value} ▸", "en": "⏰ Reminders (h before): {value} ▸"},
    "ui_set_off": {"pl": "wyłączone", "en": "off"},
    # --- per-course settings (courseprefs.py) ---
    "ui_cp_files": {"pl": "Materiały", "en": "Materials"},
    "ui_cp_announcements": {"pl": "Ogłoszenia", "en": "Announcements"},
    "ui_cp_grades": {"pl": "Oceny", "en": "Grades"},
    "ui_cp_deadlines": {"pl": "Zmiany terminów", "en": "Deadline changes"},
    "ui_cp_reminders": {"pl": "Przypomnienia", "en": "Reminders"},
    "ui_cp_calendar": {"pl": "Terminy w kalendarzu", "en": "Deadlines in calendar"},
    "ui_cp_classes": {"pl": "Zajęcia w kalendarzu", "en": "Classes in calendar"},
    "ui_cp_title": {"pl": "⚙️ <b>{course}</b>\nCo ten kurs może Ci wysyłać i wpisywać do kalendarza: ✅ włączone, "
                          "🔕 wyłączone. Pliki pobierają się zawsze, a /terminy, /dzis i /kursy pokazują wszystko.",
                    "en": "⚙️ <b>{course}</b>\nWhat this course may send you and put into your calendar: ✅ on, "
                          "🔕 off. Files are downloaded either way, and /deadlines, /today and /courses show everything."},
    "ui_cp_global_off": {"pl": "⛔ Teraz nie działa dla żadnego kursu (wyłączone w /ustawienia albo brak Kalendarza "
                               "Google / Telegrama): {kinds}",
                         "en": "⛔ Off for every course right now (muted in /settings, or no Google Calendar / "
                               "Telegram): {kinds}"},
    "ui_cp_list": {"pl": "📘 <b>Ustawienia kursów</b>\n🔔 wszystko włączone · 🔉 część wyciszona · 🔕 wszystko "
                         "wyłączone. Wybierz kurs.",
                   "en": "📘 <b>Course settings</b>\n🔔 everything on · 🔉 partly muted · 🔕 everything off. "
                         "Pick a course."},
    "ui_cp_list_button": {"pl": "📘 Ustawienia kursów ▸", "en": "📘 Per course ▸"},
    "ui_cp_open": {"pl": "⚙️ Ustawienia kursu", "en": "⚙️ Course settings"},
    "ui_cp_all_off": {"pl": "🔕 Wycisz cały kurs", "en": "🔕 Mute the whole course"},
    "ui_cp_all_on": {"pl": "🔔 Włącz wszystko", "en": "🔔 Switch everything on"},
    "ui_cp_muted": {"pl": "🔕 Wyciszone: {kind} z kursu <b>{course}</b>. Włączysz z powrotem w ustawieniach kursu.",
                    "en": "🔕 Muted: {kind} from <b>{course}</b>. Switch it back on in the course settings."},
    "notify_mute_course": {"pl": "🔕 Wycisz to z tego kursu", "en": "🔕 Mute this for this course"},
    "files_muted": {"pl": "Bez powiadomienia (wyciszone kursy): {n} plików",
                    "en": "Not notified (muted courses): {n} files"},
    "watch_muted": {"pl": "wyciszone w ustawieniach kursu: {title}", "en": "muted in the course settings: {title}"},
    "ui_cp_autosend": {"pl": "📨 Pliki na czat", "en": "📨 Files to chat"},
    "ui_cp_hidden_note": {"pl": "🙈 Kurs jest ukryty: nie synchronizuje się i nic z niego nie przychodzi, "
                                "cokolwiek tu ustawisz. Pokażesz go w /kursy → 🙈 Ukryte.",
                          "en": "🙈 This course is hidden: it isn't synced and nothing comes from it, whatever "
                                "you set here. Show it again in /courses → 🙈 Hidden."},
    "ui_set_autosend_some": {"pl": "📨 Nowe pliki na czat: tylko wybrane kursy ▸",
                             "en": "📨 New files to chat: chosen courses only ▸"},
    "ui_set_autosend_all": {"pl": "📨 Nowe pliki na czat: wszystkie kursy ▸", "en": "📨 New files to chat: every course ▸"},
    "files_autosend_too_big": {"pl": "📨 {name}: powyżej 50 MB, nie wysyłam na czat (zostaje przycisk ⬇️)",
                               "en": "📨 {name}: over 50 MB, not sent to the chat (the ⬇️ button stays)"},
    "files_autosend_failed": {"pl": "📨 {name}: nie udało się wysłać na czat", "en": "📨 {name}: couldn't send it to the chat"},
    "files_autosend_limit": {"pl": "📨 Na czat idzie najwyżej 10 plików naraz; {n} pozostałych ma przyciski ⬇️",
                             "en": "📨 At most 10 files go to the chat at once; the other {n} have ⬇️ buttons"},
    # --- hidden courses ---
    "ui_hide": {"pl": "🙈 Ukryj kurs", "en": "🙈 Hide course"},
    "ui_show": {"pl": "👁 Pokaż kurs", "en": "👁 Show course"},
    "ui_hidden_button": {"pl": "🙈 Ukryte ({n}) ▸", "en": "🙈 Hidden ({n}) ▸"},
    "ui_hidden_title": {"pl": "🙈 <b>Ukryte kursy</b>\nNie synchronizują się i nic z nich nie przychodzi; pliki pobierzesz "
                              "na żądanie w /sync. Kurs ukryty na eNauczaniu (Moodle) jest ukryty i tutaj.",
                        "en": "🙈 <b>Hidden courses</b>\nThey aren't synced and nothing comes from them; /sync fetches "
                              "their files on request. A course hidden on Moodle's dashboard is hidden here too."},
    "ui_hidden_done": {"pl": "🙈 Ukryto: <b>{course}</b>.", "en": "🙈 Hidden: <b>{course}</b>."},
    "ui_shown_done": {"pl": "👁 Znów widoczny: <b>{course}</b>.", "en": "👁 Shown again: <b>{course}</b>."},
    "ui_hide_moodle_failed": {"pl": "(Tylko w bocie – Moodle nie przyjął zmiany: {error})",
                              "en": "(In the bot only - Moodle didn't take the change: {error})"},
    # --- /menu (tiles) ---
    "bot_cmd_menu": {"pl": "Wszystko jako kafelki", "en": "Everything as tiles"},
    "ui_hub_title": {"pl": "🧩 <b>Menu</b>\nWybierz kafelek. Pełna lista komend: /pomoc",
                     "en": "🧩 <b>Menu</b>\nPick a tile. Every command: /help"},
    "ui_hub_studies_title": {"pl": "🗂 <b>Studia</b>\nPlan, przedmioty obieralne, przypisanie kursów i karty przedmiotów.",
                             "en": "🗂 <b>Studies</b>\nPlan, electives, which course is which subject, subject cards."},
    "ui_hub_service_title": {"pl": "🛠 <b>Serwis</b>\nStan, błędy, synchronizacja, pauza, porządki i aktualizacja. "
                                   "Przeniesienie plików, gdy synchronizacja o to poprosi: /reorganize.",
                             "en": "🛠 <b>Service</b>\nStatus, errors, sync, pause, cleanup and updates. Moving files, "
                                   "when the sync asks for it: /reorganize."},
    "ui_hub_update": {"pl": "🆕 Aktualizacja", "en": "🆕 Update"},
    "ui_hub_update_title": {"pl": "🆕 <b>Aktualizacja</b>\nZainstalowana wersja: {version}. Po instalacji bot się "
                                  "zrestartuje.",
                            "en": "🆕 <b>Update</b>\nInstalled version: {version}. The bot restarts afterwards."},
    "ui_hub_update_install": {"pl": "⬇️ Zainstaluj najnowszą wersję", "en": "⬇️ Install the newest version"},
    "ui_hub_update_rollback": {"pl": "⏪ Wróć do poprzedniej wersji", "en": "⏪ Back to the previous version"},
    "ui_cal_applying": {"pl": "Aktualizuję kalendarz…", "en": "Updating the calendar…"},
    "ui_cal_applied": {"pl": "🗓 Kalendarz Google zaktualizowany.", "en": "🗓 Google Calendar updated."},
    "ui_cal_later": {"pl": "🗓 Trwa synchronizacja – kalendarz zmieni się przy następnej (do 15 min).",
                     "en": "🗓 A sync is running - the calendar changes with the next one (within 15 min)."},
    "ui_cal_failed": {"pl": "🗓 Nie udało się zaktualizować kalendarza teraz; spróbuję przy następnej synchronizacji.",
                      "en": "🗓 Couldn't update the calendar now; the next sync tries again."},
    "ui_hub_back": {"pl": "↩️ Menu", "en": "↩️ Menu"},
    "ui_hub_search_prompt": {"pl": "🔎 Napisz, czego szukać – np. <i>wykład 3</i> albo nazwę kursu.",
                             "en": "🔎 Type what to look for - e.g. <i>lecture 3</i> or a course name."},
    "ui_hub_deadlines": {"pl": "📅 Terminy", "en": "📅 Deadlines"},
    "ui_hub_new": {"pl": "📚 Nowe", "en": "📚 New"},
    "ui_hub_grades": {"pl": "🎓 Oceny", "en": "🎓 Grades"},
    "ui_hub_courses": {"pl": "📘 Kursy", "en": "📘 Courses"},
    "ui_hub_today": {"pl": "🗓 Dziś", "en": "🗓 Today"},
    "ui_hub_search": {"pl": "🔎 Szukaj", "en": "🔎 Search"},
    "ui_hub_submit": {"pl": "📤 Oddaj", "en": "📤 Submit"},
    "ui_hub_forum": {"pl": "💬 Forum", "en": "💬 Forum"},
    "ui_hub_attendance": {"pl": "✋ Obecność", "en": "✋ Attendance"},
    "ui_hub_studies": {"pl": "🗂 Studia ▸", "en": "🗂 Studies ▸"},
    "ui_hub_settings": {"pl": "⚙️ Ustawienia", "en": "⚙️ Settings"},
    "ui_hub_service": {"pl": "🛠 Serwis ▸", "en": "🛠 Service ▸"},
    "ui_hub_ai": {"pl": "🧠 AI", "en": "🧠 AI"},
    # --- AI submenu & HITL cards ---
    "ui_ai_title": {"pl": "🧠 <b>Asystent AI</b>", "en": "🧠 <b>AI Assistant</b>"},
    "ui_ai_provider": {"pl": "🔌 Dostawca: <b>{provider}</b>", "en": "🔌 Provider: <b>{provider}</b>"},
    "ui_ai_models": {
        "pl": "⚡ Szybki: <code>{fast}</code> · 🧠 Dokładny: <code>{strong}</code>",
        "en": "⚡ Fast: <code>{fast}</code> · 🧠 Strong: <code>{strong}</code>",
    },
    "ui_ai_status_on": {"pl": "Status: <b>✅ Włączony</b>", "en": "Status: <b>✅ On</b>"},
    "ui_ai_status_off": {"pl": "Status: <b>⏸ Wyłączony</b>", "en": "Status: <b>⏸ Off</b>"},
    "ui_ai_no_key": {
        "pl": "⚠️ <b>Brak klucza {env_key}</b> — dopisz <code>{env_key}=...</code> w .env, zanim zatwierdzisz kartę.",
        "en": "⚠️ <b>{env_key} is missing</b> — add <code>{env_key}=...</code> to .env before approving a card.",
    },
    "ui_ai_mode_local": {
        "pl": "🏠 Tryb: lokalny · darmowy (bez limitu)",
        "en": "🏠 Mode: local · free (unlimited)",
    },
    "ui_ai_mode_free": {"pl": "🆓 Tryb: darmowy tier", "en": "🆓 Mode: free tier"},
    "ui_ai_daily_capped": {"pl": "📊 Dziś: <b>{used} / {limit}</b>", "en": "📊 Today: <b>{used} / {limit}</b>"},
    "ui_ai_daily_open": {"pl": "📊 Dziś: <b>{used}</b>", "en": "📊 Today: <b>{used}</b>"},
    "ui_ai_budget": {
        "pl": "💵 Budżet: <b>${spent:.4f}</b> / ${budget:.2f} (zostało ~${remaining:.4f})",
        "en": "💵 Budget: <b>${spent:.4f}</b> / ${budget:.2f} (${remaining:.4f} left)",
    },
    "ui_ai_budget_unlimited": {
        "pl": "💵 Wydano: <b>${spent:.4f}</b> (bez limitu)",
        "en": "💵 Spent: <b>${spent:.4f}</b> (unlimited)",
    },
    "ui_ai_calls": {
        "pl": "📈 Wywołania ({provider}): {calls} ({in_tok:,} in / {out_tok:,} out)",
        "en": "📈 Calls ({provider}): {calls} ({in_tok:,} in / {out_tok:,} out)",
    },
    "ui_ai_jobs": {
        "pl": "📄 Karty: oczekujące {pending} · gotowe {done} · pominięte {skipped}",
        "en": "📄 Cards: pending {pending} · done {done} · skipped {skipped}",
    },
    "ui_ai_filter_all": {"pl": "📘 Kursy: wszystkie aktywne", "en": "📘 Courses: all active"},
    "ui_ai_filter_none": {"pl": "🚫 Kursy: żaden (wyłączone)", "en": "🚫 Courses: none (excluded)"},
    "ui_ai_filter_wl": {"pl": "🎯 Kursy (tylko wybrane): {courses}", "en": "🎯 Courses (whitelist): {courses}"},
    "ui_ai_filter_bl": {"pl": "🚫 Wykluczone kursy: {courses}", "en": "🚫 Excluded courses: {courses}"},
    "ui_ai_btn_on": {"pl": "✅ AI: Wł.", "en": "✅ AI: On"},
    "ui_ai_btn_off": {"pl": "⏸ AI: Wył.", "en": "⏸ AI: Off"},
    "ui_ai_btn_provider": {"pl": "🔌 Dostawca ▸", "en": "🔌 Provider ▸"},
    "ui_ai_btn_courses": {"pl": "📘 Kursy AI ▸", "en": "📘 Courses ▸"},
    "ui_ai_providers_title": {
        "pl": "🔌 <b>Dostawca AI</b>\nWybierz aktywnego dostawcę (zapisze <code>AI_PROVIDER</code> w .env).\n<i>✅ aktywny · 🔑 klucz w .env · ⚪ brak klucza · 🏠 lokalny</i>",
        "en": "🔌 <b>AI Provider</b>\nPick the active provider (saves <code>AI_PROVIDER</code> to .env).\n<i>✅ active · 🔑 key in .env · ⚪ no key · 🏠 local</i>",
    },
    "ui_ai_courses_title": {
        "pl": "📘 <b>Kursy dla AI</b>\nKliknij numer, aby włączyć ✅ lub wyłączyć 🔕 kurs.",
        "en": "📘 <b>AI Courses</b>\nTap a number to include ✅ or exclude 🔕 a course.",
    },
    "ui_ai_courses_empty": {
        "pl": "Brak wykrytych kursów. Uruchom synchronizację albo ustaw AI_COURSE_WHITELIST / AI_COURSE_BLACKLIST w .env.",
        "en": "No courses found yet. Run a sync or set AI_COURSE_WHITELIST / AI_COURSE_BLACKLIST in .env.",
    },
    "ui_ai_courses_all": {"pl": "✅ Wszystkie", "en": "✅ All"},
    "ui_ai_courses_current": {"pl": "📅 Ten semestr", "en": "📅 This term"},
    "ui_ai_courses_none": {"pl": "🚫 Odznacz", "en": "🚫 Clear all"},
    "ai_mode_notes": {"pl": "Notatki", "en": "Notes"},
    "ai_mode_workflow": {"pl": "Workflow", "en": "Workflow"},
    "ai_mode_options": {"pl": "Spis opcji", "en": "Options"},
    "ai_mode_solutions": {"pl": "Rozwiązania zadań", "en": "Solutions"},
    "ai_mode_english": {"pl": "Angielski / Ściąga", "en": "English / Sheet"},
    "ai_mode_notebook_map": {"pl": "Mapa notebooka", "en": "Notebook map"},
    "ai_warn_low_text": {
        "pl": "⚠️ Niska warstwa tekstowa (prawdopodobny skan / slajdy obrazkowe)",
        "en": "⚠️ Low text density (likely a scan or image slides)",
    },
    "ai_warn_oversized": {
        "pl": "🛑 Duży plik — przekracza limit! Odpowiedz (Reply) z zakresem stron (np. 'tylko strony 12-25') lub Pomiń",
        "en": "🛑 Large file — exceeds limit! Reply with a page range (e.g. 'pages 12-25') or Skip",
    },
    "ai_warn_many_tasks": {
        "pl": "📚 Dużo zadań (>8) — podzielę na paczki albo odpowiedz (Reply) np. 'tylko zadania 1-8'",
        "en": "📚 Many tasks (>8) — will auto-chunk, or Reply e.g. 'tasks 1-8'",
    },
    "ai_warn_multi_topic": {
        "pl": "🔀 Kilka tematów do wyboru — zacznij od 'Spis opcji', potem Reply z numerem tematu",
        "en": "🔀 Multiple project topics — start with 'Options', then Reply with the topic number",
    },
    "ai_warn_has_sibling_tables": {
        "pl": "📊 Wykryto pliki tabelaryczne w folderze (dokleję ich metryczkę jako kontekst)",
        "en": "📊 Tabular files found in folder (their schema/preview will be attached)",
    },
    "ai_batch_header": {
        "pl": "🧠 <b>AI: {n} nowych materiałów gotowych do analizy</b>",
        "en": "🧠 <b>AI: {n} new materials ready for analysis</b>",
    },
    "ai_batch_skipped": {
        "pl": "<i>Pominięto lokalnie ({details})</i>",
        "en": "<i>Skipped locally ({details})</i>",
    },
    "ai_card_title": {"pl": "🧠 <b>Propozycja AI #{id}</b>", "en": "🧠 <b>AI Proposal #{id}</b>"},
    "ai_card_course": {"pl": "📘 Kurs: {course}", "en": "📘 Course: {course}"},
    "ai_card_meta": {
        "pl": "🏷 Typ: <b>{mode}</b> · Stron/sekcji: <b>{pages}</b> · ~<b>{tokens:,}</b> tok.",
        "en": "🏷 Type: <b>{mode}</b> · Pages/sections: <b>{pages}</b> · ~<b>{tokens:,}</b> tok.",
    },
    "ai_card_model": {
        "pl": "🔌 {provider} · model: <code>{model}</code>",
        "en": "🔌 {provider} · model: <code>{model}</code>",
    },
    "ai_card_local": {
        "pl": "🏠 Lokalnie · ~{tok_k} tok. (<code>{model}</code>)",
        "en": "🏠 Local · ~{tok_k} tok. (<code>{model}</code>)",
    },
    "ai_card_free": {
        "pl": "🆓 Darmowy · ~{tok_k} tok. (<code>{model}</code>)",
        "en": "🆓 Free · ~{tok_k} tok. (<code>{model}</code>)",
    },
    "ai_card_cost": {
        "pl": "💵 Szac. koszt: ⚡ {light}{light_mark} | 🧠 {strong}{strong_mark}",
        "en": "💵 Est. cost: ⚡ {light}{light_mark} | 🧠 {strong}{strong_mark}",
    },
    "ai_card_cost_unknown": {
        "pl": "💵 Model: <code>{model}</code> · ~{tok_k} tok. (koszt nieznany)",
        "en": "💵 Model: <code>{model}</code> · ~{tok_k} tok. (cost unknown)",
    },
    "ai_card_range": {"pl": "📌 Zakres stron: <code>{range}</code>", "en": "📌 Page range: <code>{range}</code>"},
    "ai_card_instr": {"pl": "💬 Doprecyzowanie: <i>{text}</i>", "en": "💬 Instruction: <i>{text}</i>"},
    "ai_card_reply_hint": {
        "pl": "<i>Odpowiedz (Reply) na tę wiadomość, aby doprecyzować (np. zakres stron lub zadania).</i>",
        "en": "<i>Reply to this message to narrow scope (e.g. page range or task numbers).</i>",
    },
    "ai_btn_notes": {"pl": "📝 Notatki", "en": "📝 Notes"},
    "ai_btn_workflow": {"pl": "🧭 Workflow", "en": "🧭 Workflow"},
    "ai_btn_solutions": {"pl": "🧮 Rozwiąż", "en": "🧮 Solve"},
    "ai_btn_options": {"pl": "📋 Spis opcji", "en": "📋 Options"},
    "ai_btn_english": {"pl": "🇬🇧 Ćwiczenia", "en": "🇬🇧 Exercises"},
    "ai_btn_notebook": {"pl": "📓 Mapa kodu", "en": "📓 Notebook map"},
    "ai_btn_fast": {"pl": "⚡ Szybki", "en": "⚡ Fast"},
    "ai_btn_fast_active": {"pl": "✓ Szybki", "en": "✓ Fast"},
    "ai_btn_strong": {"pl": "🧠 Dokładny", "en": "🧠 Strong"},
    "ai_btn_strong_active": {"pl": "✓ Dokładny", "en": "✓ Strong"},
    "ai_btn_skip": {"pl": "⏭ Pomiń", "en": "⏭ Skip"},
    "ai_btn_full_workflow": {"pl": "🧭 Pełny Workflow", "en": "🧭 Full Workflow"},
    "ai_res_already": {
        "pl": "ℹ️ To zadanie ({name}) zostało już przetworzone lub trwa.",
        "en": "ℹ️ This job ({name}) has already been processed or is running.",
    },
    "ai_res_rate_limit": {
        "pl": "⏳ Limit zapytań dostawcy — spróbuj później lub zmień dostawcę (<b>{name}</b>).",
        "en": "⏳ Provider rate limit reached — try again later or switch provider (<b>{name}</b>).",
    },
    "ai_res_daily_limit": {
        "pl": "⏳ Osiągnięto dzienny limit wywołań ({used} / {limit}) dla <b>{provider}</b>. Zmień dostawcę lub spróbuj jutro.",
        "en": "⏳ Daily call limit reached ({used} / {limit}) for <b>{provider}</b>. Switch provider or try tomorrow.",
    },
    "ai_res_budget": {
        "pl": "💸 <b>Przekroczono limit budżetu AI!</b>\nWydano: <b>${spent:.4f}</b> / ${budget:.2f}.\nWywołanie dla <b>{name}</b> zostało zatrzymane.",
        "en": "💸 <b>AI budget limit reached!</b>\nSpent: <b>${spent:.4f}</b> / ${budget:.2f}.\nCall for <b>{name}</b> was stopped.",
    },
    "ai_res_error": {"pl": "❌ Błąd analizy <b>{name}</b>: {error}", "en": "❌ Analysis error <b>{name}</b>: {error}"},
    "ai_res_cost": {
        "pl": "💵 Koszt: ~${cost:.4f} ({in_tok:,} in / {out_tok:,} out) · Budżet: ${spent:.4f}/${budget:.2f} (zostało ${remaining:.4f})",
        "en": "💵 Cost: ~${cost:.4f} ({in_tok:,} in / {out_tok:,} out) · Budget: ${spent:.4f}/${budget:.2f} (${remaining:.4f} left)",
    },
    "ai_res_cost_unlimited": {
        "pl": "💵 Koszt: ~${cost:.4f} ({in_tok:,} in / {out_tok:,} out) · Wydano: ${spent:.4f} (bez limitu)",
        "en": "💵 Cost: ~${cost:.4f} ({in_tok:,} in / {out_tok:,} out) · Spent: ${spent:.4f} (unlimited)",
    },
    "ai_res_cost_local": {
        "pl": "🏠 Lokalnie · {in_tok:,} in / {out_tok:,} out ($0.00)",
        "en": "🏠 Local · {in_tok:,} in / {out_tok:,} out ($0.00)",
    },
    "ai_res_cost_free": {
        "pl": "🆓 Darmowy tier · {in_tok:,} in / {out_tok:,} out",
        "en": "🆓 Free tier · {in_tok:,} in / {out_tok:,} out",
    },
    "ai_res_cost_unknown": {
        "pl": "💵 Tokeny: {in_tok:,} in / {out_tok:,} out (koszt nieznany)",
        "en": "💵 Tokens: {in_tok:,} in / {out_tok:,} out (cost unknown)",
    },
    "ai_res_options_hint": {
        "pl": "<i>Odpowiedz (Reply) numerem tematu, a potem kliknij Pełny Workflow.</i>",
        "en": "<i>Reply with your chosen topic number, then tap Full Workflow.</i>",
    },
    "ai_res_skipped": {"pl": "⏭ Pominięto: <b>{name}</b>", "en": "⏭ Skipped: <b>{name}</b>"},
    "ai_res_not_found": {"pl": "⚠️ Nie znaleziono zadania AI #{id}.", "en": "⚠️ AI job #{id} not found."},
    "ai_reply_updated": {
        "pl": "✏️ <b>Zaktualizowano parametry analizy</b>",
        "en": "✏️ <b>Analysis parameters updated</b>",
    },
    "ai_reply_bad_range": {
        "pl": "⚠️ Niepoprawny zakres / błąd odczytu: {error}",
        "en": "⚠️ Invalid range / read error: {error}",
    },
    "ui_hub_plan": {"pl": "🗂 Plan", "en": "🗂 Plan"},
    "ui_hub_electives": {"pl": "🎯 Obieralne", "en": "🎯 Electives"},
    "ui_hub_assign": {"pl": "🔗 Przypisz", "en": "🔗 Assign"},
    "ui_hub_card": {"pl": "📄 Karta", "en": "📄 Card"},
    "ui_hub_status": {"pl": "🤖 Status", "en": "🤖 Status"},
    "ui_hub_errors": {"pl": "🧾 Błędy", "en": "🧾 Errors"},
    "ui_hub_sync": {"pl": "🔄 Synchronizuj", "en": "🔄 Sync"},
    "ui_hub_pause": {"pl": "⏸ Pauza", "en": "⏸ Pause"},
    "ui_hub_cleanup": {"pl": "🧹 Porządki", "en": "🧹 Cleanup"},
    "bot_cmd_settings": {"pl": "Powiadomienia i ustawienia każdego kursu", "en": "Notifications and each course's settings"},
    "step_reminders": {"pl": "Przypomnienia", "en": "Reminders"},
    "remind_off": {"pl": "Przypomnienia wyłączone (REMIND_HOURS, NOTIFY_REMINDERS) albo brak kanału powiadomień.",
                   "en": "Reminders are off (REMIND_HOURS, NOTIFY_REMINDERS) or there's no notification channel."},
    "remind_sent": {"pl": "Wysłane przypomnienia: {n}", "en": "Reminders sent: {n}"},
    "remind_title": {"pl": "Za {left} termin – jeszcze nie oddane", "en": "Due in {left} – not handed in yet"},
    "course_skipped": {"pl": "[pominięto] {course}: {error}", "en": "[skipped] {course}: {error}"},
    "choose_number": {"pl": "Wybierz numer", "en": "Choose a number"},
    "yes_no_default_yes": {"pl": "[T/n]", "en": "[Y/n]"},
    "yes_no_default_no": {"pl": "[t/N]", "en": "[y/N]"},
    "attachments": {"pl": "Załączniki", "en": "Attachments"},

    # --- files ---
    "files_relocating": {"pl": "Przenoszenie {n} plików (zmiana kategorii/nazw):",
                         "en": "Moving {n} files (category/name change):"},
    "files_to_download": {"pl": "Do pobrania: {n} plików (~{mb:.1f} MB) -> {dir}",
                          "en": "To download: {n} files (~{mb:.1f} MB) -> {dir}"},
    "files_none": {"pl": "Brak plików do pobrania.", "en": "No files to download."},
    "files_too_large": {"pl": "pominięto: większy niż MAX_FILE_MB={mb:g}", "en": "skipped: larger than MAX_FILE_MB={mb:g}"},
    "files_incomplete": {"pl": "niepełny plik: {got} z {expected} B", "en": "incomplete file: {got} of {expected} B"},
    "files_summary": {"pl": "Pobrano: {ok}, błędy: {failed}", "en": "Downloaded: {ok}, errors: {failed}"},
    "files_baseline": {"pl": "Oznaczono {n} plików jako pobrane (bez pobierania).",
                       "en": "Marked {n} files as done (without downloading)."},
    "files_mass_move": {"pl": "UWAGA: obecne ustawienia przeniosłyby {n} już pobranych plików do innych folderów\n"
                              "(np. po zmianie LANGUAGE, nazw kursów albo reguł kategorii). Dla bezpieczeństwa niczego nie\n"
                              "przenoszę ani nie pobieram. Sprawdź ustawienia: python -m moodle_sync doctor\n"
                              "Jeśli ta zmiana jest zamierzona, zatwierdź ją raz: python -m moodle_sync download --reorganize\n"
                              "(albo komendą /reorganize w bocie Telegram)",
                        "en": "WARNING: the current settings would move {n} already downloaded files to other folders\n"
                              "(e.g. after changing LANGUAGE, course names or category rules). To be safe, nothing is moved\n"
                              "or downloaded. Check the settings: python -m moodle_sync doctor\n"
                              "If the change is intended, confirm it once: python -m moodle_sync download --reorganize\n"
                              "(or with /reorganize in the Telegram bot)"},
    "notify_files_title": {"pl": "Nowe materiały ({n})", "en": "New course materials ({n})"},
    "notify_files_download": {"pl": "⬇️ Pobierz", "en": "⬇️ Download"},
    "notify_files_download_all": {"pl": "⬇️ Pobierz wszystkie ({n})", "en": "⬇️ Download all ({n})"},
    "courses_header": {"pl": "Kursy: {n}. Nazwy i kategorie możesz zmienić w {file} (patrz courses.example.json).",
                       "en": "Courses: {n}. You can change names and categories in {file} (see courses.example.json)."},
    "courses_no_files": {"pl": "brak plików", "en": "no files"},

    # --- study plan (semester folders, subject cards) ---
    "plan_semester_folder": {"pl": "Semestr {n}", "en": "Semester {n}"},
    "plan_card_file": {"pl": "Karta przedmiotu.pdf", "en": "Subject card.pdf"},
    "plan_empty": {"pl": "na stronie {url} nie ma semestrów - czy to lista przedmiotów kierunku?",
                   "en": "no semesters on {url} - is it the subject list of a field of study?"},
    "plan_cached": {"pl": "Katalog ECTS niedostępny ({error}) - używam zapisanego planu.",
                    "en": "The ECTS catalogue is unavailable ({error}) - using the saved plan."},
    "plan_unavailable": {"pl": "Nie mogę pobrać planu studiów z {url}: {error}\n"
                               "Nie przenoszę ani nie pobieram plików, dopóki plan nie będzie dostępny "
                               "(albo usuń STUDY_PLAN_URL).",
                         "en": "Can't fetch the study plan from {url}: {error}\n"
                               "No files are moved or downloaded until it's available (or remove STUDY_PLAN_URL)."},
    "plan_not_pdf": {"pl": "to nie jest PDF", "en": "not a PDF"},
    "plan_off": {"pl": "Karty przedmiotów wyłączone (brak STUDY_PLAN_URL).",
                 "en": "Subject cards are off (no STUDY_PLAN_URL)."},
    "plan_cards_new": {"pl": "Karty przedmiotów ({n})", "en": "Subject cards ({n})"},
    "plan_card_changed": {"pl": "Zmieniła się karta przedmiotu: {subject}", "en": "Subject card changed: {subject}"},
    "plan_cards_summary": {"pl": "Karty przedmiotów: nowe {new}, zmienione {changed}, błędy {failed}",
                           "en": "Subject cards: new {new}, changed {changed}, errors {failed}"},
    "plan_header": {"pl": "Plan studiów: {url}", "en": "Study plan: {url}"},
    "plan_now": {"pl": "teraz", "en": "now"},
    "plan_winter": {"pl": "zimowy", "en": "winter"},
    "plan_summer": {"pl": "letni", "en": "summer"},
    "plan_no_moodle": {"pl": "brak kursu w Moodle", "en": "no Moodle course"},
    "plan_by_dates": {"pl": "Semestry liczone od dat rozpoczęcia kursów (STUDY_START={start}).",
                      "en": "Semesters counted from the course start dates (STUDY_START={start})."},
    "plan_none": {"pl": "Brak planu studiów. Znajdź swój kierunek:  python -m moodle_sync plan --search \"nazwa\"\n"
                        "albo ustaw pierwszy semestr:  python -m moodle_sync set STUDY_START 2025/2026-winter",
                  "en": "No study plan. Find your field of study:  python -m moodle_sync plan --search \"name\"\n"
                        "or set your first semester:  python -m moodle_sync set STUDY_START 2025/2026-winter"},
    "plan_unmatched": {"pl": "Kursy z Moodle bez przedmiotu w planie (przypiszesz je w courses.json -> \"plan\"):",
                       "en": "Moodle courses without a subject in the plan (assign them in courses.json -> \"plan\"):"},
    "plan_no_semester": {"pl": "bez semestru", "en": "no semester"},
    "plan_search_none": {"pl": "Nie znalazłem kierunku „{query}” w katalogu ECTS.",
                         "en": "No field of study \"{query}\" in the ECTS catalogue."},
    "plan_no_catalog": {"pl": "Podaj adres katalogu ECTS swojej uczelni: --catalog https://ects.uczelnia.edu.pl\n"
                              "(albo ustaw go raz: python -m moodle_sync set STUDY_CATALOG <adres>)",
                        "en": "Give the address of your university's ECTS catalogue: --catalog https://ects.university.edu\n"
                              "(or set it once: python -m moodle_sync set STUDY_CATALOG <address>)"},
    "plan_specialisation": {"pl": "specjalność", "en": "specialisation"},
    "plan_search_hint": {"pl": "Skopiuj link swojego kierunku (albo specjalności) i ustaw go:\n"
                               "  python -m moodle_sync set STUDY_PLAN_URL <link>\n"
                               "Podgląd semestrów i przedmiotów:  python -m moodle_sync plan",
                         "en": "Copy the link of your field of study (or specialisation) and set it:\n"
                               "  python -m moodle_sync set STUDY_PLAN_URL <link>\n"
                               "Preview semesters and subjects:  python -m moodle_sync plan"},

    "wiz_plan_header": {"pl": "Semestry i karty przedmiotów (opcjonalnie)",
                        "en": "Semesters and subject cards (optional)"},
    "wiz_plan_help": {"pl": "Jeśli Twoja uczelnia ma katalog ECTS z planem studiów i kartami przedmiotów,\n"
                            "pliki trafią do folderów \"Semestr N/Przedmiot\", a karty przedmiotów pobiorą się same.",
                      "en": "If your university has an ECTS catalogue with study plans and subject cards,\n"
                            "files go into \"Semester N/Subject\" folders and subject cards are downloaded too."},
    "wiz_plan_catalog": {"pl": "Adres katalogu ECTS, np. https://ects.uczelnia.edu.pl (Enter = pomiń)",
                         "en": "Address of the ECTS catalogue, e.g. https://ects.university.edu (Enter = skip)"},
    "wiz_plan_prompt": {"pl": "Nazwa kierunku (Enter = pomiń)", "en": "Field of study (Enter = skip)"},
    "wiz_plan_choose": {"pl": "Który to Twój kierunek i rocznik?", "en": "Which one is your field of study and intake?"},
    "wiz_plan_skip": {"pl": "żaden – pomiń", "en": "none - skip"},
    "wiz_plan_specialisation": {"pl": "Twoja specjalność:", "en": "Your specialisation:"},
    "wiz_plan_common": {"pl": "bez specjalności (wspólny plan)", "en": "no specialisation (common plan)"},
    "wiz_plan_done": {"pl": "Zapisano. Podgląd: python -m moodle_sync plan",
                      "en": "Saved. Preview: python -m moodle_sync plan"},

    # --- interactive bot (interactive.py) ---
    "ui_sync_title": {"pl": "🔄 Synchronizacja: aktualne kursy (jak co 15 minut) czy jeden kurs?",
        "en": "🔄 Sync: current courses (like every 15 minutes) or one course?"},
    "ui_sync_all": {"pl": "🔄 Aktualne",
        "en": "🔄 Current"},
    "ui_sync_hidden": {"pl": "🙈 Pliki z ukrytych kursów ({n})", "en": "🙈 Files of hidden courses ({n})"},
    "ui_sync_hidden_name": {"pl": "ukryte kursy ({n})", "en": "hidden courses ({n})"},
    "ui_sync_pick": {"pl": "📚 Wybierz kurs",
        "en": "📚 Pick a course"},
    "ui_sync_pick_title": {"pl": "📚 Który kurs pobrać teraz? (potem wyślę nowe pliki do chmury)",
        "en": "📚 Which course to fetch now? (then the new files go to the cloud)"},
    "ui_sync_course_started": {"pl": "⏳ Pobieram: {course}…",
        "en": "⏳ Fetching: {course}…"},
    "ui_sync_course_done": {"pl": "{course}: gotowe",
        "en": "{course}: done"},
    "ui_cu_misplaced": {"pl": "📦 Pliki w złym miejscu: przeniosę {moved}, pobiorę ponownie z Moodle {missing} (po cichu)",
        "en": "📦 Files in the wrong place: {moved} to move, {missing} to fetch again from Moodle (quietly)"},
    "ui_cu_fix": {"pl": "🧹 Napraw ({n})",
        "en": "🧹 Fix ({n})"},
    "cleanup_misplaced": {"pl": "Pliki w złym miejscu w chmurze: do przeniesienia {moved}, do ponownego pobrania {missing}",
        "en": "Files in the wrong place in the cloud: {moved} to move, {missing} to fetch again"},
    "ui_el_overview": {"pl": "🎓 <b>Przedmioty obieralne</b> – dotknij modułu, żeby wybrać (✅ wybrane, ❓ bez wyboru):",
        "en": "🎓 <b>Elective subjects</b> – tap a module to choose (✅ chosen, ❓ no choice yet):"},
    "cal_join": {"pl": "Dołącz do zajęć online",
        "en": "Join the online class"},
    "ui_map_facts": {"pl": "od {start}, plików: {n}",
        "en": "since {start}, files: {n}"},
    "ui_map_add": {"pl": "➕ Też inny semestr",
        "en": "➕ Another semester too"},
    "ui_map_rename": {"pl": "✏️ Nazwa folderu",
        "en": "✏️ Folder name"},
    "ui_map_pick_sem_add": {"pl": "📂 <b>{course}</b> – w którym semestrze jeszcze? Pliki rozdzielę według dat.",
        "en": "📂 <b>{course}</b> – which other semester? Files are split by their dates."},
    "ui_map_rename_first": {"pl": "Najpierw przypisz kurs do przedmiotu.",
        "en": "Assign the course to a subject first."},
    "ui_map_rename_prompt": {"pl": "✏️ Obecna nazwa folderu: <b>{current}</b>\nNapisz nową (kropka = z powrotem nazwa z planu).",
        "en": "✏️ Current folder name: <b>{current}</b>\nType a new one (a dot = back to the plan's name)."},
    "ui_card_none": {"pl": "Wszystko, co bierzesz, ma kartę w katalogu.",
        "en": "Everything you take has a card in the catalogue."},
    "ui_card_pick": {"pl": "📄 Przedmioty bez karty w katalogu – do którego dodać link? (🔗 = już masz swój link)",
        "en": "📄 Subjects without a card in the catalogue - which one gets a link? (🔗 = has your link)"},
    "ui_card_prompt": {"pl": "Wyślij link do karty przedmiotu (PDF albo strona). Minus „-” usuwa Twój link.",
        "en": "Send the link to the subject card (PDF or a web page). A minus \"-\" removes your link."},
    "ui_card_bad": {"pl": "To nie wygląda na link do PDF-a ani strony.",
        "en": "That doesn't look like a link to a PDF or a page."},
    "ui_card_removed": {"pl": "Usunięto link.",
        "en": "Link removed."},
    "ui_card_saved": {"pl": "✅ Pobrałem kartę ({kind}, {size}) – trafi do folderu przedmiotu przy najbliższej synchronizacji.",
        "en": "✅ Got the card ({kind}, {size}) - it lands in the subject's folder on the next sync."},
    "ui_err_title": {"pl": "🩺 <b>Ostatnia synchronizacja</b> ({when})",
        "en": "🩺 <b>Last sync</b> ({when})"},
    "ui_err_none": {"pl": "Bez błędów. 👍",
        "en": "No errors. 👍"},
    "bot_cmd_card": {"pl": "Dodaj link do karty przedmiotu spoza katalogu",
        "en": "Add a card link for a subject outside the catalogue"},
    "bot_cmd_errors": {"pl": "Szczegóły ostatnich błędów",
        "en": "Details of the last errors"},
    "ui_cu_duplicates": {"pl": "📁 Zdublowane foldery/pliki w chmurze: {n} – zostaną scalone",
        "en": "📁 Duplicated folders/files in the cloud: {n} - they'll be merged"},
    "ui_el_external": {"pl": "🌐 Spoza katalogu (inna uczelnia)",
        "en": "🌐 Not in the catalogue (another university)"},
    "ui_map_title": {"pl": "📂 Kursy z Moodle i ich foldery (✓ automatycznie, ✋ Twój wybór, ❓ brak przedmiotu). Dotknij kursu, żeby zmienić:",
        "en": "📂 Moodle courses and their folders (✓ automatic, ✋ your choice, ❓ no subject). Tap a course to change it:"},
    "ui_map_pick_sem": {"pl": "📂 <b>{course}</b> – który semestr?",
        "en": "📂 <b>{course}</b> – which semester?"},
    "ui_map_pick_subject": {"pl": "📂 <b>{course}</b> – który przedmiot ({semester})? 🎓 = cały moduł obieralny, np. dla kursu z innej uczelni.",
        "en": "📂 <b>{course}</b> – which subject ({semester})? 🎓 = the whole elective module, e.g. for a course from another university."},
    "ui_map_auto": {"pl": "♻️ Automatycznie",
        "en": "♻️ Automatic"},
    "ui_map_none": {"pl": "🚫 Bez przedmiotu",
        "en": "🚫 No subject"},
    "ui_map_saved": {"pl": "✅ Zapisano. Pliki przeniosą się przy najbliższej synchronizacji (przy wielu plikach potwierdź przez /reorganize).",
        "en": "✅ Saved. Files move on the next sync (with many files, confirm with /reorganize)."},
    "plan_assign_hint": {"pl": "Przypisz je w bocie Telegram: /przypisz",
        "en": "Assign them in the Telegram bot: /assign"},
    "bot_cmd_assign": {"pl": "Przypisz kursy z Moodle do przedmiotów",
        "en": "Assign Moodle courses to subjects"},
    "ui_el_none": {"pl": "W Twoim planie nie ma modułów obieralnych.",
        "en": "Your study plan has no elective modules."},
    "ui_el_module": {"pl": "🎓 <b>{semester}: {module}</b>\nZaznacz swój wybór i zapisz (📄 = karta przedmiotu, po niej poznasz swoją opcję):",
        "en": "🎓 <b>{semester}: {module}</b>\nTick your choice and save (📄 = the subject card, it tells which option is yours):"},
    "ui_el_save": {"pl": "💾 Zapisz",
        "en": "💾 Save"},
    "ui_el_saved": {"pl": "✅ Zapisano: {subjects}. Karty i foldery pojawią się przy najbliższej synchronizacji.",
        "en": "✅ Saved: {subjects}. Cards and folders appear on the next sync."},
    "ui_dl_gone": {"pl": "🤷 Nie śledzę już tego pliku – mógł zniknąć z Moodle. Ostatnie pliki: /nowe",
        "en": "🤷 This file is no longer tracked - it may have been removed from Moodle. Recent files: /new"},
    "ui_dl_missing": {"pl": "❌ Nie ma pliku {name} ani w folderze pobranych, ani w chmurze.",
        "en": "❌ {name} is neither in the download folder nor in the cloud."},
    "ui_dl_too_big": {"pl": "📎 {name} ma {mb:.0f} MB, a bot może wysłać najwyżej 50 MB.",
        "en": "📎 {name} is {mb:.0f} MB; a bot can send at most 50 MB."},
    "ui_dl_open_drive": {"pl": "Otwórz na Dysku", "en": "Open in Drive"},
    "ui_dl_failed": {"pl": "❌ Nie udało się wysłać pliku {name}. Szczegóły są w logu bota.",
        "en": "❌ Couldn't send {name}. Details are in the bot's log."},
    "ui_cu_searching": {"pl": "🔎 Szukam starych kopii plików (lokalnie i w chmurze)…",
        "en": "🔎 Looking for old copies of files (local and cloud)…"},
    "ui_cu_none": {"pl": "✅ Nie ma starych kopii – wszystko jest na swoim miejscu.",
        "en": "✅ No old copies - everything is where it should be."},
    "ui_cu_found": {"pl": "🧹 Stare kopie (ta sama nazwa i rozmiar co plik w nowym miejscu): lokalnie {local}, w chmurze {remote}",
        "en": "🧹 Old copies (same name and size as a file in its new place): local {local}, cloud {remote}"},
    "ui_cu_delete": {"pl": "🗑 Usuń {n}",
        "en": "🗑 Delete {n}"},
    "ui_cu_working": {"pl": "⏳ Usuwam…",
        "en": "⏳ Deleting…"},
    "ui_cu_done": {"pl": "✅ Usunięto {n} starych kopii.",
        "en": "✅ Deleted {n} old copies."},
    "plan_cards_missing": {"pl": "Przedmioty bez karty w katalogu ({n})",
        "en": "Subjects without a card in the catalogue ({n})"},
    "plan_electives_pending": {"pl": "Moduły obieralne bez wyboru ({n}) – wybierz w bocie: /obieralne",
        "en": "Elective modules without a choice ({n}) - pick in the bot: /electives"},
    "plan_electives_hint": {"pl": "Wybierz w bocie Telegram: /obieralne",
        "en": "Pick them in the Telegram bot: /electives"},
    "plan_no_card": {"pl": "brak karty w katalogu",
        "en": "no card in the catalogue"},
    "cleanup_found": {"pl": "{where}: stare kopie: {n}",
        "en": "{where}: old copies: {n}"},
    "cleanup_local": {"pl": "Lokalnie",
        "en": "Local"},
    "cleanup_remote": {"pl": "W chmurze",
        "en": "Cloud"},
    "cleanup_hint": {"pl": "Usuń je: python -m moodle_sync upload --cleanup --yes  (albo /porzadki w bocie)",
        "en": "Delete them: python -m moodle_sync upload --cleanup --yes  (or /cleanup in the bot)"},
    "cleanup_done": {"pl": "Usunięto: {n}",
        "en": "Deleted: {n}"},
    "cleanup_failed": {"pl": "⚠️ Część się nie udała – rclone zgłosił błąd (szczegóły w logu i w /bledy).",
        "en": "⚠️ Some of it failed - rclone reported an error (details in the log and in /errors)."},
    "bot_cmd_electives": {"pl": "Wybierz przedmioty obieralne",
        "en": "Pick your elective subjects"},
    "bot_cmd_cleanup": {"pl": "Usuń stare kopie plików po przenosinach",
        "en": "Delete old copies left after moving files"},
    "ui_att_open": {"pl": "✋ Otwórz obecność",
        "en": "✋ Open attendance"},
    "ui_att_open_link": {"pl": "Otwórz stronę obecności – zalogujesz się jak zwykle, a hasło z kodu QR jest już w linku. Wybierz „Obecny” i zapisz.",
        "en": "Open the attendance page - you're logged in as usual and the QR password is already in the link. Pick \"Present\" and save."},
    "ui_att_open_pick": {"pl": "✋ Obecność w Twoich kursach – otwórz właściwą:",
        "en": "✋ Attendance in your courses - open the right one:"},
    "ui_att_no_modules": {"pl": "Twoje kursy nie mają modułów obecności.",
        "en": "Your courses have no attendance activities."},
    "ui_courses": {"pl": "📚 Twoje kursy:",
        "en": "📚 Your courses:"},
    "ui_back": {"pl": "↩️ Wróć",
        "en": "↩️ Back"},
    "ui_sections": {"pl": "Wybierz sekcję:",
        "en": "Pick a section:"},
    "ui_day": {"pl": "🗓 <b>Nowe i zmienione: {day}</b>",
        "en": "🗓 <b>New and changed: {day}</b>"},
    "ui_day_empty": {"pl": "Tego dnia nic się nie pojawiło.",
        "en": "Nothing appeared that day."},
    "ui_submit_help": {"pl": "📎 Wyślij mi plik (📎 → Plik), a zapytam, do którego zadania go oddać.",
        "en": "📎 Send me a file (📎 → File) and I'll ask which assignment it's for."},
    "ui_actions_off": {"pl": "Oddawanie zadań, fora i obecność są wyłączone. Włączysz je na komputerze/Pi:\npython -m moodle_sync set MOODLE_ACTIONS 1  (potem uruchom bota ponownie)",
        "en": "Submitting, forums and attendance are off. Turn them on on your computer/Pi:\npython -m moodle_sync set MOODLE_ACTIONS 1  (then restart the bot)"},
    "ui_no_assignments": {"pl": "Nie widzę teraz otwartych zadań z plikami.",
        "en": "No assignments accepting files right now."},
    "ui_pick_assignment": {"pl": "📎 Do którego zadania oddać <b>{file}</b>?",
        "en": "📎 Which assignment is <b>{file}</b> for?"},
    "ui_cancel": {"pl": "✖️ Anuluj",
        "en": "✖️ Cancel"},
    "ui_cancelled": {"pl": "Anulowano.",
        "en": "Cancelled."},
    "ui_assign_nofiles": {"pl": "To zadanie nie przyjmuje plików (pewnie tylko tekst online).",
        "en": "This assignment doesn't take files (probably online text only)."},
    "ui_need_types": {"pl": "Dozwolone formaty: {types}",
        "en": "Allowed types: {types}"},
    "ui_need_size": {"pl": "Maksymalny rozmiar: {size}",
        "en": "Maximum size: {size}"},
    "ui_send_again": {"pl": "Wyślij poprawny plik – trafi od razu do tego zadania.",
        "en": "Send a file that fits - it goes straight to this assignment."},
    "ui_assign_locked": {"pl": "Tego zadania nie można już zmienić (oddane do oceny albo zablokowane).",
        "en": "This submission can't be changed any more (submitted for grading or locked)."},
    "ui_submit_confirm": {"pl": "❓ <b>Oddać ten plik?</b>",
        "en": "❓ <b>Submit this file?</b>"},
    "ui_due": {"pl": "⏰ Termin: {when}",
        "en": "⏰ Due: {when}"},
    "ui_replaces": {"pl": "⚠️ Zastąpi obecne pliki: {files}",
        "en": "⚠️ Replaces the current files: {files}"},
    "ui_send": {"pl": "✅ Wyślij",
        "en": "✅ Send"},
    "ui_expired": {"pl": "To już nieaktualne – zacznij od nowa.",
        "en": "This has expired - start again."},
    "ui_sending": {"pl": "⏳ Wysyłam do Moodle…",
        "en": "⏳ Uploading to Moodle…"},
    "ui_submitted": {"pl": "✅ Zapisano w Moodle jako <b>{name}</b>.",
        "en": "✅ Saved in Moodle as <b>{name}</b>."},
    "ui_draft_note": {"pl": "To na razie wersja robocza – prowadzący wymaga kliknięcia „Prześlij do oceny”.",
        "en": "It's a draft for now - the teacher requires \"Submit for grading\"."},
    "ui_submit_grading": {"pl": "📨 Prześlij do oceny",
        "en": "📨 Submit for grading"},
    "ui_later": {"pl": "Później",
        "en": "Later"},
    "ui_graded_sent": {"pl": "📨 Przesłano do oceny (z akceptacją oświadczenia o samodzielności, jeśli było wymagane).",
        "en": "📨 Submitted for grading (accepting the submission statement, if required)."},
    "ui_forum_course": {"pl": "💬 W którym kursie napisać?",
        "en": "💬 Which course?"},
    "ui_forum_pick": {"pl": "Które forum?",
        "en": "Which forum?"},
    "ui_forum_none": {"pl": "Ten kurs nie ma forów.",
        "en": "This course has no forums."},
    "ui_forum_denied": {"pl": "Na tym forum nie możesz zakładać wątków (np. ogłoszenia prowadzącego).",
        "en": "You can't start discussions in this forum (e.g. the teacher's announcements)."},
    "ui_forum_subject": {"pl": "Napisz temat wątku.",
        "en": "Type the subject of the discussion."},
    "ui_forum_message": {"pl": "Teraz napisz treść.",
        "en": "Now type the message."},
    "ui_forum_preview": {"pl": "❓ <b>Opublikować na forum?</b>",
        "en": "❓ <b>Post it to the forum?</b>"},
    "ui_forum_posted": {"pl": "✅ Opublikowano na forum.",
        "en": "✅ Posted to the forum."},
    "ui_att_no_private": {"pl": "Obecność wymaga „private token”. Pobierz token jeszcze raz (raz):\npython -m moodle_sync token",
        "en": "Attendance needs the \"private token\". Get the token again (once):\npython -m moodle_sync token"},
    "ui_att_autologin_wait": {"pl": "Moodle pozwala otworzyć stronę z bota raz na ~6 minut – spróbuj za chwilę.",
        "en": "Moodle allows opening a page from the bot about once per 6 minutes - try again soon."},
    "ui_att_searching": {"pl": "🔎 Szukam dzisiejszych sesji obecności…",
        "en": "🔎 Looking for today's attendance sessions…"},
    "ui_att_none": {"pl": "Nie ma teraz sesji, w których możesz sam zaznaczyć obecność.\nMasz link albo kod QR od prowadzącego? Wyślij mi link albo zdjęcie kodu.",
        "en": "No sessions you can mark yourself right now.\nGot a link or a QR code from the teacher? Send me the link or a photo of the code."},
    "ui_att_pick": {"pl": "✋ Która sesja?",
        "en": "✋ Which session?"},
    "ui_att_no_form": {"pl": "Na tej stronie nie ma formularza obecności.",
        "en": "There's no attendance form on this page."},
    "ui_att_status": {"pl": "✋ <b>Obecność</b> – wybierz status:",
        "en": "✋ <b>Attendance</b> – pick your status:"},
    "ui_att_password": {"pl": "🔑 Ta sesja wymaga hasła od prowadzącego – napisz je (wiadomość od razu usunę).",
        "en": "🔑 This session needs the teacher's password - type it (I'll delete your message)."},
    "ui_att_confirm": {"pl": "❓ Zaznaczyć obecność: <b>{status}</b>?",
        "en": "❓ Mark attendance: <b>{status}</b>?"},
    "ui_att_done": {"pl": "Obecność zapisana.",
        "en": "Attendance recorded."},
    "ui_att_failed": {"pl": "Moodle nie przyjął obecności.",
        "en": "Moodle didn't accept it."},
    "ui_qr_no_tool": {"pl": "Nie umiem jeszcze czytać zdjęć z kodem QR – na Pi: sudo apt install zbar-tools\nAlbo zeskanuj kod aparatem i wyślij mi sam link.",
        "en": "I can't read QR photos yet - on the Pi: sudo apt install zbar-tools\nOr scan the code with your camera and send me the link."},
    "ui_qr_none": {"pl": "Na zdjęciu nie znalazłem kodu QR z obecnością. Pliki do zadań wysyłaj jako plik (📎 → Plik).",
        "en": "No attendance QR code in this photo. Send assignment files as a file (📎 → File)."},
    "bot_cmd_courses": {"pl": "Podgląd kursów i materiałów",
        "en": "Browse courses and materials"},
    "bot_cmd_today": {"pl": "Co nowego dziś (albo /dzis wczoraj, /dzis 12.10)",
        "en": "What's new today (or /today 1, /today 12.10)"},
    "bot_cmd_submit": {"pl": "Oddaj zadanie (wyślij plik)",
        "en": "Submit an assignment (send a file)"},
    "bot_cmd_forum": {"pl": "Napisz na forum kursu",
        "en": "Post to a course forum"},
    "bot_cmd_attendance": {"pl": "Zaznacz obecność (albo wyślij link / zdjęcie QR)",
        "en": "Mark attendance (or send the link / a QR photo)"},

    # --- storage ---
    "storage_disabled": {"pl": "Wysyłka do chmury wyłączona (brak RCLONE_REMOTE) - pliki zostają w folderze lokalnym.",
                         "en": "Cloud upload disabled (no RCLONE_REMOTE) - files stay in the local folder."},
    "storage_no_rclone": {"pl": "Nie znaleziono programu '{bin}' - zainstaluj rclone (docs: storage).",
                          "en": "Program '{bin}' not found - install rclone (docs: storage)."},
    "storage_no_remote": {"pl": "rclone nie ma remote'a '{remote}:' - skonfiguruj: rclone config",
                          "en": "rclone has no remote '{remote}:' - configure it: rclone config"},
    "storage_moving": {"pl": "Przenoszenie w chmurze: {n} plików (z {queued} w kolejce - reszta jest już na miejscu)",
                       "en": "Moving in the cloud: {n} files (of {queued} queued - the rest is already in place)"},
    "storage_list_failed": {"pl": "Nie udało się pobrać listy plików z chmury - przenosiny ponowię przy następnym przebiegu.",
                            "en": "Couldn't list the cloud files - moves will be retried next run."},
    "storage_move_gave_up": {"pl": "odpuszczam po {n} próbach: {path}", "en": "giving up after {n} attempts: {path}"},
    "storage_nothing": {"pl": "Brak folderu {dir} - nie ma nic do wysłania.", "en": "Folder {dir} doesn't exist - nothing to upload."},
    "storage_backup_failed": {"pl": "[kopia] nie udało się skopiować {name} (spróbuję następnym razem)",
                              "en": "[backup] couldn't copy {name} (will retry next time)"},

    # --- calendar ---
    "cal_deadlines": {"pl": "terminy", "en": "deadlines"},
    "cal_classes": {"pl": "zajęcia", "en": "classes"},
    "cal_course": {"pl": "Kurs", "en": "Course"},
    "cal_summary": {"pl": "Wydarzenia w Moodle: {events} | do dodania/aktualizacji: {upsert} | do usunięcia: {delete}",
                    "en": "Events in Moodle: {events} | to add/update: {upsert} | to delete: {delete}"},
    "cal_timeline_failed": {"pl": "[oś czasu] nie pobrano statusu zadań: {error}",
                            "en": "[timeline] couldn't get assignment status: {error}"},
    "cal_created": {"pl": "Utworzono kalendarz Google: {name}", "en": "Created Google calendar: {name}"},
    "cal_no_client_secret": {"pl": "Brak {file} - pobierz klienta OAuth z Google Cloud (docs: google-calendar).",
                             "en": "Missing {file} - download the OAuth client from Google Cloud (docs: google-calendar)."},
    "cal_authorized": {"pl": "Zapisano {file}. Traktuj go jak hasło.", "en": "Saved {file}. Treat it like a password."},
    "cal_not_configured": {"pl": "Kalendarz Google nieskonfigurowany (brak google_token.json).",
                           "en": "Google Calendar not configured (no google_token.json)."},
    "cal_no_libs": {"pl": "Brak bibliotek Google - uruchom: pip install -r requirements.txt",
                    "en": "Google libraries missing - run: pip install -r requirements.txt"},
    "notify_new_deadlines": {"pl": "Nowe terminy ({n})", "en": "New deadlines ({n})"},
    "notify_moved_deadlines": {"pl": "Zmienione terminy ({n})", "en": "Changed deadlines ({n})"},
    "ics_intro": {"pl": "Twój prywatny adres subskrypcji kalendarza Moodle (Outlook: Dodaj kalendarz -> Z internetu;\n"
                        "Apple: Plik -> Nowa subskrypcja). Adres zawiera tajny klucz - nie udostępniaj go:",
                  "en": "Your private Moodle calendar subscription URL (Outlook: Add calendar -> From internet;\n"
                        "Apple: File -> New Calendar Subscription). It contains a secret key - don't share it:"},
    "ics_unavailable": {"pl": "Ten serwer Moodle nie udostępnia eksportu kalendarza.",
                        "en": "This Moodle site doesn't offer calendar export."},

    # --- watch ---
    "watch_announcement": {"pl": "ogłoszenie: {title}", "en": "announcement: {title}"},
    "watch_forums_baseline": {"pl": "fora: zapamiętano {n} istniejących wątków (bez powiadomień)",
                              "en": "forums: remembered {n} existing discussions (no notifications)"},
    "watch_grades_baseline": {"pl": "oceny: zapamiętano {n} pozycji (bez powiadomień)",
                              "en": "grades: remembered {n} items (no notifications)"},
    "watch_forums_result": {"pl": "Ogłoszenia: nowych {n}", "en": "Announcements: {n} new"},
    "watch_forums_recent": {"pl": "Ogłoszenia: sprawdzone niedawno, pomijam", "en": "Announcements: checked recently, skipping"},
    "watch_grades_result": {"pl": "Oceny: nowych/zmienionych {n}", "en": "Grades: {n} new/changed"},
    "notify_grade_title": {"pl": "Ocena: {grade} — {name}", "en": "Grade: {grade} — {name}"},
    "grade_previous": {"pl": "(poprzednio: {old})", "en": "(previously: {old})"},
    "grade_feedback": {"pl": "Komentarz prowadzącego", "en": "Teacher's feedback"},

    # --- runner ---
    "notify_error_title": {"pl": "Błąd: {step}", "en": "Error: {step}"},
    "hint_moodle_token": {"pl": "Token Moodle wygasł albo został unieważniony (np. po zmianie hasła). "
                                "Odnów go: python -m moodle_sync token",
                          "en": "The Moodle token expired or was revoked (e.g. after a password change). "
                                "Renew it: python -m moodle_sync token"},
    "hint_google_token": {"pl": "Google odrzucił token. Zaloguj się ponownie: python -m moodle_sync calendar --auth "
                                "(i sprawdź, czy aplikacja w Google Cloud ma status 'In production').",
                          "en": "Google rejected the token. Log in again: python -m moodle_sync calendar --auth "
                                "(and check the Google Cloud app is 'In production')."},
    "hint_rclone_token": {"pl": "rclone nie może odświeżyć logowania do chmury: rclone config reconnect <remote>:",
                          "en": "rclone can't refresh the cloud login: rclone config reconnect <remote>:"},
    "hint_mass_move": {"pl": "Bezpiecznik: zmiana ustawień w .env przeniosłaby wiele plików, więc niczego nie ruszyłem. "
                             "Jeśli to zamierzone, zatwierdź /reorganize w bocie. Jeśli nie - sprawdź, czy w .env nie ma "
                             "sklejonej linii: python -m moodle_sync doctor",
                       "en": "Fuse: a change in .env would move many files, so nothing was touched. If it's intended, "
                             "confirm with /reorganize in the bot. If not, look for a glued line in .env: "
                             "python -m moodle_sync doctor"},
    "arch_cookie_help": {"pl": "Zaloguj się w przeglądarce na https://{host}{path}, potem F12 -> Aplikacja (Application) -> Pliki cookie -> https://{host}. Skopiuj wartość MoodleSession ze ścieżką (Path) {path}/ - jeśli jest kilka MoodleSession, weź to z tą ścieżką. Ciasteczko nie jest nigdzie zapisywane.",
        "en": "Log in in your browser at https://{host}{path}, then F12 -> Application -> Cookies -> https://{host}. Copy the value of MoodleSession with the path {path}/ - if there are several, take the one with this path. The cookie is not saved anywhere."},
    "arch_cookie_prompt": {"pl": "MoodleSession (niewidoczne przy wklejaniu): ",
        "en": "MoodleSession (hidden while pasting): "},
    "arch_session_expired": {"pl": "❌ Sesja nie działa albo wygasła - zaloguj się w przeglądarce jeszcze raz, skopiuj nowe ciasteczko i uruchom ponownie (pobrane pliki zostają, zacznie od miejsca, w którym skończył).",
        "en": "❌ The session doesn't work or has expired - log in again in the browser, copy the new cookie and run again (downloaded files stay, it continues where it stopped)."},
    "arch_courses": {"pl": "Kursy: {n}",
        "en": "Courses: {n}"},
    "arch_summary": {"pl": "Pobrano {ok} plików, błędów: {failed}. Folder: {dir}",
        "en": "Downloaded {ok} files, errors: {failed}. Folder: {dir}"},
    "arch_uploading": {"pl": "Kopiuję do chmury: {dest}",
        "en": "Copying to the cloud: {dest}"},
    "files_submissions_failed": {"pl": "Wysłane zadania: nie udało się sprawdzić ({error}) - spróbuję za godzinę.",
                                 "en": "Submitted work: check failed ({error}) - trying again in an hour."},
    "files_new_courses_title": {"pl": "Nowe kursy w Moodle ({n})", "en": "New Moodle courses ({n})"},
    "files_new_course_unmatched": {"pl": "❓ nie pasuje do planu studiów – przypisz go w /przypisz",
                                   "en": "❓ not in the study plan – assign it with /assign"},
    "files_relocated_title": {"pl": "Przeniesiono pliki do nowych folderów ({n})",
                              "en": "Files moved into the new folders ({n})"},
    "files_relocated_body": {"pl": "Po zmianie planu, przypisań albo aktualizacji. Dysk dogoni przy tej synchronizacji.",
                             "en": "After a change of the plan, assignments or an update. The cloud follows in this sync."},
    "cleanup_duplicates": {"pl": "W chmurze: zdublowane foldery/pliki o tej samej nazwie: {n} (zostaną scalone)",
                           "en": "Cloud: duplicated folders/files with the same name: {n} (they'll be merged)"},
    "hint_network": {"pl": "Brak sieci / DNS - sprawdź połączenie z internetem.",
                     "en": "No network / DNS - check the internet connection."},
    "hint_server_down": {"pl": "Serwer {host} nie odpowiada (nieudane synchronizacje z rzędu: {n}). Zwykle to "
                               "chwilowa awaria po stronie uczelni - spróbuję ponownie przy następnej synchronizacji. "
                               "Pełny komunikat: /bledy",
                         "en": "The server {host} isn't responding (failed syncs in a row: {n}). Usually a short "
                               "outage on the university's side - I'll try again on the next sync. Full output: /errors"},
    "run_transient_wait": {"pl": "Problem z siecią lub serwerem ({n}/{runs}) - powiadomię, jeśli się powtórzy.",
                           "en": "Network or server problem ({n}/{runs}) - I'll notify you if it happens again."},
    "weekly_title": {"pl": "Działam — podsumowanie tygodnia", "en": "Still running — weekly summary"},
    "weekly_counts": {"pl": "W tym tygodniu: {files} nowych plików, {posts} ogłoszeń, {grades} ocen.",
                      "en": "This week: {files} new files, {posts} announcements, {grades} grades."},
    "weekly_deadlines": {"pl": "Terminy na najbliższe 7 dni:", "en": "Deadlines in the next 7 days:"},
    "weekly_none": {"pl": "brak 🎉", "en": "none 🎉"},
    "weekly_deadlines_failed": {"pl": "(Nie udało się pobrać terminów: {error})", "en": "(Couldn't get deadlines: {error})"},

    # --- Telegram bot ---
    "bot_help": {"pl": "🧩 /menu — wszystko jako kafelki. Każdą komendę z listy możesz też wpisać.\n\n"
                       "📅 Na co dzień\n/terminy — najbliższe terminy (14 dni)\n/nowe — ostatnio pobrane materiały\n"
                       "/oceny — ostatnie oceny\n/kursy — podgląd kursów i materiałów\n"
                       "/dzis — co nowego dziś (/dzis wczoraj, /dzis 12.10)\n"
                       "/szukaj — znajdź pobrany plik (np. /szukaj wykład 3)\n\n"
                       "✍️ W Moodle\n/oddaj — oddaj zadanie (albo po prostu wyślij plik)\n/forum — napisz na forum\n"
                       "/obecnosc — zaznacz obecność (albo wyślij link / zdjęcie kodu QR)\n\n"
                       "🗂 Studia\n/plan — semestry i przedmioty\n/obieralne — wybierz przedmioty obieralne\n"
                       "/przypisz — przypisz kursy z Moodle do przedmiotów\n"
                       "/karta — link do karty przedmiotu spoza katalogu\n\n"
                       "⚙️ Ustawienia\n/ustawienia — powiadomienia, cisza nocna, przypomnienia i ustawienia każdego kursu\n"
                       "/pauza — wstrzymaj albo wznów synchronizację\n\n"
                       "🛠 Serwis\n/status — stan automatu\n/bledy — szczegóły ostatnich błędów\n"
                       "/sync — synchronizuj teraz (wszystko albo jeden kurs)\n/porzadki — usuń stare kopie plików\n"
                       "/reorganize — zatwierdź przeniesienie plików (np. do folderów semestrów)\n"
                       "/update — zainstaluj najnowszą wersję\n/rollback — wróć do poprzedniej wersji\n/pomoc — ta lista",
                 "en": "🧩 /menu — everything as tiles. You can also type any command below.\n\n"
                       "📅 Every day\n/deadlines — upcoming deadlines (14 days)\n/new — recently downloaded materials\n"
                       "/grades — latest grades\n/courses — browse courses and materials\n"
                       "/today — what's new today (/today 1, /today 12.10)\n"
                       "/search — find a downloaded file (e.g. /search lecture 3)\n\n"
                       "✍️ In Moodle\n/submit — submit an assignment (or just send a file)\n/forum — post to a forum\n"
                       "/attendance — mark attendance (or send the link / a QR photo)\n\n"
                       "🗂 Studies\n/plan — semesters and subjects\n/electives — pick your elective subjects\n"
                       "/assign — assign Moodle courses to subjects\n"
                       "/card — a card link for a subject outside the catalogue\n\n"
                       "⚙️ Settings\n/settings — notifications, quiet hours, reminders and each course's settings\n"
                       "/pause — pause or resume the sync\n\n"
                       "🛠 Service\n/status — status of the sync\n/errors — details of the last errors\n"
                       "/sync — sync now (everything or one course)\n/cleanup — delete old copies of files\n"
                       "/reorganize — confirm moving files (e.g. into semester folders)\n"
                       "/update — install the newest version\n/rollback — go back to the previous version\n/help — this list"},
    "bot_cmd_deadlines": {"pl": "Najbliższe terminy (14 dni)", "en": "Upcoming deadlines (14 days)"},
    "bot_cmd_new": {"pl": "Ostatnio pobrane materiały", "en": "Recently downloaded materials"},
    "bot_cmd_grades": {"pl": "Ostatnie oceny", "en": "Latest grades"},
    "bot_cmd_status": {"pl": "Stan automatu", "en": "Status of the sync"},
    "bot_cmd_sync": {"pl": "Synchronizuj teraz (wszystko albo jeden kurs)", "en": "Sync now (everything or one course)"},
    "bot_cmd_plan": {"pl": "Semestry i przedmioty", "en": "Semesters and subjects"},
    "bot_cmd_reorganize": {"pl": "Zatwierdź przeniesienie plików do nowych folderów",
                           "en": "Confirm moving files into the new folders"},
    "bot_reorganize_started": {"pl": "Przenoszę pliki do nowych folderów…", "en": "Moving files into the new folders…"},
    "bot_reorganize_done": {"pl": "Przenoszenie zakończone (chmura zaktualizuje się przy najbliższej synchronizacji)",
                            "en": "Moving finished (the cloud catches up on the next sync)"},
    "bot_cmd_help": {"pl": "Lista komend", "en": "List of commands"},
    "bot_cmd_pause": {"pl": "Wstrzymaj albo wznów synchronizację", "en": "Pause or resume the sync"},
    "run_paused": {"pl": "⏸ Synchronizacja wstrzymana {when} (/pauza w bocie) - nic nie robię.",
                   "en": "⏸ Sync paused {when} (/pause in the bot) - doing nothing."},
    "ui_pause_title": {"pl": "⏸ <b>Wstrzymywanie synchronizacji</b>\nWstrzymana kopia nie pobiera plików, nie zmienia "
                             "kalendarza i nie wysyła powiadomień. Po wznowieniu nadrobi wszystko przy najbliższej "
                             "synchronizacji.\n",
                       "en": "⏸ <b>Pausing the sync</b>\nA paused site downloads nothing, leaves the calendar alone and "
                             "sends no notifications. Once resumed, the next sync catches up on everything.\n"},
    "ui_site_unavailable": {"pl": "⚠️ Nie udało się zajrzeć do {error}", "en": "⚠️ Couldn't look into {error}"},
    "ui_search_help": {"pl": "🔎 Napisz, czego szukać: /szukaj wykład 3 (kurs albo nazwa pliku, bez polskich znaków też zadziała)",
        "en": "🔎 Tell me what to look for: /search lecture 3 (course or file name)"},
    "ui_search_none": {"pl": "🔎 Nic nie pasuje do „{query}” wśród pobranych plików.",
        "en": "🔎 Nothing among the downloaded files matches \"{query}\"."},
    "ui_search_found": {"pl": "🔎 Pasujące pliki ({n}) dla „{query}”, najnowsze pierwsze:",
        "en": "🔎 Matching files ({n}) for \"{query}\", newest first:"},
    "bot_cmd_search": {"pl": "Znajdź pobrany plik (np. /szukaj wykład 3)", "en": "Find a downloaded file (e.g. /search lecture 3)"},
    "ui_pause_running": {"pl": "✅ {site}: działa", "en": "✅ {site}: running"},
    "ui_pause_paused": {"pl": "⏸ {site}: wstrzymana {when}", "en": "⏸ {site}: paused {when}"},
    "ui_pause_missing": {"pl": "❓ {site}: nie ma takiego folderu – sprawdź OTHER_SITES",
                         "en": "❓ {site}: no such folder – check OTHER_SITES"},
    "ui_pause_until": {"pl": "do {when}", "en": "until {when}"},
    "ui_pause_indefinitely": {"pl": "do odwołania", "en": "until resumed"},
    "ui_pause_day": {"pl": "⏸ {site}: 1 dzień", "en": "⏸ {site}: 1 day"},
    "ui_pause_week": {"pl": "7 dni", "en": "7 days"},
    "ui_pause_resume": {"pl": "▶️ {site}: wznów", "en": "▶️ {site}: resume"},
    "bot_cmd_update": {"pl": "Zainstaluj najnowszą wersję z GitHuba", "en": "Install the newest version from GitHub"},
    "bot_cmd_rollback": {"pl": "Wróć do poprzedniej wersji", "en": "Go back to the previous version"},
    "bot_update_checking": {"pl": "Szukam nowej wersji na GitHubie…", "en": "Checking GitHub for a new version…"},
    "bot_update_latest": {"pl": "{version} to najnowsza wersja.", "en": "{version} is the newest version."},
    "bot_update_installing": {"pl": "Instaluję {tag} (teraz {version}). Zależności mogą instalować się kilka minut…",
                              "en": "Installing {tag} (now {version}). Dependencies may take a few minutes…"},
    "bot_update_failed": {"pl": "Aktualizacja nie udała się, działa dalej {version}.",
                          "en": "Update failed, still running {version}."},
    "bot_update_restart": {"pl": "Zainstalowano {tag}, restartuję bota… Jeśli coś jest nie tak: /rollback",
                           "en": "{tag} installed, restarting the bot… If something is wrong: /rollback"},
    "bot_rollback_none": {"pl": "Nie ma poprzedniej wersji do przywrócenia.",
                          "en": "There is no previous version to go back to."},
    "bot_rollback_restart": {"pl": "Wracam do {version}, restartuję bota…", "en": "Back to {version}, restarting the bot…"},
    "bot_no_deadlines": {"pl": "Brak terminów w ciągu najbliższych 14 dni.", "en": "No deadlines in the next 14 days."},
    "bot_deadlines_header": {"pl": "Najbliższe terminy (14 dni)", "en": "Upcoming deadlines (14 days)"},
    "bot_no_new": {"pl": "Nie pobrano jeszcze nowych plików.", "en": "No new files downloaded yet."},
    "bot_new_header": {"pl": "Ostatnio pobrane", "en": "Recently downloaded"},
    "bot_no_grades": {"pl": "Brak ocen.", "en": "No grades."},
    "bot_grades_header": {"pl": "Oceny (najnowsze na górze)", "en": "Grades (newest first)"},
    "bot_status_header": {"pl": "Status", "en": "Status"},
    "bot_last_run": {"pl": "Ostatni przebieg: {when} ({secs} s)", "en": "Last run: {when} ({secs} s)"},
    "bot_next_run": {"pl": "Następny: ok. {time}", "en": "Next: around {time}"},
    "bot_never_ran": {"pl": "Automat jeszcze się nie uruchomił.", "en": "The sync hasn't run yet."},
    "bot_files_count": {"pl": "Plików w archiwum: {n}", "en": "Files in the archive: {n}"},
    "bot_disk": {"pl": "Wolne miejsce: {free:.1f} GB z {total:.0f} GB", "en": "Free space: {free:.1f} GB of {total:.0f} GB"},
    "bot_uptime": {"pl": "Czas działania: {d} d {h} h", "en": "Uptime: {d} d {h} h"},
    "bot_sync_started": {"pl": "Uruchamiam synchronizację…", "en": "Starting the sync…"},
    "bot_sync_busy": {"pl": "Synchronizacja właśnie trwa - sprawdź /status za chwilę.",
                      "en": "A sync is running right now - check /status in a moment."},
    "bot_sync_done": {"pl": "Synchronizacja zakończona", "en": "Sync finished"},
    "bot_not_configured": {"pl": "Brak TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID - uruchom: python -m moodle_sync bot --setup",
                           "en": "Missing TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID - run: python -m moodle_sync bot --setup"},
    "bot_running": {"pl": "Bot działa, czekam na komendy… (Ctrl+C kończy)", "en": "Bot running, waiting for commands… (Ctrl+C to stop)"},
    "bot_need_token": {"pl": "Najpierw dopisz do .env: TELEGRAM_BOT_TOKEN=<token od @BotFather>",
                       "en": "First add to .env: TELEGRAM_BOT_TOKEN=<token from @BotFather>"},
    "bot_bad_token": {"pl": "Telegram odrzucił token - sprawdź TELEGRAM_BOT_TOKEN.", "en": "Telegram rejected the token - check TELEGRAM_BOT_TOKEN."},
    "bot_send_message": {"pl": "Otwórz Telegram, znajdź @{username} i wyślij mu dowolną wiadomość (np. /start). Czekam do 3 minut…",
                         "en": "Open Telegram, find @{username} and send it any message (e.g. /start). Waiting up to 3 minutes…"},
    "bot_connected": {"pl": "Połączono! Tu będą przychodzić powiadomienia z Moodle.",
                      "en": "Connected! Moodle notifications will arrive here."},
    "bot_setup_done": {"pl": "Zapisano TELEGRAM_CHAT_ID={chat_id} w .env. Gotowe.", "en": "Saved TELEGRAM_CHAT_ID={chat_id} to .env. Done."},
    "bot_setup_timeout": {"pl": "Nie dostałem wiadomości w ciągu 3 minut - spróbuj ponownie.",
                          "en": "No message received within 3 minutes - try again."},

    # --- doctor ---
    "doc_header": {"pl": "Sprawdzam konfigurację…", "en": "Checking the configuration…"},
    "doc_no_env": {"pl": "Brak pliku .env - uruchom: python -m moodle_sync setup",
                   "en": "No .env file - run: python -m moodle_sync setup"},
    "doc_env_bad_line": {"pl": ".env, linia {n}: brak '=' i brak '#' - linia jest pomijana (dodaj '#' na początku)",
                         "en": ".env, line {n}: no '=' and no '#' - the line is ignored (add '#' in front)"},
    "doc_env_glued": {"pl": ".env, linia {n}: wartość {key} zawiera kolejne ustawienie - dwie linie sklejone w jedną "
                            "(brak nowej linii). Popraw: python -m moodle_sync set <KLUCZ> <WARTOŚĆ>",
                      "en": ".env, line {n}: the value of {key} contains another setting - two lines glued into one "
                            "(missing newline). Fix: python -m moodle_sync set <KEY> <VALUE>"},
    "doc_settings": {"pl": "Język: {lang}, nazwa: {label}, foldery: {folders}",
                     "en": "Language: {lang}, label: {label}, folders: {folders}"},
    "set_bad_key": {"pl": "Nieprawidłowa nazwa ustawienia: {key} (dozwolone: WIELKIE_LITERY_I_CYFRY)",
                    "en": "Invalid setting name: {key} (allowed: UPPER_CASE_AND_DIGITS)"},
    "set_done": {"pl": "Zapisano w .env: {key}={value}", "en": "Saved to .env: {key}={value}"},
    "doc_no_url": {"pl": "Brak MOODLE_BASE_URL w .env - uruchom: python -m moodle_sync setup",
                   "en": "No MOODLE_BASE_URL in .env - run: python -m moodle_sync setup"},
    "doc_site_ok": {"pl": "Moodle: {name} ({url})", "en": "Moodle: {name} ({url})"},
    "doc_site_failed": {"pl": "Nie mogę połączyć się z {url}: {error}", "en": "Can't connect to {url}: {error}"},
    "doc_token_ok": {"pl": "Token działa - zalogowano jako {name} (Moodle {release})",
                     "en": "Token works - logged in as {name} (Moodle {release})"},
    "doc_token_failed": {"pl": "Token nie działa: {error} -> python -m moodle_sync token",
                         "en": "Token doesn't work: {error} -> python -m moodle_sync token"},
    "doc_fn_missing": {"pl": "Token nie ma dostępu do {fn} - nie zadziała: {feature}",
                       "en": "The token can't use {fn} - this won't work: {feature}"},
    "doc_fn_courses": {"pl": "lista kursów", "en": "course list"},
    "doc_fn_files": {"pl": "pobieranie plików", "en": "file downloads"},
    "doc_fn_calendar": {"pl": "kalendarz", "en": "calendar"},
    "doc_fn_forums": {"pl": "ogłoszenia", "en": "announcements"},
    "doc_fn_grades": {"pl": "oceny", "en": "grades"},
    "doc_courses": {"pl": "Kursy: {n}", "en": "Courses: {n}"},
    "doc_folder": {"pl": "Folder na pliki: {dir} (wolne: {free:.1f} GB)", "en": "Download folder: {dir} (free: {free:.1f} GB)"},
    "doc_folder_failed": {"pl": "Nie mogę użyć folderu {dir}: {error}", "en": "Can't use folder {dir}: {error}"},
    "doc_storage": {"pl": "Chmura: {status}", "en": "Cloud: {status}"},
    "doc_calendar": {"pl": "Kalendarz Google: {status}", "en": "Google Calendar: {status}"},
    "doc_notify": {"pl": "Powiadomienia: {channels}", "en": "Notifications: {channels}"},
    "doc_none": {"pl": "brak", "en": "none"},
    "doc_healthcheck": {"pl": "Alarm „nie działa” (healthchecks.io)", "en": "Dead-man alarm (healthchecks.io)"},
    "doc_courses_file": {"pl": "Plik {file} poprawny", "en": "File {file} is valid"},
    "doc_courses_file_bad": {"pl": "Błąd w pliku {file}: {error}", "en": "Error in {file}: {error}"},
    "doc_all_ok": {"pl": "Wszystko w porządku. ✨", "en": "All good. ✨"},
    "doc_problems": {"pl": "Problemów do naprawy: {n} (opis przy ❌).", "en": "Problems to fix: {n} (see ❌ lines)."},

    # --- setup wizard ---
    "wiz_cancelled": {"pl": "Przerwano. Kreator możesz uruchomić ponownie w każdej chwili.",
                      "en": "Cancelled. You can run the wizard again any time."},
    "wiz_rules_header": {"pl": "Zanim zaczniesz - zasady", "en": "Before you start - the rules"},
    "wiz_rules_text": {"pl": "moodle-sync jest do użytku OSOBISTEGO, na Twoim własnym koncie:\n"
                             "  • materiały z kursów należą do prowadzących - trzymaj je prywatnie, nie udostępniaj\n"
                             "    folderu ani linków publicznie i nie wrzucaj ich na grupy roku,\n"
                             "  • ogłoszenia mogą zawierać dane innych studentów - nie przesyłaj ich dalej,\n"
                             "  • token to hasło - nie dawaj go nikomu i nie uruchamiaj programu dla innych,\n"
                             "  • przestrzegaj regulaminów swojej uczelni.\n"
                             "Dane zostają na Twoim komputerze i w usługach, które sam wybierzesz (projekt nie ma serwerów).\n"
                             "Więcej: docs/pl/responsible-use.md oraz PRIVACY.md",
                       "en": "moodle-sync is for PERSONAL use, on your own account:\n"
                             "  • course materials belong to the teachers - keep them private, never share the folder\n"
                             "    or links publicly, don't post them to group chats,\n"
                             "  • announcements may contain other students' data - don't forward them,\n"
                             "  • the token is a password - never give it to anyone or run the tool for others,\n"
                             "  • follow your university's rules.\n"
                             "Your data stays on your computer and in services you choose (the project has no servers).\n"
                             "More: docs/en/responsible-use.md and PRIVACY.md"},
    "wiz_rules_continue": {"pl": "Enter = rozumiem, dalej (Ctrl+C = przerwij) ", "en": "Enter = I understand, continue (Ctrl+C = cancel) "},
    "wiz_site_header": {"pl": "1/6  Adres Twojego Moodle", "en": "1/6  Your Moodle address"},
    "wiz_site_help": {"pl": "Wklej adres strony Moodle Twojej uczelni - może być dowolna jej podstrona,\n"
                            "np. https://moodle.example.edu.pl/2025/my/",
                      "en": "Paste the address of your school's Moodle - any page of it works,\n"
                            "e.g. https://moodle.example.edu/my/"},
    "wiz_site_prompt": {"pl": "Adres Moodle", "en": "Moodle address"},
    "wiz_site_ok": {"pl": "Znaleziono: {name} ({url})", "en": "Found: {name} ({url})"},
    "wiz_site_failed": {"pl": "{url} nie odpowiada jak Moodle z włączoną aplikacją mobilną ({error}). Sprawdź adres.",
                        "en": "{url} doesn't respond like Moodle with the mobile app enabled ({error}). Check the address."},
    "wiz_token_header": {"pl": "2/6  Dostęp do Twojego konta (token)", "en": "2/6  Access to your account (token)"},
    "wiz_token_keep": {"pl": "Obecny token działa ({name}). Zostawić go?", "en": "The current token works ({name}). Keep it?"},
    "wiz_token_existing_invalid": {"pl": "Obecny token nie działa - zdobądźmy nowy.", "en": "The current token doesn't work - let's get a new one."},
    "wiz_login_sso": {"pl": "Ten Moodle loguje przez przeglądarkę (SSO: konto uczelniane / Microsoft / Google).\n"
                            "Wybierz „przeglądarka” - login i hasło Moodle tu nie zadziałają.",
                      "en": "This Moodle logs in through the browser (SSO: university / Microsoft / Google account).\n"
                            "Pick \"browser\" - a Moodle username and password won't work here."},
    "wiz_login_password": {"pl": "Ten Moodle loguje zwykłym formularzem (login i hasło Moodle).\n"
                                 "Wybierz „login i hasło” - logowanie przez przeglądarkę pokaże tu błąd "
                                 "„Wtyczka nie jest włączona lub skonfigurowana”.",
                           "en": "This Moodle uses a normal login form (Moodle username and password).\n"
                                 "Pick \"username and password\" - the browser method would show "
                                 "\"The plugin is not enabled or configured\" here."},
    "wiz_recommended": {"pl": "polecane dla tego Moodle", "en": "recommended for this Moodle"},
    "wiz_method_prompt": {"pl": "Jak zdobyć token?", "en": "How to get the token?"},
    "wiz_method_sso": {"pl": "Przez przeglądarkę (SSO, np. logowanie uczelniane / Microsoft / Google)",
                       "en": "Via the browser (SSO, e.g. university / Microsoft / Google login)"},
    "wiz_method_password": {"pl": "Login i hasło Moodle", "en": "Moodle username and password"},
    "wiz_method_paste": {"pl": "Mam już token - wkleję go", "en": "I already have a token - I'll paste it"},
    "wiz_sso_steps": {"pl": "\nZa chwilę otworzy się przeglądarka (albo otwórz ten adres ręcznie):\n  {url}\n\n"
                            "  1. Zaloguj się jak zwykle. Potem strona „nic nie zrobi” albo zapyta o aplikację Moodle -\n"
                            "     to normalne (ewentualne okienko anuluj).\n"
                            "  2. Naciśnij F12 i otwórz zakładkę Console (Konsola). Zobaczysz błąd w stylu:\n"
                            "       Failed to launch 'moodlemobile://token=AbCd...'\n"
                            "     (Firefox: zakładka Sieć / Network -> ostatnie przekierowanie.)\n"
                            "  3. Skopiuj adres zaczynający się od moodlemobile://token= i wklej go poniżej.\n",
                      "en": "\nA browser will open now (or open this address manually):\n  {url}\n\n"
                            "  1. Log in as usual. Afterwards the page will \"do nothing\" or ask about the Moodle app -\n"
                            "     that's expected (cancel the popup if there is one).\n"
                            "  2. Press F12 and open the Console tab. You'll see an error like:\n"
                            "       Failed to launch 'moodlemobile://token=AbCd...'\n"
                            "     (Firefox: Network tab -> the last redirect.)\n"
                            "  3. Copy the address starting with moodlemobile://token= and paste it below.\n"},
    "wiz_sso_paste": {"pl": "Wklej moodlemobile://token=... (Enter = wróć)", "en": "Paste moodlemobile://token=... (Enter = back)"},
    "wiz_sso_bad": {"pl": "To nie wygląda na token - skopiuj cały adres moodlemobile://token=...",
                    "en": "That doesn't look like a token - copy the whole moodlemobile://token=... address"},
    "wiz_password_note": {"pl": "Hasło trafia tylko do Twojego Moodle (HTTPS), jednorazowo, i nie jest nigdzie zapisywane.",
                          "en": "The password goes only to your Moodle (HTTPS), once, and is never stored."},
    "wiz_username": {"pl": "Login", "en": "Username"},
    "wiz_password": {"pl": "Hasło (nie będzie widoczne)", "en": "Password (hidden)"},
    "wiz_password_failed": {"pl": "Logowanie nie powiodło się: {error}", "en": "Login failed: {error}"},
    "wiz_paste_token": {"pl": "Token", "en": "Token"},
    "wiz_token_invalid": {"pl": "Token nie działa: {error}", "en": "The token doesn't work: {error}"},
    "wiz_token_ok": {"pl": "Zalogowano jako {name}. Token zapisany w .env (traktuj go jak hasło).",
                     "en": "Logged in as {name}. Token saved to .env (treat it like a password)."},
    "wiz_courses_found": {"pl": "Twoich kursów: {n}", "en": "Your courses: {n}"},
    "wiz_basics_header": {"pl": "3/6  Nazwa i folder", "en": "3/6  Name and folder"},
    "wiz_label_prompt": {"pl": "Krótka nazwa uczelni (do nazw kalendarzy, np. UNI)",
                         "en": "Short name of your school (for calendar names, e.g. MIT)"},
    "wiz_folder_help": {"pl": "Gdzie zapisywać materiały? Wskazówka: jeśli masz na komputerze Dysk Google / OneDrive /\n"
                              "Dropbox, podaj folder wewnątrz nich (np. C:\\Users\\Ty\\OneDrive\\Moodle) - wtedy pliki\n"
                              "trafią do chmury bez żadnej dodatkowej konfiguracji.",
                        "en": "Where to save the materials? Tip: if you have Google Drive / OneDrive / Dropbox on your\n"
                              "computer, point to a folder inside it (e.g. C:\\Users\\You\\OneDrive\\Moodle) - files then\n"
                              "reach the cloud with no extra setup."},
    "wiz_folder_prompt": {"pl": "Folder na materiały", "en": "Folder for materials"},
    "wiz_notify_header": {"pl": "4/6  Powiadomienia (opcjonalne)", "en": "4/6  Notifications (optional)"},
    "wiz_notify_help": {"pl": "Możesz wybrać kilka. Telegram jako jedyny obsługuje też komendy (/terminy, /sync...).\n"
                              "Kanał ma być PRYWATNY (Twój czat / Twój serwer) - powiadomienia zawierają treść ogłoszeń i Twoje oceny.",
                        "en": "You can pick several. Only Telegram also supports commands (/deadlines, /sync...).\n"
                              "Keep the channel PRIVATE (your own chat / server) - notifications contain announcements and your grades."},
    "wiz_notify_current": {"pl": "Obecnie skonfigurowane: {channels}", "en": "Currently configured: {channels}"},
    "wiz_keep_existing": {"pl": "Zostawić obecne ustawienia?", "en": "Keep the current settings?"},
    "wiz_telegram_q": {"pl": "Telegram?", "en": "Telegram?"},
    "wiz_telegram_steps": {"pl": "  1. W Telegramie otwórz @BotFather i wyślij /newbot\n"
                                 "  2. Podaj nazwę i login kończący się na 'bot'\n"
                                 "  3. Skopiuj token (wygląda jak 123456789:AAH...)",
                           "en": "  1. In Telegram, open @BotFather and send /newbot\n"
                                 "  2. Choose a name and a username ending in 'bot'\n"
                                 "  3. Copy the token (looks like 123456789:AAH...)"},
    "wiz_telegram_token": {"pl": "Token bota", "en": "Bot token"},
    "wiz_discord_q": {"pl": "Discord?", "en": "Discord?"},
    "wiz_discord_steps": {"pl": "  Na swoim (np. prywatnym, tylko dla siebie) serwerze Discord: ustawienia kanału ->\n"
                                "  Integracje -> Webhooki -> Nowy webhook -> Kopiuj URL webhooka",
                          "en": "  On your (e.g. private, just-for-you) Discord server: channel settings ->\n"
                                "  Integrations -> Webhooks -> New Webhook -> Copy Webhook URL"},
    "wiz_discord_url": {"pl": "URL webhooka", "en": "Webhook URL"},
    "wiz_ntfy_q": {"pl": "ntfy (aplikacja push, bez konta)?", "en": "ntfy (push app, no account)?"},
    "wiz_ntfy_topic": {"pl": "Temat (działa jak hasło - zostaw losowy)", "en": "Topic (works like a password - keep it random)"},
    "wiz_ntfy_steps": {"pl": "  Zainstaluj aplikację ntfy -> + -> Subscribe to topic -> wpisz: {topic}",
                       "en": "  Install the ntfy app -> + -> Subscribe to topic -> enter: {topic}"},
    "wiz_email_q": {"pl": "E-mail?", "en": "E-mail?"},
    "wiz_email_help": {"pl": "  Gmail: potrzebne „hasło do aplikacji” (Konto Google -> Bezpieczeństwo -> Weryfikacja\n"
                             "  dwuetapowa -> Hasła do aplikacji), NIE Twoje zwykłe hasło.",
                       "en": "  Gmail: you need an \"app password\" (Google Account -> Security -> 2-Step Verification ->\n"
                             "  App passwords), NOT your normal password."},
    "wiz_email_user": {"pl": "Login SMTP (adres e-mail)", "en": "SMTP login (e-mail address)"},
    "wiz_email_password": {"pl": "Hasło SMTP / hasło aplikacji (nie będzie widoczne)", "en": "SMTP / app password (hidden)"},
    "wiz_email_to": {"pl": "Wysyłaj na adres", "en": "Send to"},
    "wiz_test_title": {"pl": "Test powiadomień", "en": "Notification test"},
    "wiz_test_body": {"pl": "Jeśli to widzisz, powiadomienia z moodle-sync działają. 🎉",
                      "en": "If you can see this, moodle-sync notifications work. 🎉"},
    "wiz_test_sent": {"pl": "Wysłano test na: {channels} - sprawdź, czy doszedł.", "en": "Test sent to: {channels} - check it arrived."},
    "wiz_storage_header": {"pl": "5/6  Chmura (opcjonalne)", "en": "5/6  Cloud storage (optional)"},
    "wiz_storage_help": {"pl": "Jeśli folder z kroku 3 jest w Dysku Google/OneDrive na tym komputerze - możesz to pominąć.\n"
                               "rclone przydaje się na Raspberry Pi/serwerze (docs: storage).",
                         "en": "If the folder from step 3 is inside Google Drive/OneDrive on this computer - skip this.\n"
                               "rclone is useful on a Raspberry Pi/server (docs: storage)."},
    "wiz_storage_no_rclone": {"pl": "rclone nie jest zainstalowany - pomijam (instrukcja: docs/pl/storage.md).",
                              "en": "rclone is not installed - skipping (guide: docs/en/storage.md)."},
    "wiz_storage_no_remotes": {"pl": "rclone nie ma żadnego remote'a - uruchom 'rclone config' (docs/pl/storage.md), potem ponownie kreator.",
                               "en": "rclone has no remotes - run 'rclone config' (docs/en/storage.md), then the wizard again."},
    "wiz_storage_remotes": {"pl": "Remote'y rclone: {remotes}", "en": "rclone remotes: {remotes}"},
    "wiz_storage_remote": {"pl": "Nazwa remote'u - to, co na liście wyżej stoi przed dwukropkiem, np. gdrive "
                                 "(puste = bez chmury)",
                           "en": "Remote name - what stands before the colon in the list above, e.g. gdrive "
                                 "(empty = no cloud)"},
    "wiz_storage_dest": {"pl": "Folder w chmurze na materiały, np. Studia/Moodle (powstanie sam; niczego w nim nie usuwam)",
                         "en": "Folder in the cloud for the materials, e.g. Studies/Moodle (created if needed; "
                               "nothing in it is deleted)"},
    "wiz_calendar_header": {"pl": "6/6  Kalendarz Google (opcjonalne)", "en": "6/6  Google Calendar (optional)"},
    "wiz_calendar_ok": {"pl": "Kalendarz Google już skonfigurowany.", "en": "Google Calendar already configured."},
    "wiz_calendar_help": {"pl": "Wymaga jednorazowej konfiguracji w Google Cloud (~10 min): docs/pl/google-calendar.md\n"
                                "Outlook/Apple: zamiast tego użyj adresu z: python -m moodle_sync ics",
                          "en": "Needs a one-time Google Cloud setup (~10 min): docs/en/google-calendar.md\n"
                                "Outlook/Apple: use the URL from: python -m moodle_sync ics instead"},
    "wiz_calendar_login_q": {"pl": "Znaleziono client_secret.json - zalogować do Google teraz?",
                             "en": "Found client_secret.json - log in to Google now?"},
    "wiz_first_header": {"pl": "Pierwsza synchronizacja", "en": "First sync"},
    "wiz_first_prompt": {"pl": "Na Twoich kursach jest {n} plików (~{mb:.0f} MB). Co zrobić?",
                         "en": "Your courses have {n} files (~{mb:.0f} MB). What to do?"},
    "wiz_first_all": {"pl": "Pobierz wszystko teraz", "en": "Download everything now"},
    "wiz_first_baseline": {"pl": "Pomiń istniejące, pobieraj tylko nowe od teraz", "en": "Skip existing, only download new ones from now on"},
    "wiz_first_later": {"pl": "Później", "en": "Later"},
    "wiz_done_header": {"pl": "Gotowe!", "en": "Done!"},
    "wiz_done_common": {"pl": "Sprawdzenie całości:  python -m moodle_sync doctor\nDokumentacja:         docs/pl/",
                        "en": "Check everything:  python -m moodle_sync doctor\nDocumentation:     docs/en/"},
    "wiz_done_windows": {"pl": "Ręcznie: dwuklik na sync.bat\n"
                               "Automatycznie co 30 min, gdy komputer jest włączony:\n"
                               "  powershell -ExecutionPolicy Bypass -File deploy\\windows\\schedule.ps1",
                         "en": "Manually: double-click sync.bat\n"
                               "Automatically every 30 min while the computer is on:\n"
                               "  powershell -ExecutionPolicy Bypass -File deploy\\windows\\schedule.ps1"},
    "wiz_done_macos": {"pl": "Ręcznie: ./sync.sh\nAutomatycznie co 30 min, gdy Mac jest włączony:\n  bash deploy/macos/schedule.sh",
                       "en": "Manually: ./sync.sh\nAutomatically every 30 min while the Mac is on:\n  bash deploy/macos/schedule.sh"},
    "wiz_done_linux": {"pl": "Ręcznie: ./sync.sh\nAutomatycznie na tym komputerze: bash deploy/linux/schedule-user.sh\n"
                             "Raspberry Pi / serwer 24/7:      bash deploy/linux/install-server.sh",
                       "en": "Manually: ./sync.sh\nAutomatically on this computer: bash deploy/linux/schedule-user.sh\n"
                             "Raspberry Pi / 24/7 server:     bash deploy/linux/install-server.sh"},
}


def t(message_key: str, /, **kwargs) -> str:
    """Message in the configured language, formatted with kwargs (which may include `key`)."""
    entry = MESSAGES.get(message_key)
    if entry is None:
        return message_key
    text = entry.get(config.language()) or entry["en"]
    return text.format(**kwargs) if kwargs else text


def weekday(index: int) -> str:
    return WEEKDAYS[config.language()][index]
