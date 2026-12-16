"""Optional semi-automatic AI study material analysis module (Claude API + Telegram HITL)."""

from pathlib import Path

from .. import config as core_config, state as state_mod, storage
from .config import is_enabled, set_enabled

__all__ = ["is_enabled", "set_enabled", "run_sync_step", "run_cli"]


def _collect_pending_entries(state: dict) -> list[tuple[str, str]]:
    items: list[tuple[str, str]] = []
    seen: set[str] = set()
    for entry in state.get("ai_pending_files") or []:
        if isinstance(entry, dict) and entry.get("path") and entry["path"] not in seen:
            seen.add(entry["path"])
            items.append((str(entry.get("id") or ""), str(entry["path"])))
    for rel in state.get("last_downloaded_paths") or []:
        if rel and rel not in seen:
            seen.add(rel)
            items.append(("", str(rel)))
    return items


def _consume_pending_items(state: dict) -> list[tuple[str, str]]:
    """Pop queued (moodle_file_id, rel_path) items from state.json (supports legacy last_downloaded_paths)."""
    items = _collect_pending_entries(state)
    if state.get("ai_pending_files") or state.get("last_downloaded_paths"):
        state["ai_pending_files"] = []
        state["last_downloaded_paths"] = []
        state_mod.save(state)
    return items


def run_sync_step(ai_override: bool | None = None, *, poll_telegram: bool = True) -> int:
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

    # Inside runner.py, step_storage runs immediately after step_ai, so avoid duplicate rclone upload here.
    if poll_telegram:
        polled = ai_tg.poll_updates(db=database, timeout=0, upload_to_cloud=False)
        if polled:
            print(f"[ai] processed {polled} Telegram update(s)")

        # Re-check toggle in case user just sent `/ai off` during polling!
        if not is_enabled(cli_override=ai_override):
            print("[ai] disabled via /ai off")
            return 2

    state = state_mod.load()
    pending_items = _consume_pending_items(state)
    if not pending_items:
        print("[ai] no newly downloaded files in this run")
        return 0

    root = core_config.download_dir()
    abs_paths: list[Path] = []
    file_ids: dict[Path, str] = {}
    for fid, rel in pending_items:
        abs_p = (root / rel).resolve()
        abs_paths.append(abs_p)
        if fid:
            file_ids[abs_p] = fid

    ingest = service.ingest_new_files(abs_paths, download_root=root, db=database, file_ids=file_ids)
    sent = ai_tg.send_proposals(ingest, db=database)
    print(
        f"[ai] proposed={len(ingest.proposed)} (sent={sent}), "
        f"auto_skipped={ingest.auto_skipped}, duplicates={ingest.duplicates}, "
        f"course_filtered={ingest.course_filtered}"
    )
    for err in ingest.errors:
        print(f"[ai] extract warning: {err}")
    return 0


def _scan_root_for(target: Path) -> Path | None:
    """Choose the course-inference root for an explicit scan target (--dir or file path)."""
    resolved = target.resolve()
    if resolved.is_dir():
        return resolved
    dl_root = core_config.download_dir()
    if resolved.is_relative_to(dl_root):
        return dl_root
    return None


def _dry_run_scan(target_arg: str) -> int:
    from . import service

    if target_arg:
        target = Path(target_arg).resolve()
        scan_paths = service.collect_scan_paths(target)
        items = service.dry_run_files(scan_paths, download_root=_scan_root_for(target))
        print(service.format_dry_run_report(items))
        return 0

    dl_root = core_config.download_dir()
    local_paths = service.collect_scan_paths(dl_root)
    if local_paths:
        items = service.dry_run_files(local_paths, download_root=dl_root)
        print(service.format_dry_run_report(items))
        return 0

    # KEEP_LOCAL=0 fallback: empty DOWNLOAD_DIR -> inspect state.json metadata without downloading files.
    downloaded = state_mod.load().get("downloaded", {})
    state_rel_paths = [str(e["path"]) for e in downloaded.values() if isinstance(e, dict) and e.get("path")]
    if state_rel_paths:
        items = service.dry_run_metadata(state_rel_paths)
        print(service.format_dry_run_report(items, source_label="state.json"))
        return 0

    # Last fallback when state.json is empty too: rclone lsf (still zero file downloads).
    if core_config.rclone_remote():
        remote = storage.remote_files()
        if remote:
            items = service.dry_run_metadata(sorted(remote))
            print(service.format_dry_run_report(items, source_label="rclone lsf"))
            return 0

    print("AI dry-run: no files found.")
    return 0


def _cmd_status() -> int:
    from . import config as ai_config, db as ai_db

    spec = ai_config.provider_spec()
    policy = ai_config.budget_policy(spec.name)
    summary = ai_db.AIDatabase().usage_summary(provider=spec.name)
    print(f"AI enabled: {'ON' if is_enabled() else 'OFF'}")
    print(f"Provider: {spec.label} ({spec.name}) | fast={ai_config.model_light(spec.name)}, strong={ai_config.model_strong(spec.name)}")
    if policy.mode == "local":
        print("Budget: local / free (unlimited)")
    elif policy.mode == "free_tier":
        daily_str = f"{summary['daily_calls']} / {policy.daily_limit}" if policy.daily_limit > 0 else str(summary["daily_calls"])
        print(f"Budget: free tier | today: {daily_str}")
    elif policy.mode == "usd_unlimited":
        print(f"Budget: ${summary['spent_usd']:.4f} spent (unlimited)")
    else:
        print(f"Budget: ${summary['spent_usd']:.4f} / ${policy.budget_usd:.2f}")
    print(f"API calls: {summary['calls']} ({summary['input_tokens']} in / {summary['output_tokens']} out)")
    print(f"Jobs by status: {summary['jobs_by_status']}")
    return 0


def _cmd_scan(target_arg: str, dry_run: bool) -> int:
    from . import db as ai_db, service, telegram as ai_tg

    if dry_run:
        return _dry_run_scan(target_arg)
    if not is_enabled():
        print("AI module is disabled (AI_ENABLED=0). Use --dry-run or enable with: python -m moodle_sync ai on")
        return 2
    target = Path(target_arg).resolve() if target_arg else core_config.download_dir()
    scan_paths = service.collect_scan_paths(target)
    database = ai_db.AIDatabase()
    scan_root = _scan_root_for(target) if target_arg else core_config.download_dir()
    ingest = service.ingest_new_files(scan_paths, download_root=scan_root, db=database)
    sent = ai_tg.send_proposals(ingest, db=database)
    print(
        f"AI scan: proposed={len(ingest.proposed)} (sent={sent}), "
        f"auto_skipped={ingest.auto_skipped}, duplicates={ingest.duplicates}, "
        f"course_filtered={ingest.course_filtered}"
    )
    return 0


def run_cli(action: str, *, path: str = "", scan_dir: str = "", dry_run: bool = False, timeout: int = 0) -> int:
    """Entry point for `python -m moodle_sync ai <status|on|off|scan|poll>`."""
    from . import db as ai_db, telegram as ai_tg

    if action == "on":
        set_enabled(True)
        print("AI module enabled (AI_ENABLED=1).")
        return 0
    if action == "off":
        set_enabled(False)
        print("AI module disabled (AI_ENABLED=0).")
        return 0
    if action == "status":
        return _cmd_status()
    if action == "poll":
        n = ai_tg.poll_updates(db=ai_db.AIDatabase(), timeout=timeout, upload_to_cloud=True)
        print(f"AI poll processed {n} update(s).")
        return 0
    if action == "scan":
        return _cmd_scan(scan_dir or path, dry_run)
    return 2
