# DeskWeave 双主题（暗色 / 亮色）设计规范

- 日期：2026-12-18
- 关联文档：[`ui-ux-refinement-plan.md`](./ui-ux-refinement-plan.md)（P0 令牌与可访问性底座）
- 范围：`apps/desktop` 的配色、对比度、组件状态、图标、主题切换入口与交互反馈
- 原则：两套主题只允许「颜色与阴影参数」不同，字号、间距、圆角、描边宽度、图标几何与布局完全一致

## 1. 主题模型

| 项 | 约定 |
| --- | --- |
| 偏好值 | `system`（默认） / `light` / `dark` |
| 解析结果 | `light` 或 `dark`，写到 `<html data-theme="...">`，并随主题切换 `color-scheme` |
| 持久化 | `localStorage` key：`deskweave.theme`；只存偏好值（含 `system`），不存解析结果 |
| 优先级 | 已保存的合法 `light` / `dark` → 已保存的 `system` 或未保存时跟随 `prefers-color-scheme` → 无法探测时回退 `dark` |
| 损坏/不可用 | 非法值按 `system` 处理；`localStorage` 被禁用时本次会话内仍可切换，只是不持久化（与 `locale.ts` 同一降级策略） |
| 运行中变化 | 偏好为 `system` 时监听 `matchMedia("(prefers-color-scheme: light)")` 的 `change`，系统切主题即时跟随，不重载 |
| 首帧无闪白 | `index.html` 在样式与模块脚本之前加载同源经典脚本 `public/theme-init.js`：读 key → 解析 → 设置 `data-theme`。**不用内联脚本**（Tauri CSP `default-src 'self'`，`script-src` 回退为 `'self'`，内联会被拦截；`style-src` 已有 `'unsafe-inline'` 但无需用到） |
| 纯函数与测试 | `src/lib/theme.ts` 承载与 `theme-init.js` 相同的解析/持久化/应用逻辑；纯函数（`isThemePreference`、`readStoredTheme`、`resolveTheme`、`applyDocumentTheme`）参照 `locale.ts` 组织，单测覆盖优先级、损坏值、系统切换、存储异常 |

**CSS 层叠**：`tokens.css` 中 `:root` 定义暗色基准（与当前应用默认一致），`:root[data-theme="light"]` 整块覆写亮色令牌；可选加 `:root[data-theme="dark"]` 明确声明，避免受外部样式影响。`color-scheme` 同时让原生控件、滚动条、输入框光标跟随主题。

## 2. 切换入口（Settings → 外观）

```
设置
├─ 外观                     ← 新增卡片，位于「界面语言」之后
│  └─ 主题
│     [ 🖥 跟随系统 ] [ ☀ 浅色 ] [ ☾ 深色 ]   ← segmented control，单选
│     选择界面配色方案，切换立即生效并会自动记住。
│     跟随系统（当前：深色）                    ← 仅选中「跟随系统」时显示
├─ 界面语言
└─ 运行时
```

- **唯一入口放在「设置 / 外观」**：顶栏不再放第二枚切换按钮，避免误触和视觉噪音；当前顶栏已承载运行时状态与刷新，保持克制。将来若加命令面板，复用同一个 `setTheme()` 动作即可。
- 控件形态：3 段胶囊式分段控件（`role="radiogroup"` + 每段 `role="radio"` / `aria-checked`，或原生 `input[type=radio]` 视觉隐藏），高度 36px，圆角 `--dw-radius-md`，外框 `--dw-control-border`，底 `--dw-surface-raised`；选中段：`--dw-accent-soft` 底 + `--dw-accent-text` 文字/图标 + 内描边，未选中段 `--dw-muted`，悬停 `--dw-surface-hover` + `--dw-text`。
- 测试钩子：容器 `data-test="theme-options"`，每段 `data-theme-choice="system|light|dark"`，当前偏好可用 `aria-checked` 断言。
- 建议文案键（双语文案同步补齐）：
  - `settings.appearanceTitle`：外观 / Appearance
  - `settings.appearanceDescription`：选择界面配色方案，切换立即生效并会自动记住。/ Choose the interface palette. Changes apply immediately and are remembered.
  - `settings.themeLabel`：主题 / Theme
  - `settings.themeSystem` / `themeLight` / `themeDark`：跟随系统 / 浅色 / 深色；System / Light / Dark
  - `settings.themeSystemHint`：跟随系统（当前：{theme}）/ Following system ({theme})

## 3. 配色方案与令牌

### 3.1 暗色（默认）

表面层级由深到浅共 4 级：页面底 → 卡片/顶栏 → 内嵌子块 → 悬停；层间同时有边框与阴影辅助，不单靠亮度差。

```css
:root,
:root[data-theme="dark"] {
  color-scheme: dark;

  --dw-bg: #0e1015;
  --dw-surface: #151922;
  --dw-surface-raised: #1b2030;
  --dw-surface-hover: #212739;

  --dw-border: #262c3a;            /* 装饰性细线：卡片边、分隔线 */
  --dw-border-strong: #343c4f;     /* 强调容器边、悬停边 */
  --dw-control-border: #62718c;    /* 表单控件边界（≥3:1） */
  --dw-control-border-hover: #7584a0;

  --dw-text: #e8eaf0;
  --dw-text-secondary: #b4bbcc;
  --dw-muted: #8b93a7;

  --dw-accent: #4f46e5;            /* 填充：主按钮、选中指示 */
  --dw-accent-hover: #5b57e0;
  --dw-accent-active: #4338ca;
  --dw-accent-text: #a5b4fc;       /* 文字/链接/图标强调，替代原 2.76:1 的用法 */
  --dw-accent-soft: color-mix(in srgb, var(--dw-accent) 16%, transparent);

  --dw-ok: #34d399;
  --dw-warn: #fbbf24;
  --dw-danger: #f87171;
  --dw-info: #60a5fa;
  --dw-ok-soft: color-mix(in srgb, var(--dw-ok) 12%, transparent);
  --dw-warn-soft: color-mix(in srgb, var(--dw-warn) 12%, transparent);
  --dw-danger-soft: color-mix(in srgb, var(--dw-danger) 12%, transparent);
  --dw-info-soft: color-mix(in srgb, var(--dw-info) 12%, transparent);

  --dw-disabled-bg: #262c3a;
  --dw-disabled-text: #8b93a7;

  --dw-focus-halo: var(--dw-bg);
  --dw-focus-ring-color: #818cf8;
  --dw-focus-ring: 0 0 0 2px var(--dw-focus-halo), 0 0 0 4px var(--dw-focus-ring-color);

  --dw-shadow-sm: 0 1px 2px rgb(0 0 0 / 0.30);
  --dw-shadow-md: 0 8px 24px rgb(0 0 0 / 0.35);
}
```

### 3.2 亮色

亮色不是简单反色：页面底用极浅冷灰（`#f4f6fa`），卡片/顶栏为纯白（`#ffffff`），以「白卡片 + 细边 + 极轻阴影」建立层级；强调色填充沿用同品牌 `#4f46e5` 保证主按钮认知一致，文字型强调改用更深的 `#4338ca` 达标；语义色整体加深（600–800 档）以在浅底上保持对比。

```css
:root[data-theme="light"] {
  color-scheme: light;

  --dw-bg: #f4f6fa;
  --dw-surface: #ffffff;
  --dw-surface-raised: #f8f9fc;
  --dw-surface-hover: #eef1f7;

  --dw-border: #dfe4ee;
  --dw-border-strong: #c3cbdb;
  --dw-control-border: #7e889c;
  --dw-control-border-hover: #68748b;

  --dw-text: #111827;
  --dw-text-secondary: #3b4559;
  --dw-muted: #5c667a;

  --dw-accent: #4f46e5;
  --dw-accent-hover: #4338ca;
  --dw-accent-active: #3730a3;
  --dw-accent-text: #4338ca;
  --dw-accent-soft: color-mix(in srgb, var(--dw-accent) 12%, transparent);

  --dw-ok: #065f46;
  --dw-warn: #92400e;
  --dw-danger: #b91c1c;
  --dw-info: #1d4ed8;
  --dw-ok-soft: color-mix(in srgb, var(--dw-ok) 12%, transparent);
  --dw-warn-soft: color-mix(in srgb, var(--dw-warn) 12%, transparent);
  --dw-danger-soft: color-mix(in srgb, var(--dw-danger) 12%, transparent);
  --dw-info-soft: color-mix(in srgb, var(--dw-info) 12%, transparent);

  --dw-disabled-bg: #eef1f7;
  --dw-disabled-text: #5c667a;

  --dw-focus-halo: var(--dw-bg);
  --dw-focus-ring-color: #4338ca;
  --dw-focus-ring: 0 0 0 2px var(--dw-focus-halo), 0 0 0 4px var(--dw-focus-ring-color);

  --dw-shadow-sm: 0 1px 2px rgb(16 24 40 / 0.06);
  --dw-shadow-md: 0 8px 24px rgb(16 24 40 / 0.12);
}
```

### 3.3 用色规则

1. 组件只引用语义令牌，不直接写色值；两套主题共用同一份组件 CSS。
2. `--dw-accent`（填充）与 `--dw-accent-text`（文字/图标）严格分工：主按钮白字用前者，链接、激活标签、选中图标用后者。
3. `--dw-border` 只做装饰细线；**输入框、下拉、分段控件、按钮等可交互边界必须用 `--dw-control-border`**，保证非文本对比 ≥ 3:1。
4. 语义色（成功/警告/危险/信息）的「文字色」直接取 `--dw-ok/warn/danger/info`，柔和底取 `--dw-*-soft`；状态永远同时有文字标签 + 圆点/图标，不单靠颜色。
5. 占位符使用 `--dw-muted`（不另设更浅颜色），保持可读。
6. 原生滚动条/输入控件通过 `color-scheme` 跟随；可选给滚动条 `scrollbar-color: var(--dw-border-strong) transparent`。

## 4. 背景与文字对比（实测对比度）

WCAG 2.2 AA 底线：正文/小字文字 ≥ 4.5:1；大号文字与图标、控件边界、焦点环 ≥ 3:1；禁用态也尽量 ≥ 4.5:1。以下为按上表色值计算的对比度：

### 4.1 文字与前景

| 前景（令牌） | 背景 | 暗色 | 亮色 | 结论 |
| --- | --- | --- | --- | --- |
| `--dw-text` 主文字 | `--dw-surface` / `--dw-bg` | 14.62 / 15.82 | 17.74 / 16.40 | 远超 AA（接近 AAA） |
| `--dw-text-secondary` 次文字 | `--dw-surface` / `--dw-surface-hover` | 9.15 / 7.72 | 9.63 / 8.51 | AA 通过 |
| `--dw-muted` 辅助/占位符 | `--dw-surface` / `--dw-bg` | 5.72 / 6.19 | 5.77 / 5.34 | AA 通过，两主题观感一致 |
| `--dw-accent-text` 链接/强调文字 | `--dw-surface` / `--dw-bg` | 8.82 / 9.54 | 7.90 / 7.30 | AA 通过（原暗色 2.76 已淘汰） |
| 白色文字 `#fff` | `--dw-accent` / `--dw-accent-hover` | 6.29 / 5.41 | 6.29 / 7.90 | AA 通过；主按钮两主题同色 |
| `--dw-ok` | surface / ok-soft 12% 底 | 9.15 / 7.33 | 7.68 / 6.36 | AA 通过 |
| `--dw-warn` | surface / warn-soft 12% 底 | 10.54 / 8.23 | 7.09 / 5.88 | AA 通过 |
| `--dw-danger` | surface / danger-soft 12% 底 | 6.36 / 5.37 | 6.47 / 5.29 | AA 通过 |
| `--dw-info` | surface / info-soft 12% 底 | 6.92 / 5.69 | 6.70 / 5.57 | AA 通过 |
| `--dw-accent-text`（徽标） | accent-soft 底 | 6.99 | 6.48 | AA 通过 |
| `--dw-disabled-text` | `--dw-disabled-bg` | 4.54 | 5.10 | 禁用态仍保持 AA |

### 4.2 非文本与控件边界

| 元素（令牌） | 相邻背景 | 暗色 | 亮色 | 说明 |
| --- | --- | --- | --- | --- |
| `--dw-focus-ring-color` | `--dw-focus-halo` | 6.38 | 7.30 | 焦点环清晰可见（≥3:1） |
| `--dw-control-border` | `--dw-surface` | 3.57 | 3.57 | 输入框/下拉/分段控件边界达标 |
| `--dw-control-border-hover` | `--dw-surface` | 4.66 | 4.71 | 悬停边界加强 |
| `--dw-border`（装饰细线） | `--dw-surface` | 1.26 | 1.28 | 只做卡片分隔；**不用于表达可交互边界**；卡片层级另由底色差与阴影承担 |
| 主按钮填充 `--dw-accent` | `--dw-bg` | 3.03 | 5.81 | 按钮靠填充与白字识别，不靠边框 |

**可读性结论**：两套主题所有文字角色 ≥ 4.5:1，控件边界/焦点环 ≥ 3:1；暗色对比略高、亮色靠加深语义色补齐，视觉重量基本等重。切换到亮色时不允许降低字号、字重、描边或用透明度压字色。

## 5. 组件状态规范

两主题共用下表规则；颜色列写令牌名，实际色值由主题自动解析。「禁用」用独立令牌（不靠整体 `opacity`），文字仍可读且与可用态在底色、阴影、指针上可区分。

### 5.1 按钮（`AppButton`）

| 变体 | 默认 | 悬停 | 按下 | 焦点 | 禁用 | 加载 |
| --- | --- | --- | --- | --- | --- | --- |
| `primary` | 底 `accent`，字 `#fff` | 底 `accent-hover` | 底 `accent-active` | `--dw-focus-ring` | 底 `disabled-bg`，字 `disabled-text`，无阴影 | 保留 `accent` 底 + 旋转图标 + 文案「处理中…」，宽度锁定防跳动 |
| `secondary` | 底 `surface-raised`，边 `control-border`，字 `text` | 底 `surface-hover`，边 `control-border-hover` | 底 `surface-hover` | 焦点环 | `disabled-bg` / `disabled-text`，边 `border` | 旋转图标 + 原文案，`aria-busy` |
| `ghost` | 透明，字 `text-secondary` | 底 `surface-hover`，字 `text` | 底 `surface-hover` | 焦点环 | 透明，字 `disabled-text` | 同 secondary |
| `danger` | 透明，字/边 `danger` | 底 `danger-soft` | 底 `danger-soft` 加深（`color-mix 20%`） | 焦点环 | 同 secondary | 同 secondary |
| `link` | 无底无边，字 `accent-text` | 同色 + 下划线 | 同色 + 下划线 + 字重不变 | 焦点环 + 圆角 4px | 字 `disabled-text` | 文案变「处理中…」 |

通用：高度 `sm 28px` / `md 36px`；圆角 `radius-md`（link 除外）；`transition: background-color, border-color, color 120ms`；`active` 允许 `transform: translateY(0.5px)`（reduced-motion 关闭）。

### 5.2 表单控件

| 状态 | 底色 | 边框 | 文字 | 其他 |
| --- | --- | --- | --- | --- |
| 默认 | `bg`（亮色 `surface` 内嵌时用 `surface-raised` 亦可，整页统一取 `bg`） | `control-border` | `text`；占位符 `muted` | 36px 高，`radius-md` |
| 悬停 | 同上 | `control-border-hover` | `text` | 120ms 过渡 |
| 聚焦 | 同上 | `accent` + `--dw-focus-ring` | `text` | 不改变尺寸（用 box-shadow，不换 border-width） |
| 错误 `aria-invalid="true"` | 同上 | `danger` | `text` | 下方 `danger` 文字 + 警示图标，`role="alert"`；可用 `0 0 0 3px var(--dw-danger-soft)` 外环 |
| 禁用 | `disabled-bg` | `border` | `disabled-text` | `cursor: not-allowed`，不用 `opacity` |

### 5.3 状态徽标（`StatusBadge`）

| 语义 | 色系 | 暗色文字/圆点 | 亮色文字/圆点 | 底色 | 备注 |
| --- | --- | --- | --- | --- | --- |
| 成功 `ok / succeeded / connected` | 绿 | `ok` | `ok` | `ok-soft` | 静态圆点 |
| 需要确认 `waiting_for_confirmation` | 品牌紫 | `accent-text` | `accent-text` | `accent-soft` | 最醒目但不刺眼，与运行区分 |
| 进行中 `running / pending / connecting` | 琥珀 | `info` 或 `warn`（建议 `warn` 暗/亮各自取值） | `warn` | `*-soft` | 圆点 1.2s 脉冲，reduced-motion 静态 |
| 失败 `failed / error` | 红 | `danger` | `danger` | `danger-soft` | 静态圆点 |
| 中性 `unknown / cancelled / stopped` | 灰 | `muted` | `muted` | `surface-hover` | 须与正文可区分 |

统一：`radius-pill`、`xs` 字号、600 字重，1px 柔和描边（`color-mix(色 30%, transparent)`），6px 圆点；保留 `data-status` 与本地化文案。状态变化不做闪烁动画，靠颜色 + 圆点 + 文字同步更新。

### 5.4 卡片 / 列表行 / 导航

| 元素/状态 | 暗色表现 | 亮色表现 |
| --- | --- | --- |
| 卡片默认 | `surface` + `border` + `shadow-sm` | `surface` + `border` + `shadow-sm`（白卡在浅灰底上自然浮起） |
| 卡片/列表行悬停（可交互） | 边 `border-strong`，底可提至 `surface-hover` | 边 `border-strong`，底 `surface-hover`，阴影保持 `shadow-sm` |
| 选中卡（候选图） | 2px `accent` 边 + `accent-soft` 轻外发光 + 勾选图标 | 2px `accent` 边 + `accent-soft` 外环（不用重阴影） |
| 侧栏默认 / 悬停 / 激活 | `muted` → `surface-hover` + `text` → `surface-raised` + `text` + 左侧 2px `accent` 指示条 + 图标 `accent-text` | 同左（白侧栏/白顶栏配浅灰分隔） |
| 表格表头 / 行悬停 | 表头 `surface-raised` + `xs muted`；行悬停 `surface-hover` | 表头 `surface-raised`；行悬停 `surface-hover`，表格外框或卡片用 `surface` + `border` |
| 顶栏 | 底 `surface` + 底边 `border` | 白底 + 底边 `border`，不使用重阴影 |

### 5.5 提示横幅 / 加载 / 空态

| 类型 | 文本与图标色 | 底 | 边 |
| --- | --- | --- | --- |
| info | `info` | `info-soft` | `color-mix(info 30%, transparent)` |
| success | `ok` | `ok-soft` | `ok` 30% |
| warning | `warn` | `warn-soft` | `warn` 30% |
| error | `danger` | `danger-soft` | `danger` 30% |

- 加载：`AppSpinner` 圆环 `border` 色 + 顶边 `accent`；亮色圆环底边用 `border`、顶边 `accent` 同样清晰。
- 空态：虚线/实线边 `border`，图标 `muted`，标题 `text`，说明 `muted`，主行动按钮 `primary`；两主题同一布局、同一图标尺寸。
- 选中文本 `::selection`：底 `color-mix(in srgb, var(--dw-accent) 38%, transparent)`，字保持 `text`。

## 6. 图标样式

| 项 | 规范 |
| --- | --- |
| 形态 | 统一线性（outline）几何图标：24×24 viewBox，圆角端点 `stroke-linecap="round"`、`stroke-linejoin="round"`，`fill="none"`，`stroke="currentColor"` |
| 线宽 | `stroke-width="1.5"`（16px 与 20px 显示时视觉线宽一致，不再按主题或尺寸改线宽） |
| 尺寸 | 16px：按钮内、表单标签、徽标旁、设置行；20px：侧栏导航、页头、空态；禁止非标尺寸（品牌 logo 除外） |
| 颜色 | 继承文字颜色（`currentColor`），随所在组件状态变化：默认 `muted`/`text-secondary`，悬停 `text`，激活 `accent-text`，主按钮内 `#fff`，危险操作 `danger`，成功提示 `ok`；两主题通过同一令牌自动换色，**不维护两套素材** |
| 品牌标记 | `logo.svg` 的深色渐变方块 + 紫色经线在两主题下保持原图（在白色顶栏上仍有足够对比）；若使用 `logo-mark-mono.svg`，颜色取 `--dw-accent-text`（亮色 `#4338ca`、暗色 `#a5b4fc`，对比度均 ≥ 7:1） |
| 对齐 | 图标 `flex: none`，与文字垂直居中（`display:inline-flex; align-items:center; gap: var(--dw-space-2)`）；导航图标 20px + 12px 间距；图标不参与文字基线挤压 |
| 仅图标按钮 | 刷新、复制等必须有 `aria-label` + 悬停 tooltip（`title` 或轻量 tooltip），可点击区域 ≥ 32×32px，图标居中；装饰性图标 `aria-hidden="true"` |
| 动效 | 仅 3 处：刷新图标在 `refreshing` 时匀速旋转（1s 线性），勾选图标选中时 0.9→1 缩放 120ms，脉冲状态点（1.2s 循环）；全部在 `prefers-reduced-motion` 下停止/静态化 |
| 状态表达 | 图标只做辅助，不单独承担语义：状态徽标同时有圆点 + 文字，错误横幅有图标 + 文字，焦点只用焦点环不替换图标 |

首批图标清单（`AppIcon` 组件）：`overview`（布局/网格）、`tasks`（清单）、`references`（图片/图层）、`plugins`（拼图/方块）、`logs`（终端/文档）、`settings`（齿轮）、`refresh`、`external-link`、`copy`、`folder`、`search`、`alert-triangle`、`check-circle`、`info`、`monitor`（跟随系统）、`sun`、`moon`、`chevron-down`。

## 7. 切换与交互反馈

| 场景 | 反馈 |
| --- | --- |
| 点击/键盘选择主题 | 立即生效（同一帧切换 `data-theme`），选中段高亮切换 120ms，描述行立即更新；不弹确认框、不弹 toast、不重载页面 |
| 键盘操作 | 分段控件遵循 radiogroup：`Tab` 进入控件，左右方向键移动选项并选中，`Enter/Space` 确认；焦点环用 `--dw-focus-ring`，切换后焦点留在控件上 |
| 跟随系统 | 设置行显示「跟随系统（当前：深色/浅色）」；操作系统外观变化时界面即时跟随，分段选中仍停在「跟随系统」，提示文字同步更新 |
| 屏幕阅读器 | 分组有 `aria-label="外观主题"`，选项有 `aria-checked`；可选 `aria-live="polite"` 的状态区播报「已切换为深色模式」 |
| 持久化失败 | 与语言切换一致：本次会话立即生效，下次启动回退系统偏好，不弹错误打断操作 |
| 首帧 / 重启 | `theme-init.js` 在首帧前设置正确主题，不出现先暗后亮或先白后黑的闪烁 |
| 切换时的稳定性 | 不触发任何运行时请求（不调用 `refresh()`）；保留当前标签页、滚动位置、焦点、输入内容、候选图选择、展开的 `details` 状态 |
| 过渡策略 | 主题切换本身即时完成（不做全站大面积颜色过渡，避免拖影与低端设备掉帧）；各控件自身的悬停/聚焦过渡保持 120–160ms，`prefers-reduced-motion` 下关闭 |
| 切换中布局 | 两主题共用相同盒模型：所有边框仍为 1px（只换颜色）、阴影不占位、图标尺寸一致、字号行高一致；用截图对比确认元素位置零位移、不出现滚动条增减 |

## 8. 风格统一与实现清单

**不变量（两主题必须一致）**：字体栈与字号角色、间距刻度、圆角、描边粗细、控件高度、图标几何/线宽/尺寸、网格与断点、focus 位置与顺序、所有文案与 `data-test`/`data-status` 钩子、语义交互与禁用条件。

**新增/修改文件（实现阶段）**

| 文件 | 改动 |
| --- | --- |
| `src/styles/tokens.css` | 暗色 `:root` + 亮色覆写块；纳入 `--dw-control-border*`、`--dw-disabled-*`、`--dw-focus-*`、语义软底色等完整令牌 |
| `public/theme-init.js` | 首帧前读取 `deskweave.theme`，设置 `documentElement.dataset.theme`（外部同源脚本，符合 CSP） |
| `src/lib/theme.ts`、`src/lib/theme.test.ts` | 纯函数解析/持久化/应用；监听 `matchMedia` 变化；与 `theme-init.js` 同逻辑 |
| `index.html` | `<head>` 中、样式与模块脚本之前引入 `/theme-init.js` |
| `src/views/SettingsView.vue` | 新增「外观」卡片与 `ThemeSwitcher` 分段控件，接入 `setTheme` |
| `src/i18n/locales/{zh-CN,en-US}.ts` | 新增外观与主题文案键，保持键对齐 |
| `src/styles/tokens.css` / 全局 `style.css` | `:focus-visible` 使用新的焦点令牌；`::selection`、`color-scheme` 生效 |

**验收清单**

1. `theme.test.ts`：默认 `system`；存储 `light`/`dark` 覆盖系统；非法值回退 `system`；存储抛错仍可切换；`matchMedia` 变化时 `system` 跟随而显式选择不跟随。
2. 对比度守卫测试：解析 `tokens.css` 两套色值，断言本文第 4 节所有文字组合 ≥ 4.5、焦点环/控件边界 ≥ 3.0。
3. 组件测试：`SettingsView` 切换主题立即更新 `document.documentElement.dataset.theme`、`color-scheme`、选中态 `aria-checked` 与本地存储；系统模式提示文案；不触发 `refresh()` 相关调用。
4. 视觉走查：6 个页面 × 暗/亮 × `1280×800` / `900×600` 截图；键盘 `Tab` 走查两主题焦点环；系统主题实时切换验证无闪白。
5. 回归：现有前端 128 个单测 + lint / format / build + `scripts/ui_smoke.py` 通过；`data-test` 与业务行为零变更。

> 本文为设计规范；实现按 P0（令牌与 `theme.ts` / 切换入口）→ P1/P2（组件消费令牌与状态）分阶段落地，并同步补充 `ui-ux-refinement-plan.md` 的实施顺序。
