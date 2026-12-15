"""Optional semi-automatic AI study material analysis module (Claude API + Telegram HITL)."""

from pathlib import Path

from .. import config as core_config, state as state_mod
from .config import is_enabled, set_enabled

__all__ = ["is_enabled", "set_enabled", "run_sync_step", "run_cli"]


def run_sync_step(ai_override: bool | None = None) -> int:
    """
    Sync runner step (returns 2 if disabled, 0 on success):
    1. Polls pending Telegram interactions (button taps, Reply refinements, /ai commands) idempotently.
    2. Runs local Stage 0 ONLY on files newly downloaded in this sync run (never scans the whole disk).
    3. Sends grouped proposal cards for real candidates (zero API calls until approved).
    """
    if not is_enabled(cli_override=ai_override):
        return 2

    from . import db as ai_db, service, telegram as ai_tg

    database = ai_db.AIDatabase()

    # Process any pending Telegram approvals / replies / /ai commands first (no 24/7 server needed).
    polled = ai_tg.poll_updates(db=database, timeout=0)
    if polled:
        print(f"[ai] processed {polled} Telegram update(s)")

    # Re-check toggle in case user just sent `/ai off` during polling!
    if not is_enabled(cli_override=ai_override):
        print("[ai] disabled via /ai off")
        return 2

    state = state_mod.load()
    rel_paths = list(state.get("last_downloaded_paths") or [])
    if rel_paths:
        state["last_downloaded_paths"] = []
        state_mod.save(state)

    if not rel_paths:
        print("[ai] no newly downloaded files in this run")
        return 0

    root = core_config.download_dir()
    abs_paths = [root / rel for rel in rel_paths]
    ingest = service.ingest_new_files(abs_paths, download_root=root, db=database)
    sent = ai_tg.send_proposals(ingest, db=database)
    print(
        f"[ai] proposed={len(ingest.proposed)} (sent={sent}), "
        f"auto_skipped={ingest.auto_skipped}, duplicates={ingest.duplicates}, "
        f"course_filtered={ingest.course_filtered}"
    )
    for err in ingest.errors:
        print(f"[ai] extract warning: {err}")
    return 0


def run_cli(action: str, *, path: str = "", dry_run: bool = False, timeout: int = 0) -> int:
    """Entry point for `python -m moodle_sync ai <status|on|off|scan|poll>`."""
    from . import db as ai_db, service, telegram as ai_tg

    if action == "on":
        set_enabled(True)
        print("AI module enabled (AI_ENABLED=1).")
        return 0
    if action == "off":
        set_enabled(False)
        print("AI module disabled (AI_ENABLED=0).")
        return 0
    if action == "status":
        database = ai_db.AIDatabase()
        summary = database.usage_summary()
        from . import config as ai_config

        print(f"AI enabled: {'ON' if is_enabled() else 'OFF'}")
        print(f"Budget: ${summary['spent_usd']:.4f} / ${ai_config.budget_usd():.2f}")
        print(f"API calls: {summary['calls']} ({summary['input_tokens']} in / {summary['output_tokens']} out)")
        print(f"Jobs by status: {summary['jobs_by_status']}")
        return 0
    if action == "poll":
        database = ai_db.AIDatabase()
        n = ai_tg.poll_updates(db=database, timeout=timeout)
        print(f"AI poll processed {n} update(s).")
        return 0
    if action == "scan":
        target = Path(path).resolve() if path else core_config.download_dir()
        scan_paths = service.collect_scan_paths(target)
        if dry_run:
            items = service.dry_run_files(scan_paths, download_root=core_config.download_dir())
            print(service.format_dry_run_report(items))
            return 0
        if not is_enabled():
            print("AI module is disabled (AI_ENABLED=0). Use --dry-run or enable with: python -m moodle_sync ai on")
            return 2
        database = ai_db.AIDatabase()
        ingest = service.ingest_new_files(scan_paths, download_root=core_config.download_dir(), db=database)
        sent = ai_tg.send_proposals(ingest, db=database)
        print(
            f"AI scan: proposed={len(ingest.proposed)} (sent={sent}), "
            f"auto_skipped={ingest.auto_skipped}, duplicates={ingest.duplicates}, "
            f"course_filtered={ingest.course_filtered}"
        )
        return 0
    return 2
