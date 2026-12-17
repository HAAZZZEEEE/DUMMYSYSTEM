"""从本地结构化证据提取模型运行信息。绝不执行归档中的命令。"""

import hashlib
import json
import math
import re
from pathlib import Path
from uuid import UUID

CAP = "evidence/capture/"
REQUESTS = CAP + "requests.jsonl"
SUMMARY = CAP + "request-summary.json"
TRACE = "analysis/critical-path-summary.json"
FILES = {
    "README.md": "实验说明",
    "run.json": "Run 记录",
    REQUESTS: "逐次请求",
    SUMMARY: "计时与输出摘要",
    TRACE: "Trace 指标",
    "run-validation.json": "检查记录",
    "evidence/before.txt": "设备快照",
    "evidence/container.txt": "容器快照",
    "evidence/requests.log": "请求日志",
    "evidence/launcher.log": "调度日志",
    "run.sh": "运行脚本",
    "create-container.sh": "容器配置",
    "serve.sh": "启动脚本",
    "boot.sh": "引导脚本",
    "request.py": "请求脚本",
    "model-method.json": "方法清单",
}
LABELS = {
    "stock": "stock",
    "one_six": "1+6",
    "three_four": "3+4",
    "six_one": "6+1",
    "one_five_one": "1+5+1",
    "off": "关闭",
    "on": "开启",
}


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def uid(value):
    if not isinstance(value, str) or str(UUID(value)) != value:
        raise ValueError("非规范 UUID")
    return value


def signature(folder):
    # 大日志只展示原件链接，不逐字节扫描。
    return digest_inputs(folder, (name for name in FILES if not name.endswith(".log")))


def local(folder, name):
    path = folder / name
    if Path(name).is_absolute() or ".." in Path(name).parts or path.resolve() != folder.resolve() / name:
        raise ValueError(f"文件超出来源目录 {name}")
    return path.is_file()


def digest_inputs(folder, names):
    return {n: sha(folder / n) for n in names if local(folder, n)}


def read_environment(folder):
    def text(name):
        return (
            (folder / name).read_text(encoding="utf-8", errors="replace") if local(folder, name) else ""
        )

    board = text("evidence/before.txt")
    devices = re.findall(r"^\|\s*(\d+)\s*\|\s*(Ascend\w+)\s*\|", board, re.M)
    smi = re.search(r"npu-smi\s+([\w.]+)", board)
    container = re.search(r"^/([\w.-]+)\s+sha256:([0-9a-f]{64})", text("evidence/container.txt"))
    weight = re.search(r"([a-f0-9]{64})\s+\S+/model_index\.json", text("create-container.sh"))
    boot = re.search(r"^exec bash serve\.sh (\d+)\s*$", text("boot.sh"), re.M)
    serve = text("serve.sh")
    parallel = []
    if boot and "U=${1:-" in serve:
        for arg, name in [
            ("--usp", "USP"),
            ("--text-encoder-tp-size", "文本 TP"),
            ("--vae-patch-parallel-size", "VAE 并行"),
        ]:
            if arg + ' "$U"' in serve:
                parallel.append(name + boot[1])
    return {
        "NPU 快照": f"{len(devices)} 张 · {devices[0][1]}" if devices else None,
        "并行参数（启动脚本）": " · ".join(parallel) or None,
        "npu-smi": smi[1] if smi else None,
        "容器": container[1] if container else None,
        "镜像 ID": container[2] if container else None,
        "模型索引 SHA-256（脚本要求）": weight[1] if weight else None,
    }


def timing(x):
    return type(x) in (float, int) and math.isfinite(x) and x > 0


def h3(folder, verify):
    """H3 的 warm/full/profile 请求格式。独立保留每个请求，拒绝静默覆盖。"""

    def optional(name):
        return read_json(folder / name) if local(folder, name) else {}

    summary, checks, trace = map(optional, (SUMMARY, "run-validation.json", TRACE))
    warnings, rows, seen, inputs = [], [], set(), []
    with (folder / REQUESTS).open(encoding="utf-8-sig") as stream:
        for line, raw in enumerate(stream, 1):
            if not raw.strip():
                continue
            rec = json.loads(raw)
            tag = rec["tag"]
            phase, _, key = tag.partition("-")
            if not re.fullmatch(r"[\w.-]+", key) or phase not in ("warm", "profile", "full"):
                raise ValueError(f"第 {line} 行标签不符合 H3 请求格式")
            if tag in seen:
                raise ValueError(f"重复请求 {tag}，请保留唯一的请求编号")
            seen.add(tag)
            if rec.get("profile") is not (phase == "profile"):
                raise ValueError(f"采集标识冲突 {tag}")
            req = rec["request"]
            if type(rec.get("steps")) is not int or rec["steps"] <= 0 or req.get("num_inference_steps") != rec["steps"]:
                raise ValueError(f"步数不一致 {tag}")
            ok = (
                rec.get("returncode") == 0
                and not rec.get("error")
                and str(rec.get("curl", "")).split()[:1] == ["200"]
                and timing(rec.get("e2e_s"))
            )
            if not ok:
                warnings.append(f"{tag} 请求异常或计时缺失，已排除")
            keep = (
                "model",
                "width",
                "height",
                "fps",
                "seconds",
                "seed",
                "num_inference_steps",
                "flow_shift",
            )
            item = dict(
                tag=tag,
                line=line,
                phase=phase,
                key=key,
                label=LABELS.get(key, key),
                steps=rec.get("steps"),
                seconds=rec.get("e2e_s") if ok else None,
                request={k: req[k] for k in keep if isinstance(req.get(k), (str, int, float))},
            )
            rows.append(item)
            if phase != "full":
                continue
            inputs.append(req)
            details = trace.get(key, {}).get("all", {})
            block = details.get("eight_rank_us", {}).get("block_us", {}).get("median")
            item["block"] = block / 1000 if timing(block) else None
            item["overlap"] = details.get("next_pack_overlapped_percent", {}).get("qkv1_pack2")
            check = checks.get("numeric_checks", {}).get(key)
            item["check"] = check if isinstance(check, (bool, int, float)) else None
            item["log"] = f"evidence/service-{key}.log"
            item["video"] = f"{CAP}requests/{tag}.mp4"
            item["sha"] = summary.get("mp4_sha256", {}).get(key)
            if verify and not item["sha"]:
                warnings.append(f"{tag} 缺少历史 SHA-256，未核验视频")
            if not local(folder, item["log"]):
                item["log"] = None
            if not local(folder, item["video"]):
                item["video"] = None
                if item["sha"]:
                    warnings.append(f"{tag} 缺少本地 MP4")
            elif verify and item["sha"]:
                if sha(folder / item["video"]) != item["sha"]:
                    raise ValueError(f"{tag} 文件与 MP4 摘要不符")
                item["verified"] = True
    times = {x["key"]: x["seconds"] for x in rows if x["phase"] == "full" and x["seconds"] is not None}
    if not rows:
        raise ValueError("请求记录为空")
    if not times:
        warnings.append("没有有效的正式请求")
    if "e2e_s" not in summary:
        warnings.append("无独立请求摘要，计时仅取自逐次记录")
    for src in (summary, checks):
        if "e2e_s" in src and times != src["e2e_s"]:
            raise ValueError("逐次记录与正式请求计时摘要不符")
    if checks.get("request_count", len(rows)) != len(rows):
        raise ValueError("请求数量与检查记录不符")
    if (
        "media_sha256" in checks
        and "mp4_sha256" in summary
        and checks["media_sha256"] != summary["mp4_sha256"]
    ):
        raise ValueError("输出摘要冲突")
    if inputs and any(q != inputs[0] for q in inputs):
        warnings.append("正式请求输入不完全相同，隐藏基准差值")
    env = read_environment(folder)
    env["代码 revision"] = checks.get("revision")
    if summary.get("widths"):
        env["入选切分"] = "+".join(map(str, summary["widths"]))
    return rows, warnings, env, bool(inputs) and all(q == inputs[0] for q in inputs)


def collect(folder: Path, adapter="auto", verify=False):
    run = read_json(folder / "run.json")
    for key in ("run_id", "task_id"):
        uid(run[key])
    if run["status"] not in ("completed", "failed", "cancelled"):
        raise ValueError("仅处理已结束的 Run")
    method = read_json(folder / "model-method.json") if local(folder, "model-method.json") else {}
    # 仅保留明确的说明字段。
    extra = {
        k: method[k]
        for k in (
            "model",
            "precision",
            "parallel",
            "weights",
            "patches",
            "warmup",
            "measurement",
            "recipe",
            "base_run",
        )
        if method.get(k) and isinstance(method[k], (str, int, float))
    }
    if adapter == "auto":
        adapter = method.get("adapter", "generic")
        if adapter not in ("generic", "h3"):
            raise ValueError("未知的 adapter，请选择 generic 或 h3")
    metrics = method.get("metrics", {})
    if not isinstance(metrics, dict) or not all(
        name.strip() and type(value) in (int, float) and math.isfinite(value)
        for name, value in metrics.items()
    ):
        raise ValueError("metrics 需要非空指标名称和有限数值")
    if adapter == "h3":
        if not local(folder, REQUESTS):
            raise ValueError("h3 需要逐次请求记录")
        rows, warnings, env, comparable = h3(folder, verify)
    else:
        rows, warnings, env = [], [], read_environment(folder)
        if not metrics:
            warnings.append("未提供通用指标，仅展示方法与证据")
        comparable = False
    heading = ""
    if local(folder, "README.md"):
        with (folder / "README.md").open(encoding="utf-8-sig", errors="replace") as src:
            first = src.readline(150).strip()
            if first.startswith("# "):
                heading = first[2:]
    keep = (
        "run_id",
        "task_id",
        "title",
        "status",
        "started_at",
        "finished_at",
        "host",
        "exit_code",
        "retry_of",
    )
    return dict(
        run={k: run.get(k) for k in keep},
        method=extra,
        metrics=metrics,
        environment=env,
        references=[name for name in FILES if local(folder, name)],
        rows=rows,
        warnings=warnings,
        adapter=adapter,
        files=signature(folder),
        heading=heading or run["title"],
        comparable=comparable,
    )
