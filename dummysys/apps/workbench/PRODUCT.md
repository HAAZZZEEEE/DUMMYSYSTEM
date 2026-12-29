# Workbench product context

## Platform

web

## Purpose and audience

DUMMYSYS Workbench is a local, desktop-first browser and optional native-window
interface for an individual developer working with coding agents.

The product is a **browse-and-search-first personal workbench**
（陈列／搜索优先的个人工作台）. Its primary purpose is to organize projects,
files, Tasks and Runs so the user can find things and revisit past records.
Detailed reading of an individual file is a supporting activity.

The interface should make project context and available actions understandable
without requiring knowledge of the underlying storage or execution machinery.

## Core tasks

1. Browse organized project, document, resource and repository locations, with
   enough context to recognize the item being sought.
2. Search for a project, Task, Run or file, distinguish similar results, and
   navigate to the correct owning location.
3. Revisit past Tasks, Runs, outcomes and evidence. Keep recent visits distinct
   from execution history: opening an item is not an execution event.
4. Inspect a selected item's context or preview when needed, preserving the
   current listing, filters and location when returning.
5. Perform supported managed operations with clear scope, state and recoverable
   feedback; open external applications when the relevant capability exists.

## Experience priorities

- Give organized listings, search and historical context priority in the main
  workspace. Browsing and keyword lookup are complementary ways to find things.
- Make result identity clear through useful names, types, owning project/Task,
  relative location, and relevant time or status; avoid requiring an item to be
  opened merely to identify it.
- Make historical outcomes and evidence easy to trace to their Task and Run.
- Keep previews and extended reading available on demand, secondary to finding
  and revisiting items.
- Clear location and scope, efficient scanning, readable Chinese/mixed-language
  names, keyboard support, predictable feedback and error recovery.
- Preserve learned interaction patterns during focused refinements. Make major
  navigation or density changes visible for comparison before implementation.

This priority does not select a specific sidebar, search layout, default entry
page or preview placement. Those remain design decisions to evaluate against
the primary finding and history-review tasks.

## Implementation and boundaries

Flask serves static HTML/CSS and modular plain JavaScript. Core/CLI owns
Project/Task/Run rules and managed writes through public JSON contracts.
Authentication and preview isolation remain functional requirements.

Desktop browser and optional macOS/Windows native shells have distinct
verification requirements. Narrow-window behavior is supported according to
the actual implementation; no complete phone-native experience is promised.

Personal content, machine binding, tokens and execution evidence remain outside
the source repository. Use isolated synthetic data for design exploration.
Do not replace the framework, deployment, synchronization model, or installed
application as an incidental part of a visual change.

## Context ownership

This file is the reusable product brief. DESIGN.md owns the technical design
specification. Update this brief when the target audience, core tasks, product priorities, or
supported scope changes. Keep implementation details in the relevant technical
documentation.

服务器档案支持日常开发和操盘手两种使用范围。同一端点可以同时属于两者。集群、角色等标签用于筛选，保存视图只记录查询条件。

### 首页的 MindIE Agent 视图

工作区显式启用后，服务器档案优先展示 MA 算力清单，原有带数据的档案仍可展开。已登记主机中，带 `long-term-preferred` 的整机优先显示。带 `needs-review` 的地址单列，不计入已登记或长期授权数量，也不提供检查请求。按芯片和分组取交集，查询没有匹配时由用户决定是否切换范围。

单机可选择显示 SSH 账号。MA 认证绑定与本机是否已保存密码分开显示。支持本机密码管理的客户端允许用户在原生窗口新增、更新和短时查看密码，保留服务器账号和远端认证状态。其他客户端明确提示能力边界。

单机展示最近探测时间、硬件和逐卡显存、AI Core、健康、温度及功耗。对比视图按机器展示逐卡显存与最近一次探测结果。未探测、探测失败和没有观测值分别提示。授权标签和历史快照均不能证明当前空闲或已获租约。
