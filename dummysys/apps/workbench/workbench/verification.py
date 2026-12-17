"""Isolated verification entry points. No path to a user's config or launcher."""

import json
import os
import subprocess
import sys
import tempfile
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

from .processes import run_background


def register(sub):
    for name in ("test", "verify"):
        parser = sub.add_parser(name, help="隔离后台验证")
        if name == "test":
            parser.add_argument("suite", choices=("ui", "native"))
            parser.add_argument("--scenario", default="all")
        else:
            parser.add_argument("--isolated", action="store_true", required=True)
        parser.add_argument("--json", action="store_true")
        parser.add_argument("--output", default=os.getenv("WORKBENCH_TEST_OUTPUT"))
        parser.set_defaults(func=run)


def run(args):
    try:
        return verify(args)
    except OSError as error:
        print(json.dumps({"schema_version": 1, "passed": False, "error": type(error).__name__}))
        return 1


def verify(args):
    suites = {
        "ui": ("navigation", "refresh", "reconnect"),
        "native": ("startup", "reconnect", "upgrade"),
    }
    selected = getattr(args, "suite", None)
    scenario = getattr(args, "scenario", "all")
    if selected and scenario not in (*suites[selected], "all"):
        print(json.dumps({"error": "invalid_scenario", "choices": suites[selected]}))
        return 2
    root = Path(args.output or tempfile.gettempdir()).resolve()
    root.mkdir(parents=True, exist_ok=True)
    output = Path(tempfile.mkdtemp(prefix="workbench-verify-", dir=root))
    results = []
    for suite, scenarios in suites.items():
        if selected and selected != suite:
            continue
        chosen = scenarios if scenario == "all" else (scenario,)
        entry = dict(suite=suite, scenarios=chosen, passed=False)
        results.append(entry)
        # A stuck native event loop must not block CI or keep a test server alive.
        with tempfile.TemporaryDirectory(dir=output) as tmp:
            env = dict(os.environ, TMPDIR=tmp, TEMP=tmp, TMP=tmp)
            # Use exactly the package selected by the parent, even from another cwd.
            env["PYTHONPATH"] = os.pathsep.join(
                filter(None, (str(Path(__file__).resolve().parents[1]), env.get("PYTHONPATH")))
            )
            try:
                with (output / (suite + ".log")).open("w") as log:
                    result = run_background(
                        [
                            sys.executable,
                            "-P",
                            "-B",
                            "-m",
                            "workbench.verification",
                            suite,
                            str(output),
                            tmp,
                            *chosen,
                        ],
                        env=env,
                        timeout=100,
                        stdout=log,
                        stderr=log,
                    )
                entry["exit_code"] = result.returncode
                entry["passed"] = result.returncode == 0
            except (TimeoutError, OSError, subprocess.TimeoutExpired) as error:
                entry["error"] = type(error).__name__
        evidence = output / (suite + ".json")
        try:
            entry["checks"] = json.loads(evidence.read_text()) if evidence.exists() else []
        except (ValueError, OSError):
            entry["checks"] = []
        required = set()
        if suite == "native":
            required.update(("startup", "view_closed"))
            if "upgrade" in chosen:
                required.add("simulated_release_change")
        else:
            required.update(set(chosen) & {"navigation", "refresh"})
            if "reconnect" in chosen:
                required.add("session_expired")
        if "reconnect" in chosen or "upgrade" in chosen:
            required.update(("offline", "reconnect_via_fresh_bootstrap"))
        entry["passed"] &= isinstance(entry["checks"], list) and all(
            k in entry["checks"] for k in required
        )
        if not entry["passed"]:
            entry["log"] = suite + ".log"
    passed = all(entry["passed"] for entry in results)
    report = dict(
        schema_version=1,
        platform=sys.platform,
        package=str(Path(__file__).parent),
        limitations=[
            "fresh_bootstrap_not_reconnect_button",
            "hidden_view_not_desktop",
            "version_change_simulated_not_installation",
        ],
        isolated=True,
        passed=passed,
        output=str(output),
        results=results,
    )
    encoded = json.dumps(report, ensure_ascii=False, indent=2)
    (output / "report.json").write_text(encoded, encoding="utf8")
    print(encoded)
    return 0 if passed else 1


@contextmanager
def server(root, label):
    from werkzeug.serving import WSGIRequestHandler, make_server

    from .verification_fixture import build_application, build_workspace
    from .web import create_app

    class Quiet(WSGIRequestHandler):
        def log(self, *args):
            pass

    workspace = build_workspace(
        root,
        {
            label: dict(
                project_id=label,
                docs_root="dmy_vault/" + label,
                resource_root="runtime/project_src/" + label,
            )
        },
    )
    application, _ = build_application(workspace, root / "task")
    instance = uuid4().hex
    with make_server("127.0.0.1", 0, None, threaded=True, request_handler=Quiet) as http:
        app = create_app(
            application,
            dict(instance_id=instance, port=http.server_port, app_id="workbench-test", schema_version=1),
        )
        http.app = app
        thread = threading.Thread(target=http.serve_forever, daemon=True)
        thread.start()
        try:
            yield instance, f"http://127.0.0.1:{http.server_port}/", app.extensions["bootstrap_issuer"]
        finally:
            http.shutdown()
            thread.join()


def ui(tmp, output, scenarios, check):
    from playwright.sync_api import expect, sync_playwright

    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            headless=True, **({"channel": "msedge"} if sys.platform == "win32" else {})
        )
        print("Chromium", browser.version, "1440x1000 light")
        page = browser.new_page(viewport={"width": 1440, "height": 1000}, color_scheme="light")
        errors = []
        offline_origin = None
        expired_origin = None

        def failed(req):
            if not req.failure or "ABORTED" in req.failure:
                return
            if offline_origin and req.url.startswith(offline_origin):
                print("expected transport failure on disconnected server")
                return
            errors.append("transport")

        def response(res):
            if res.status == 401 and expired_origin and res.url.startswith(expired_origin):
                print("expected unauthorized response after clearing cookies")
                return
            if res.status >= 400:
                errors.append(res.status)

        page.on("requestfailed", failed)
        page.on("pageerror", lambda _: errors.append("javascript"))
        page.on("response", response)
        page.set_default_timeout(10000)

        def load(origin, issue, label):
            page.goto(origin + "#token=" + issue())
            page.wait_for_function("document.documentElement.dataset.workbenchReady==='true'")
            expect(page.locator(f'[data-testid="project-link"][data-id="{label}"]')).to_be_visible()

        try:
            with server(tmp / "A", "alpha") as (first, origin, issue):
                load(origin, issue, "alpha")
                if {"navigation", "refresh"} & set(scenarios):
                    page.get_by_test_id("project-link").first.click()
                    page.get_by_role("tab", name="项目内容", exact=True).click()
                    row = page.get_by_test_id("directory-entry").filter(has_text="README.md").first
                    expect(row).to_be_visible()
                    check("navigation")
                if "refresh" in scenarios:
                    docs = tmp / "A/workspace/dmy_vault/alpha"
                    (docs / "fresh.md").write_text("fresh")
                    page.get_by_test_id("directory-refresh").click()
                    expect(
                        page.get_by_test_id("directory-entry").filter(has_text="fresh.md")
                    ).to_be_visible()
                    page.reload()
                    expect(row).to_be_visible()
                    check("refresh")
                page.screenshot(path=output / "ui.png")
                if "reconnect" in scenarios:
                    expired_origin = origin
                    page.context.clear_cookies()
                    status = page.evaluate("fetch('/api/v1/session').then(r=>r.status)")
                    if status != 401 or errors:
                        raise RuntimeError("expected one expired session")
                    offline_origin = origin
                    check("session_expired")
            if "reconnect" in scenarios:
                if not page.evaluate("fetch('/healthz').then(()=>false,()=>true)"):
                    raise RuntimeError("old backend still responds")
                if errors:
                    raise RuntimeError("unexpected network failure")
                check("offline")
                with server(tmp / "B", "beta") as (second, origin, issue):
                    # Stop allowing expected faults before authenticating B.
                    page.goto("about:blank")
                    offline_origin = expired_origin = None
                    load(origin, issue, "beta")
                    current = page.evaluate(
                        "fetch('/api/v1/session').then(r=>r.json()).then(x=>x.data.instance_id)"
                    )
                    if current != second or current == first:
                        raise RuntimeError("wrong backend")
                    check("reconnect_via_fresh_bootstrap")
            if errors:
                raise RuntimeError("unexpected page or HTTP error")
        except Exception:
            print("unexpected errors", errors)
            page.screenshot(path=output / "failure.png", timeout=3000)
            raise
        finally:
            browser.close()


def native(tmp, output, scenarios, check):
    from .inspection import PROBE, page_status
    from .native_host import host_backend

    def wait_for(predicate):
        deadline = time.monotonic() + 18
        while time.monotonic() < deadline:
            view.pump(0.2)
            sample = view.evaluate(PROBE)
            if sample and predicate(sample):
                return
        raise RuntimeError("native probe timeout")

    def ready(instance, label):
        def matched(sample):
            status = page_status(sample, instance)
            return (
                status["connected"]
                and status["page_ready"]
                and view.evaluate(
                    f"""!!document.querySelector('[data-testid="project-link"][data-id="{label}"]')"""
                )
            )

        wait_for(matched)

    with host_backend().test_view(tmp) as view:
        with server(tmp / "A", "alpha") as (first, origin, issue):
            view.load(origin + "#token=" + issue())
            ready(first, "alpha")
            check("startup")
        if "reconnect" in scenarios or "upgrade" in scenarios:
            wait_for(lambda sample: page_status(sample, first)["last_error"] == "unreachable")
            check("offline")
            with server(tmp / "B", "beta") as (second, origin, issue):
                view.load(origin + "#token=" + issue())
                ready(second, "beta")
                check("reconnect_via_fresh_bootstrap")
                if "upgrade" in scenarios:
                    from unittest.mock import patch

                    from .release_info import release_info

                    changed = dict(release_info(), version="simulated-upgrade")
                    with patch("workbench.web.release_info", return_value=changed):
                        view.evaluate(
                            "fetch('/api/v1/meta').then(r=>r.json()).then(x=>window.__upgrade=x.data.restart_required)"
                        )
                        wait_for(lambda _: view.evaluate("window.__upgrade===true"))
                    check("simulated_release_change")
    check("view_closed")


def worker(suite, folder, temp, *scenarios):
    output = Path(folder)
    checks = []

    def check(name):
        print(name, flush=True)
        checks.append(name)
        (output / (suite + ".json")).write_text(json.dumps(checks))

    try:
        if suite == "ui":
            ui(Path(temp), output, scenarios, check)
        else:
            native(Path(temp), output, scenarios, check)
    except Exception as error:
        import traceback

        # Exceptions from navigation may include a bootstrap URL.
        for frame in traceback.extract_tb(error.__traceback__):
            print(Path(frame.filename).name, frame.name, frame.lineno)
        print(type(error).__name__, getattr(error, "name", "") if isinstance(error, ImportError) else "")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(worker(*sys.argv[1:]))
