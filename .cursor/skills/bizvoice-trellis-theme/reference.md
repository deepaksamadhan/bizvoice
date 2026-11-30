# Trellis token reference (BizVoice)

## Colors (`:root` in globals.css)

| Token | Value | Role |
|-------|-------|------|
| `--bg` | `#F0F0F0` | Canvas |
| `--bg-sidebar` | `#333333` | Sidebar + top chrome |
| `--bg-card` | `#FFFFFF` | Panels / drawers |
| `--bg-muted` | `#F5F5F5` | Hover / muted |
| `--text` | `#333333` | Core text |
| `--text-muted` | `#666666` | Secondary / table headers |
| `--text-soft` | `#8A8A8A` | Placeholders |
| `--text-on-dark` | `#FFFFFF` | On charcoal |
| `--line` | `#CCCCCC` | Default border |
| `--line-strong` | `#8A8A8A` | Secondary button border |
| `--primary` | `#00494B` | Primary CTA |
| `--primary-hover` | `#006162` | CTA hover |
| `--brand` | `#FF4800` | Logo spark only |
| `--info` | `#016DE1` | Links |
| `--positive` / `--green` | `#00823A` | Success |
| `--alert` | `#AC0020` | Danger |
| `--orange` | `#C93700` | Accent |
| `--cyan` / teal soft | `#CDF8F5` via soft tokens | Status washes |

## Radius / shadow

| Token | Value |
|-------|-------|
| `--radius-sm` | `6px` |
| `--radius-md` / `--radius` | `16px` |
| `--radius-pill` | `9999px` |
| `--shadow` | `0 1px 8px rgba(20,20,20,0.08)` |
| `--shadow-lg` | `0 8px 16px rgba(20,20,20,0.04)` |

## Component recipes

### Button primary
`h-9 px-4 rounded-pill bg-primary text-white text-sm font-normal hover:bg-primary-hover`

### Button secondary
`h-9 px-4 rounded-pill border border-line-strong bg-white text-text text-sm`

### IconButton
`h-9 w-9 rounded-full border border-line-strong bg-white text-text-muted`

### Panel (object home)
`rounded-panel bg-bg-card shadow-[var(--shadow)]` (optional thin border)

### Nav item (sidebar, active)
`rounded-pill bg-white/12 text-white` on `--bg-sidebar`

### Table header
`text-sm font-normal text-text-muted` — sentence case, not uppercase tracking

## Layout

Charcoal sidebar (~260px) + charcoal top strip + `#F0F0F0` canvas + white `rounded-panel` main sheet.
