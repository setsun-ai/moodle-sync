# Changelog

🇵🇱 [Po polsku](CHANGELOG.pl.md)

## 1.15.1 (2026-12)

- **Fix (AI course filter & study plan):** `/menu` → **🧠 AI** → **📚 Courses** and **📅 This term** now resolve courses to the exact on-disk folder names used by `files.py` (`courses.json` overrides, ECTS `studyplan` subject names, and split multi-semester courses), preventing duplicate entries and silent `course_filtered` drops during sync.
- **Fix (commas & special characters in `.env` course lists):** course names containing commas, quotes, `#`, or `$` are stored safely as a dotenv-compatible JSON list in `AI_COURSE_WHITELIST` / `AI_COURSE_BLACKLIST` instead of splitting on `,`, while keeping plain comma-separated `.env` entries fully supported.
- **Fix (Roman numeral matching):** trailing Roman numeral suffixes (e.g. `Course I` vs `Course II`) no longer false-match across semesters in `AI_COURSE_WHITELIST` / `AI_COURSE_BLACKLIST`.
- **Fix (single-course `/sync`):** running `/sync` for a single course in the Telegram bot now runs the AI proposal step between `download` and `upload` when `AI_ENABLED=1` (preventing lost proposals with `KEEP_LOCAL=0`).

## 1.15.0 (2026-12)

- 🔌 **Multi-provider AI assistant (pure `requests`, zero extra SDKs):** switch freely between **Anthropic**, **Google Gemini** (`x-goog-api-key` header, never `?key=` in URLs), **OpenAI**, **OpenRouter**, **Groq**, **Ollama** (local & free, no API key needed), and any OpenAI-compatible **Custom** endpoint (`AI_BASE_URL`). Existing `.env` files with `ANTHROPIC_API_KEY` auto-detect Anthropic with zero manual changes.
- **Telegram provider switcher & universal cards:** `/menu` → **🧠 AI** → **🔌 Provider ▸** switches `AI_PROVIDER` in place (showing `✅` active, `🔑` key configured, `⚪` missing key, `🏠` local) and names the exact missing `.env` variable when needed. Proposal cards now use phone-fitted **⚡ Fast** / **🧠 Strong** buttons (with backwards compatibility for legacy Haiku/Sonnet callbacks) and display the active model and provider mode.
- **Provider-aware budgets, daily limits, and HTTP 429 recovery:** `ai_state.db` tracks usage per provider (migrating existing rows as `anthropic`). Supports per-provider USD caps (`ANTHROPIC_BUDGET_USD`, `OPENAI_BUDGET_USD`, `GEMINI_BUDGET_USD`, `OPENROUTER_BUDGET_USD`, `GROQ_BUDGET_USD`), optional daily call limits (`AI_DAILY_LIMIT`), free-tier mode for Gemini/Groq, local/free mode for Ollama, unknown-cost models without blocking, and safe retry on HTTP 429 without losing the card.
- **Fix (Python 3.10/3.11):** split `ai` CLI subcommands (`status`, `on`, `off`, `scan`, `poll`) into nested subparsers so `ai scan --dry-run <path>` works identically on Python 3.10–3.14.
- **Documentation:** added [AI assistant guide](docs/en/ai.md) ([PL](docs/pl/ai.md)) and updated `.env.example` with copy-pasteable presets.

## 1.14.0 (2026-12)

- 🧠 **Optional AI study assistant (Claude API + Telegram Human-in-the-Loop), off by default (`AI_ENABLED=0`):** analyses newly downloaded study materials only after your explicit tap on Telegram, never modifies original files, and writes results to `<course>/ai-notes/*.ai.md`.
- **Zero-cost local Stage 0 sieve:** SHA-256 deduplication in `ai_state.db` (backed up and restored with `state.json`), automatic skipping of syllabuses/archives/media/DOCX/standalone tables/drafts, local extraction (PDF, PPTX, IPYNB with base64 outputs stripped, PY, plus sibling CSV/TSV/XLSX schema previews), scan & size safety fuses (`AI_MAX_PAGES`, `AI_MAX_CHARS`), and local token/cost estimation (Haiku vs Sonnet).
- **5 "light transparent" generation modes:** Notes, Project/Lab Workflow (plus 2-step Options table for multi-topic briefs), Problem-Set Solutions (auto-chunked for >8 tasks), English Worksheets (with strict missing-source rule), and Notebook/Code Map.
- **Telegram `/menu` → 🧠 AI & HITL controls:** in-place submenu with ON/OFF toggle, USD budget tracker (`AI_BUDGET_USD`), missing `ANTHROPIC_API_KEY` warning, per-course filter screen with numbered full names + bulk actions (*All*, *This term*, *Clear all*), proposal cards with model switcher (Haiku/Sonnet), Reply refinement (e.g. page ranges `pages 12-25`), TL;DR + `.ai.md` document attachment, and full `KEEP_LOCAL=0` support (temporary SQLite text cache + `rclone copyto` fallback + immediate cloud upload).
- **CLI & dry-run:** `python -m moodle_sync ai <status|on|off|scan|poll>`, `ai scan --dry-run [--dir PATH]` (works even with empty `DOWNLOAD_DIR` via `state.json` / `rclone lsf`), and `run --ai` / `run --no-ai`.

## 1.13.3 (2026-11)

- **Tiles fit on a phone.** "⚙️ Settings" (in Polish "⚙️ Ustawienia") showed as "U…ienia" in the row of three in /menu. Just before a message goes out, a row of buttons that doesn't fit is now split into more rows (same order, nothing disappears), and a single button that is still too long (a long course name) is shortened in the middle, so the start and the end stay visible. One rule for every menu and notification: 42 characters per row, emoji count as two.

## 1.13.2 (2026-11)

- **Fix: `upload --cleanup --yes` from the command line waits for a running sync.** It used to delete files and rewrite `state.json` next to the scheduled sync, which could lose entries (files downloaded and announced again). Now it says that another run is in progress and exits, like /cleanup in the bot.
- **Fix: cleanup no longer reports deletions that failed.** When rclone can't delete, move or dedupe in the cloud, the count leaves those out and you get a warning (details in the log and in /errors); the command exits with 1.

## 1.13.1 (2026-10)

- The menu under **/** has just `/menu` and `/help` - everything else is a tile. Typed commands all still work.
- After `/menu` every reply has **↩️ Menu**, also messages that start a conversation below it, so `/menu` never has to be sent again. Typing another command closes it.
- 🛠 Service → **🆕 Update**: install the newest version or go back to the previous one, after one more tap; the bot restarts as with `/update`.
- Fix: switching a course's calendar off (or hiding the course) removed its events only with the next timer sync, up to 15 minutes later, and the bot didn't say so. Now the bot syncs that site's Google calendar right away and says when it's done. For a second site (`OTHER_SITES`) it runs against that site's data folder.

## 1.13.0 (2026-10)

- 🎛️ **Per-course settings:** every course can have its own *materials*, *announcements*, *grades*, *deadline changes* and *reminders* notifications switched on or off, and its *deadlines* and *classes* kept in or out of the Google calendars. In the bot: `/settings` → **📘 Per course**, or `/courses` → a course → **⚙️ Course settings**; **🔕 Mute the whole course** in one tap. Files are still downloaded, and what you ask for (`/deadlines`, `/today`, `/courses`, the weekly summary) still shows every course. A calendar switched off for a course removes its events; switched on again, they come back without a "new deadlines" notification.
- **🔕 Mute this for this course** under announcement and grade notifications (also of a second site).
- `courses.json` → `"mute"`: the same by a fragment of the course name, for setups without the bot (`{"Sandbox": "all"}`).
- **`/menu`** (and `/start`): everything as tiles in one message - 📅 📚 🎓 📘 🗓 🔎 ✋ ⚙️ plus 🗂 Studies ▸ and 🛠 Service ▸. Tiles open in place, ↩️ Menu goes back; submit and forum appear with `MOODLE_ACTIONS=1`, Studies with a study plan.
- A shorter command menu under **/**: the 10 everyday commands instead of 23. Every command still works when typed, and `/help` lists them in groups.
- 📨 **Files to chat** (per course, off by default): new files of the course arrive in the Telegram chat as documents, without tapping ⬇️ - up to 10 per sync, up to 50 MB each. `/settings` → **📨 New files to chat: every course** (`AUTOSEND_FILES=1`) switches it on for all courses. Sent by the sync itself, no bot process needed.
- 🙈 **Hidden courses**, like *Hide from the dashboard* on Moodle - and a course hidden there is hidden here too. `/courses` → a course → **🙈 Hide course** / **👁 Show course**; `/courses` lists the current courses and **🙈 Hidden (N)**. A hidden course isn't synced (files, calendar, announcements, grades, reminders) and is left out of `/today` and `/deadlines`; `/sync` → **🙈 Files of hidden courses** fetches them on request. With `MOODLE_ACTIONS=1` hiding in the bot hides it on Moodle's dashboard too. **Note:** courses you had already hidden on Moodle stop syncing after this update.
- `/sync` → **🔄 Current** (was *Everything*): the courses that aren't hidden, as the timer does.
- `course_settings.json` is backed up to the cloud with `state.json` and brought back by `restore`.

## 1.12.0 (2026-10)

- `/deadlines`, `/new` and `/grades` include a second site too (`OTHER_SITES`), in one list sorted by time, its items marked "UG · ". When that site is down, the rest still shows, with a short note.
- ⏰ Reminders: an assignment or quiz you haven't handed in yet is reminded about 24 h and 3 h before the deadline (`REMIND_HOURS`, `NOTIFY_REMINDERS=0` mutes them). Never about what you've submitted, each reminder once.
- `/search` (`/szukaj`): find a downloaded file by course or name on every site, diacritics optional, with ⬇️ buttons.
- `QUIET_HOURS=23-7`: notifications in those hours arrive without a sound (Telegram silent message, ntfy low priority).
- `NOTIFY_LABEL=1`: `[SITE_LABEL]` in front of notification titles, for a second site in the same chat.
- One weekly summary for every site: the first copy's summary includes `OTHER_SITES` (set `NOTIFY_SUMMARY=0` in the second copy).
- `/status` and `/errors` show a second site's last run too.
- `/settings` (`/ustawienia`) in the bot: switch notification kinds on and off, pick quiet hours and reminder times, for a second site too - no SSH, it writes `.env`.
- `restore`: brings `state.json` and the courses config back from the cloud backup after a new SD card or a reinstall, so nothing is downloaded and announced again. Never overwrites without `--force`, refuses a damaged backup.
- A notification when the disk with the downloads is almost full (below `LOW_DISK_GB`, default 1 GB, once a day), with a hint about `KEEP_LOCAL=0`.
- Fix: **⬇️ Download** under a second site's *New course materials* answered "no longer tracked" - the bot now looks the file up on every site.

## 1.11.0 (2026-10)

- `/courses` and `/today` show the courses of a second site too (`OTHER_SITES`): the first copy's bot reads that site's `.env` and data for the moment. Its courses appear as "UG · course"; when that site is down, your other courses still show, with a short note.
- The bot writes it to its log when Telegram rejects the command menu (until now the old menu just stayed).

## 1.10.0 (2026-10)

- `/pause` (`/pauza`) in the bot: pause the sync for 1 day, 7 days or until resumed, and resume it. A paused site downloads nothing, leaves the calendar alone and sends no notifications; the timer keeps running (and pinging the healthcheck), so after resuming the next sync catches up. With `OTHER_SITES` (data folders, comma-separated) the first copy's bot pauses a second site too; `/status` shows what is paused.

## 1.9.1 (2026-10)

- A Moodle server that doesn't answer (timeout, connection refused, HTTP 502/503/504) or no network is notified only when it lasts 2 syncs in a row - university servers often vanish for a moment. The notification names the server in one sentence instead of a traceback; the full output stays in `/errors`.

## 1.9.0 (2026-10)

- *New course materials* names the course: files are grouped under each course. With semester folders the notification (and `/new`) showed the semester instead.
- **⬇️ Download** buttons under *New course materials* in Telegram: the bot sends you the file itself - one button per file (the first 6) and *Download all*. From `DOWNLOAD_DIR`, or fetched from the cloud with `KEEP_LOCAL=0`; above Telegram's 50 MB limit you get a link to the Drive copy. `TELEGRAM_FILE_BUTTONS=0` hides them (e.g. without the bot process).
- Security: error output of a failed step (written to `logs/` and sent in error notifications) and healthchecks errors now mask the Telegram, Discord and SMTP credentials and the healthchecks URL too, not only Moodle tokens.
- Docs: the `state.json` cloud backup is described accurately (no credentials, but private data such as grades); `PRIVACY.md` has a data / storage / retention table.

## 1.8.0 (2026-10)

- `/sync` asks: 🔄 everything (as the timer does) or 📚 one course from a list - then only that course's files are fetched and the new ones uploaded. CLI: `download --course ID`.

## 1.7.0 (2026-10)

- `archive`: a one-off copy of an old Moodle site you can only open in the browser (single sign-on giving tokens for the new site only) - through your browser session cookie, asked for hidden and never saved. Courses, sections, files of resources, folders, assignments (incl. your submissions), pages and labels, in the usual layout, then copied to a cloud folder; it continues where it stopped.

## 1.6.0 (2026-10)

- Files you handed in to assignments are kept too, in `Submitted work/<assignment>/` of each subject (checked hourly, without a notification). `SUBMITTED_FILES=0` turns it off.

## 1.5.5 (2026-10)

- A new Moodle course gets a notification with the folder its files go to; when the study plan has no match for it, the message says so and points to `/assign`.
- Subject names written In Title Case in the catalogue become sentence case, like the CAPITALS ("Team Research Project I" -> "Team research project I"); files move on the next sync, without the fuse.
- `/status` shows the installed version.

## 1.5.4 (2026-10)

- **`/cleanup` repairs files the state and the cloud disagree about:** when a move in the cloud had failed (the duplicate-folder bug fixed in 1.5.0), moodle-sync believed the file was in the new folder while it stayed in the old one - old folders that `/cleanup` didn't see. Now such files are found by name and the folder above them and moved into place; files found nowhere are fetched again from Moodle, without a "new materials" message.
- A course assigned to a whole module with one option ("Language I" -> "English I"), or with one option picked in `/electives`, goes to that option's folder - the same as its card.

## 1.5.3 (2026-10)

- A Moodle course without the part number ("English") now matches its part of the plan ("English I" or "English II") by the semester it started in - before, its files stayed in a folder of their own next to the card's.
- A course that matches part I of a series continuing later (one "Team research project" course for parts I and II) is split by file date automatically, into the options you picked in `/electives`.
- Picked electives beat their same-named alternatives when matching. Files move to the corrected folders on the next sync, without the fuse.

## 1.5.2 (2026-10)

- `/electives` is one message: a short list of modules (✅ chosen, ❓ not yet); a module opens in the same message, with ↩️ back. Long modules have pages ◀ ▶ - options past the 25th used to be missing.

## 1.5.1 (2026-10)

- `/electives`: ✏️ renames the folder of a whole module - e.g. to the name of the course you take at another university, so its card (`/card`) lands next to its files.

## 1.5.0 (2026-10)

- **Fixed: duplicated folders in Google Drive.** Moves ran three at a time, and Google Drive allows several folders with the same name - three moves into a new folder created it three times ("English" x3). Target folders are now created one by one before moving. `/cleanup` also finds duplicated folders and merges them (`rclone dedupe`).
- **Errors you can read:** rclone's own messages now reach the log and the error notification (they used to show only the commands), the notification leads with the error lines, and `/errors` (`/bledy`) shows the last sync step by step with the full output of failed steps.
- **No false alarm after deliberate changes:** an update, `/assign`, `/electives` or `courses.json` moving many files is done right away with a "files moved" notification; the fuse (and its message, now pointing to `/reorganize`) is kept for unexplained mass moves such as a broken `.env`.
- **`/assign`:** each course shows when it started and how many files it has (two "English" courses are told apart), ✏️ renames its folder, ➕ adds another semester - one Moodle course for two subjects, files split by their dates.
- **`/card` (`/karta`):** your own link (PDF or page) to the card of a subject the catalogue has none for, e.g. a course from another university.
- **Calendar:** online classes get their join link (Teams, Zoom, Meet, Webex, BigBlueButton…) as the event's location and at the top of its description.
- Readable names keep proper nouns ("Język Python"); the setup wizard says plainly which login method to pick and what to type for the cloud remote and folder; docs: Google Calendar for a second Moodle site.

## 1.4.0 (2026-10)

- **Folders are named after the study plan**, always: a subject in capitals becomes readable ("Laboratorium dyplomowe I", "Modelowanie QSAR, QSPR"), and the Moodle courses go into those folders - no more one folder per Moodle spelling. Switching moves files once (`/reorganize`).
- **`/assign` (`/przypisz`)**: every Moodle course with its folder (✓ automatic, ✋ your choice, ❓ none); tap one to put it under any subject of any semester, under a whole elective module (e.g. a course from another university), under no subject, or back to automatic.
- **`/electives`**: options are numbered and link to their subject cards - ten options called "Team research project I" are told apart by the card; choices are stored per card. New "🌐 another university" option for electives taken outside the catalogue.

## 1.3.0 (2026-10)

- **Elective subjects:** the study plan now knows which alternatives belong to which elective module. `/electives` (`/obieralne`) in the bot shows each module with a toggle per subject; what you pick gets its card and folder. An elective you already have a Moodle course for counts as chosen, and the bot reminds you once about modules without a choice.
- **Subjects without a card** in the catalogue are no longer skipped silently: `plan` marks them and you get one message listing them (again only when the list changes).
- **Old copies after moving:** `upload --cleanup` (and `/cleanup` in the bot) finds files left behind when a move to the new folders failed - same name and size as a file moodle-sync keeps elsewhere - and deletes them, locally and in the cloud, after you confirm.
- **A second Moodle site:** `courses.json` → `only` syncs just the courses you list; docs show how to run a second copy (e.g. one inter-university course) with its own data folder and timer, into the same cloud folder.

## 1.2.2 (2026-10)

- **Attendance without the private token** (some universities never hand it out, and their key can't be reset): a QR link or photo gets an "✋ Open attendance" button - one tap, you're logged in as usual and the QR password is already in the link; `/attendance` lists the attendance activities of your courses as such buttons. This works without `MOODLE_ACTIONS` too.

## 1.2.1 (2026-10)

- Study plans written in CAPITALS no longer give SHOUTING folders: a subject with a Moodle course keeps the course's name, the others get normal capitalisation ("Otwarte bazy danych").

## 1.2.0 (2026-10)

- **Moodle in Telegram.** `/courses` (`/kursy`): a course → its sections → what's in them, every item with the most useful link - your Drive copy of a file (opens only for you), the link a teacher shared, links inside labels, or the activity in Moodle. `/today` (`/dzis`): what appeared in all your courses today, or `/today 1`, `/today 12.10`, with ◀ ▶ between days.
- **Submitting assignments** (with `MOODLE_ACTIONS=1`): send the bot a file, pick the assignment, the bot checks the allowed types, size and whether you can still change the submission, renames the file after the assignment (`SUBMISSION_NAME`, default `{assignment} {course} {student_id}`), shows a summary and uploads only after ✅. "Submit for grading" is a separate tap.
- **Forum posts** (`/forum`): course → forum → subject → message → preview → ✅.
- **Attendance** (`/attendance`, `/obecnosc`, or send the QR link / a photo of the QR code): the bot opens the attendance page logged in as you (autologin, like the Moodle app), shows the statuses your teacher allows (Present first) and submits the one you pick after ✅; a session password is asked for and deleted from the chat. Needs `MOODLE_PRIVATE_TOKEN`, now saved by `python -m moodle_sync token`.
- All new commands are in the Telegram menu. Read-only stays the default: without `MOODLE_ACTIONS=1` the bot never changes anything in Moodle.

## 1.1.1 (2026-10)

- **No university is hard-wired any more.** The ECTS catalogue address is a setting (`STUDY_CATALOG`, or taken from `STUDY_PLAN_URL`); `plan --search "name" --catalog <address>`; the setup wizard asks for it.
- Documentation and examples no longer name a particular university; PRIVACY lists the requests to the catalogue.
- Polish changelog: [CHANGELOG.pl.md](CHANGELOG.pl.md).

## 1.1.0 (2026-10)

- **Semester folders and subject cards.** Set `STUDY_PLAN_URL` to your field of study in the ECTS catalogue and files go into `Semester N/<subject>/…`, with course folders named after the subjects of the plan. Each subject's card (syllabus PDF) is downloaded next to its materials, re-checked every 30 days and notified when it changes. Compulsory subjects get their card before they appear in Moodle; electives only when you have the course.
- Without a catalogue, `STUDY_START=2025/2026-winter` numbers the semesters from the course start dates.
- `python -m moodle_sync plan` previews semesters, subjects and the Moodle course feeding each folder; `plan --search "name"` finds your field of study and its specialisations; `plan --cards` downloads the cards now. The setup wizard has an optional step for it.
- courses.json: `plan` (which subject a course is) and `semester` (force a semester).
- Telegram bot: `/plan` (semesters and subjects) and `/reorganize` (confirm the one-time move of downloaded files without logging in to the Raspberry Pi).
- Switching the layout on moves already downloaded files locally and in the cloud, after a one-time `download --reorganize` (or `/reorganize` in the bot). If the catalogue is offline, the last saved plan is used; with no saved plan nothing is moved.

## 1.0.4 (2026-10)

- **`/update` in the Telegram bot**: downloads the newest GitHub release, runs `pip install -r requirements.txt` only if it changed, imports the new code once (selftest) and only then swaps `moodle_sync/` and restarts the bot. `.env`, `courses.json`, `state.json`, Google tokens and `downloads/` are never touched. It waits if a sync is running, and no sync can start during the swap. If anything fails, the old version keeps running and the error is shown.
- **`/rollback`**: back to the version that ran before the last `/update` (kept in `.update/previous`); a second `/rollback` goes forward again.
- The bot refreshes its command menu at every start, so new commands appear without `bot --setup`.
- For copies unpacked from a release archive; in a git clone keep using `git pull`.

## 1.0.3 (2026-09)

Maintenance release: no changes in behaviour.

- CI tests every supported Python (3.10-3.14) on Linux, and 3.10 and 3.14 on Windows and macOS.
- Dependabot opens weekly update PRs for Python packages and GitHub Actions; workflows use `actions/checkout@v7` and `actions/setup-python@v7`.

## 1.0.2 (2026-09)

- **Calendar: no more duplicate calendars.** A temporary Google error (expired login, a 5xx) while checking the calendars was treated as "calendar deleted", and a second "<SITE_LABEL> – deadlines" calendar was created. Now a calendar is recreated only when Google really says it's gone (404/410).
- **Calendar: a calendar deleted by hand is refilled completely** on the next run. Before, it came back only after the next change in Moodle, and only with the changed events. The refill doesn't send "new deadline" notifications.
- **Telegram:** a long message cut inside an HTML tag or entity was rejected by Telegram and lost. Such a message is now delivered as plain text.
- The Telegram bot survives a non-JSON answer (e.g. a proxy error page) instead of stopping.
- Releases: pushing a version tag runs the tests and publishes a GitHub release with notes from this file.

## 1.0.1 (2026-09)

- **Safety fuse:** if a settings change would move a large part of the already downloaded archive, nothing is moved or downloaded until you confirm with `download --reorganize`. The error notification explains why. Found in real use: `LANGUAGE` was lost in a glued `.env` line, and every folder started to be renamed to English.
- `doctor` shows the effective language and folder names, and detects broken `.env` lines (glued or without `=`).
- New `set KEY VALUE` command to change `.env` safely. `.env` is always written with LF line endings.
- **Cloud moves are "netted" first.** One listing of the cloud folder, then only the moves that are really needed: already-done moves and round trips (A→B→A) cost nothing, and chains collapse. They run 3 in parallel and save progress every 20 files. Before this, an interrupted re-organisation meant hundreds of useless ~8 s rclone calls on a Raspberry Pi, and "source doesn't exist" was wrongly retried as an error.

## 1.0.0 (2026-09)

First public release: a universal tool for any Moodle.

- Python package `moodle_sync` with one CLI: `setup`, `doctor`, `run`, `token`, `download`, `upload`, `calendar`, `watch`, `courses`, `ics`, `bot`, `notify-test`.
- **Setup wizard:** detects password vs. SSO login and gets the token (incl. the `moodlemobile://` flow).
- **Files:** categories (Lectures / Exercises / Labs / Projects / Other) in Polish or English, own rules and names in `courses.json`, automatic moving after rule changes (locally and in the cloud), safe file names for Windows and Linux, size limit.
- **Cloud:** rclone (Google Drive, OneDrive, Dropbox...), or simply a folder synced by a desktop app; backup of `state.json`.
- **Calendar:** Google Calendar sync with ✅ for submitted work, a separate calendar for classes, notifications about moved deadlines; `.ics` subscription URL for other calendars.
- **Watch:** announcements and grades (with teacher feedback), throttled requests, no floods on the first run or when a new forum gets watched.
- **Notifications:** Telegram (with commands), Discord webhook, ntfy, e-mail; per-kind muting; weekly summary; healthchecks.io dead-man alarm.
- **Running:** manual launchers, Windows Task Scheduler, macOS launchd, Linux user timer, Raspberry Pi / server systemd units with automatic security updates.
- Polish and English UI and docs, tests and CI on Windows, macOS and Linux.

## 0.x

Personal scripts for one university's Moodle, the origin of this project.
