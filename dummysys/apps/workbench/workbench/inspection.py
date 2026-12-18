"""Read-only agent diagnostics. Never launch, activate or repair an instance."""

import json
import time
from threading import Event, Thread
from uuid import uuid4

from .identity import identity_matches
from .lifecycle import Instance, health_matches, health_probe, read_json, write_json
from .platform_runtime import create_opener, process_identity
from .release_info import release_info

# Only copy fixed status fields out of the view. No URLs, cookies or error messages.
PROBE = """(() => {
 const root = document.documentElement;
 const previous = window.__workbenchProbe;
 const now = Date.now();
 fetch('/api/v1/session', {cache:'no-store', signal:AbortSignal.timeout(4000)})
 .then(async r => {
   const data = r.ok ? (await r.json()).data : null;
   window.__workbenchProbe = {at:now, id:data?.instance_id, error:
     r.status===401 ? 'session_expired' : data?.authenticated ? null : 'http_error'};
 }).catch(() => {window.__workbenchProbe = {at:now,error:'unreachable'}});
 return {ready:root.dataset.workbenchReady==='true' && document.querySelector('#app')?.hidden===false,
         failed:root.dataset.workbenchReady==='false',
         session:previous && now-previous.at < 15000 ? previous : null};
})()"""


def page_status(sample, instance_id):
    session = sample.get("session") or {}
    error = session.get("error")
    if error not in ("session_expired", "unreachable", "http_error"):
        error = None
    connected = session.get("id") == instance_id if session else None
    if connected is False and not error:
        error = "instance_changed"
    return dict(
        page_ready=sample.get("ready") is True,
        connected=connected,
        last_error=error or ("page_failed" if sample.get("failed") else None),
    )


def observe(window, state, record):
    path = state / "windows" / (uuid4().hex + ".json")
    stop = Event()

    def monitor():
        try:
            while not stop.is_set():
                try:
                    raw = window.run_js("JSON.stringify(" + PROBE + ")")
                    status = page_status(json.loads(raw), record["instance_id"])
                except Exception:
                    status = dict(page_ready=None, connected=None, last_error="view_unavailable")
                try:
                    write_json(path, dict(record, observed_at=time.time(), **status))
                except OSError:
                    pass
                stop.wait(5)
        finally:
            try:
                path.unlink(missing_ok=True)
            except OSError:
                # Inspection ignores records after their host exits.
                pass

    thread = Thread(target=monitor, daemon=True)

    def start():
        if thread.ident is None and not stop.is_set():
            thread.start()

    def close():
        stop.set()

    window.events.shown += start
    window.events.closed += close


def inspect(config):
    instance = Instance(config)
    record = instance.is_healthy() or {}
    response = health_probe(record["port"]) if record else {}
    if not health_matches(response, record):
        record = {}
    release = response.get("data", {}).get("running_release") if record else None
    backend = dict(
        healthy=bool(record),
        instance_id=record.get("instance_id"),
        port=record.get("port"),
        record_state=instance.read_state()["state"],
        release={k: release.get(k) for k in ("sha", "version", "source_fingerprint")}
        if isinstance(release, dict)
        else None,
    )
    restart = None
    if isinstance(release, dict):
        current = release_info()
        if current.get("source_path") == release.get("source_path"):
            restart = any(
                current.get(k) != release.get(k) for k in ("sha", "version", "source_fingerprint")
            )
    opener = create_opener(config)
    windows = []
    primary = read_json(instance.window_path)
    for path in [*(instance.state / "windows").glob("*.json"), instance.window_path]:
        item = primary if path == instance.window_path else read_json(path)
        if not item:
            continue
        if path == instance.window_path and any(identity_matches(item, row) for row in windows):
            continue
        live = False
        try:
            if identity_matches(item, item) and item["pid"] <= 0xFFFFFFFF:
                live = identity_matches(process_identity(item["pid"]), item)
        except (OSError, RuntimeError, ValueError):
            pass
        if not live and path != instance.window_path:
            continue
        native = item.get("kind") == "native"
        matched = bool(
            record
            and item.get("instance_id") == record["instance_id"]
            and item.get("port") == record["port"]
        )
        observed = item.get("observed_at")
        fresh = live and type(observed) in (int, float) and 0 <= time.time() - observed < 20
        windows.append(
            dict(
                pid=item.get("pid"),
                process_created_at=item.get("process_created_at"),
                user_sid=item.get("user_sid"),
                instance_id=item.get("instance_id"),
                process_alive=live,
                instance_match=matched,
                native_ready=bool(live and opener.native_app_ready(item)) if native else None,
                observed_at=observed,
                fresh=fresh,
                **{k: item.get(k) if fresh else None for k in ("page_ready", "connected", "last_error")},
            )
        )
    stale = [row["pid"] for row in windows if not row["instance_match"] or not row["process_alive"]]
    return dict(
        schema_version=1, restart_required=restart, backend=backend, windows=windows, stale_windows=stale
    )


def command(args):
    from .__main__ import _print
    from .config import load_config

    try:
        result = inspect(load_config(args.config))
    except (ValueError, OSError, RuntimeError) as error:
        _print(dict(schema_version=1, error=type(error).__name__))
        return 2
    if args.command == "windows":
        _print({k: result[k] for k in ("schema_version", "windows", "stale_windows")})
        return 0
    if args.command != "health":
        _print(result)
        return 0
    ok = result["backend"]["healthy"]
    if args.deep:
        ok = (
            ok
            and bool(result["windows"])
            and not result["stale_windows"]
            and all(
                row["page_ready"] is True and row["connected"] is True and row["native_ready"] is True
                for row in result["windows"]
            )
        )
    _print(dict(result, passed=bool(ok)))
    return 0 if ok else 1
