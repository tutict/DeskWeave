# DeskWeave 桌面前端 UI/UX 提升与美化计划

- 日期：2026-12-18
- 范围：`apps/desktop/src`（Vue 3 + vue-i18n + scoped CSS），不涉及 Tauri 壳、运行时协议与任务状态机
- 约束：**保持现有核心功能与行为不变**；分阶段交付，每个阶段可单独验证、可回滚

## 1. 目标与设计方向

把界面从「功能可用的原型样式」提升到「安静、清晰、有层次的桌面协作工具」：

| 参考产品 | 值得借鉴的点 | 落到 DeskWeave |
| --- | --- | --- |
| Linear | 中性深色表面 + 极少量强调色；标题短而有力；列表行高克制、悬停清晰 | 强调色只用于主操作、选中态、焦点环与链接；一次视图只有一个主按钮 |
| Notion / Slack | 明确的一级页头（标题 + 一句说明 + 右侧操作）；卡片与分组用留白而非堆边框 | 统一 `PageHeader`：20–24px 标题 + 13px 说明 + 右侧操作区 |
| Raycast / Arc | 控件高度、圆角、内边距高度一致；状态反馈即时且克制 | 8px 圆角、36px 控件高度、120–160ms 过渡；加载/禁用/成功/错误态成体系 |
| Figma / GitHub Desktop | 属性区「标签在上、值在下」或「标签左、值右」的稳定网格；等宽字体只给 ID/路径/数值 | `dl.facts` 统一为同一套定义列表样式；等宽字体 + `tabular-nums` 只用于技术值 |

设计原则（按优先级）：

1. **层级先于装饰**：每屏先回答「我在哪（页头）→ 现在什么状态（徽标/摘要）→ 能做什么（操作）」，再谈配色与动效。
2. **令牌先于局部样式**：颜色、字号、间距、圆角、焦点环、动效全部从 `:root` 令牌取值，禁止再在视图里写死。
3. **状态必须可见且可区分**：默认 / 悬停 / 按下 / 聚焦 / 禁用 / 加载 / 选中 / 错误 / 成功，一个都不能只靠颜色区分。
4. **克制的强调色**：`--dw-accent` 是「主操作与焦点」专用色，不用作小号正文颜色（当前对比度不达标）。

## 2. 现状诊断（实测数据）

对 `apps/desktop/src` 下 `.vue` / `.css` 的扫描结果：

| 指标 | 现状 | 问题 |
| --- | --- | --- |
| 全局设计令牌 | `style.css` 仅 37 行、9 个颜色值 + `--dw-mono` | 没有间距、字号、字重、圆角、阴影、焦点环、动效令牌 |
| 字号种类 | 13 种（`0.7 / 0.72 / 0.75 / 0.78 / 0.8 / 0.85 / 0.9 / 0.95 / 1 / 1.05 / 1.1rem / 14px / 1rem`） | 角色重叠（0.72–0.85 混用为「辅助文字」），没有排版比例 |
| 内边距 / 间距 | 24 种 `padding` 取值、15 种 `gap` 取值 | 缺少 4/8 步进，卡片内边距在 0.9 / 1 / 1.25rem 间摇摆 |
| 圆角 | 5 种：`0.375rem`(11) / `0.5rem`(8) / `0.75rem`(2) / `999px`(2) / `50%` | 同类元素圆角不一致，视觉不统一 |
| 焦点样式 | 全仓只有 1 处 `:focus-visible`（`TechnicalDetails`） | 键盘用户在按钮、导航、输入框、卡片上**看不到焦点**，属可访问性缺陷 |
| 响应式 | 0 个 `@media` / 容器查询 | 200px 固定侧栏 + 固定 1.5rem 内边距，窄窗口易挤压；无自适应降级 |
| 动效 | 2 处，均为重复定义的 `@keyframes spin`（`LoadingState`、`ReferenceCard`） | 旋转动画重复实现；无过渡、无 `prefers-reduced-motion` |
| 配色对比度 | `--dw-accent #4f46e5` 在 `--dw-surface #171a23` 上仅 **2.76:1**、在 `--dw-bg` 上 **3.0:1** | 用作 `.card__link`（12px）、`.link` 按钮文字时低于 WCAG AA 4.5:1 |
| 按钮样式 | 在 `ReferencesView`、`PluginsView`、`ErrorState`、`App.vue` 各写一套 `button` 规则 | 悬停/按下/加载反馈缺失或各写各的；禁用态 `opacity` 有 0.45 / 0.5 两种 |
| 页面骨架 | 仅 `ReferencesView`、`PluginsView` 有 `.intro` 页头；`SettingsView` 只有卡片标题；`OverviewView`、`TasksView`、`LogsView` 无页标题 | 页面间标题层级和起点不一致；`h1` 被顶栏品牌名占用，内容标题从 `h2` 或 `h3` 起跳 |
| 空态 | `EmptyState` 只有标题 + 说明，固定 `h3` | 没有「下一步去哪」的行动入口；`LogsView` 把页面标题塞进空态 `h3` |
| 状态徽标 | `StatusBadge` 全部为透明底 + 同色边框；`running` / `pending` / `waiting_for_confirmation` 同为琥珀色 | 「需要你确认」与「后台运行中」无法一眼区分；缺少状态圆点/运行脉冲等第二通道 |

### 具体页面问题（按严重度）

1. **任务页（Tasks）**：没有页标题与任务数；表头 0.85rem、辅助文字 0.75rem 偏小；`run_id` 整串直接撑宽列；无行悬停；状态与更新时间扫读性差；空态没有「去采集参考图」入口。
2. **概览（Overview）**：没有页面标题，直接是卡片；运行时长、数据库路径与普通正文同级；适配器卡内风险徽标与能力文字挤在一行；窄屏无列折叠。
3. **参考图（References）**：搜索区标签 0.72rem 全大写 + 0.04em 字距，但其他表单标签是 0.75rem；`input[aria-invalid="true"]` 只显示下方红字，输入框自身不变色；失败/成功/恢复提示各自一套颜色与字号；候选卡选中反馈仅描边变紫。
4. **插件（Plugins）**：操作区 4 个按钮视觉权重接近（保存审批/激活/撤销/卸载）；主操作在中间，危险操作贴在末尾无间隔分组；禁用态说明与按钮分离。
5. **设置（Settings）**：卡片标题 1rem 与页面级标题 1.1rem 差距过小；语言选择控件与说明文字的对应关系弱；没有页面标题。
6. **全局壳层**：顶栏「刷新」是纯描边按钮且无悬停；侧栏选中态与普通项只差背景/字重（同色系 `--dw-surface` 与 `--dw-bg` 对比很弱）；标签页切换没有过渡，内容区最大宽度不受限，宽屏下长行阅读吃力。

## 3. 优先级总览

| 优先级 | 主题 | 核心动作 | 影响面 | 风险 |
| --- | --- | --- | --- | --- |
| **P0** | 设计令牌 + 双主题 + 可访问性底座 | 补全暗/亮两套令牌与切换机制（`theming.md`）、全局焦点环、对比度修正、`prefers-reduced-motion` | `tokens.css`、`theme.ts`、`SettingsView.vue`、各视图少量替换 | 低（只增令牌与基础样式 + 独立主题模块） |
| **P1** | 信息层级与页面骨架 | `PageHeader`、统一排版角色与间距节奏、重排任务表 / 概览 / 卡片层级 | `App.vue`、6 个视图 | 中（模板结构调整，需保留测试钩子） |
| **P2** | 组件状态与交互反馈 | 统一按钮/输入/徽标/横幅/空态规范与状态，补齐悬停/按下/聚焦/加载/错误反馈 | 视图与共享组件 | 中（行为不变，只改表现与反馈） |
| **P3** | 打磨与自适应 | 响应式断点、图标体系、动效细节、技术文本排版、视觉回归基线 | 全局与全部视图 | 低 |

---

## 4. P0 — 设计令牌与可访问性底座（先做，收益最大）

**问题**：没有间距/字号/圆角/焦点令牌，样式按视图各写各的；键盘焦点不可见；强调色作为正文对比度不达标；`@keyframes spin` 重复。

**改进措施**

1. **新增 `apps/desktop/src/styles/tokens.css`**（在 `style.css` 顶部 import）。**双主题（暗色 / 亮色）完整配色、对比度实测、组件状态、图标与切换入口见 [`theming.md`](./theming.md)**；下方为暗色基准令牌摘要：

   ```css
   :root,
   :root[data-theme="dark"] {
     /* 表面与边框：更中性的蓝灰，拉开 4 级层次 */
     --dw-bg: #0e1015;
     --dw-surface: #151922;
     --dw-surface-raised: #1b2030;
     --dw-surface-hover: #212739;
     --dw-border: #262c3a;            /* 装饰细线 */
     --dw-border-strong: #343c4f;
     --dw-control-border: #62718c;    /* 表单控件边界 ≥3:1 */
     --dw-control-border-hover: #7584a0;

     /* 文本：全部满足 AA（在 --dw-surface 上 ≥ 4.5:1） */
     --dw-text: #e8eaf0;            /* 14.6:1 */
     --dw-text-secondary: #b4bbcc;  /* 9.1:1 */
     --dw-muted: #8b93a7;           /* 5.7:1，占位符也用它 */

     /* 品牌与强调：填充用 accent，文字/链接只用 accent-text */
     --dw-accent: #4f46e5;          /* 白字对比 6.29:1 */
     --dw-accent-hover: #5b57e0;    /* 白字对比 5.41:1 */
     --dw-accent-active: #4338ca;
     --dw-accent-text: #a5b4fc;     /* 在 surface 上 8.8:1，替换原 2.76:1 的用法 */
     --dw-accent-soft: color-mix(in srgb, var(--dw-accent) 16%, transparent);

     /* 语义色 + 柔和底色 */
     --dw-ok: #34d399;
     --dw-warn: #fbbf24;
     --dw-danger: #f87171;
     --dw-info: #60a5fa;
     --dw-ok-soft: color-mix(in srgb, var(--dw-ok) 12%, transparent);
     --dw-warn-soft: color-mix(in srgb, var(--dw-warn) 12%, transparent);
     --dw-danger-soft: color-mix(in srgb, var(--dw-danger) 12%, transparent);
     --dw-info-soft: color-mix(in srgb, var(--dw-info) 12%, transparent);

     /* 禁用态独立令牌（不靠整体 opacity，保持文字可读） */
     --dw-disabled-bg: #262c3a;
     --dw-disabled-text: #8b93a7;

     /* 字体与排版角色（6 级封顶） */
     --dw-font-sans: system-ui, -apple-system, "Segoe UI", Roboto, "PingFang SC",
       "Microsoft YaHei UI", sans-serif;
     --dw-font-mono: ui-monospace, SFMono-Regular, "SF Mono", Menlo, Consolas, monospace;
     --dw-text-xs: 0.75rem;    /* 12px：元信息、表头、徽标 */
     --dw-text-sm: 0.8125rem;  /* 13px：辅助说明、表单标签 */
     --dw-text-base: 0.875rem; /* 14px：正文、按钮、输入 */
     --dw-text-md: 1rem;       /* 16px：卡片标题、分区标题 */
     --dw-text-lg: 1.25rem;    /* 20px：页面标题 */
     --dw-leading-tight: 1.35;
     --dw-leading-base: 1.55;

     /* 间距（4/8 步进） */
     --dw-space-1: 0.25rem;
     --dw-space-2: 0.5rem;
     --dw-space-3: 0.75rem;
     --dw-space-4: 1rem;
     --dw-space-5: 1.25rem;
     --dw-space-6: 1.5rem;
     --dw-space-8: 2rem;
     --dw-space-10: 2.5rem;

     /* 圆角 / 阴影 */
     --dw-radius-sm: 6px;
     --dw-radius-md: 8px;
     --dw-radius-lg: 12px;
     --dw-radius-pill: 999px;
     --dw-shadow-sm: 0 1px 2px rgb(0 0 0 / 0.30);
     --dw-shadow-md: 0 8px 24px rgb(0 0 0 / 0.35);

     /* 亮色覆写块（:root[data-theme="light"]）与切换机制见 theming.md */

     /* 焦点环 / 动效 */
     --dw-focus-halo: var(--dw-bg);
     --dw-focus-ring-color: #818cf8;
     --dw-focus-ring: 0 0 0 2px var(--dw-focus-halo), 0 0 0 4px var(--dw-focus-ring-color);
     --dw-duration-fast: 120ms;
     --dw-duration-base: 160ms;
     --dw-ease: cubic-bezier(0.2, 0.8, 0.2, 1);
   }
   ```

2. **`style.css` 全局基础层**
   - `body` 使用 `var(--dw-font-sans)`、`var(--dw-text-base)`、`line-height: var(--dw-leading-base)`；开启 `-webkit-font-smoothing: antialiased`。
   - 全局焦点规则（放在 `@layer base` 或文件末尾，保证覆盖 scoped 样式）：
     ```css
     :where(a, button, input, select, textarea, summary, [tabindex]):focus-visible {
       outline: none;
       box-shadow: var(--dw-focus-ring);
       border-radius: var(--dw-radius-sm);
     }
     ```
   - `@media (prefers-reduced-motion: reduce) { *, *::before, *::after { animation-duration: 0.01ms !important; transition-duration: 0.01ms !important; } }`
   - 抽取共享的 `.dw-mono`（`font-family: var(--dw-font-mono); font-variant-numeric: tabular-nums;`）和 `.dw-sr-only`。
3. **删除重复的 spinner**：抽到 `components/AppSpinner.vue`（或全局 `.dw-spinner`），`LoadingState` 与 `ReferenceCard` 复用同一实现。
4. **强调色用法纠正**：`.card__link`、`.link`、`nav-item` 激活文字统一改用 `--dw-accent-text`；按钮填充仍用 `--dw-accent`。

**预期效果**：整站颜色/字号/圆角/间距立刻统一；键盘 `Tab` 走查每个可交互元素都有清晰焦点环；所有正文与链接对比度 ≥ 4.5:1；动效对前庭敏感用户可控；后续 P1–P3 只消费令牌，不再新增魔法数。

**验收**
- 新增单测/守卫：读取 `tokens.css` 校验关键令牌存在；扫描视图禁止新增裸 `#hex`/`rgb(`（`tokens.css` 白名单内除外）；对前景/背景令牌跑对比度断言 ≥ 4.5。
- 键盘走查 6 个页面：所有按钮、输入框、下拉、候选卡、导航项、`summary` 可见焦点。
- 既有 128 个单测全绿，视觉对比截图（改前/改后）存档。

---

## 5. P1 — 信息层级与页面骨架

**问题**：页面标题缺失或各自为政（1.1rem / 1rem / 无）；`h1` 被品牌占用；空态只有说明没有下一步；内容区无最大宽度；任务表与概览缺少「一眼看懂」的层次。

**改进措施**

| 问题 | 改进措施 | 预期效果 |
| --- | --- | --- |
| 各页标题样式与位置不一致，`Tasks` / `Logs` 无页标题 | 新增 `components/PageHeader.vue`：`eyebrow?`、`title`（唯一 `<h1>`）、`description?`、`actions` 插槽。6 个页面全部使用；顶栏品牌名从 `<h1>` 改为 `<span class="brand__name">` | 每屏第一眼知道「这是哪、能做什么」，文档大纲正确（h1→h2→h3） |
| `LogsView` 把页面标题塞进 `EmptyState` 的 `h3`；空态无行动入口 | `EmptyState` 支持 `headingLevel`（默认 3）与 `actions` 插槽；`LogsView` 改用 `PageHeader` + 占位空态；`Tasks` 空态加「去采集参考图」按钮（由 `App.vue` 传入切页事件）、`References` 空态可聚焦搜索框 | 空态不再是死胡同，标题层级语义正确 |
| 字号 13 种、间距 24/15 种 | 建立角色映射：页标题 `lg/600`、卡片与分区标题 `md/600`、正文 `base/400`、辅助 `sm`、元信息 `xs`（表头/时间/徽标）。页面根容器统一 `display:grid; gap: var(--dw-space-6); padding: var(--dw-space-6) var(--dw-space-8); max-width: 1180px`（`Tasks` 可放宽到 `1360px`） | 节奏稳定、宽屏不拉长行；阅读密度接近 Linear |
| 卡片半径/内边距不统一（0.5 / 0.75rem；0.9 / 1 / 1.25rem） | 一级卡片：`radius-lg` + `space-5/6` + `border` + `shadow-sm`；内部子块（适配器/候选/插件项）用 `radius-md` + `space-4`，底色 `--dw-surface-raised` | 内外层区分明确，嵌套不再「卡套卡同色」 |
| 任务表扫读性差：无标题/计数，`run_id` 撑宽，行无悬停 | 页头右侧放任务总数与刷新状态；表格：任务名 `base/600` 在上、`task_id` `xs mono muted` 在下；状态列固定宽度；`run_id` 单行 `text-overflow: ellipsis` + `title` 全文 + 复制按钮（悬停显示）；时间 `xs` 等宽数字；行高 44–48px、`tbody tr:hover` 用 `--dw-surface-hover`；表头小号大写/中等字重、背景略深 | 任务名成为视觉主锚点，长 ID 不再破坏列宽，状态与时间一眼可扫 |
| 概览信息无主次：运行时长、数据库路径与正文同级 | 顶部一行「状态摘要条」：运行时状态徽标 + 版本 + 架构版本；健康卡内 `.facts` 改为统一两列/响应式网格；数据库路径 `mono xs` 截断 + 复制；适配器卡头「名称 + 版本」与风险徽标分行；能力描述用 `sm muted` | 关键状态 3 秒内可读，技术细节降为次级信息 |
| 参考图任务卡信息混杂：状态、时间、提示、候选网格挤在一起 | 任务卡结构统一为：卡头（查询词 `md/600` + 状态徽标）/ 元信息行（更新时间、候选数、恢复提示）/ 选择工具条（已选 N 张 + 平面名输入 + 主操作靠右）/ 候选网格 `repeat(auto-fill, minmax(220px, 1fr))` / 结果区（`.produced` 用 `--dw-ok-soft` 底色 + 产品信息 + 次操作） | 操作路径从左到右、从上到下自然阅读；主操作位置稳定 |
| 插件页 4 个操作视觉权重接近，危险操作无分组 | `.actions` 左对齐次要操作（保存审批、撤销），右侧 `margin-left:auto` 放主操作（激活），`卸载` 单独用分割线隔开；禁用按钮旁用 `sm muted` 写出原因（如「需先保存并生效审批」） | 主操作清晰，破坏性操作不易误触 |
| 设置页像一张普通卡片列表 | 页头 + 设置行布局：左侧「标题 + 说明」，右侧控件（最大宽度 720px）；运行信息用 `dl.facts` 三列网格 | 设置项与说明一一对应，符合桌面工具习惯 |

**预期效果**：6 个页面共享同一套页头、间距、标题层级与卡片规范；任务页与参考图页的主任务路径更清晰，长 ID/长路径不再破坏布局。

**验收**：`1280×800` 与 `900×600` 截图检查通过；所有既有 `data-test`、`.nav-item`、`.refresh`、`.state--error`、`.state--loading`、`.task__meta` 等测试选择器保留；不改变任何按钮业务逻辑、禁用条件与确认闸门。

---

## 6. P2 — 组件状态与交互反馈

**问题**：按钮、输入框、徽标、提示条样式分散且状态不全；`waiting_for_confirmation` 与 `running` 同为琥珀色；表单错误只有文字；禁用/加载反馈不统一。

**改进措施**

1. **统一按钮体系**（`components/AppButton.vue` + 兼容包装，或全局 `.dw-btn` 类）：
   - 尺寸：`sm` 28px / `md` 36px 高，水平内边距 10px / 14px，`radius-md`，`text-sm/base`，字重 500/600。
   - 变体：`primary`（accent 填充 + 白字）、`secondary`（`surface-raised` + border）、`ghost`（透明，悬停才出底色）、`danger`（danger 文字/边框，悬停 `danger-soft` 底）、`link`（`accent-text`，悬停下划线）。
   - 状态：`hover`（背景 `--dw-accent-hover` / `surface-hover`）、`active`（亮度 −6% 或 `translateY(0.5px)`）、`disabled`（`opacity:.45; cursor:not-allowed`，保留可读文字，不用 `cursor:progress`）、`loading`（`aria-busy="true"` + 内联 `AppSpinner` + 文案变「处理中…」，宽度不跳动：`min-width` 固定或保留原文字宽度）。
   - 替换 `App.vue .refresh`（改为 `secondary`/`ghost` + 旋转刷新图标，保留现状「刷新中… + aria-busy」）、`ErrorState` 重试、`ReferencesView` 的 `.primary/.secondary/.link`、`PluginsView` 的四个按钮。
2. **表单控件规范**：
   - 输入框/下拉 36px 高、`--dw-bg` 底、`--dw-control-border` 边界、`radius-md`，悬停 `--dw-control-border-hover`，聚焦焦点环；占位符用 `--dw-muted`。
   - `input[aria-invalid="true"]`：边框转 `--dw-danger` + 柔和外环；错误文案前加警示图标，保留 `role="alert"` 与现有文案；标签去掉小号全大写（保留 0.04em 字距做 12px 中文微增，英文可用 `text-transform` 但仅在 `lang=en`）。
   - 数字输入固定宽度、`inputmode="numeric"`；搜索框内加搜索图标（absolute 定位，不改变现有 `input[type='search']` 选择器）。
3. **状态徽标升级**（`StatusBadge.vue`，**保持 `data-status` 与本地化文案不变**）：
   - 统一「柔和底色 + 同色文字 + 6px 状态圆点」；`ok/succeeded/connected` → 绿；`waiting_for_confirmation` → accent 紫/信息蓝（需要用户行动，最醒目）；`running/pending/connecting` → 琥珀 + 圆点脉冲（`prefers-reduced-motion` 下静态）；`failed/error` → 红；`unknown/cancelled/stopped` → 中性灰。
   - 圆角 `--dw-radius-pill`，字重 600，字号 `xs`。
4. **提示与横幅统一**（`NoticeBanner.vue`）：
   - 4 种语义：`info / success / warning / error`，均为「柔和底色 + 边框（30% 透明）+ 16px 线性图标 + 正文 + 可选右侧操作」。
   - 替换 `ErrorState`、`ReferencesView` 的 `.banner/.error/.success/.note--recovery`、`PluginsView` 的 `.error/.notice`；所有 `role="alert"` 保留。
5. **任务卡与候选卡交互反馈**：
   - 候选卡：悬停边框提亮 + `shadow-sm`；选中：2px accent 边框 + 轻外发光 + 勾选图标缩放进入（120ms）；键盘聚焦可见；禁用候选降低饱和并保留文本可读。
   - 可点击任务/列表行：悬停底色过渡 120ms；操作按钮点击即 `:active` 反馈。
   - 标签页切换：内容区 120ms 淡入/上移 2px（reduced-motion 关闭），避免明显闪动；侧栏激活项左侧加 2px accent 指示条 + `surface-raised` 底。
6. **加载与空态反馈**：
   - 首次加载保留文字 + `AppSpinner`；后台刷新**不出现整页 loading**（与本次任务页刷新修复一致，按钮显示忙碌态）；
   - 任务页无数据空态：图标 + 标题 + 一句说明 + 主按钮「去采集参考图」；
   - 长任务（采集/确认中）在按钮上显示进行中文案，成功/失败信息紧邻对应任务卡，3–5 秒内可读，不弹全局 toast 打断操作。

**预期效果**：同一种控件在所有页面表现一致；用户始终知道「系统在干什么、我能不能点、点了会怎样」；「等待确认」在列表里一眼可辨；键盘与鼠标操作反馈完整。

**验收**：每个交互控件具备 hover / focus-visible / active / disabled 四态截图；`StatusBadge` 单测补充「`waiting_for_confirmation` 与 `running` 不再使用同一 tone」；保留 `data-status`、文案与现有 i18n 键，新增文案同步补齐 `zh-CN` / `en-US`（`locales.test.ts` 键对齐测试通过）。

---

## 7. P3 — 打磨、响应式与图标体系

| 问题 | 改进措施 | 预期效果 |
| --- | --- | --- |
| 0 个响应式规则，窄窗口内容挤压 | 断点：`≤ 1120px` 页面内边距降至 `space-4`、概览/适配器网格单列；`≤ 920px` 侧栏收为 64px 图标轨道（`title` + `aria-label` 提示）或顶部横向滚动标签；任务表隐藏 `run_id` 列或改为任务名下方折叠展示；最小支持 `900×600` | 窗口缩小时不横向滚动、不遮挡主操作 |
| 无图标，纯文字导航/刷新/外链 | 引入 `components/AppIcon.vue`（内联 SVG，16/20px，1.5 描边，`currentColor`）：概览、任务、参考图、插件、日志、设置、刷新、外部链接、复制、文件夹、警示、成功、搜索；侧栏标签加 16px 图标 | 扫读更快、更接近成熟桌面工具质感，且零外部依赖 |
| 技术文本与数字排版粗糙 | 路径/ID 用 `mono` + `tabular-nums`；时间列右对齐或等宽；长路径 `direction`/省略保留首尾（`overflow-wrap:anywhere` + `title`）；中英混排给标题 `letter-spacing:-0.01em`，正文保持默认 | 技术信息整齐、对齐稳定，长内容不破版 |
| 动效缺失或刺眼 | 过渡统一 `var(--dw-duration-fast/base)` + `var(--dw-ease)`；只做透明度/位移 ≤ 4px/颜色；禁止布局属性动画；全部受 `prefers-reduced-motion` 约束 | 界面「跟手」但不喧宾夺主 |
| 缺少视觉回归基线 | 用 `scripts/ui_smoke.py` 在固定视口（1280×800、900×600）输出基准截图；每次样式 PR 附前后对比；Computer Use 走查脚本覆盖 6 页面 + 设置语言切换 | 视觉改动可验证、可回退，不靠感觉验收 |

## 8. 实施顺序与文件清单

| 阶段 | 主要文件 | 迁移动作 |
| --- | --- | --- |
| P0 | 新增 `src/styles/tokens.css`（暗/亮令牌）、`public/theme-init.js`、`src/lib/theme.ts` + `theme.test.ts`；改 `index.html`、`src/style.css`、`LoadingState.vue`、`ReferenceCard.vue`、`OverviewView.vue`（`.card__link` 类链接）、`ReferencesView.vue`（`.link`）、`SettingsView.vue`（外观卡片 + 分段控件） | 引入双主题令牌与首帧无闪切换；全局焦点/降级动效；替换 accent 文本色；合并 spinner |
| P1 | 新增 `src/components/PageHeader.vue`；改 `App.vue`、`TasksView.vue`、`OverviewView.vue`、`ReferencesView.vue`、`PluginsView.vue`、`SettingsView.vue`、`LogsView.vue`、`EmptyState.vue`、`AdapterList.vue` | 页面骨架、标题层级、任务表、概览与设置布局 |
| P2 | 新增 `src/components/AppButton.vue`（或 `.dw-btn` 样式）、`NoticeBanner.vue`、`AppIcon.vue`/`AppSpinner.vue`；改 `StatusBadge.vue`、`ErrorState.vue`、`TechnicalDetails.vue`、`App.vue` | 控件状态、徽标语义色、统一提示条 |
| P3 | 全局与视图样式表、`scripts/ui_smoke.py` 截图参数、文档/注释 | 断点、图标、动效、视觉基线 |

每个阶段一个独立提交；遵循「先 P0 后 P1」：P1/P2 只消费 P0 令牌，避免返工。

## 9. 不破坏现有功能的护栏

1. **不动逻辑层**：不改 `runtimeClient.ts` 接口、`useReferences.ts` / `useRuntime.ts` 的数据流与状态语义；不改确认闸门、禁用条件、`aria-invalid` 触发条件、任务状态轮询规则。
2. **保留测试与可访问性契约**：`data-test`（`submit`、`confirm`、`cancel`、`locale-select`、`card-*`、`open-artifact` 等）、`data-status`、`role="alert"`、`role="status"`、`details/summary` 结构与 `.nav-item`、`.refresh`、`.state--error`、`.state--loading`、`.error`、`.failures`、`.task__meta` 等选择器不删除；若确需调整，同步更新对应单测并在 PR 说明。
3. **双语文案**：任何新增文案同时进 `zh-CN.ts` 与 `en-US.ts`，占位符保持一致（`locales.test.ts` 自动校验）。
4. **每阶段验证命令**（仓库根目录）：
   ```bash
   corepack pnpm --filter @deskweave/desktop test
   corepack pnpm --filter @deskweave/desktop lint
   corepack pnpm --filter @deskweave/desktop format:check
   corepack pnpm --filter @deskweave/desktop build
   .venv/Scripts/python.exe scripts/ui_smoke.py   # 真实运行时 + Chromium 冒烟与截图
   ```
5. **量化验收底线**：正文/链接对比度 ≥ 4.5:1；全仓仅 1 套按钮/徽标/提示条样式实现；`@keyframes spin` 仅 1 处；交互元素 `:focus-visible` 覆盖率 100%；`900×600` 无横向滚动；现有 128 个前端单测 + 冒烟脚本通过。
