(() => {
  // 1. Terminal tabs & copy
  const termData = {
    daily: {
      cmd: "帮我查下锁座超时为什么是 15 分钟？（正常提需求，不用提知识库）",
      output: [
        "AI 正常完成你的代码排查后，FactLedger 在轮末自动收尾：",
        "",
        '<span class="term-ok">[已静默记账]</span> 源码实证「Redis 延迟队列 900s 超时释放」',
        "  → 已顺路写入《02-课程预约与核销生命周期》，并附源码行号锚点",
        "",
        '<span class="term-amber">[待确认记账]</span> 对话中口头提到的「大客户可手动豁免」',
        "  → 请确认这是线上既定现状还是临时设想？你回“确认”我再落盘",
      ].join("\n"),
    },
    install: {
      cmd: "请读取 INSTALL-BY-AGENT.md，帮我把 FactLedger 安装到我的工作台",
      output: [
        '<span class="term-ok">✓ 自动识别工作台（WorkBuddy / Claude Code / Cursor / Antigravity 等）</span>',
        "  1. 用中文向你确认：装全局还是当前项目、选哪套行业预设",
        "  2. 合并注入自动记账 Hooks（绝不覆盖你原有的规则和配置）",
        "  3. 生成四层隔离知识库 + 首检通过",
        "",
        '<span class="term-ok">全程不用敲命令行，重启或新开对话即可开始用。</span>',
      ].join("\n"),
    },
    drift: {
      cmd: "新开会话时自动触发（无需手动运行命令）",
      output: [
        '<span class="term-ok">[FactLedger 开会话巡检提醒]</span> 发现 2 项需要关注的变化：',
        "",
        '<span class="term-amber">[源码漂移]</span> 《02-课程预约》引用的 ttl.go 昨天刚被改过，请顺手复核规则是否变化',
        '<span class="term-amber">[超长提醒]</span> 《03-结算规则》已超过 280 行，建议按子域拆分成独立小文档，省 Token',
      ].join("\n"),
    },
    fix: {
      cmd: "帮我运行一次知识库体检，并把能自动修的先修好",
      output: [
        '<span class="term-ok">✓ 已自动完成 3 项安全整理：</span>',
        "  - 补登了 1 篇漏进目录索引的新文档《03-结算口径》",
        "  - 规范了 2 处双链格式与缺失的核验日期",
        "  - 全库证据覆盖率：100%（8/8 已确认文档均带出处锚点）",
      ].join("\n"),
    },
  };

  const cmdEl = document.getElementById("term-cmd");
  const outEl = document.getElementById("term-output");
  const copyBtn = document.getElementById("term-copy");
  let currentCmd = termData.daily.cmd;

  document.querySelectorAll(".term-tab").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".term-tab").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      const key = btn.getAttribute("data-tab");
      const item = termData[key];
      if (!item) return;
      currentCmd = item.cmd;
      cmdEl.textContent = item.cmd;
      outEl.innerHTML = item.output;
    });
  });

  if (copyBtn) {
    copyBtn.addEventListener("click", async () => {
      try {
        await navigator.clipboard.writeText(currentCmd);
        copyBtn.textContent = "已复制";
        setTimeout(() => (copyBtn.textContent = "复制"), 1500);
      } catch {
        copyBtn.textContent = "复制失败";
        setTimeout(() => (copyBtn.textContent = "复制"), 1500);
      }
    });
  }

  // 2. Before / After comparison
  const comparePanels = {
    before: {
      cls: "compare-panel is-before",
      html: `
        <span class="compare-tag">未隔离知识库 · 常见 AI 幻觉</span>
        <p>“目前支持工作日 10:00–16:00 把 2 号教室设为共享区，可以同时排 1 节私教和 1 节小团课；免费体验券跨店核销也会按常规比例给门店结算。”</p>
        <ul>
          <li><strong>严重串味</strong>：把 <code>projects/</code> 里还在评审的未上线草案当成现行功能回答；</li>
          <li><strong>口径编造</strong>：未核对财务原件，把“免费体验券不参与现金分账”说反；</li>
          <li><strong>无法复核</strong>：整段回答没有代码路径、没有原件出处，只能靠人凭记忆排查。</li>
        </ul>
      `,
    },
    after: {
      cls: "compare-panel is-after",
      html: `
        <span class="compare-tag">使用 FactLedger 后 · 证据锚定回答</span>
        <p>“<strong>目前线上不支持混排</strong>：教室排班表存在 <code>(store_id, room_id, start_ts)</code> 唯一索引，同一教室同一时段仅限 1 节课程 <span class="evidence-chip">[源码核验 booking-svc/migrations/004_room_slots.sql:19]</span>。混排仅在 <code>projects/2026Q4-私教团课混排改造</code> 评审中，尚未上线。”</p>
        <ul>
          <li><strong>跨店分账口径</strong>：付费通用次卡按 <strong>85% 履约店 / 15% 售卡店</strong>分账；<strong>免费体验券 0% 现金分账</strong>，仅计入教练课时绩效 <span class="evidence-chip">[业务确认 [[2026-11-05-财务结算口径确认邮件]] §1]</span>。</li>
          <li><strong>自动避坑</strong>：两跳索引直达 <code>truth/</code>，在研草案被物理隔离在 <code>projects/</code>，彻底杜绝拿废案当现实。</li>
        </ul>
      `,
    },
  };

  const compareSlot = document.getElementById("compare-slot");
  document.querySelectorAll(".toggle-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".toggle-btn").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      const mode = btn.getAttribute("data-mode");
      const data = comparePanels[mode];
      if (!data || !compareSlot) return;
      compareSlot.className = data.cls;
      compareSlot.innerHTML = data.html;
    });
  });

  // 3. Presets switcher
  const presets = {
    pm: {
      title: "产品经理 / 复杂系统研发协作版（主打深度版）",
      tagline: "专治多端复杂系统迭代中的 AI 失忆与方案串味，把终端职责、状态机、历史技术限制与前端组件契约沉淀为可核验真相。",
      audience: "B端/SaaS/中后台产品经理、业务架构师、跨端研发协作团队",
      tags: ["[源码核验]", "[业务确认]", "[线上实测]"],
      files: [
        "truth/",
        "├── INDEX.md / log.md",
        "├── 业务全景与端侧职责.md",
        "├── 统一业务词典.md",
        "├── system/",
        "│   ├── 系统地图与历史限制.md",
        "│   └── 界面规范与复用组件.md",
        "└── business/",
        "    └── 01-核心业务规则范例.md",
      ].join("\n"),
    },
    dev: {
      title: "软件工程师 / 独立开发者版",
      tagline: "让 AI 编码助手记住多仓调用拓扑、线上故障根因与架构决策（ADR），避免重构时把历史防坑逻辑误删。",
      audience: "全栈工程师、后端/前端架构师、独立开发者、重度 AI 编程用户",
      tags: ["[源码核验]", "[线上实测]", "[ADR决议]"],
      files: [
        "truth/",
        "├── INDEX.md / log.md",
        "├── 工程全景与代码地图.md",
        "├── architecture/",
        "│   └── 核心服务与调用契约.md",
        "└── runbooks/",
        "    └── 故障根因与ADR记录.md",
      ].join("\n"),
    },
    general: {
      title: "通用知识管理 / 超级个体与内容运营版",
      tagline: "把项目复盘、内容生产 SOP、对外表达红线与一手素材沉淀为可复用的个人知识资产。",
      audience: "超级个体、内容创作者、运营与增长、自由职业顾问",
      tags: ["[实战复盘]", "[一手出处]", "[数据核验]"],
      files: [
        "truth/",
        "├── INDEX.md / log.md",
        "├── 个人定位与受众画像.md",
        "├── 对外口径与表达红线.md",
        "├── playbooks/",
        "│   └── 内容生产与复盘SOP.md",
        "└── assets/",
        "    └── 一手素材与数据出处.md",
      ].join("\n"),
    },
    research: {
      title: "投研 / 咨询 / 法务与学术研究版",
      tagline: "一手信源分级（T1/T2/T3）、适用法域与生效日期锚定、潜在利益冲突披露，研究报告与客观底稿彻底解耦。",
      audience: "行业研究员、投资分析、管理咨询顾问、律师/合规专员、科研人员",
      tags: ["[一手公告]", "[多源交叉]", "[法规原文]"],
      files: [
        "truth/",
        "├── INDEX.md / log.md",
        "├── 信源评级与引用规范.md",
        "├── 指标口径与术语词典.md",
        "└── topics/",
        "    └── 专题研究底稿范例.md",
      ].join("\n"),
    },
  };

  const presetDetail = document.getElementById("preset-detail");
  function renderPreset(key) {
    const p = presets[key];
    if (!p || !presetDetail) return;
    presetDetail.innerHTML = `
      <div>
        <h3>${p.title}</h3>
        <p class="preset-tagline">${p.tagline}</p>
        <div class="tag-row">${p.tags.map((t) => `<span class="tag-chip">${t}</span>`).join("")}</div>
        <p style="font-size:13px;color:var(--ink-muted);margin:0;">
          <strong>适用人群：</strong>${p.audience}<br/>
          <strong>命名支持：</strong>原生内置中文与英文 <code>en-kebab</code> 两套文件名映射，任意模式首检 0 Error。
        </p>
      </div>
      <pre class="preset-files">${p.files}</pre>
    `;
  }

  document.querySelectorAll(".preset-tab").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".preset-tab").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      renderPreset(btn.getAttribute("data-preset"));
    });
  });
  renderPreset("pm");

  // 4. FAQ accordion
  document.querySelectorAll(".faq-q").forEach((btn) => {
    btn.addEventListener("click", () => {
      const item = btn.closest(".faq-item");
      if (item) item.classList.toggle("open");
    });
  });
})();
