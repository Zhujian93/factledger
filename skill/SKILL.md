---
name: factledger
version: 2.2.0
display_name: 事实账本（FactLedger）
display_name_en: FactLedger
description_zh: >-
  Fact-in-the-Loop（事实在回路）静默记录员：不提醒没积累，提醒了嫌烦，还总把过程讨论记成事实。
  查清的实证顺路记成本地 Markdown，草稿隔离，存疑轮末轻声问你确认，人机共读且省 Token。
description_en: >-
  Fact-in-the-Loop silent recorder for AI workbenches: logs verified evidence to
  local Markdown, isolates drafts, confirms uncertain facts at turn-end, and saves tokens.
description: >-
  Local evidence-backed Markdown knowledge base ("FactLedger / 事实账本") with progressive
  loading and zero-tool onboarding. Use when the user opens/asks about this skill
  (what it does / how to use), initializes a vault, looks up verified facts, records
  conclusions, compiles raw docs, migrates existing notes, audits/fixes wiki health,
  or archives a finished project.
  Triggers: factledger, 事实账本, 这是干啥的, 怎么用, 初始化事实账本, 搭建知识库, 查知识库,
  记入事实账本, 沉淀结论, 编译入库, 批量导入笔记, 知识库体检, 修复索引, 归档废弃项目.
  Do NOT use for: cleaning build/git artifacts ("clean project"), general Obsidian plugin Q&A,
  or chemistry crystallization topics.
---

# FactLedger（事实账本）v2.2 — 轻量总控入口

> **省积分与渐进加载铁律（最高优先）**：
> 1. **禁止未判意图就扫目录**：触发本技能后，先看用户想干什么。若只是问“这是干啥的/怎么用”或直接点开技能，**禁止调用任何搜索/读文件/脚本工具**，直接输出下方「分支 0」小白引导卡片。
> 2. **按需单文件加载**：仅在命中对应分支时，才读取 `references/` 下**那 1 个**参考手册；严禁一次性读完所有参考文件。
> 3. **单次合体执行**：查找 `wiki-config.json` 时只检查当前工作区根目录与 `./FactLedger`（禁止全盘递归扫描）；运行脚本尽量用 `&&` 合并为 1 条命令，避免多轮往返浪费 Token/积分。

---

## 分支 0：用户刚安装 / 问“干嘛的、怎么用” / 没说具体任务（0 工具调用）

直接用大白话回复以下欢迎卡片（不要堆砌英文术语，不要先跑脚本或扫目录）：

> 你好！我是 **事实账本（FactLedger）**——挂在你 AI 工作台里的「静默事实记录员」。
>
> **一句话看懂我能帮你干嘛**：
> 平时你照常和 AI 聊需求、查代码、改 Bug；查清的客观事实我会顺路帮你记成本地 Markdown（你用 Obsidian 看得懂，AI 下次也能直接查）；未定方案和过程讨论自动隔开；拿不准是不是既定现状的，我会在一轮结束时轻声问你一句再记。
>
> **回复数字即可开始（全白话引导，不用记命令）**：
> 1. **帮我 10 秒建一个新账本**（推荐新手）
> 2. **把我已有的旧笔记 / Obsidian / Notion 导进来**
> 3. **我已经有账本了**（查现状 / 记一条结论 / 跑一次体检）
> 4. **先不动任何文件，给我看一个日常使用的真实小例子**

- 若用户回复 **4**（看例子）：同样 **0 工具调用**，直接用一段简短示例演示“用户排查代码并顺口提到两条业务规则 → AI 正常答完问题 → 末尾附一行 `[已静默记账]` 和一行 `[待确认记账]` 轻声询问”，并问要不要选 `1` 开始建库。

---

## 意图按需路由表（命中哪个，只读对应的 1 个参考文件）

| 用户意图 | 按需读取（仅读 1 个） | 省积分要点 |
|---|---|---|
| **建新账本 / 初始化**（回复 `1` 或“初始化/搭建知识库”） | `references/bootstrap.md` | 只问 1 个中文场景选择题；默认路径 `./FactLedger`；单条 `&&` 命令一次跑完建库+首检 |
| **查事实 / 顺路记账 / 编译原件**（Lookup / Record / Compile） | `references/record-and-format.md` | 两跳读索引直达目标文档；遵循 `auto_crystallize` 开关 |
| **导旧笔记 / 体检修复 / 归档项目**（Migrate / Audit / Archive） | `references/ops-migrate-audit.md` | 归档默认移入 `archive/` 不物理删除；修复先 `--dry-run` |

---

## 日常 4 条常驻底线（无需额外读手册即可遵守）

1. **四层隔离**：`raw/` 只读原件不改写；`drafts/` 草稿；`projects/` 在研草案与讨论；`truth/` 仅存带证据标签（如 `[源码核验]`、`[业务确认]`）的已证实事实。
2. **默认 `hybrid` 静默模式**：有精确源码 `file:line` 或原件章节的客观事实顺路写入 `truth/`，末尾一行简报 `[已静默记账] [[文档名]]：<摘要>`；口述背景或存疑结论绝不擅自入库，轮末合并问一句 `[待确认记账]`。
3. **直写最新态**：纠错直接覆写正文，变更轨迹倒序置顶记入 `truth/log.md`；不留“此前误写为…”的过程噪音。
4. **过长拆分省 Token**：单篇文档过长（> 280 行）或混入多主题时，提醒按域拆分为独立主文档并同步索引。
