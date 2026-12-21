# Changelog

All notable changes to **FactLedger（事实账本）** are documented in this file.

## [2.2.0] - 2026-12-22

### Changed & Added
- **三层渐进式预加载（Progressive Disclosure）**：将原本 184 行的胖入口 `skill/SKILL.md` 瘦身至轻量总控路由（体积直降 > 60%），详细流程拆分为 `skill/references/bootstrap.md`、`record-and-format.md` 与 `ops-migrate-audit.md` 按需单文件懒加载，大幅降低 WorkBuddy 等平台的首次调用积分/Token 消耗。
- **零工具调用小白欢迎引导（分支 0）**：首次打开技能或询问“干啥的 / 怎么用”时，严禁先扫目录或跑脚本，直接 0 工具调用输出大白话欢迎卡片与 1/2/3/4 编号引导。
- **单次合并初始化**：初始化从多轮追问 + 多轮脚本调用精简为「1 个中文场景选择题 + 1 条 `init && lint` 合并命令」，并在开启自动 Hooks 前透明提示积分影响。
- **防过度触发省积分优化**：`stop_record_check.py` 默认 `--min-tool-calls` 从 `2` 提升至 `4`，避免轻度只读问答误触发额外一轮大模型自检。
- **开源协议切换**：项目与技能包统一采用 **MIT License** 开源（新增根目录 `LICENSE` 并同步 `LICENSE.md` 与 `skill/LICENSE.md`）。

## [2.1.0] - 2026-12-17

### Added
- **常驻收尾自检 + 八大工作台原生 Hooks 机制保障**：
  - `agent-rules/AGENTS.md` 与 `agent-rules/factledger.mdc` 新增「每轮收尾自检（Fact-in-the-Loop）」常驻规则，不再依赖 Skill 按需命中；
  - 新增 `skill/hooks/stop_record_check.py` 与 `skill/hooks/session_start_brief.py`（通过 `--client` 原生适配 **Claude Code、Antigravity、Cursor、Codex、WorkBuddy、Trae、Qoder、Kiro** 八大工作台协议），实现实质性轮次结束前兜底记账提醒与开会话主动漂移/超长巡检；
  - `install.py` 自动安全合并与无损卸载八大工作台的 Hooks 配置文件（支持 `--no-hooks`）。
- **源码证据漂移与超长待拆分检测（`lint_wiki.py`）**：
  - 新增 `[DRIFT]` 检测：解析正文代码锚点并调用 `git log` / `git status` 检查自文档 `updated` 日期后源码是否发生提交或本地未提交改动（支持 `--repo-root` 与 `--no-drift`）；
  - 新增 `[OVERSIZE]` 检测：支持 `max_doc_lines`（默认 280）与 `max_doc_h2`（默认 8）阈值告警，提醒拆分并重排索引；
  - 同步更新 `wiki-config.schema.json` 与 4 套预设配置。

## [2.0.0] - 2026-12-16

### Added
- **全新品牌与配置规范**：正式定名 **FactLedger（事实账本）**，配套 `LICENSE.md`（v2.2.0 起统一为 MIT License）与 `wiki-config.schema.json`。
- **一键安装器 `install.py`**：自动探测 Claude Code / Cursor / Antigravity / Codex 等工具目录，采用标记块安全注入规则文件（绝不覆盖已有 `AGENTS.md`/`CLAUDE.md`），支持 `--uninstall` 无损卸载与全自动路径填充（零占位符）。
- **证据覆盖率与污染门禁（`lint_wiki.py`）**：
  - 新增 `[EVIDENCE]` 证据标签与覆盖率统计、`[PLACEHOLDER]` 占位模板告警、`[TRUTH_LINKS_DRAFT]` 事实层误链草稿/项目告警；
  - 新增 `--fix` 自动修复模式（含 `--dry-run` 预演）：自动补登索引、补全 YAML 键、给 `related` 双链补引号、规范 `[[x.md]]`；
  - 新增 `--format text|json|md` 与 `--stats` 知识库健康统计视图；
  - 完整适配 Obsidian 语法：`![[image.png]]` 附件校验、`[[doc.md]]`、`[[doc\|别名]]`、`[[doc#标题]]`、全库 `raw/` 原件解析、跳过 ```` ``` ```` 与 `~~~` 代码块和行内代码；
  - 全面兼容 UTF-8 BOM 与异常编码文件（报 `[ENCODING]` 而不崩溃）。
- **更安全的初始化脚手架（`init_wiki.py`）**：
  - 样板文档默认标记 `status: template`，避免占位内容冒充已确认事实；
  - 全部 4 套预设原生支持 `zh` / `en-kebab` / `any-no-spaces` 三种命名模式，任意组合首检 0 Error；
  - 新增 `--dry-run`、非 TTY 安全退出、`--force` 永不覆盖 `log.md` / `wiki-config.json` 且自动备份。
- **深度打磨 4 套虚构业务预设**：主打「产品经理 / 复杂系统研发协作」，附赠「软件工程师 / 独立开发者」「通用知识管理 / 超级个体」「投研 / 咨询 / 法律与学术研究」。
- **真实感示例库 `sample-vault/`**：「青禾会员与预约平台」完整演示库（覆盖四层目录、Mermaid 架构与状态图、两月演进日志、Retire 归档示例，通过 `lint_wiki.py --strict` 零告警验收）。
- **自动化测试套件 `tests/`**：覆盖 4 套预设 × 多命名模式、Obsidian 语法与编码边界用例、`lint --fix`、`install.py` 注入/卸载与 `sample-vault` 全量体检。
