# NeuroRoute Design System

Version: 1.0  
Date: 2026-12-08  
Inspiration: Linear, LangSmith, Grafana, Vercel Dashboards

## 1. Visual Identity & Core Principles

NeuroRoute is an **AI inference control plane and observability product**. Every screen must prioritize **information density, structural clarity, and honest telemetry** over decorative styling.

### Explicit Anti-Patterns (Prohibited)
- Purple or blue gradients
- Glassmorphism (`backdrop-blur`, translucent floating panels)
- Glowing cards or neon drop-shadows
- Excessive rounded containers (`rounded-2xl`, `rounded-3xl`, pill-heavy cards)
- Oversized marketing headings or hero sections
- Decorative emojis anywhere in the UI
- Generic chat-bubble / AI-chatbot layouts
- Placeholder or fabricated metrics presented as real data

---

## 2. Color Palette

Neutral charcoal/graphite surfaces with thin subtle borders and a restrained teal accent.

| Token | Hex | Usage |
| :--- | :--- | :--- |
| `--bg-canvas` | `#0B0D10` | Primary application canvas |
| `--bg-surface` | `#111418` | Panels, sidebar, table headers, cards |
| `--bg-elevated` | `#161A20` | Interactive inputs, hover states, nested trace blocks |
| `--bg-muted` | `#1C2129` | Subtle active row / selected tab surface |
| `--border-subtle` | `#232830` | Primary 1px hairline borders |
| `--border-strong` | `#303742` | Focused inputs, active graph node borders |
| `--text-primary` | `#E6EAF0` | Primary headings, body values |
| `--text-secondary` | `#9AA4B2` | Labels, descriptions, secondary metadata |
| `--text-muted` | `#636D7B` | Timestamps, disabled states, subtle captions |
| `--accent-teal` | `#14B8A6` | Primary action, active nav indicator, adaptive series |
| `--accent-teal-dim` | `#0F766E` | Subtle teal badge border / hover fill |
| `--status-success` | `#22C55E` | Verified / succeeded node & run status |
| `--status-warning` | `#F59E0B` | Escalated / uncertain status |
| `--status-error` | `#EF4444` | Failed node / blocked budget / error state |
| `--baseline-slate` | `#64748B` | Baseline series in charts & comparisons |

---

## 3. Typography

- **UI Sans:** `Inter`, `-apple-system`, `BlinkMacSystemFont`, `Segoe UI`, `sans-serif`
- **Technical Monospace:** `JetBrains Mono`, `ui-monospace`, `SFMono-Regular`, `Menlo`, `Consolas`, `monospace`
- **Scale (Compact, Information-Dense):**
  - Page title: `16px` (`font-semibold`, `tracking-tight`)
  - Section header: `12px` uppercase (`font-medium`, `tracking-wider`, `--text-secondary`)
  - Body / table cell: `13px` (`leading-5`)
  - Technical metrics, latencies, token counts, costs, node IDs, run IDs: **always monospace** (`12px`–`14px`, `tabular-nums`)

---

## 4. Layout, Spacing & Geometry

- **Desktop-first:** Optimized for `1440x900` and `1280x720` with a fixed `220px` left navigation rail and a `48px` top context bar.
- **Spacing system:** `4px` base unit (`8px`, `12px`, `16px`, `20px` gaps).
- **Border radii:** Small and consistent:
  - Inputs, buttons, badges, nodes: `4px` (`rounded`)
  - Panels and containers: `6px` (`rounded-md`)
- **Borders:** `1px solid #232830` everywhere instead of drop shadows.

---

## 5. Component Standards

1. **Execution Graph (React Flow):**
   - Custom compact nodes (`190px`–`220px` wide) displaying node type, label, status dot, and measured latency (`ms`).
   - Solid edges for `always` transitions; dashed amber/teal edges for `if_escalate` conditional edges.
   - Executed nodes highlighted with `--border-strong` + status dot; skipped nodes rendered at `45%` opacity with `SKIPPED` badge.
2. **Charts (Recharts):**
   - Minimal gridlines (`#1C2129`), `11px` monospace axis labels, crisp tooltips with `#111418` background and `1px solid #232830` border.
   - Always clearly label data source mode (`SIMULATED (Mock)` vs `LIVE (Groq/Gemini)`).
3. **States:**
   - Every view handles **loading**, **empty**, and **error** states cleanly with actionable recovery controls.
