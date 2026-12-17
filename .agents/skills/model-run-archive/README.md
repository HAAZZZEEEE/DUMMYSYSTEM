# 模型运行档案

这是一套可直接复制的离线工具和 Codex Skill。只需要 Python 3.11 或更高版本，脚本使用标准库，样式随附。无需安装 DUMMYSYS Python 包或配置网络。Workbench 可以浏览生成的档案。

## 第一次使用

从源码仓库根目录执行。Windows 可将 `python` 换为 `py -3.13`，macOS 可用 `python3`。

~~~sh
python -I -B .agents/skills/model-run-archive/scripts/archive.py --demo "~/dummysys-archive-demo"
~~~

打开终端打印的项目索引，进入示例报告。所有数字均为合成数据。演示只在新目录创建模拟输入和档案，已有目录会被拒绝。演示目录不是已登记的工作区，不会出现在真实项目中。

仓库内可通过 [SKILL.md](SKILL.md) 使用。若要在独立工作区使用，可将整个 `model-run-archive` 文件夹复制到个人技能目录，例如 `~/.agents/skills/model-run-archive`。保留 `scripts/`、本说明和测试。已有同名技能时先核对版本，避免覆盖。重新打开客户端后在新会话使用 `$model-run-archive`。直接运行脚本无需安装 Skill。更新 CLI 或 Workbench 的 wheel 不会同步个人技能副本。

## 处理已有 Run

~~~sh
python -I -B .agents/skills/model-run-archive/scripts/archive.py --run "<Run 资源目录>"
~~~

传入含有 `run.json` 的实际目录，可使用绝对路径或相对当前目录的路径。重复使用 `--run` 可以跨任务或跨项目批处理。脚本位置和工作区互相独立。只在可信的本地工作区操作。

- 使用实际 runtime 下的 `project_src/<项目>/<Task>/runs/<Run>/`。支持自定义 runtime。项目的 `project.json` 与任务的 `task.json` 须有相同的 `project_id`，任务和 Run 的 `task_id` 一致。各 ID 使用小写标准 UUID。历史迁移后按当前绑定归档，保留原始身份记录。
- 仅处理 `completed`、`failed`、`cancelled`。不要手改受管状态。归档是计时结束后的可选步骤，允许与现有日志、视频、分析报告并存。生成成功不代表模型质量或性能验收。
- 默认 `--adapter auto` 读取方法清单中的 `adapter`，未指定时使用 `generic`。命令行显式传入 `generic` 或 `h3` 会覆盖本批选择。项目名和机器路径不参与判断。旧的 H3 记录没有方法清单时使用 `--adapter h3`。
- 退出码 0 表示档案和索引生成成功。某一条失败会继续处理其他条目，最终返回非零。查看标准错误，排查 ID、状态、输入冲突或损坏的历史档案。旧页可能过期，核实后重新生成。避免同时写入同一项目的索引。

### 通用指标和运行方法

默认提取运行身份、时间、状态、已有环境快照与可用文件链接。可选的 `model-method.json` 放在 Run 根目录。以下示例仅用于说明格式。

~~~json
{
  "model": "demo",
  "precision": "FP32",
  "parallel": "单设备",
  "warmup": "预热 2 次",
  "measurement": "5 次正式请求的中位数",
  "metrics": {"端到端中位数 (s)": 1.25, "样本数": 5}
}
~~~

`metrics` 的键包含指标名和单位，值为有限数值。可补充 `weights`、`patches`、`recipe`、`base_run` 等简短文本。指标由调用方提供，工具不猜测单位或统计口径。只有方法时沿用项目专题与版本化配置，无需建立空 Run。

### 可选的 H3 请求适配

`evidence/capture/requests.jsonl` 每行一个请求。以下是一个合成的正式请求。

~~~json
{"tag":"full-stock","profile":false,"steps":10,"request":{"model":"demo","num_inference_steps":10},"returncode":0,"curl":"200","e2e_s":1.25}
~~~

标签为 `warm-方案`、`full-方案`、`profile-方案`，每个标签唯一。只有采集请求的 `profile` 为 true。步数必须对应。仅成功、无错误、HTTP 200 且耗时为正的 full 请求进入计时。完整正式请求参数一致时才能展示相对 stock 或 off 的单次差值。若存在独立摘要 `evidence/capture/request-summary.json` 或 `run-validation.json`，核对其中的 `e2e_s` 方案映射。独立 Trace 使用 `analysis/critical-path-summary.json` 的八卡统计字段，不推算缺失值。

视频按 `evidence/capture/requests/<tag>.mp4` 引用。`--verify-media` 在存在视频及摘要 `mp4_sha256` 方案映射时核对 SHA-256。不匹配报错，缺失不会算作通过。其他输入及字段见 [records.py](scripts/records.py)。

## 输出与隐私

项目资源下的 `model-archive/index.html` 是项目索引。每个 `<run_id>/` 包含 `index.html`、`record.json` 和 `page.sha256`。内容相同且页面完整时复用。移动证据后重新生成，跨项目移动时另行核查旧项目索引。刷新 Workbench 后，项目和 Run 各自按页面是否存在显示报告图标。旧版校验器若不认识此目录，请使用包含本变更的 core。

工具不执行记录中的命令，不上传数据，不把完整日志和提示词嵌入报告。标题、主机、方法字段、环境摘要、输出哈希和相对链接仍可能含敏感信息。原件链接可指向含命令或提示词的记录。请在采集时移除凭据，分享前逐项检查 HTML、JSON 和原件。不要把真实档案提交到源码仓库。

## 回归

在源码仓库根目录运行。测试仅使用临时合成数据。

~~~sh
python -I -B -m unittest discover -s .agents/skills/model-run-archive/tests -v
~~~
