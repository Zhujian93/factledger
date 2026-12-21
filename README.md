# FactLedger（事实账本）v2.2

> **Fact-in-the-Loop（事实在回路）— 给你的 AI 工作台装一位静默的事实记录员**  
> 100% 本地纯文本 Markdown · 零第三方依赖（Python 3.9+ 标准库） · Obsidian 原生图谱 · 跨 Claude Code / Antigravity / Cursor / Codex / Trae / Qoder / WorkBuddy / Kiro 通用  
> **在线官网**：https://zhujian93.github.io/factledger/ · **GitHub**：https://github.com/Zhujian93/factledger · **下载 Release**：https://github.com/Zhujian93/factledger/releases  
> Copyright © 2026 FactLedger Contributors · 开源协议详见 [LICENSE](./LICENSE)（MIT License） · 版本记录见 [CHANGELOG.md](./CHANGELOG.md)

---

## 一、FactLedger 解决什么问题？

主打面向 **产品经理 / 复杂业务系统研发协作团队**（同时附赠工程研发、通用知识与运营、投研咨询/法务学术 3 套开箱预设），专治长期使用 AI 协作时的 4 类高频失控：

1. **方案与现状混为一谈**：在研草稿、评审废案和线上既定规则混在同一个目录，AI 拿废弃方案当现行事实作答；
2. **新对话反复失忆**：跨端角色边界、术语口径、历史技术限制每次重讲，费 Token 且容易漏；
3. **结论没有出处**：记了一堆笔记却分不清哪条核验过代码/原件、哪条只是随口猜测；
4. **文档过 20 篇就腐烂**：索引漏登、双链断裂、大小写重名、旧项目删完留一堆死链。

**FactLedger 的四项核心工程能力**：
- **四层物理隔离 + 冷归档**：`raw/`（只读原件）· `drafts/`（草稿）· `projects/`（在研项目）· `truth/`（唯一事实层）· `archive/`（安全归档）；
- **机制级防遗漏（常驻自检 + 八大工作台原生 Hooks）**：常驻规则内嵌每轮收尾自检；支持 **Claude Code、Antigravity、Cursor、Codex、WorkBuddy、Trae、Qoder、Kiro** 自动注入 `Stop` Hook（干完实活自动提醒记账，闲聊不打扰）与 `SessionStart` Hook（开会话主动汇报源码漂移与超长文档）；
- **一键零占位符安装**：`install.py` 自动探测工具目录，采用标记块安全注入规则与 Hooks（绝不覆盖你已有的 `AGENTS.md` / `CLAUDE.md` / `settings.json`），支持 `--uninstall` 无损卸载；
- **证据漂移、超长拆分与自动修复体检**：`lint_wiki.py` 检查证据覆盖率（`[EVIDENCE]`）、结合 Git 检测源码证据漂移（`[DRIFT]`）、超长待拆分提醒（`[OVERSIZE]`）、事实层误链草稿（`[TRUTH_LINKS_DRAFT]`），并支持 `--fix --dry-run` 一键自动修复；
- **真实感示例库开箱体验**：内置虚构公司 `sample-vault/`（青禾会员与预约平台），100% 证据覆盖率、含 2 个月演进日志与 Archive 归档样例，用 Obsidian 打开立即可见效果。

---

## 二、套件目录结构

```text
factledger/
├── README.md                              # 本使用指南
├── LICENSE                                # MIT 开源许可协议
├── LICENSE.md                             # MIT 开源许可协议（Markdown 版）
├── CHANGELOG.md                           # 版本变更记录
├── install.py                             # 一键安装与无损卸载器（零占位符）
├── skill/                                 # 完整自包含 Agent Skill 目录
│   ├── SKILL.md                           # 轻量总控入口（三层渐进式预加载，瘦身 71%）
│   ├── LICENSE.md                         # MIT 开源许可副本（随技能包独立分发）
│   ├── references/                        # 按需单文件懒加载子手册
│   │   ├── bootstrap.md                   # 极速初始化与小白引导
│   │   ├── record-and-format.md           # 日常查阅、沉淀与格式规范
│   │   └── ops-migrate-audit.md           # 旧笔记迁移、体检修复与项目归档
│   ├── hooks/                             # 跨八大工作台机制级 Hooks（Stop + SessionStart）
│   │   ├── stop_record_check.py
│   │   └── session_start_brief.py
│   ├── schemas/
│   │   └── wiki-config.schema.json        # 配置文件 JSON Schema（VS Code 自动补全）
│   ├── presets/                           # 4 套行业开箱预设（均支持中/英文命名）
│   │   ├── product-manager.json           # 【主打】产品经理 / 复杂系统研发协作版
│   │   ├── developer.json                 # 【附赠】软件工程师 / 独立开发者版
│   │   ├── general.json                   # 【附赠】通用知识管理 / 超级个体与运营版
│   │   └── research-consulting.json       # 【附赠】投研 / 咨询 / 法务与学术研究版
│   └── scripts/
│       ├── enable_hooks.py                # 技能市场独立安装后一键启用 Hooks
│       ├── init_wiki.py                   # 零依赖初始化脚手架（支持 --dry-run 与备份保护）
│       └── lint_wiki.py                   # 零依赖健康体检与 --fix 自动修复脚本
├── scripts/
│   └── build_release.py                   # 发布包构建脚本（输出完整套件包与标准技能上传包）
├── agent-rules/                           # 跨工具入口规则模板（由 install.py 自动渲染）
│   ├── AGENTS.md
│   ├── CLAUDE.md
│   ├── GEMINI.md
│   └── factledger.mdc
├── site/                                  # 纯静态产品官网（通过 GitHub Pages 自动部署）
├── sample-vault/                          # 虚构公司示例库（青禾会员与预约平台）
└── tests/                                 # 自动化单元测试套件
```

---

## 三、5 分钟真正跑通（推荐用一键安装器）

> **命令提示**：macOS / Linux 请使用 `python3`；Windows 若 `python3` 不可用，替换为 `python` 即可。

### 第 1 步：先看 30 秒示例库效果（可选但强烈推荐）
1. 打开免费的 **Obsidian** → 选择「打开本地仓库（Open folder as vault）」→ 指向本套件中的 `sample-vault/`；
2. 点击左侧「关系图谱（Graph View）」查看双链网络；打开 `truth/business/02-课程预约与核销生命周期.md` 在**阅读视图**查看原生渲染的 Mermaid 状态机；
3. 在终端运行一次体检，查看证据覆盖率报告：
   ```bash
   python3 skill/scripts/lint_wiki.py --root ./sample-vault --stats --strict
   ```

### 第 2 步：一键安装到你的工作区
假设你的项目或工作目录是 `~/my-workspace`：

```bash
# 先预览安装动作（不改动任何文件）
python3 install.py --workspace ~/my-workspace --preset product-manager --dry-run

# 正式安装：自动探测 AI 工具、安全注入规则标记块、初始化知识库并完成首检
python3 install.py --workspace ~/my-workspace --preset product-manager --wiki-root ~/my-workspace/MyFactLedger
```

常用参数说明：
- `--tools agents,claude,cursor,codex,workbuddy,trae,qoder,kiro`：手动指定要安装的工具（默认 `auto` 自动探测）；
- `--scope project|global`：安装到当前工作区（默认）或用户全局目录（如 `~/.claude/skills/factledger`、`~/.codex/skills/factledger`、`~/.workbuddy/skills/factledger`）；
- `--index-name CLAUDE.md`：重度 Claude Code 用户可将索引文件名设为 `CLAUDE.md`；
- `--naming en-kebab`：若团队习惯英文文件名，可切换为全英文 kebab-case（4 套预设均内置原生英文文件名，首检 0 Error）；
- `--no-hooks`：若不需要自动注入各工具的 `Stop` / `SessionStart` Hooks，可加此参数跳过（默认自动安全合并注入，Codex 首次安装后需在交互界面输入 `/hooks` 确认信任）。

> **重要提醒**：安装完成后，请**重启你的 AI IDE / CLI 或新开一个对话窗口**，让工具重新扫描并加载 `factledger` Skill。

<details>
<summary>手动安装路径对照表（不使用 install.py 时参考）</summary>

| AI 工具 | 项目级 Skill 路径 | 全局 Skill 路径 | Hooks 配置文件 |
|---|---|---|---|
| **Antigravity / `.agents` 规范** | `<工作区>/.agents/skills/factledger/` | `~/.gemini/config/skills/factledger/` | `.agents/hooks.json` / `~/.gemini/config/hooks.json` |
| **Claude Code** | `<工作区>/.claude/skills/factledger/` | `~/.claude/skills/factledger/` | `.claude/settings.json` / `~/.claude/settings.json` |
| **Cursor** | `<工作区>/.cursor/skills/factledger/` | `~/.cursor/skills/factledger/` | `.cursor/hooks.json` / `~/.cursor/hooks.json` |
| **Codex** | `<工作区>/.codex/skills/factledger/` | `~/.codex/skills/factledger/` | `.codex/hooks.json` / `~/.codex/hooks.json`（首次需 `/hooks` 信任） |
| **腾讯 WorkBuddy** | `<工作区>/.workbuddy/skills/factledger/` | `~/.workbuddy/skills/factledger/` | `.workbuddy/settings.json` / `~/.workbuddy/settings.json` |
| **字节 Trae** | `<工作区>/.trae/skills/factledger/` | `~/.trae/skills/factledger/` | `.trae/hooks.json` / `~/.trae/hooks.json` |
| **阿里 Qoder** | `<工作区>/.qoder/skills/factledger/` | `~/.qoder/skills/factledger/` | `.qoder/settings.json` / `~/.qoder/settings.json` |
| **AWS Kiro** | `<工作区>/.kiro/skills/factledger/` | `~/.kiro/skills/factledger/` | `.kiro/hooks/factledger.json` / `~/.kiro/hooks/factledger.json` |

</details>

---

## 四、第一天怎么用（4 句自然语言上手）

初始化后会生成标记为 `status: template` 的样板文档（不会冒充已确认真相误导 AI）。日常协作只需自然语言指令：

1. **导入你已有的旧笔记（Migrate）**：
   > “我原来有一个旧笔记目录 `./old-notes`，请按 FactLedger 的 Migrate 工作流先盘点分流，帮我把常青事实分批编译进 `truth/`。”
2. **干活前查现行真相（Lookup）**：
   > “先查事实账本，确认一下会员等级和跨店分账的现行规则，再帮我评估新需求方案。”
3. **干活后沉淀新结论（Record）**：
   > “刚才我们核对过 `booking-svc` 的锁座超时逻辑了，把结论和代码行号沉淀进事实账本。”
4. **项目收尾安全归档（Archive）与体检修复（Audit）**：
   > “`projects/2026Q4-私教团课混排改造` 已中止，按 Archive 工作流先抢救有效事实再安全归档，然后跑一次知识库体检。”

终端手动体检与自动修复常用命令：
```bash
# 查看健康报告、证据覆盖率与源码漂移统计（可指定多个代码仓路径）
python3 skill/scripts/lint_wiki.py --root ./MyFactLedger --repo-root ./backend-svc --stats

# 跳过 Git 源码漂移检测（纯静态检查）
python3 skill/scripts/lint_wiki.py --root ./MyFactLedger --no-drift

# 预览可自动修复项（补登索引、补全 YAML 键、双链引号、剥除 [[x.md]]）
python3 skill/scripts/lint_wiki.py --root ./MyFactLedger --fix --dry-run

# 执行自动修复
python3 skill/scripts/lint_wiki.py --root ./MyFactLedger --fix

# 输出可直接粘贴进日志的 Markdown 报告，或 CI 用 JSON 报告
python3 skill/scripts/lint_wiki.py --root ./MyFactLedger --format md
python3 skill/scripts/lint_wiki.py --root ./MyFactLedger --format json --strict
```

---

## 五、核心配置项（`wiki-config.json`）

- `auto_crystallize`：`hybrid`（默认，带精确源码/原件实证的客观事实静默记账并一行简报，存疑或口述内容轮末轻声询问确认后再落盘） / `ask`（全部先提案再落盘） / `on`（高置信实证直接落盘） / `off`（仅手动触发）；
- `crystallize_prompt`：`end-of-task`（默认，任务阶段结束时合并一条提案，不刷屏） / `every-turn` / `off`；
- `evidence_tags`：证据标签列表，用于 `[EVIDENCE]` 证据覆盖率统计；
- `stale_days`：保鲜复核提醒天数（默认 `90` 天，设为 `0` 关闭）；
- `max_doc_lines` / `max_doc_h2`：文档超长待拆分阈值（默认 `280` 行 / `8` 个二级标题，触发 `[OVERSIZE]` 提醒，设为 `0` 关闭）；
- `check_drift` / `code_roots`：是否开启基于 `git log` / `git status` 的源码证据漂移检测（`[DRIFT]`）及代码仓根路径列表；
- `naming_mode`：`any-no-spaces` / `zh` / `en-kebab`。

---

## 六、无损卸载与 FAQ

### 无损卸载
```bash
python3 install.py --workspace ~/my-workspace --uninstall
```
仅移除已安装的 `factledger` Skill 目录、`.cursor/rules/factledger.mdc`、`.claude/settings.json` 中的 FactLedger Hook 条目以及 `AGENTS.md`/`CLAUDE.md`/`GEMINI.md` 中的 `<!-- factledger:start --> ... <!-- factledger:end -->` 标记块；**你原有的规则内容、其他 Hooks 与本地知识库文件夹会被完整保留**。

### 常见问题（FAQ）
- **Q：macOS 终端提示 `python: command not found`？**  
  A：macOS 默认只提供 `python3`，将命令中的 `python` 换成 `python3` 即可。
- **Q：安装了 Skill 但对 AI 说“体检知识库”没有触发？**  
  A：请先重启 AI IDE/CLI 或开启全新会话；同时检查目标路径是否为 `skills/factledger/SKILL.md`（注意不要多套一层目录）。
- **Q：Windows 下编辑文件后体检报 `[ENCODING]`？**  
  A：部分旧编辑器或 PowerShell 默认按 GBK 保存文件。`lint_wiki.py` 不会崩溃，只需在编辑器中将该文件重新以 **UTF-8** 编码保存即可消除告警。
- **Q：如何运行本套件自带的自动化测试？**  
  A：在套件根目录执行 `python3 -m unittest discover -s tests -v`。
