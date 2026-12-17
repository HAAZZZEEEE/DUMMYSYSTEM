"""模型运行档案的只读页面包。保留生成器的相对路径，仅提供已登记页面和引用。"""
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urljoin, urlsplit

from .catalog import TargetForbidden, TargetNotFound


class References(HTMLParser):
    def __init__(self, page, run):
        super().__init__()
        self.page = page
        self.prefix = run + "/"
        self.files = set()

    def handle_starttag(self, tag, attrs):
        if tag not in ("a", "video", "source"):
            return
        value = dict(attrs).get("href" if tag == "a" else "src")
        if not value:
            return
        url = urlsplit(urljoin("/" + self.page, value))
        path = unquote(url.path[1:])
        if (not url.scheme and not url.netloc and path.startswith(self.prefix)
                and not any(part.startswith(".") for part in path.split("/"))
                and Path(path).suffix.lower() in {".mp4", ".md", ".txt", ".log", ".json", ".jsonl", ".sh", ".py"}):
            self.files.add(path)


class Archive:
    def __init__(self, catalog, project_id, entry):
        nav = catalog.list_project_nav(project_id)
        self.catalog = catalog
        self.project_id = project_id
        self.pages = {}
        self.files = set()
        if nav["model_archive"]:
            self.pages["model-archive/index.html"] = None
        for task in [*nav["tasks"], {"runs": nav["orphan_runs"]}]:
            for run in task["runs"]:
                if run.get("model_archive"):
                    self.pages[run["model_archive"]["relative_path"]] = run["target"]["relative_path"]
        if entry not in self.pages:
            raise TargetNotFound("运行档案不存在，请刷新项目")
        self.entry = entry
        self.base = self.resolve("")

    def resolve(self, relative):
        info = self.catalog.resolve_target({"project_id": self.project_id, "root_id": "resources",
                                            "relative_path": relative})
        if not info["available"] or info["navigation_only"] or (relative and info["kind"] != "file"):
            raise TargetNotFound("档案文件不可用")
        return Path(info["path"])

    def asset(self, relative):
        if relative not in self.pages and relative not in self.files:
            raise TargetForbidden("未登记的档案文件")
        path = self.resolve(relative)
        if path != self.base / relative:
            raise TargetForbidden("档案路径已改变")
        if relative in self.pages and self.pages[relative]:
            links = References(relative, self.pages[relative])
            links.feed(path.read_text(encoding="utf-8"))
            self.files.update(links.files)
            self.files.add(relative.removesuffix("index.html") + "record.json")
        return path
