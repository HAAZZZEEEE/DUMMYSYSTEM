"""No test may activate a window or use the caller's Workbench config."""

import io
import json
import os
import tempfile
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from workbench import inspection
from workbench.__main__ import main
from workbench.lifecycle import APP_ID, Instance, read_json, write_json
from workbench.platform_runtime import process_identity


class AgentTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.config = dict(task_root=root, workspace_root=root, apps={})
        self.instance = Instance(self.config)
        self.instance.write(os.getpid(), 39123, "now")
        self.record = dict(
            process_identity(os.getpid()),
            kind="native",
            port=39123,
            instance_id=self.instance.instance_id,
        )
        self.path = self.instance.state / "windows" / "test.json"
        self.health = dict(
            schema_version=1,
            data=dict(
                ready=True, app_id=APP_ID, schema_version=1, instance_id=self.instance.instance_id
            ),
        )
        self.opener = Mock()
        for target, value in [
            ("workbench.lifecycle.health_probe", self.health),
            ("workbench.inspection.health_probe", self.health),
            ("workbench.inspection.create_opener", self.opener),
            ("workbench.config.load_config", self.config),
        ]:
            self.enterContext(patch(target, return_value=value))

    def invoke(self, *args):
        stream = io.StringIO()
        with redirect_stdout(stream):
            rc = main(list(args))
        return rc, json.loads(stream.getvalue())

    def test_legacy_window_unknown_and_read_only(self):
        write_json(self.instance.window_path, self.record)
        before = self.instance.instance_path.read_bytes()
        rc, data = self.invoke("health", "--deep", "--json", "--config", "unused")
        self.assertEqual(rc, 1)
        self.assertTrue(data["backend"]["healthy"])
        self.assertIsNone(data["windows"][0]["page_ready"])
        self.assertEqual(before, self.instance.instance_path.read_bytes())
        self.assertEqual(read_json(self.instance.window_path), self.record)
        self.opener.activate_native_app.assert_not_called()

    def test_expired_or_wrong_instance_never_pass(self):
        for age, instance, expected in [
            (0, self.instance.instance_id, 0),
            (90, self.instance.instance_id, 1),
            (0, "old", 1),
        ]:
            write_json(
                self.path,
                dict(
                    self.record,
                    observed_at=time.time() - age,
                    instance_id=instance,
                    page_ready=True,
                    connected=True,
                ),
            )
            rc, data = self.invoke("health", "--deep", "--config", "unused")
            self.assertEqual(rc, expected)
            self.assertEqual(bool(data["stale_windows"]), instance == "old")

    def test_observer_publishes_only_status_and_cleans_up(self):
        window = SimpleNamespace(events=SimpleNamespace(shown=Handlers(), closed=Handlers()))
        window.run_js = Mock(
            return_value=json.dumps(
                dict(ready=True, session=dict(id=self.instance.instance_id, csrf="private"))
            )
        )
        inspection.observe(window, self.instance.state, self.record)
        window.events.shown[0]()
        try:
            for _ in range(100):
                data = inspection.inspect(self.config)
                if data["windows"]:
                    break
                time.sleep(0.02)
            self.assertTrue(data["windows"][0]["connected"])
            self.assertNotIn("private", json.dumps(data))
        finally:
            window.events.closed[0]()
        self.assertFalse(list(self.path.parent.glob("*.json")))

    def test_untrusted_status(self):
        for session, reason in [
            ({"error": "session_expired"}, "session_expired"),
            ({"id": "wrong", "error": "private"}, "instance_changed"),
            ({"error": "unreachable"}, "unreachable"),
        ]:
            state = inspection.page_status({"session": session}, "expected")
            self.assertFalse(state["connected"])
            self.assertEqual(state["last_error"], reason)

    def test_verify_requires_isolation_and_forbids_config(self):
        with patch("workbench.verification.run_background") as start, redirect_stderr(io.StringIO()):
            for args in [["verify"], ["--config", "daily", "verify", "--isolated"]]:
                with self.assertRaises(SystemExit):
                    main(args)
            start.assert_not_called()

    def test_missing_evidence_and_failed_workers_fail_closed(self):
        with patch(
            "workbench.verification.run_background",
            side_effect=[SimpleNamespace(returncode=0), SimpleNamespace(returncode=1)],
        ):
            rc, data = self.invoke("verify", "--isolated", "--output", str(self.instance.state))
            self.assertEqual(rc, 1)
            self.assertFalse(any(row["passed"] for row in data["results"]))


class Handlers(list):
    def __iadd__(self, fn):
        self.append(fn)
        return self
