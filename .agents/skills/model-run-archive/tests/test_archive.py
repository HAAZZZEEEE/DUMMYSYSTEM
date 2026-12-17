import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import archive
import records


def save(path, obj):
    path.write_text(json.dumps(obj), encoding="utf8")


class LocalArchive(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve() / "中文 空格" / "project_src"
        self.project = self.root / "示例项目"
        self.task = self.project / "task"
        self.folder = self.task / "runs" / "round"
        self.capture = self.folder / "evidence/capture"
        self.capture.mkdir(parents=True)
        self.run = dict(
            run_id=str(uuid4()),
            task_id=str(uuid4()),
            status="completed",
            title="a <script>危</script>",
            host="node",
            command="should_not_be_embedded",
        )
        save(self.folder / "run.json", self.run)
        project_id = str(uuid4())
        save(self.project / "project.json", {"project_id": project_id})
        save(self.task / "task.json", {"task_id": self.run["task_id"], "project_id": project_id})
        save(self.folder / "model-method.json", {"adapter": "h3"})
        self.rows = [
            dict(
                tag=p + "-stock",
                steps=n,
                profile=p == "profile",
                returncode=0,
                curl="200 3",
                request=dict(num_inference_steps=n, model="demo"),
                e2e_s=sec,
            )
            for p, n, sec in [("warm", 2, 1), ("full", 50, 3), ("profile", 4, 2)]
        ]
        self.requests()
        save(self.capture / "request-summary.json", {"e2e_s": {"stock": 3}})

    def requests(self):
        (self.capture / "requests.jsonl").write_text(
            "\n".join(map(json.dumps, self.rows)), encoding="utf8"
        )

    def build(self, **kwargs):
        directory, result = archive.archive(self.folder, root=self.root, **kwargs)
        archive.rebuild(directory)
        return Path(result["页面"])

    def test_stable_and_separate(self):
        before = records.digest_inputs(self.folder, records.FILES)
        path = self.build()
        body = path.read_text(encoding="utf8")
        self.assertIn("3.000000", body)
        self.assertNotIn("<script>", body)
        self.assertNotIn("should_not_be_embedded", body)
        self.assertIn("stock", path.parents[1].joinpath("index.html").read_text(encoding="utf8"))
        with patch.object(archive.pages, "page", side_effect=AssertionError):
            self.build()
        path.write_text("broken")
        self.assertEqual(self.build().read_text(encoding="utf8"), body)
        self.assertEqual(records.digest_inputs(self.folder, records.FILES), before)

    def test_conflict_preserves_last_good(self):
        page = self.build()
        contents = page.read_bytes()
        original = self.rows
        for mutant in [
            [*self.rows, self.rows[1]],
            [self.rows[0], dict(self.rows[1], profile=True)],
            [dict(self.rows[1], e2e_s=4)],
            [self.rows[0]],
        ]:
            self.rows = mutant
            self.requests()
            with self.assertRaises(ValueError):
                self.build()
            self.assertEqual(contents, page.read_bytes())
        self.rows = original

    def test_absent_data_and_failure(self):
        (self.capture / "requests.jsonl").unlink()
        save(self.folder / "run.json", dict(self.run, status="failed"))
        save(self.folder / "model-method.json", dict(precision="BF16", secret="sensitive"))
        body = self.build().read_text(encoding="utf8")
        self.assertIn("BF16", body)
        self.assertNotIn("sensitive", body)
        self.assertIn("failed", body)
        self.assertNotIn("3.000000", body)

    def test_missing_or_wrong_video(self):
        save(
            self.capture / "request-summary.json",
            {"e2e_s": {"stock": 3}, "mp4_sha256": {"stock": "incorrect"}},
        )
        self.assertIn("缺少本地 MP4", self.build().read_text(encoding="utf8"))
        (self.capture / "requests").mkdir()
        (self.capture / "requests/full-stock.mp4").write_bytes(b"video")
        with self.assertRaises(ValueError):
            self.build(verify=True)

    def test_reject_bad_identity_and_running(self):
        for change in [dict(run_id="../escape"), dict(task_id=str(uuid4())), dict(status="running")]:
            save(self.folder / "run.json", dict(self.run, **change))
            with self.assertRaises(ValueError):
                self.build()
        self.assertFalse((self.project / "model-archive").exists())
        with self.assertRaises(ValueError):
            archive.locate(self.task, self.root)

    def cli(self, *args):
        return subprocess.run(
            [sys.executable, "-I", "-B", archive.__file__, *args],
            cwd=self.root.parent, capture_output=True, encoding="utf-8",
        )

    def test_offline_demo_and_no_overwrite(self):
        dest = self.root.parent / "合成 示例"
        result = self.cli("--demo", dest)
        self.assertEqual(result.returncode, 0, result.stderr)
        page = Path(json.loads(result.stdout.splitlines()[0])["页面"])
        self.assertIn("示例耗时", page.read_text(encoding="utf8"))
        self.assertIn("1.25", (page.parents[1] / "index.html").read_text(encoding="utf8"))
        self.assertNotEqual(self.cli("--demo", dest).returncode, 0)

    def test_multiple_runs_from_another_directory(self):
        save(self.folder / "model-method.json", {"metrics": {"耗时 <s>": 0}})
        bad = self.folder.parent / "missing"
        result = self.cli("--run", bad, "--run", self.folder)
        self.assertEqual(result.returncode, 1)
        self.assertIn("归档失败", result.stderr)
        page = Path(json.loads(result.stdout.splitlines()[0])["页面"])
        self.assertIn("耗时 &lt;s&gt;", page.read_text(encoding="utf8"))
        self.assertNotIn("should_not_be_embedded", page.with_name("record.json").read_text(encoding="utf8"))
        stamp = page.stat().st_mtime_ns
        repeat = self.cli("--run", self.folder)
        self.assertEqual(repeat.returncode, 0, repeat.stderr)
        self.assertIn("内容未变", repeat.stdout)
        self.assertEqual(page.stat().st_mtime_ns, stamp)

    def test_metrics_are_finite_numbers_and_adapter_is_explicit(self):
        for invalid in (True, float("inf"), "5 s", None, {"nested": "value"}):
            save(self.folder / "model-method.json", {"metrics": {"耗时": invalid}})
            with self.assertRaises(ValueError):
                self.build()
        save(self.folder / "model-method.json", {"model": "demo"})
        self.assertNotIn("3.000000", self.build().read_text(encoding="utf8"))
        self.assertIn("3.000000", self.build(adapter="h3").read_text(encoding="utf8"))

    def test_method_and_request_fields_are_not_copied_wholesale(self):
        save(self.folder / "model-method.json", {"secret": "omit-me", "recipe": {"nested": "omit-me"}})
        self.rows[1]["request"].update(prompt="omit-me", private="omit-me")
        self.requests()
        page = self.build(adapter="h3")
        for item in (page, page.with_name("record.json"), page.parents[1] / "index.html"):
            self.assertNotIn("omit-me", item.read_text(encoding="utf8"))

    def test_media_verified_and_linked(self):
        video = self.capture / "requests/full-stock.mp4"
        video.parent.mkdir()
        video.write_bytes(b"synthetic media")
        save(self.capture / "request-summary.json",
             {"e2e_s": {"stock": 3}, "mp4_sha256": {"stock": records.sha(video)}})
        html = self.build(verify=True).read_text(encoding="utf8")
        self.assertIn("已核对", html)
        self.assertIn("requests/full-stock.mp4", html)

    def test_mixed_request(self):
        self.rows.append(
            dict(self.rows[1], tag="full-off", request={"num_inference_steps": 50, "prompt": "other"})
        )
        self.requests()
        save(self.capture / "request-summary.json", {"e2e_s": {"stock": 3, "off": 3}})
        self.assertIn("隐藏基准差值", self.build().read_text(encoding="utf8"))
