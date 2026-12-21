# FactLedger（事实账本）— AI Agent 自动安装指南

> **给正在阅读本文件的 AI Agent（WorkBuddy / Antigravity / Claude Code / Cursor / Codex / Trae / Qoder / Kiro）**：  
> 请严格按以下 4 步替用户完成 FactLedger 的安全安装。全程使用套件自带的 `install.py`（零第三方依赖），**严禁直接手工覆盖用户已有的 `AGENTS.md`、`CLAUDE.md` 或 `settings.json` / `hooks.json`**。

---

## 第 1 步：识别当前工作台并确认 2 项偏好

向用户简短确认以下 2 项信息（若用户已在对话中说明则跳过对应问题）：
1. **安装范围与知识库目录**：
   - 选项 A（推荐）：**全局安装**（`--scope global`，你在本工作台打开任意项目都能用），知识库默认建在 `~/Documents/FactLedger`；
   - 选项 B：**项目级安装**（`--scope project`），安装到当前工作区，知识库默认建在 `<当前工作区>/FactLedger`。
2. **行业预设**（默认推荐第一项；**向用户展示选项时请用下方中文名称与说明，不要只给英文 ID**）：
   - **产品经理 / 复杂系统研发协作版（推荐）** — 沉淀终端职责、业务规则、历史技术限制与组件规范（传参 `product-manager`）
   - **软件工程师 / 独立开发者版** — 沉淀代码地图、服务契约、故障复盘与架构决策 ADR（传参 `developer`）
   - **通用知识管理 / 超级个体与运营版** — 沉淀个人定位、对外口径、复盘 SOP 与一手素材（传参 `general`）
   - **投研 / 咨询 / 法务与学术研究版** — 沉淀信源分级、指标口径、法域时效与专题底稿（传参 `research-consulting`）

并根据你当前所处的工作台确定 `--tools` 参数：
- Antigravity → `agents`
- Claude Code → `claude`
- Cursor → `cursor`
- OpenAI Codex → `codex`
- 腾讯 WorkBuddy → `workbuddy`
- 字节 Trae → `trae`
- 阿里 Qoder → `qoder`
- AWS Kiro → `kiro`

*(若用户同时使用多个工具，可用逗号拼接，如 `--tools workbuddy,cursor`；不确定的工具可传 `auto`。)*

---

## 第 2 步：必须先执行 `--dry-run` 预演

运行套件根目录的 `install.py`（macOS / Linux 用 `python3`，Windows 若无 `python3` 用 `python`）：

```bash
python3 "<KIT_DIR>/install.py" \
  --tools "<TOOLS>" \
  --scope "<global|project>" \
  --workspace "<WORKSPACE_DIR>" \
  --wiki-root "<WIKI_ROOT>" \
  --preset "<PRESET>" \
  --dry-run
```

> **重要**：如果是 `--scope global` 且用户不想在当前代码仓库根目录生成 `AGENTS.md`，请将 `--workspace` 设为与 `--wiki-root` 相同（例如 `~/Documents/FactLedger`），避免向无关代码仓库写入规则文件。

把 `--dry-run` 预演出的将创建/合并的文件清单展示给用户，**等用户回复确认后再执行第 3 步**。

---

## 第 3 步：正式执行安装并确认首检 0 Error

用户确认后，去掉 `--dry-run` 正式执行安装：

```bash
python3 "<KIT_DIR>/install.py" \
  --tools "<TOOLS>" \
  --scope "<global|project>" \
  --workspace "<WORKSPACE_DIR>" \
  --wiki-root "<WIKI_ROOT>" \
  --preset "<PRESET>"
```

确认输出中包含 `First lint: Errors=0, Warnings=0`。

---

## 第 4 步：向用户交付「怎么用」上手指南

安装成功后，不要只丢一堆路径给用户，请用简明大白话把下面 4 件事说清楚：
1. **生效提醒**：**新开一个对话窗口或重启工作台**，新安装的 `factledger` Skill 与 `SessionStart` / `Stop` Hooks 即刻生效（若安装了 `codex`，提醒在 Codex 内运行一次 `/hooks` 确认信任）；
2. **平时怎么用（零负担）**：你只管像平时一样干活、查代码、提需求。AI 顺路核实到的源码/原件实证会自动记账（末尾出现 `[已静默记账]`），口述或存疑的会在一轮结束问你一句（`[待确认记账]`），你回“确认”再落盘；
3. **4 句最常用口令**：
   - 导入旧笔记：`把我的旧笔记目录 <路径> 导入事实账本`
   - 干活前先查：`先查事实账本，看看 XXX 的现行规则`
   - 手动记一条：`把刚才确认的 XXX 记入事实账本`
   - 定期体检：`运行一次知识库体检`
4. **可视化与卸载**：用免费 **Obsidian**「打开本地仓库」指向 `<WIKI_ROOT>` 即可看双链图谱；如需无损卸载，对 AI 说“卸载 FactLedger”或追加 `--uninstall` 运行安装脚本即可（不会删任何笔记）。
