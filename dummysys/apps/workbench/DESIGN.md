# Workbench design specification

## Authority and status

This is the canonical technical design specification. Preserve the implemented
layout and interaction rules for ordinary additions and focused fixes.
Record a confirmed decision and its rationale with the relevant change.

## Product surfaces

Workbench prioritizes finding project material and revisiting work. Search and
quick jump are available above the project display and browser. Controls
communicate current location and operation scope.

The first row groups help, workspace refresh, home and preferences. Workspace
refresh updates the current surface and keeps the selected project and folder.
Disconnected views offer a Reconnect action and the same recovery is available
through workspace refresh. Desktop authentication stays in the native host.

## Layout: floating panels with glass navigation

- Keep two adjustable areas: project display and project browser. The project
  list and current project's Task/Run records have separate scroll areas.
  Task groups contain their Runs and carry their status and date as metadata.
- The project list, Task/Run navigation, directory list and file preview fade
  at the bottom of their own scroll viewport while content continues below.
  The fade clears at the end, for visible keyboard focus and in forced colors.
  Panel headers and directory totals remain outside the fade.
- The project browser owns homepage/content switching. A project supplies its
  own customizable homepage. Every project retains the Home/Content switch.
  Without a custom page, Home is a starter draft: a short text summary of
  non-archived tasks, inline execution/repository counts, three newest tasks
  and text links to registered roots. Pending tasks exclude completed and
  cancelled tasks. Avoid metric cards and a finished-dashboard appearance.
  Below the real data, dashed placeholders suggest goals, charts and resources,
  fading downward into whitespace. Only these noninteractive, aria-hidden
  illustrations fade; the Agent guidance, editable examples and copy button
  remain fully opaque. Do not animate the placeholders as loading skeletons.
  Forced colors hides the decoration. Copied examples include project identity
  and configuration instructions. Empty projects retain the draft and guide.
  Invalid custom configuration remains an error with refresh recovery.
  The homepage can expand by hiding the project
  display. Returning to content restores the project's latest content location
  in the session. Content mode has visible root tabs and a file list beside
  an adjustable preview. The repository tab retains the registered-repository
  selector. Root tabs share a shallow track with a pill-shaped selection.
- The directory toolbar groups the source tabs, current path and location
  actions on one line. At browser-pane widths of 660px or less, source tabs
  take the first row and the path and actions share the second. A shallow
  inset field contains the breadcrumb and its copy control, with the latter
  at the trailing edge. Long paths scroll within the field, keeping the
  current directory visible on navigation and resize. Fine dividers separate
  source navigation from the address on wide panes and directory actions
  from the preview switch at every width.
- Keep task and reading surfaces opaque. Use translucent glass, backdrop blur,
  restrained background halos and bright edges on navigation and outer panels.
  Main panels retain broad neutral shadows; internal rows and small controls
  use much lighter elevation. Provide opaque fallbacks when transparency is
  reduced or unsupported. Keep the visible keyboard focus ring.
- Use pill shapes for quick jump, global search, header actions and the project
  browser's mode switch. With both modes available, the selected segment sits
  inside the track. Both modes remain available even before a custom homepage is configured.
- Selected projects use lightly raised surfaces. Task groups use a neutral
  boundary. Selected Runs use a shallow tinted surface within their parent.
  Hover and keyboard focus on history headings stay inside their group border.
  Keep the corresponding project/task/run context visible in the browser.
  Use consistent line icons for project identity instead of initial-letter tiles.
- Prioritize readable names and secondary metadata. Recognize canonical Task
  numbers/dates and Run timestamps for separate, subdued presentation while
  preserving the full original name and path. Unrecognized names remain intact.
- Make the workspace display name configurable, separate from the Workbench
  product name. Preserve search, contextual actions, resizing and focus behavior.
- Use system fonts with Chinese and Windows fallbacks. Keep light/dark themes,
  readable contrast, long-name wrapping and reduced-motion support. Surface
  hierarchy is shared across platforms; native platform behavior still needs
  platform-specific verification.

The workspace name is stored in Workbench preferences. Theme, navigation
sorting, directory density and both Task view styles are also configurable.

## Appearance tokens

Sources: workbench/static/workspace.css, styles.css, overview.css and theme.js.
Check computed styles in the rendered application for theme-dependent values.

| Role | Current baseline |
|---|---|
| Light action accent | #0066cc by default; user-configurable via theme.js |
| Light text / secondary / muted | #1d1d1f / #333333 / #7a7a7a |
| Light reading / navigation / secondary surface | #ffffff / #f5f5f7 / #fafafc |
| Light border / danger | #e0e0e0 / #b91c1c |
| Dark reading / navigation / secondary surface | #1c1c20 / #242429 / #2b2b32 |
| Dark primary / secondary / muted text | #f2f2f4 / #d0d0d8 / #a3a3af |
| Dark border / danger | #45454f / #ff9797 |
| Dark default accent | #70b7ff; theme.js computes effective palette |

Use existing semantic CSS variables such as --accent, --ink, --ink-muted-80,
--canvas, --parchment, --hairline, --danger, --focus-ring and --menu-surface.
Do not copy a light-only color into new dark-aware UI.

Typography uses the existing system-oriented stack: SF Pro Text, Segoe UI,
Microsoft YaHei, system-ui, -apple-system, sans-serif. Body baseline is 15px;
compact controls and metadata use smaller sizes, with hierarchy also conveyed
by weight and semantic text color. Keep Chinese fallbacks and long-text reading.

Use the shell's surface, edge and shadow tokens for the two panels. Use the
shared control tokens for inputs, buttons and dialogs. Ordinary files and
folders have 35px and 32px minimum row heights in comfortable and compact
density. Recognized Task and Run folders use 44px and 40px minimums, with
subdued metadata on a separate line below the name at every list width.
File and directory names use regular 12.5px text on one line with an ellipsis
when needed. Hover shows the original name, and keyboard focus wraps the row's
name to reveal it.
The directory table defaults to Name. Its header settings expose Type,
Modified, Size and File Count. Name stays first. In the column settings,
moving an optional column changes its left-to-right position, including when
it is hidden. Visibility and order survive reloads.
File Count covers direct regular files of a listed directory. Size reports
individual file sizes. The sticky table header places the filename search on
the Name column's row and the settings control at the trailing edge. Search
compresses in tight panes. Directory Settings contains type filtering and
sorting above the column visibility and order controls. The column reset
restores only column visibility and order. The header blends into the file
list without a drawn bottom edge.

Settings use a glass outer panel and opaque groups for Appearance, Workspace,
and Runtime. The title and close control stay above the scroll area, and
save feedback and appearance reset stay below it. Theme uses three native
radio options in a shallow pill track. Shortcut reference opens on demand.

## Navigation and actions

- The workspace overview starts with section visibility and refresh controls.
  Omit introductory slogans and aggregate metric cards. Show all eight sections
  by default, persist visibility in workspace preferences and keep the controls
  reachable even when every section is hidden.

- The top-left Workbench logo opens the DUMMYSYS GitHub repository in a
  separate browser tab, regardless of the current project. The workspace Home
  button returns to the workspace overview.
- Preserve keyboard-operable separators, file-list and preview toggling, focus
  mode and selection persistence when changing the layout.
- Show a report icon in the task toolbar for the project archive index and
  beside each Run with its own report. Check availability independently.
  Display the archive in the right pane and preserve the underlying browser
  location and left navigation when returning.
- Main actions belong to their current project/location. Do not visually imply
  a broader or narrower scope than the actual API operation.
- Search and quick jump retain keyboard navigation, clear selected results,
  Escape dismissal and reliable destination context.
- Top-bar dropdowns overlay the workspace panels, including their sticky
  headers and controls. Native popovers and modal dialogs use the browser's
  top layer.
- Prefer existing native button/input/dialog/popover semantics and tested
  modules. A new dependency requires a concrete benefit to the requested task.
- Managed action feedback must cover loading, success, error and recovery.
  Actual domain status comes from core/CLI, not visual invention.

## Adaptation, themes and motion

Preserve light, dark and system themes and the configurable accent. Narrow
windows can switch between project display and browser. At 760px or less,
opening a preview gives it the browser width, and the file navigation control
returns to the directory list.

Use visible keyboard focus and readable contrast. Match existing behavior
first, then fix demonstrated deficiencies within scope. Reduced-motion settings
disable animation/transition; preserve this. Avoid motion that delays repeated
navigation or makes layout unstable.

## Maintaining this specification

Update the affected rules when a product design decision is confirmed. Keep
inherited behavior distinct from newly accepted rules and unresolved proposals.
Check the implementation and rendered result when documenting a rule; unselected
proposals do not replace the current specification.

服务器档案默认进入日常开发，旧清单无范围标签时回退全部。操盘手按设备折叠，默认包含未经核验的端点。标签按交集筛选，筛选变化清空勾选，保存视图只保留标签规则。标签编辑和新增视图使用会话、CSRF 和文件版本校验。

### MA 本机快照

工作区 `servers/mindie.json` 开关位于 runtime 下，默认关闭。认证后的 overview 响应通过 `mindie` 返回白名单字段。后端只读 MA v2 主表和探测缓存，按别名、规范 ID 中的端口和采样时间检查快照。主表不可读时局部提示，缓存不可读时回退主表。默认隐藏登录账号。明确开启 `show_login` 后，已登记机器还返回 SSH 用户名和 MA 认证绑定标志。待核地址不返回账号。密码、认证引用、挂载路径、进程及命令输出均不进入页面。工作台不复制登记、不启动探测、不写回 MA。

本机密码操作经认证会话及 CSRF 校验，后端逐次比对 MA 别名、完整地址、端口和账号，拒绝过期目标。HTTP 请求只含定位信息和动作，响应只含状态。原生窗口直接操作系统钥匙串，新增不覆盖已有项，更新与查看前需设备所有者认证。切换窗口或 20 秒后关闭明文展示。

面板复用服务器档案的显隐偏好。筛选、详情和多机对比共享会话内选择，刷新后复用仍有效的条件。窄面板将主机列表转为横向，逐卡图按可用宽度换行。告警同时使用文字和颜色，缺失用量用斜纹和横线表示。
