"""离线静态页面，无外部资源或脚本依赖。"""

import html
import os
import json
from collections import Counter
from pathlib import Path
from urllib.parse import quote

from records import FILES

CSS = Path(__file__).with_name("style.css").read_text(encoding="utf-8")
PHASES = {"warm": "预热", "full": "正式", "profile": "采集"}
METHOD = {
    "model": "模型",
    "precision": "精度",
    "parallel": "并行配置",
    "weights": "权重",
    "patches": "补丁",
    "warmup": "预热",
    "measurement": "计时口径",
    "recipe": "方法版本",
    "base_run": "基线 Run",
}


def esc(v):
    return html.escape(str(v)) if v is not None else "—"


def facts(items, css="info"):
    return (
        f'<dl class="{css}">'
        + "".join(f"<div><dt>{esc(k)}</dt><dd>{esc(v)}</dd></div>" for k, v in items.items())
        + "</dl>"
    )


def shell(title, nav, body):
    return f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="referrer" content="no-referrer"><meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; media-src 'self' file:; base-uri 'none'">
<title>{esc(title)} · 模型运行档案</title><style>{CSS}</style></head>
<body><header><nav><a class="logo" href="{('../' if nav else '')}index.html">DUMMYSYS　/　模型运行档案</a>
<div class="actions">{nav}</div></nav></header><main>{body}
<footer>本地派生视图 · 时间沿用原记录 · 缺失值显示为 — · 原始证据保留在所属 Run</footer>
</main></body></html>"""


def fold(title, inside):
    return f'<details><summary>{esc(title)}</summary><div class="inside">{inside}</div></details>'


def table(cols, lines, note):
    head = "".join(f'<th scope="col">{esc(x)}</th>' for x in cols)
    body = "".join("<tr>" + "".join(f"<td>{v}</td>" for v in row) + "</tr>" for row in lines)
    return f'<div class="panel"><div class="scroll"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div><div class="caption">{esc(note)}</div></div>'


def fmt(x, digits=3):
    return "—" if x is None else f"{x:.{digits}f}"


def results(full, link, comparable):
    valid = [r for r in full if r["seconds"] is not None]
    base = next((r for r in valid if r["key"] in ("stock", "off")), None)
    if not comparable:
        base = None
    scale = max((abs(x["seconds"] - base["seconds"]) for x in valid), default=0) if base else 0

    def delta(row):
        if not base or row["seconds"] is None:
            return "—"
        if row == base:
            return "基准"
        ms = (row["seconds"] - base["seconds"]) * 1000
        side, color = ("right", "good") if ms < 0 else ("left", "warn")
        width = abs(ms) / (scale or 1) * 50
        return f'<span class="delta {color}">{ms:+.2f}<span class="spark"><b style="{side}:50%;width:{width:.2f}%"></b></span></span>'

    title = f'较 {base["label"]} (ms)' if base else "差值 (ms)"
    lines = []
    for x in full:
        links = "　".join(
            link(x[k], name) for k, name in (("video", "MP4"), ("log", "服务日志")) if x[k]
        )
        lines.append(
            [
                esc(x["label"]),
                f'<span class="value">{fmt(x["seconds"],6)}</span>',
                delta(x),
                fmt(x["block"]),
                fmt(x["overlap"], 1),
                links or "—",
            ]
        )
    note = (
        "每行取一次正式请求，差值按本行减基准计算。单次结果仅供同轮观察。"
        if base
        else "每行取一次正式请求，未设置可用的同规格基准。"
    )
    return table(
        ["方案", "E2E (s)", title, "八卡 block 中位 (ms)", "QKV₁ 与打包₂ 交叠 (%)", "原件"],
        lines,
        note + " 八卡 block 和交叠占比取自独立 Trace 的 all 分组。",
    )


def page(folder, target, data):
    run, rows = data["run"], data["rows"]

    def url(name):
        return quote(Path(os.path.relpath(folder / name, target)).as_posix(), safe="/")

    def link(name, label):
        return f'<a href="{url(name)}">{esc(label)}</a>'

    full = [r for r in rows if r["phase"] == "full"]
    counts = Counter(r["phase"] for r in rows)
    req = full[0]["request"] if full else {}
    mixed = any(x["request"] != req for x in full)
    nav = (
        '<a href="../index.html">项目索引</a><a href="#method">运行方法</a><a href="#files">原始记录</a>'
    )
    when = str(run["started_at"] or "时间未知").replace("T", " ")
    body = f'<div class="row"><span class="tag">{esc(run["status"])}</span><small>{esc(when)}　/　{esc(run["host"])}</small></div><h1>{esc(data["heading"])}</h1>'
    if rows:
        desc = " · ".join(f"{PHASES[p]} {counts[p]} 次" for p in PHASES)
        body += f"<p>{desc}</p>"
    for msg in data["warnings"]:
        body += f'<div class="warnbox">{esc(msg)}</div>'
    env = data["environment"]
    if req and not mixed:
        body += facts(
            {
                "模型": req.get("model"),
                "硬件": env["NPU 快照"],
                "请求规格": f'{req.get("width","—")} × {req.get("height","—")} · {req.get("seconds","—")} s',
                "正式步数": req.get("num_inference_steps"),
                "随机种子": req.get("seed"),
            },
            "panel facts",
        )
    if data["metrics"]:
        body += "<h2>记录指标</h2>" + facts(data["metrics"], "panel facts")
    if full:
        body += "<h2>本轮结果</h2>" + results(full, link, data["comparable"])
        files = [x for x in full if x["video"]]
        if files:
            same = (
                len(files) == len(full)
                and all(x.get("verified") for x in files)
                and len({x["sha"] for x in files}) == 1
            )
            tip = (
                f"{len(files)} 个正式 MP4 已逐个校验，SHA-256 相同" if same else "逐项核对状态见下方记录"
            )
            first = files[0]
            body += (
                '<div class="panel inside media"><video preload="metadata" controls playsinline src="'
                + url(first["video"])
                + '"></video><div>'
            )
            body += (
                f'<b>输出样例 · {esc(first["label"])}</b><p class="note">{tip}</p>'
                + link(first["video"], "打开原始视频 ↗")
                + "</div></div>"
            )
            detail = {}
            for x in files:
                detail[x["label"]] = ("已核对 · " if x.get("verified") else "仅引用摘要 · ") + (
                    x["sha"] or "—"
                )
            body += fold("正式输出 · SHA-256", facts(detail))
    body += '<h2 id="method">运行方法</h2>'
    info = {METHOD[k]: v for k, v in data["method"].items()}
    if rows:
        for k, label in PHASES.items():
            steps = sorted({str(x["steps"]) for x in rows if x["phase"] == k})
            if steps:
                info[label] = f'{counts[k]} 次 · {", ".join(steps)} 步'
        if not mixed and req:
            info["输入参数"] = json.dumps(req, ensure_ascii=False)
    for name in ("入选切分", "并行参数（启动脚本）"):
        if env.get(name):
            info[name] = env[name]
    if not info:
        body += '<p class="note">未记录运行方法。</p>'
    if info:
        body += '<div class="panel inside">' + facts(info) + "</div>"
    body += fold("硬件、镜像与代码版本", facts(env))
    if rows:
        lines = [
            [esc(x["tag"]), PHASES[x["phase"]], esc(x["steps"]), fmt(x["seconds"], 6), str(x["line"])]
            for x in rows
        ]
        body += fold(
            "全部请求 · 按实际顺序",
            table(
                ["请求", "阶段", "步数", "耗时 (s)", "JSONL 行"],
                lines,
                "仅 full 进入正式计时。原始请求含 Prompt 和完整参数。",
            ),
        )
        checks = {x["label"]: x["check"] for x in full if x["check"]}
        if checks:
            body += fold(
                "数值抽检记录", facts({k: json.dumps(v, ensure_ascii=False) for k, v in checks.items()})
            )
    body += (
        '<h2 id="files">原始记录</h2><div class="files">'
        + "".join(link(k, v) for k, v in FILES.items() if k in data["references"])
        + "</div>"
    )
    body += '<p class="note">脚本、原始请求和日志均从本地 Run 打开。复用时请重新核对挂载、版本和实验补丁。</p>'
    body += fold(
        "运行身份与来源",
        facts(
            {
                "运行名称": run["title"],
                "Run": run["run_id"],
                "Task": run["task_id"],
                "重试自": run.get("retry_of"),
                "结束时间": run["finished_at"],
                "退出码": run["exit_code"],
                "数据适配器": data["adapter"],
            }
        )
        + '<a href="record.json">查看结构化档案</a>',
    )
    return shell(data["heading"], nav, body)


def index(project, records):
    title = project.name.split("]", 1)[-1]
    body = f'<h1>{esc(title)}</h1><p class="note">已生成档案的 {len(records)} 次运行 · 仅展示收录记录，按运行开始时间倒序排列</p>'
    for item in sorted(records, key=lambda d: d["run"].get("started_at") or "", reverse=True):
        run = item["run"]
        href = run["run_id"] + "/index.html"
        when = str(run["started_at"] or "时间未知").replace("T", " ")[:19]
        body += f'<article class="entry"><div><div class="row"><small>{esc(when)}　/　{esc(run["host"])}</small><span class="tag">{esc(run["status"])}</span></div>'
        body += f'<h2><a href="{href}">{esc(item.get("heading",run["title"]))}</a></h2><small>{esc(item["task"])} · {esc(run["run_id"][:8])}</small>'
        if item.get("metrics"):
            body += facts(item["metrics"])
        if item["warnings"]:
            body += '<p class="warn">' + esc(" · ".join(item["warnings"])) + "</p>"
        body += (
            '<div class="row">'
            + "".join(
                f'<span>{esc(r["label"])}　<b class="value">{fmt(r["seconds"])} s</b></span>'
                for r in item["rows"]
                if r["phase"] == "full"
            )
            + "</div></div>"
        )
        body += f'<a class="go" href="{href}">查看档案　→</a></article>'
    return shell(title, "", body)
