# Workbench

开发与 UI 设计默认同时面向 Windows/macOS。开始修改先读 [实现入口](AGENTS.md) 和 [默认双平台开发规则](../../../docs/development.md#默认双平台开发)；环境识别、共享逻辑与平台适配由开发者主动处理，无需用户逐次指定。

<img src="workbench/static/icons/workbench-logo.svg" width="96" height="96" alt="Workbench 图标">

工作台侧栏使用透明底的 `workbench-logo.svg`，浏览器标签页使用白底的 `app-icon.svg`。两份 SVG 都在 `workbench/static/icons/`。Windows 原生窗口使用从同一 SVG 生成的 `app-icon.ico`。更新 SVG 时同步导出 256 × 256 的白底 PNG，再用 Pillow 生成含 16、24、32、48、64、128、256 像素图层的 ICO。

本机浏览器工作台：按 Project/Task/Run 浏览文档、资源和执行结果，提供受管治理入口。配置显式提供 workspace_root、task_root，路径相对配置文件解析。

从 Task 的运行资源目录切换到「文档」时，打开该 Task 的文档目录。归档 Task 使用归档后的文档路径。

完整构建安装见候选根 INSTALL.md。使用 `workbench launch --browser --config <配置>` 启动浏览器工作台，`status` 查询状态，`stop` 停止。启动入口通过当前用户管道取得一次性令牌；裸 URL 不建立认证会话。普通浏览无需 Obsidian 或 pywebview；可选应用缺失只限制相应打开/迁移动作。

配置、临时文件与状态放入目标工作区 runtime/workbench；共享规则来自安装的 dummysys-core，写入调用配套 CLI。验证见 [verification.md](docs/verification.md)。

可选原生窗口使用配置项 `apps.window_icon_path` 指定本机 ICO；相对路径以配置文件目录为准，不从当前目录或旧源码仓查找。明确配置的图标缺失时报告错误，未配置时使用包内自带的 Workbench 图标。个人图像留在 runtime，不因本机使用而收入发行包。原生窗口设置独立的 DUMMYSYS 任务栏身份，后台服务、窗口及重启进程不创建控制台。

## 首页的昇腾算力面板

已使用 MindIE Agent（MA）的工作区，可在当前工作区 runtime 下新建 `servers/mindie.json`，内容为 `{"schema_version": 1, "enabled": true}`。回到工作区首页，确保「首页内容」中的「服务器档案」已勾选。关闭开关后刷新工作台即可恢复原有展示。开关中无需填写主机、凭据或文件路径。

面板读取运行工作台的用户本地 MA 主表和探测缓存。默认文件为 `~/.mindie/machines.json` 和用户数据目录下的 `mindie-agent/state/probe_cache.json`，支持工作台进程环境中的 `MINDIE_CONFIG_HOME` 和 `MINDIE_DATA_HOME`。服务器地址、别名和标签会展示给当前工作台会话，请避免在标签中写入秘密。

在「长期授权」与「已登记」间切换，按 IP 末段、别名、标签、芯片和分组筛选。多机对比中点击别名查看逐卡快照。「刷新快照」只重读本机文件。「复制检查请求」生成给 Agent 使用的文字，用户实际发起检查后才会连接远端。机器登记、标签变更和使用前的实时检查、租约操作由 MA 负责。

### MA 账号与密码

在同一 `mindie.json` 中加入 `"show_login": true` 后刷新。单机详情显示已登记的 SSH 账号。点击「保存密码」可登记这台机器的系统登录密码，之后可按需查看、隐藏、修改。显示 30 秒后自动收起。修改账号会切换到新账号的凭据，原账号的密码保留，原有认证绑定从当前登记解除。操作只针对本机 MA，不修改远端账号，不发起 SSH，也不安装公钥。

本功能使用 MA 安装器选定的 Python 运行时与 MA 本机凭据接口。MA 将密码可逆混淆后存入用户配置目录下的 `ssh/credentials.json`。能读取此文件的人可能恢复密码，请限制文件访问和备份范围。仅在可信的个人工作区启用。旧格式文件需先保留并迁移，工作台拒绝覆盖。MA 的远程认证或清理流程可能清除对应凭据，认证绑定与本地密码保存状态分别显示。

## 模型运行档案

项目资源根下有 `model-archive/index.html` 时，「任务与运行」标题栏显示报告图标。有 `model-archive/<run_id>/index.html` 的运行也会单独显示报告图标。点击后在右侧查看索引或报告，支持索引跳转、播放本地视频、阅读关联记录。点击「返回项目浏览」恢复原位置。生成或移走页面后刷新导航即可。目录名使用 Run 的小写标准 UUID，档案路径不支持链接或重解析点。工作台只检查页面是否存在，不生成档案或判断内容是否为最新。

## 刷新与重连

顶栏「刷新工作台」更新项目清单和当前位置。连接断开或会话失效时，报错面板提供「重连」，顶栏刷新也会尝试恢复。Windows 原生窗口可用新实例继续当前页面。macOS 在服务退出时关闭旧窗口，同一服务的会话可重新认证。普通浏览器在服务端口变化后需要从工作台启动入口重新打开。

## 项目首页

每个项目都保留「首页 / 内容」。未配置自定义页时，首页以草稿形式展示简短任务摘要、最近创建的任务和文字目录入口；虚线占位与向下渐淡提示可继续扩展，下方提供可编辑、可复制的 Agent 提示词。任务统计不含已归档任务，待推进数不含已完成和已取消任务，执行记录包含归档历史；所有数字来自当前导航记录。

可让 Agent 将页面包放入项目资源目录，例如 `homepage/index.html`，再在资源根 `workbench.json` 中合入 `{"schema_version":1,"homepage":{"root_id":"resources","path":"homepage/index.html"}}`。保留其他配置字段并刷新 Workbench，自定义页面会替换默认看板。已有自定义页继续在隔离 iframe 中加载；配置损坏会显示原有错误与刷新恢复入口。

Agent 开发环境使用 `workbench verify --isolated --json` 生成隔离回归报告。日用实例只读诊断使用 `workbench inspect --config <配置> --json`。依赖与验收范围见[后台验收](docs/verification.md#后台验收)。
