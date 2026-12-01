# Automation Overview Parity — HubSpot → BizVoice

**Audit source:** Live HubSpot portal `248116298` (Marketing Hub Professional trial) on 2026-12-01  
**URLs audited:**
- `https://app-na2.hubspot.com/automation/248116298/overview`
- `https://app-na2.hubspot.com/workflows/248116298/view/default`
- KB: Understand automation overview / Organize workflows / Analyze / Health

---

## 1) Inventory — exact HubSpot labels

### 1.1 Sidebar + top tabs

| Control | Exact label |
|---|---|
| Sidebar pin / hub item | **Automation Overview** |
| Page title | **Automation** |
| Tab | **Overview** |
| Tab | **Workflows** |
| Tab | **Analyze** |
| Tab | **Health** |
| Narrow viewport collapse | **More ▾** (holds Analyze / Health) |

Header secondary actions (Overview + Workflows):
- **Review automation issues** → Health / issues queue
- **Edit Properties** (Overview only — CRM property automation settings)
- **Create workflow ▾**

### 1.2 Create workflow ▾ (live dropdown)

1. **With new builder** (badge: **New**)
2. **From scratch**
3. **From template**
4. **With AI**

### 1.3 Overview — “What do you want to automate?”

- Section title: **What do you want to automate?**
- Badge: **AI**
- Text field placeholder: **When an event happens, do an action**
- Helper (KB): recommend **When [this happens], then [do this]**
- Suggested prompts section (KB): **Prompts for you based on your portal activity** — chip click fills field
- Primary submit: paper-plane / create (opens Breeze Assistant panel)
- Panel CTA (KB): **View [automation]** → editor with draft

Adjacent cards on Overview (live):
- **Automation issues to review** — label **TOTAL**, count link
- **Pick up where you left off** — recent drafts carousel, status **Off**, **View all**

### 1.4 Overview — “Discover more automations”

- Section: **Discover more automations**
- Footer link: **View all templates**
- Per card CTAs seen live:
  - **View automated setting** (pipeline / lifecycle style settings)
  - **Create workflow** (template-style recommendations)
  - Dismiss **X**
- Example card titles (live):
  - Automate contact lifecycle stages
  - Automate lead pipelines
  - Automate deal pipelines
  - Automate quote approvals
  - Automate prospecting agent enrollment
  - Automate sequence enrollment
  - Automate ticket pipelines
  - Automate contact deletion
  - Send an email series when a form is submitted
  - Tell contact owners when leads interact with your website
  - Tell team members when a form is submitted
  - Assign new web leads to contact owners

### 1.5 Overview — “Monitor automations”

Live section title: **Monitor automations** (KB still says “Monitor performance”)

**Automations by object** counts (clickable):
| Source | Live label |
|---|---|
| Workflows | Workflows |
| Sequences | Sequences |
| Journeys | Journeys |
| Chatflows | Chatflows |
| Contact lifecycles | Contact lifecycles |
| Other | Other |

Also:
- **Workflow enrollments** — chart (last 6 months by month per KB)
- **Most used workflow actions** — chart (KB: Action usage across workflows)
- KB also lists **Discover apps to automate** (not prominent on this trial account)
- **Learn more about automating in HubSpot** → **View all academy videos**

### 1.6 Workflows index

**Views / tabs (live):**
- **All workflows** (count)
- **Deleted**
- **Unused** (count)
- **Needs review** (KB; not shown when count = 0)
- **+ Add view (3/50)**
- **All views**
- **Folders** (button / tab)

**Toolbar:**
- Search placeholder: **Search workflows**
- Filters: **On or Off**, **Object Type**, **Created by**, **Folder**, **Created in**, **Action type**
- **Add quick filter**
- **Advanced filters**
- **Set as default view**
- **Actions** (table actions / Edit columns)

**On or Off options (live):**
- All Statuses
- On
- Off

**Row actions (live + KB):**
- **Edit workflow**
- **Clone**
- **More ▾** → View details, View connections, Assign to team, Assign brand, Move to folder, Delete, Edit campaign

**Banner:** Create workflows in the new builder in Agent Hub → **Open Agent Hub**

### 1.7 Create flows

**From scratch (KB):** choose enrollment style (manual / frequency / trigger criteria) → object type → canvas.

**From template (KB):** library with search, Filters (Hub plan / Objective), Sort (Relevance | Alphabetical | Newest | Most popular), detail Overview / Details / Legal, **Use template**.

### 1.8 Analyze tab (KB)

Filters:
- **Compare** → Compare groups of workflows | Compare workflows
- Groups: Deleted, Needs review, Unused, All workflows
- Date range: this week, this month, last 30 days, last month, this quarter, this year, custom
- Comparing the past two: Weeks / Months / Quarters
- **Clear filters**

Reports:
- Top two: enrollment summaries
- Next two: enrollment over time (data frequency)
- Last two: opportunities to automate / create more workflows

### 1.9 Health tab (KB + Overview CTA)

- Header CTA: **Review automation issues**
- Reports:
  - **Workflows needing review**
  - **Unused workflows**
  - **Opportunities to review workflows with issues** → **Needs review**
  - **Opportunities to delete unused workflows** → **Unused**
- Issue queue (field notes): Needs review / Already reviewed; priority; last occurrence

### 1.10 Workflow details (KB)

- Performance / metrics
- **Action logs** (~90 days retention target)
- **Enrollment history** (~6 months)
- Filters: date, event, revision, action
- On/Off + enrollment settings entry points

### 1.11 Empty / low-data copy (captured)

| Surface | Copy |
|---|---|
| Issues card | TOTAL **0** |
| Enrollments chart | empty months when no runs |
| Discover | still shows setting/template cards even with 0 workflows |
| Workflows trial tip | “Breeze Assistant can help you get started” |
| Unused definition | Off **OR** no actions in last 90 days |
| Needs review | errors in last 7 days |

---

## 2) BizVoice current vs missing

| Area | Before | Gap |
|---|---|---|
| Tabs | Overview + Workflows only | Analyze, Health missing |
| Header Create ▾ | “Manage workflows” link | From scratch / From template / With AI |
| AI prompt block | Crude quick-create form | HubSpot-style prompt + suggested prompts + panel |
| Discover | Sales attention list | Recommendation cards + Try this + Dismiss + View all templates |
| Monitor | Total/Active/Draft counters | By-source counts, enrollments 6mo, action usage, apps |
| Workflows chrome | Orphan `PageHeader` | Must share Automation hub tabs/actions |
| Workflows views | Flat list | All / Needs review / Unused / Deleted |
| Filters | None | On/Off, Type, Creator, Folder, Created in, Action type, search |
| Folders | None | Create / list / move |
| Row ⋯ | Link only | Edit, Clone, Turn on/off, Move, Details, Delete |
| Templates UX | `workflowTemplates.ts` only | Library page search/filter/sort/detail |
| Details logs | Runs list exists | Filters + retention framing |
| Sidebar Automations | Workflows only; Overview under Breeze | Overview + Workflows (+ Analyze/Health) under Automations |

---

## 3) Acceptance criteria (per control)

### P0 — Shell
- [ ] Shared tabs Overview | Workflows | Analyze | Health on `/app/automation*`, `/app/workflows*`
- [ ] Create workflow ▾: From scratch | From template | With AI
- [ ] From scratch → blank canvas editor (`/app/workflows/[id]`)
- [ ] From template → `/app/automation/templates`
- [ ] With AI focuses Overview prompt / opens generate panel
- [ ] Review automation issues → `/app/automation/health`

### P0 — Overview content
- [ ] AI prompt section with HubSpot-like placeholder + Create automation
- [ ] Suggested portal-activity prompts fill the field
- [ ] Generate creates draft workflow and offers View → editor
- [ ] Discover cards with Try this / Create + Dismiss + View all templates
- [ ] Monitor: by-source counts, enrollments series, action usage, apps → integrations
- [ ] Pick up where you left off (recent drafts)

### P1 — Workflows index
- [ ] Subviews All / Needs review / Unused / Deleted
- [ ] Search name+description
- [ ] Filters: On or Off, Object Type (from trigger), Action type, Folder
- [ ] Folders create/list/move (DB-backed)
- [ ] Row: Edit, Clone, Turn on/off, Delete, Details
- [ ] Needs review = failed runs in 7 days; Unused = off OR no runs 90 days

### P1 — Analyze / Health
- [ ] Analyze: enrollment totals + series + opportunity cards
- [ ] Health: issues list, unused list, deep-links to fix / turn off

### P2 — Templates + details
- [ ] Template library search / objective filter / sort
- [ ] Template detail Overview/Details + Use template
- [ ] Workflow details action logs + enrollment history filters

### P3 — Polish
- [ ] Academy/help links
- [ ] Dismissed recommendations persistence
- [ ] Permissions gating
- [ ] Sidebar Automations hub secondary items

---

## 4) Mapping table

| HubSpot control | BizVoice route / API / component |
|---|---|
| Automations > Overview | `/app/automation` + `AutomationShell` |
| Tab Workflows | `/app/workflows` + same shell |
| Tab Analyze | `/app/automation/analyze` |
| Tab Health | `/app/automation/health` |
| Create ▾ From scratch | `CreateWorkflowWizard` (enrollment + object) → configured trigger canvas |
| Create ▾ From template | `/app/automation/templates` + `workflowTemplates.ts` |
| Create ▾ With AI | Overview prompt → `POST /v1/automation/generate` (intent recipes + graph) → When/Then panel → editor |
| Review automation issues | `/app/automation/health` |
| AI prompt / suggested prompts | Overview + overview API `ai_prompts` |
| Discover cards / dismiss | Overview + `POST /v1/automation/recommendations/{id}/dismiss` |
| View all templates | `/app/automation/templates` |
| Automations by object | overview `sources[]` |
| Workflow enrollments | overview `enrollments_by_month` from `WorkflowRun` |
| Most used actions | overview `action_usage` from definitions |
| Apps to automate | overview `apps[]` → `/app/integrations` |
| All / Needs review / Unused / Deleted | workflows list `?view=` |
| Filters / search | `GET /v1/workflows` query params |
| Folders | `workflow_folders` CRUD |
| Clone | `POST /v1/workflows/{id}/clone` |
| Soft delete / restore | `DELETE` + `POST .../restore` + `soft_deleted_at` |
| Analyze widgets | `GET /v1/automation/analyze` |
| Health widgets | `GET /v1/automation/health` |
| Agent Hub Create → Workflow | keep `/app/workflows?create=1` |
| Open in workflow editor | keep `/app/workflows/[id]` |

---

## 5) Screenshot notes (live states)

Captured during audit:
1. Overview populated — AI card, issues TOTAL 0, recent Off drafts, Discover heading, Create ▾ open
2. Create ▾ open — With new builder / From scratch / From template / With AI
3. Workflows index — All workflows / Deleted / Unused, filter chips, Search workflows, row Edit/Clone/More
4. On or Off open — All Statuses / On / Off

Deferred live capture (SPA load / intercept): Analyze dense widgets, Health report charts, row More full menu — supplemented from official KB labels above.

---

## 6) Implementation status

| Priority | Status |
|---|---|
| P0 shell + Overview + Create ▾ + APIs | **Done** |
| P1 Workflows index + Analyze/Health | **Done** (core filters/folders/clone/soft-delete) |
| P2 Template library + details logs | **Partial** — `/app/automation/templates` search/filter/sort/detail + Use template |
| P3 polish | Deferred |

### Shipped artifacts
- `BizVoice/AUTOMATION_OVERVIEW_PARITY.md` (this file)
- `components/automation/AutomationShell.tsx` — shared tabs + Create ▾
- `/app/automation`, `/analyze`, `/health`, `/templates`
- `/app/workflows` under Automation chrome
- APIs: `GET/POST /v1/automation/*`, folders/clone/soft-delete on workflows
- Migration `0047_automation_overview_parity`
- Sidebar Automations hub: Overview, Workflows, Analyze, Health

### Create-flow acceptance (implemented)
- [x] From scratch wizard: Manual | Schedule | Filter criteria → object → configured trigger canvas (no junk Follow-up / empty-flow log)
- [x] AI generate: intent recipes, clean name, `crm.assign_owner` for assign prompts, delay `amount`/`unit`, persisted `definition.graph`
- [x] AI assistant (Breeze-style): gap-only clarify → **proposal** (numbered plan) → **Approve and build** / Refine → draft created only on approve
- [x] After build: hyperlinked draft name opens canvas; publish Yes / Not yet; AI badge on Agent Hub Workflows
- [x] Clarify uses live portal context (default owner, unowned contact count, existing assign_owner routing) — questions only when gaps exist
- [x] Publish blocked until at least one real action exists
- [x] Agent Hub `?create=1` → contact.created configured draft; `?create=blank` opens wizard

### Remaining (P2/P3)
- Full template Legal tab + “Most popular” sort data
- Advanced AND/OR filter builder + saved views + Edit columns
- Brands / Teams / Creator user filter (needs user attribution on workflows)
- Enrollment history / action log filter UX on workflow details
- Academy video strip
- Permissions UI gating beyond existing RBAC
- “With new builder” as separate Create ▾ item → Agent Hub
- Edit Properties CRM automation settings surface
- True schedule/frequency trigger type (schedule enrollment currently maps to manual)
