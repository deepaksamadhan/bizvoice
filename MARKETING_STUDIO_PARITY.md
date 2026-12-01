# Marketing Studio Parity — Live HubSpot Audit

**Audit source:** logged-in HubSpot Marketing Studio (portal `248116298`, app-na2)  
**Primary URL:** `https://app-na2.hubspot.com/marketing/248116298/studio/home/campaigns`  
**Audit date:** 2026-12-01  
**Screenshots:** `BizVoice/docs/hubspot-audit-screenshots/`

> Live UI labels below are authoritative. Where the original product brief assumed different IA (e.g. top-level **Approvals**, campaign view switcher **Canvas | Calendar | Board | Table**), the **live HubSpot Beta** differs — those deltas are called out explicitly.

---

## A) Top tabs (Studio chrome)

Exact labels (left → right):

| Label | HubSpot route | Notes |
|-------|---------------|-------|
| **Overview** | `/studio/home` (also `/studio/home/campaigns` keeps Overview selected) | AI Insights + Campaign pipeline + **Campaigns table** |
| **Analyze** | `/studio/home/analyze` | Attribution / metrics |
| **Calendar** | `/studio/home/calendar` | Studio-level calendar |
| **Manage** | `/studio/home/manage` | **Tasks** + **Activity feed** (not the campaigns table) |
| **Assets** | `/studio/home/assets` | Unified asset index |

Header: **Marketing Studio** + **Create ▾** (global create menu).  
Badge: **Beta**.

**Delta vs brief:** Brief suggested Overview | Campaigns | Assets | Analyze | Approvals. Live HubSpot uses Overview | Analyze | Calendar | Manage | Assets. **Approvals** was **not present** anywhere in this Studio Beta session.

---

## B) Create ▾ (header)

`data-test-id="studio-create-menu-trigger"` items:

1. **Create campaign**
2. **Generate campaign with AI**
3. **Task**
4. **Automation**
5. **Email**
6. **Landing page**
7. **Form**
8. **Ad**
9. **More assets ▸** → Blog, CTA, Event, SMS, Video, Website page

### Create a campaign dialog (after “Create campaign”)

Exact options:

1. **Start with AI** — “Describe your goals and AI builds a plan, assets, and automations”
2. **Start from scratch** — “Open a blank canvas”
3. **Upload documents** — “Use a brief, strategy doc, or deck to set up your campaign”
4. **Clone campaign** — “Copy an existing campaign and select which elements to carry over”
5. **Use a template** — “Pick a proven campaign framework”

Empty-state also exposes **Create campaign** + **Start with Breeze**.

### Start from scratch form fields

- Campaign name *  
- Segments (Choose an audience) + Edit segments  
- Campaign color  
- Campaign owner  
- Campaign start date / end date (MM/DD/YYYY)  
- Campaign audience  
- Campaign notes  
- Actions: Cancel | Back | Create campaign  
- Link: Edit this form  

---

## C) Campaigns table (Overview / `/studio/home/campaigns`)

### Views

- **All campaigns** (default)  
- **Starting this quarter**  
- **Recently created**  
- **Deleted**  
- **+ Add view (n/50)**  
- **All views**

### Toolbar

- **Folders**  
- **Campaign owner ▾** — Me; All deactivated and removed owners; named owners  
- **More ▾**  
- **Advanced filters** — panel: All filters / Filters / Edit filters / Add filter  
- Search: **Search campaigns**  
- **Actions ▾** — observed: **Export campaigns**, **Edit columns**

### Columns (live)

Campaign name · Running · Marketing channels · Automations · Contacts Influenced · Attributed Revenue (Linear) · Campaign owner · Updated At · Created on · Campaign notes · Campaign start date · Campaign end date · Insight status

### Row chrome (observed with 1 campaign)

Inline: **Analyze**, **Clone**  
Status example: **Planned**  
(Full ⋯ kebab not fully exposed in empty-ish UI; canvas-level actions list is richer — see §D/E.)

**Compare:** not observed in this account state.  
**Acceptance:** table chrome + filters/views/folders/export match HubSpot labels; data can be sparse.

Screenshot: `campaigns-manage-table.png`

---

## D) Campaign actions (workspace + record)

### Canvas header — Campaign actions ▾

- Switch to another campaign  
- Rename  
- View details  
- Clone  
- Manage tracking URLs  
- Delete campaign  

### Campaign record — More options ▾

- Switch campaigns · Clone · Rename campaign · Edit in Canvas · Edit properties · Manage access · Export · Delete  

Primary CTAs on record: **Edit in Canvas**, **Analyze campaign**

---

## E) Campaign workspace views

### Live HubSpot (Studio canvas)

URL pattern: `/marketing/{portal}/studio/{campaignId}/create`  
View switcher (`aria-label="Switch view"`):

- **Create** (canvas — React Flow; `data-test-id="reactflow-wrapper"`)  
- **Automate** (overflow under **1 more**)

Toolbar: Undo · Redo · Help · Settings · Search · **+ Add asset**  
Bottom tools: Move (Move / Hand tool) · Cursor mode · Sticky note · **Campaign Brief** · Comments · Tasks · Zoom · **Breeze Assistant**

### Campaign record page

URL: `/marketing/{portal}/campaigns/{id}/assets` (tabs change path)  
Tabs: **Assets** · **Automations** · **Tasks & Activity** · **Budget**  
Sidebar icons: Comments · Tasks · Calendar  

**Delta vs brief:** Live Studio does **not** expose a campaign-level switcher labeled Canvas | Calendar | Board | Table. Calendar is studio-level; Board/Table were **not found**. BizVoice still implements `?view=canvas|calendar|board|table` as a **parity-plus** workspace (aspirational / productized beyond current HubSpot Beta chrome).

Screenshot: `canvas-empty.png`

---

## F) Canvas — Add assets

Modal tabs: **All assets** | **New**

### All assets (associate existing) — type list (exact)

Ad campaigns · Ad groups · Ads · AEO Prompts · Blog posts · CTAs · CTAs (Legacy) · Forms · Knowledge base articles · Landing pages · Marketing Emails · SMS · Meetings · Social posts (From external source) · Social posts (From this HubSpot account) · Website pages · WhatsApp messages (Beta) · Documents · Files · Playbooks · Videos · Calls · Feedback surveys · Manually associated contacts · Manually associated deals · Marketing events · One-to-one emails · Scheduling Pages · Sequences · Tickets · Tracking URLs · Workflows · Contact segments (New) · External website pages · Case studies · Podcast episodes · Custom objects  

### New — groups + types

- **General marketing:** Marketing email · Ad campaign · CTA · External website page · Feedback survey · File · Form · Marketing Event · Marketing SMS · Podcast episode · Ticket · Video · WhatsApp message · Empty card · Sticky note  
- **Website:** Blog post · Knowledge base article · Landing page · Website page  
- **Sales:** Call · Document · Meeting · One-to-one email · Playbook · Scheduling Page · Sequence  
- **Social:** Social post (From external source) · Facebook / X / LinkedIn / Instagram / Reddit / TikTok Post  

Screenshot: `add-assets-new.png`

---

## G) Campaign Brief

Fields / sections:

- Context — Add sources · drag/drop upload  
- Goal — Primary goal  
- Audience — Target audience · Segments  
- Messaging — Brand identity · Personality · Tone  
- Additional details — Campaign period · Team owner · Notes  
- Actions: Cancel · **Generate assets** · Save changes  

Screenshot: `campaign-brief.png`

---

## H) Calendar (studio tab)

Views: **All calendar events** · **Campaign tasks** · **All campaigns** · **Marketing email** · Add view · All Views  
Controls: Filters · Clear filters · Today · Jump to date · **Month | Week | Day | List** · Options (Show weekends / Show all-day events)  

Screenshot: `calendar.png`

---

## I) Assets tab

Modes: **All assets** | **Single asset type (Beta)**  
Filters: **All statuses** · **All asset types** · **All campaigns** · **All owners** · Search assets  
Columns: Name · Asset Type · Status · Owner · Campaign · Performance · Updated  
Row actions observed: **Details** · **Add campaign**  

**Brands / bulk Clone|Archive:** not observed in this account’s Assets chrome (may exist in other portals / feature flags).

---

## J) Manage tab (not Approvals)

Subviews: **Tasks** | **Activity feed**  
Empty: “No tasks yet.” · **Create task**  

**Approvals (All / Pending / Assigned / Requested):** **not present** in live Marketing Studio Beta for this portal. Tracked as BizVoice P2 scaffold / future gap.

---

## K) Analyze

Filters: **Campaigns (n)** · **Date range** · More · **Advanced filters** · Clear all  

Sections / widgets observed:

- **Topline metrics** — Contacts Influenced · Attributed revenue (+ scrollable metrics)  
- Campaign goals table columns: Campaign · Date range · Goal name · Goal type · Goal progress · Contacts influenced · Attributed revenue · Contacts with attributed revenue · Contacts created · Total spend · ROI · Manually associated deals · Meetings associated · Event registrations associated  
- **Generate & convert contacts** — Contact conversion funnel · Email/Forms/Ads flow · Funnel · Journey · Edit attribution interactions  
- Assets / Interaction source contributing to pipeline  
- **Build awareness** — Campaign brand visibility · Campaign asset citations (AEO prompts) · Contacts influenced · by source  
- **Influence deals** — Deals summary · Attributed revenue by campaign  
- **Return on spend** — ROI over time · Attributed revenue vs. spend  
- **Asset performance**  

Attribution note for BizVoice: approximate **last-touch / linear** until full HubSpot models exist; document model in Analyze UI.

Screenshot: `analyze.png`

---

## L) Campaign agent / Generate with AI

Entry points:

- Create ▾ → **Generate campaign with AI**  
- Create dialog → **Start with AI**  
- Empty state → **Start with Breeze**  
- Canvas → **Breeze Assistant**  
- Brief → **Generate assets**  

Asset types AI can create: same universe as Add assets / New (email, pages, WhatsApp, social, etc.). **Never auto-publish** in BizVoice.

---

## BizVoice current vs missing

| Area | Current | Missing / gap |
|------|---------|----------------|
| Studio chrome | Thin `/app/marketing` (Studio / Campaigns / Insights) | HubSpot tabs; Create ▾; shared layout |
| Campaigns table | `/app/campaigns` WhatsApp master-detail | Views, folders, owner filter, advanced filters, export, Analyze/Clone row actions |
| Canvas | None (xyflow only in workflows) | Campaign canvas + assets + brief drawer |
| Board / Calendar / Table | None | Campaign workspace views + studio Calendar |
| Assets registry | None | Unified index + filters |
| Analyze | `/app/analytics` separate | Studio Analyze sections |
| Approvals | None | Not in live HubSpot Studio; optional BV scaffold |
| Brief / AI generate | None | Brief fields + generate draft |
| Model | campaigns + recipients | goal, audience, messaging, canvas_json, folders, assets, insights, approvals, events |

---

## HubSpot control → BizVoice mapping

| HubSpot control | BizVoice route | API / component |
|-----------------|----------------|-----------------|
| Overview | `/app/marketing` | `GET /v1/marketing/studio/overview` · Overview page |
| Campaigns table (`/studio/home/campaigns`) | `/app/marketing/campaigns` (+ redirect `/app/campaigns` → keep WhatsApp detail accessible) | Campaigns table · folders CRUD |
| Analyze | `/app/marketing/analyze` | `GET /v1/marketing/analyze` |
| Calendar | `/app/marketing/calendar` | FullCalendar + asset due/publish |
| Manage (Tasks) | `/app/marketing/manage` | Tasks scaffold / activity |
| Assets | `/app/marketing/assets` | CampaignAsset index |
| Create ▾ 5 campaign paths | CreateCampaignDialog | `POST /v1/campaigns`, clone, generate |
| Canvas Create view | `/app/marketing/campaigns/[id]?view=canvas` | `@xyflow/react` · `canvas_json` |
| Board / Calendar / Table (BV+) | `?view=board\|calendar\|table` | dnd-kit · FullCalendar · table |
| Brief | `/app/marketing/campaigns/[id]/brief` + drawer | brief fields on Campaign |
| Approvals (BV scaffold) | `/app/marketing/approvals` | CampaignApproval (P2) |
| WhatsApp run | Campaign detail / legacy `/app/campaigns` | Existing `/v1/campaigns/{id}/run` |

---

## Acceptance criteria (per control family)

1. **Studio tabs** match live HubSpot labels/order; Create ▾ opens menu with campaign + asset entries.  
2. **Campaigns table** shows search, owner filter, advanced-filters scaffold, custom views scaffold, Folders CRUD, row Open canvas / Analyze / Clone / Delete / Move to folder.  
3. **Create campaign** dialog exposes all 5 paths (AI/template/upload may create drafts).  
4. **Canvas** add/connect/save assets; brief drawer persists; WhatsApp asset type first-class.  
5. **Board / Calendar / Table** switch works on campaign workspace.  
6. **Assets + Analyze** render real data or honest empty states.  
7. Existing WhatsApp dry/live run still works.  
8. Desktop + mobile usable; this doc updated when gaps close.

---

## Implementation priority (this delivery)

- **P0:** Studio chrome + Campaigns manage table + Create ▾ + Canvas MVP + additive APIs  
- **P1:** Board / Calendar / Table + Overview insights + Assets index  
- **P2:** Analyze charts + Campaign agent + Approvals scaffold  
- **P3:** GrapesJS/MJML, comments, AEO  

---

## OSS libraries

| Lib | Role | Status |
|-----|------|--------|
| `@xyflow/react` | Canvas | Already in repo; reuse workflows patterns |
| `elkjs` / dagre | Auto-layout | Add when wiring layout |
| `@dnd-kit/core` | Board | Add for P1 board |
| `@fullcalendar/react` (+ daygrid/timegrid/interaction) | Calendar | Add for P1 |
| `@tanstack/react-table` | Tables/filters | Add for manage/assets |
| `recharts` | Analyze charts | Add for P2 / light P1 |
| TipTap / GrapesJS / MJML | Brief / email builder | Deferred P2–P3 |

---

## Remaining gaps after this iteration

### Shipped in this pass
- [x] Live HubSpot audit + screenshots
- [x] Studio chrome tabs matching HubSpot order
- [x] `/app/marketing/campaigns` manage table + Create ▾ 5 paths
- [x] Canvas MVP (`@xyflow/react`) + brief drawer/page
- [x] Board / Calendar / Table campaign workspace views
- [x] Overview / Analyze / Calendar / Manage / Assets / Approvals scaffold
- [x] Additive models + `/v1/marketing/*` APIs + migration `0048_marketing_studio_parity`
- [x] WhatsApp run path preserved at `/app/campaigns`

### Still open
- [ ] Apply migration on live DB (`ALEMBIC_ALLOW_LIVE=1` after backup, or disposable DB on :5433)
- [ ] Board true drag-drop with `@dnd-kit` droppables (stage select works now)
- [ ] Advanced filters / saved views persistence
- [ ] Compare campaigns; Brands filter; bulk Clone/Archive on Assets
- [ ] Full Campaign agent (LLM) beyond scaffold generate
- [ ] GrapesJS/MJML email builder; TipTap brief editor; doc→brief ingest
- [ ] Real attribution events pipeline + CRM deal influence wiring
- [ ] Approvals request UX from asset publish (API exists)

Live HubSpot deltas (no Approvals tab; no Board/Table view switcher; Manage≠Campaigns) remain documented above so BizVoice does not invent HubSpot chrome.

### OSS libs added
- `@dnd-kit/core`, `@dnd-kit/sortable`, `@dnd-kit/utilities` (installed; board uses stage select for P0, dnd next)
- `@tanstack/react-table` (installed; manage table uses lightweight HTML table for P0)
- `recharts` (Analyze asset performance chart)
- `@fullcalendar/*` installed but **paused** due to v6/v7 plugin mismatch — P0 calendar uses `SimpleMonthCalendar`
- `@xyflow/react` (already present; Campaign canvas)
