"""Shared native window for the existing local Workbench service."""
from __future__ import annotations

import os
import sys
from pathlib import Path
from threading import Thread
from time import monotonic, sleep
from urllib.parse import parse_qsl, quote, urlencode, urlsplit, urlunsplit
from uuid import uuid4

from .identity import identity_matches
from .lifecycle import Lifecycle, SCHEMA_VERSION, read_json, write_json
from .native_host import host_backend
from .platform_runtime import PipeControl, create_opener, process_identity


def window_icon(config: dict) -> str | None:
    configured = config.get('apps', {}).get('window_icon_path')
    if configured:
        icon = Path(configured)
        if not icon.is_file():
            raise RuntimeError('配置的工作台窗口图标不存在')
        return str(icon)
    if sys.platform == 'darwin' and getattr(sys, 'frozen', False):
        # Let macOS render the bundled icon with its system mask and appearance.
        return None
    icon = Path(__file__).resolve().parent / 'static' / 'icons' / 'app-icon.ico'
    return str(icon) if icon.is_file() else None


def bootstrap_url(lifecycle, record, query=''):
    response = lifecycle.pipe.request(PipeControl.REQUEST_TOKEN,
                                      expected_instance_id=record["instance_id"],
                                      expected_process=record)
    token = response.get("token")
    if response.get("instance_id") != record["instance_id"] or not isinstance(token, str) or not token:
        raise RuntimeError("无法获取工作台窗口启动令牌")
    return urlunsplit(('http', f"127.0.0.1:{record['port']}", '/', query,
                      f"token={quote(token, safe='')}"))


def reconnect_window(window, lifecycle, window_record, query, *, allow_new_instance):
    source = urlsplit(window.get_current_url() or '')
    if (source.scheme, source.netloc, source.path) != ('http', f"127.0.0.1:{window_record['port']}", '/'):
        return False
    if not isinstance(query, str) or len(query) > 8192:
        return False
    keys = ('project_id', 'root_id', 'relative_path')
    params = [(key, value) for key, value in parse_qsl(query.lstrip('?'), keep_blank_values=True,
                                                       max_num_fields=32) if key in keys]
    # A different query gives same-port recovery a full page navigation.
    params.append(('_reconnect', uuid4().hex))
    if not lifecycle.launch_mutex.acquire(timeout_ms=1500):
        return False
    try:
        current = lifecycle.instance.is_healthy()
        if not current:
            return False
        changed = current['instance_id'] != window_record['instance_id']
        if changed and not allow_new_instance:
            return False
        url = bootstrap_url(lifecycle, current, urlencode(params))
        if changed:
            primary = read_json(lifecycle.instance.window_path)
            registered = (primary.get('kind') == 'native' and
                          primary.get('instance_id') == current['instance_id'] and
                          primary.get('port') == current['port'] and
                          create_opener(lifecycle.config).native_app_ready(primary))
        window.load_url(url)
        if changed:
            window_record.update(instance_id=current['instance_id'], port=current['port'])
            if not registered:
                write_json(lifecycle.instance.window_path, window_record)
        return True
    finally:
        lifecycle.launch_mutex.release()


def show(config: dict, instance_id: str) -> None:
    icon = window_icon(config)
    backend = host_backend()
    backend.prepare()
    import webview

    lifecycle = Lifecycle(config)
    record = lifecycle.instance.is_healthy()
    if not record or record["instance_id"] != instance_id:
        raise RuntimeError("工作台实例已变化，无法打开窗口")
    url = bootstrap_url(lifecycle, record)
    window = webview.create_window("DUMMYSYS 工作台", url, width=1320, height=850,
                                   min_size=(760, 500), background_color="#f6f5f8")
    identity = process_identity(os.getpid())
    if not identity:
        raise RuntimeError("无法确认工作台窗口进程")
    window_record = {"schema_version": SCHEMA_VERSION, "kind": "native",
                     "instance_id": instance_id, "port": record["port"], **identity,
                     "app_user_model_id": "DUMMYSYS.Workbench", "icon_path": icon}

    def shown():
        # The parent launches under the launch mutex; the GUI publishes itself only
        # after its real top-level window exists and can be independently verified.
        write_json(lifecycle.instance.window_path, window_record)
        (lifecycle.instance.state / "window-error.log").unlink(missing_ok=True)

    def closed():
        current = read_json(lifecycle.instance.window_path)
        if current.get("instance_id") == window_record["instance_id"] and identity_matches(current, identity):
            lifecycle.instance.window_path.unlink(missing_ok=True)

    def reconnect(query=''):
        if not lifecycle.instance.is_healthy():
            return None
        ticket = uuid4().hex

        def after_reply():
            # Wait until the JS promise has resolved before destroying its page context.
            acknowledged = f"String(document.documentElement.dataset.workbenchReconnect === '{ticket}')"
            deadline = monotonic() + 3
            try:
                while monotonic() < deadline:
                    if window.run_js(acknowledged) == 'true':
                        reconnect_window(window, lifecycle, window_record, query,
                                         allow_new_instance=backend.ALLOW_INSTANCE_REBIND)
                        return
                    sleep(.05)
            except (OSError, RuntimeError, ValueError):
                pass

        Thread(target=after_reply, daemon=True).start()
        return ticket

    window.expose(reconnect)
    window.events.shown += shown
    window.events.closed += closed
    from .inspection import observe
    observe(window, lifecycle.instance.state, window_record)
    backend.run(webview, window, lifecycle, window_record, icon)
