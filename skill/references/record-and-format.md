# FactLedger 日常读写与格式规范（Lookup / Record / Compile）

## 一、定位配置（严禁全盘递归扫描）
只检查 `<当前工作区>/wiki-config.json` 或 `<当前工作区>/FactLedger/wiki-config.json`（或用户明确给出的路径）。未找到时引导回到「建新账本」流程。

## 二、配置驱动开关（`wiki-config.json`）
- `index_filename`：索引文件名（默认 `INDEX.md`，也可为 `CLAUDE.md`）。
- `naming_mode`：`any-no-spaces` / `zh` / `en-kebab`。
- `evidence_tags`：允许的证据标签（如 `["源码核验", "业务确认", "线上实测"]`）。
- `auto_crystallize`：
  - `hybrid`（默认）：带精确源码 `file:line` 或原件章节的客观现行事实静默写入 `truth/`，末尾一行简报 `[已静默记账] [[文档名]]：<摘要>（证据：<锚点>）`；口述背景或拿不准是「既定现状」还是「临时设想」的内容，轮末合并问一句 `[待确认记账] 拟记入 [[文档名]]：<摘要> —— 请确认是【线上既定现状】还是【待定想法】？`；
  - `ask`：全部先提案、经确认后再落盘；
  - `on`：允许直接写入高置信客观实证并简报；
  - `off`：仅在用户明确要求时写入。
- `crystallize_prompt`：`end-of-task`（默认，阶段收尾合并 1 条）/ `every-turn` / `off`。
- **硬边界**：将 `projects/` 在研方案转正进 `truth/`，无论何种模式都须先列清单经用户确认。

## 三、事实治理四项准则
1. **SSOT + 自动拆分重排**：每条核心规则只在一篇主文档写全，关联页只写一句话摘要加 `[[双链]]`。单篇超过 ~280 行或混入多个独立子主题时，主动建议按域拆分并重排目录与各级索引，让 AI 每次精准只读 1~2 篇省 Token。
2. **改前影响扫描**：修改核心规则或转正前，先检索引用该 `[[文件名]]` 与核心术语的文件，改完同步闭环。
3. **直写最新态**：纠错直接覆写正文，历史轨迹倒序置顶记入 `truth/log.md`；确属现实缺陷标为 `⚠️ 已知限制`。
4. **证据锚定与缺口先行**：`status: confirmed` 文档正文必须含至少 1 处证据标签及定位锚点；前提缺失或冲突时先报缺确认，不先斩后奏。

## 四、文档格式与 Obsidian 规范
- **极简 YAML Frontmatter（8~18 行）**（索引与 `log.md` 除外）：
  ```yaml
  ---
  type: domain          # overview | domain | system | concept | reference | playbook | adr
  domain: core          # 子目录名，根目录填 root
  status: confirmed     # confirmed | partial | template
  verified-by: source
  updated: 2026-12-22
  related:
    - "[[关联文档A]]"
  ---
  ```
- `related` 双链必须加英文双引号；正文交叉引用写 `[[文件名]]`（不含 `.md`）；引用原件写 `[[原件文件名]]`；嵌入图片写 `![[图片名.png]]`。
- **结论先行 + 证据紧随**；复杂流转按需配原生 Mermaid 图（10~15 节点以内，含括号标签用英文双引号包裹）。

## 五、三大日常工作流
1. **Lookup（分层查阅）**：仅当任务涉及知识库覆盖领域时，按「根索引 → 域索引 → 目标文档」读取。优先采信 `status: confirmed`；命中 `template` / `partial` 或超期文档时提醒核实最新现状。
2. **Record（顺路沉淀 5 步）**：分拣事实与草案 → 检索引用影响并合并到主责文档 → 更新 `updated`、证据标签与 `related` → 同步域索引 → 倒序置顶追加 `truth/log.md`（动作 `record`）。
3. **Compile（外部原件编译）**：原件原样存入 `raw/`（永不修改）→ 提炼带证据标签与 `[[raw原件名]] §章节` 的事实写入 `truth/` → 同步索引与 `truth/log.md`（动作 `compile`）。
