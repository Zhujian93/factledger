# 青禾会员与预约平台 — FactLedger 示例库

> 虚构演示案例：青禾健康（QingHe Wellness）精品健身与理疗连锁门店的会员权益、课程预约与门店结算系统。
> 用 Obsidian 打开本目录即可直接浏览关系图谱与 Mermaid 状态机；运行 `lint_wiki.py --root ./sample-vault --stats --strict` 可查看 100% 证据覆盖率体检结果。

## 四层目录边界

| 目录 | 定位 | 维护规则 |
|---|---|---|
| `truth/` | **已验证事实层（唯一真相源）** | 仅允许带证据标签（`[源码核验]` / `[业务确认]` / `[线上实测]`）的既定事实入库；入口 `truth/INDEX.md` |
| `projects/` | **在研工作区** | 进行中的方案草案与评审讨论留在 `projects/INDEX.md` |
| `raw/` | **只读原件库** | 门店访谈原稿与财务确认邮件原件，永不改写 |
| `drafts/` | **灵感与草稿区** | 临时活动想法，入口 `drafts/INDEX.md` |
| `archive/` | **历史归档区** | 已收尾项目快照（含抢救事实后的安全归档示例） |

## 快速路由

- **事实层总索引** → `truth/INDEX.md`
- **系统架构与界面规范** → `truth/system/INDEX.md`
- **核心业务域真相** → `truth/business/INDEX.md`
- **事实演进日志** → `truth/log.md`
- **当前在研项目** → `projects/INDEX.md`
