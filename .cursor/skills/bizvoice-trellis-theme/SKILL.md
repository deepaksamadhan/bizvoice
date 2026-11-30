---
name: bizvoice-trellis-theme
description: >-
  BizVoice console UI theme inspired by HubSpot CRM Trellis. Use when editing
  BizVoice/web styles, layout shell, CRM pages, buttons, sidebar, TopBar,
  design tokens, globals.css, or any HubSpot-like console UI work.
---

# BizVoice Trellis Theme

Match HubSpot CRM visual language in `BizVoice/web`: charcoal nav, gray canvas, white 16px panels, teal pill CTAs, Lexend Deca. Product name stays BizVoice.

## Rules

1. Use CSS tokens from `src/app/globals.css` (`--primary`, `--bg-sidebar`, `--radius-md`, etc.). Prefer Tailwind bridges (`bg-primary`, `rounded-panel`, `rounded-pill`).
2. Use shared primitives in `src/components/ui/` (`Button`, `IconButton`, `Input`, `Badge`, `Panel`) for new or touched UI.
3. **Forbidden:** glass/blur, cyan→indigo gradients, floating rounded sidebar cards, canvas blobs/noise, `rounded-[22px]`/`[28px]` chrome, system-ui as primary font, uppercase micro-labels with wide tracking on table headers.
4. Primary CTA = teal `#00494B` pill. Brand orange `#FF4800` = logo spark only.
5. Page titles ≈ 20px / font-medium. Body/controls = 14px Lexend Deca.

See [reference.md](reference.md) for full tokens and recipes.
