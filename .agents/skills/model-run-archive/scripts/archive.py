"""生成本地 Run 的可选阅读页。运行 python archive.py --help 查看用法。"""

import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
from uuid import UUID

# 隔离模式也从本技能目录加载随附模块，避免依赖当前工作目录。
if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))

import pages
from records import collect, local, read_json, sha, uid


def demo(destination):
    """只在全新目录写入合成夹具，与真实工作区隔离。"""
    destination.mkdir(parents=True, exist_ok=False)
    project = destination / "project_src" / "[20000101]示例项目"
    task = project / "[task 1][20000101]离线示例"
    folder = task / "runs" / "[20000101-120000]示例运行"
    folder.mkdir(parents=True)
    project_id, task_id, run_id = (str(UUID(int=i)) for i in (1, 2, 3))
    for path, data in (
        (project / "project.json", dict(project_id=project_id)),
        (task / "task.json", dict(project_id=project_id, task_id=task_id)),
        (folder / "run.json", dict(run_id=run_id, task_id=task_id, status="completed",
                                   title="合成示例 · 非实测", host="demo", exit_code=0)),
        (folder / "model-method.json", dict(model="demo", precision="FP32",
                                            metrics={"示例耗时 (s)": 1.25})),
    ):
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return folder


def replace(path, text):
    raw = text.encode("utf-8")
    if path.is_symlink() or path.resolve() != path.parent.resolve() / path.name:
        raise ValueError("禁止写入符号链接")
    if path.exists() and path.read_bytes() == raw:
        return False
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as temp:
        tmp = Path(temp.name)
        try:
            temp.write(raw)
            temp.close()
            os.replace(tmp, path)
        finally:
            tmp.unlink(missing_ok=True)
    return True


def child(parent, name):
    path = parent / name
    if path.is_symlink() or path.resolve() != parent.resolve() / name:
        raise ValueError("输出必须在本项目资源目录内")
    path.mkdir(exist_ok=True)
    return path


def locate(folder, root):
    folder = folder.expanduser().absolute()
    if len(folder.parents) < 4:
        raise ValueError("Run 目录层级不足")
    base = root or folder.parents[3]
    root = base.resolve(strict=True)
    if root.name != "project_src":
        raise ValueError("预期 <runtime>/project_src/<项目>/<Task>/runs/<Run>")
    rel = folder.relative_to(base)
    folder = root / rel
    if ".." in rel.parts or folder.resolve(strict=True) != folder:
        raise ValueError("Run 路径不能包含链接或上级跳转")
    if len(rel.parts) != 4 or rel.parts[2] != "runs" or not folder.is_dir():
        raise ValueError("需要项目资源下的 <Task>/runs/<Run> 目录")
    task = folder.parents[1]
    project = task.parent
    for parent, name in ((project, "project.json"), (task, "task.json"), (folder, "run.json")):
        if not local(parent, name):
            raise ValueError("缺少 " + name)
    return folder, task, project


def archive(folder, adapter="auto", verify=False, root=None):
    folder, task, project = locate(folder, root)
    data = collect(folder, adapter, verify)
    run = data["run"]
    binding = read_json(task / "task.json")
    if (
        run["task_id"] != binding["task_id"]
        or binding["project_id"] != read_json(project / "project.json")["project_id"]
    ):
        raise ValueError("Task 或项目归属冲突")
    uid(binding["project_id"])
    data.update(schema_version=1, task=task.name, source=folder.relative_to(project).as_posix())
    directory = child(project, "model-archive")
    target = child(directory, run["run_id"])
    record = target / "record.json"
    template = Path(pages.__file__)
    data["renderer"] = sha(template) + ":" + sha(template.with_name("style.css"))
    text = json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
    view, stamp = target / "index.html", target / "page.sha256"
    changed = not (
        local(target, "record.json")
        and record.read_bytes() == text.encode()
        and local(target, "index.html")
        and local(target, "page.sha256")
        and sha(view) == stamp.read_text(encoding="ascii")
    )
    if changed:
        page = pages.page(folder, target, data)
        replace(record, text)
        replace(view, page)
        replace(stamp, hashlib.sha256(page.encode()).hexdigest())
    return directory, {
        "run_id": run["run_id"],
        "页面": str(target / "index.html"),
        "状态": "已生成" if changed else "内容未变",
        "提示": data["warnings"],
    }


def rebuild(directory):
    items = []
    for path in sorted(directory.glob("*/record.json")):
        if path.resolve() != path:
            raise ValueError("档案索引来源越界")
        data = read_json(path)
        if uid(data["run"]["run_id"]) != path.parent.name:
            raise ValueError("档案目录与 Run ID 不符")
        if local(path.parent, "index.html"):
            items.append(data)
    replace(directory / "index.html", pages.index(directory.parent, items))


def main():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(
        description="在项目资源 model-archive 下生成离线 HTML 和结构化档案。"
    )
    inputs = parser.add_mutually_exclusive_group(required=True)
    inputs.add_argument("--demo", type=Path, help="在不存在的新目录生成合成示例")
    inputs.add_argument(
        "--run", type=Path, action="append", help="Run 资源目录，可重复指定"
    )
    parser.add_argument(
        "--adapter", choices=("auto", "generic", "h3"), default="auto", help="提取方式，默认自动"
    )
    parser.add_argument(
        "--verify-media", action="store_true", help="额外读取 MP4 核对摘要，适合交付时使用"
    )
    args = parser.parse_args()
    if args.demo:
        try:
            args.run = [demo(args.demo.expanduser().resolve())]
        except OSError as error:
            parser.error(f"创建示例失败，请使用新目录。{error}")
    directories, failures = set(), []
    for path in args.run:
        try:
            directory, result = archive(path, args.adapter, args.verify_media)
            directories.add(directory)
            print(json.dumps(result, ensure_ascii=False))
        except (OSError, ValueError, KeyError, AttributeError, TypeError, OverflowError, RuntimeError) as error:
            failures.append(f"{path} 归档失败，已有页面可能过期。{error}")
    for directory in sorted(directories):
        try:
            rebuild(directory)
            print("项目索引", directory / "index.html")
        except (OSError, ValueError, KeyError, AttributeError, TypeError, OverflowError, RuntimeError) as error:
            failures.append(f"索引更新失败 {error}")
    for message in failures:
        print(message, file=sys.stderr)
    return int(bool(failures))


if __name__ == "__main__":
    sys.exit(main())
