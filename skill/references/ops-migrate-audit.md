# FactLedger 维护工作流（Migrate / Audit / Archive）

## 1. Migrate（已有笔记批量导入向导）
适用：用户已有现成的 Obsidian 仓库、Notion Markdown 导出目录或本地笔记文件夹。
1. **盘点分流**：先扫描待导入目录的文件数量与主题，按以下去向给出迁移清单，**切忌把未清洗旧笔记直接倒进 `truth/`**：
   - 原始参考 / 公告 / 会议原稿 → `raw/`
   - 未定稿方案 / 进行中需求 → `projects/`
   - 零散灵感 / 临时碎片 → `drafts/`
   - 高确定性常青事实 → 待分批编译入 `truth/`
2. **分批编译**：用户确认清单后，每次处理 5~10 篇常青文档，补齐 YAML、证据标签与 `[[双链]]`，写入 `truth/` 并同步索引。
3. **体检与自动修复**：运行 `lint_wiki.py --root "<WIKI_ROOT>" --fix --dry-run` 预览，确认后执行 `--fix`，并置顶记录 `migrate` 日志。

## 2. Audit（自动化体检与修复）
适用：用户要求体检知识库、修复索引/断链，或完成跨多篇文档大改后。
1. 运行体检脚本：
   ```bash
   python3 "<SKILL_DIR>/scripts/lint_wiki.py" --root "<WIKI_ROOT>" --stats
   ```
   检查涵盖：跨库大小写重名、命名规范、YAML 字段与枚举、证据覆盖率（`[EVIDENCE]`）、占位模板（`[PLACEHOLDER]`）、超长待拆分（`[OVERSIZE]`，默认 > 280 行或 > 8 个二级标题）、基于 Git 的源码证据漂移（`[DRIFT]`）、索引覆盖与路径、Obsidian 双链与图片附件、事实层误链草稿（`[TRUTH_LINKS_DRAFT]`）、噪音污染、保鲜超期与日志归档提醒。
2. 对可安全自动修复项（漏登索引、补全 YAML 键、双链引号、剥除 `[[x.md]]`），先执行 `--fix --dry-run` 展示变更，再运行 `--fix`（自动备份至 `.factledger-fix-backup-*`）；需人工决策项列清单交用户处理，完成后记一条 `audit` 日志。

## 3. Archive（完结 / 中止项目安全收尾）
适用：`projects/<项目>/` 已完结、上线或取消，需移出活跃工作区。
1. **抢救有效事实**：通读该项目目录，剥离未落地废案，将其中已证实但尚未入库的客观事实列清单，经用户确认后先走 **Record** 写入 `truth/`。
2. **反链排查**：在 `<WIKI_ROOT>` 全库搜索该项目目录名与文件名，清理或更新所有引用点。
3. **安全归档（默认不物理删除）**：将项目目录整体移至 `archive/projects/<YYYY-MM-DD>-<项目名>/`（仅当用户明确要求彻底删除无价值临时文件时才删除）。
4. **刷新索引与复检**：从 `projects/<INDEX>` 移除条目，在 `truth/log.md` 顶部追加 `archive` 记录，最后运行 `lint_wiki.py` 验证 0 断链。
