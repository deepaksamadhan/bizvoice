# HubSpot Agent Hub → BizVoice Parity

Live audit source: HubSpot portal `248116298` (na2), browsed 2026-05-01  
URLs: `/agent-hub/.../manage-agents/*`, `/automation/.../agent/{id}`, `/agent-inbox/{portal}`, Marketplace Agents tab.

Design rule for BizVoice: match HubSpot IA/UX labels and control structure; render with BizVoice tokens (`HubShell`, `StatusPill`, `primary` buttons). Do not invent a new design system.

---

## 1) Inventory — exact HubSpot labels

### 1.1 Header

| Control | Exact labels / options |
|---|---|
| Secondary CTA | **Agent Inbox** (`Open agent inbox`) |
| Primary CTA | **Create** ▾ |
| Create ▾ items | **Workflow** — “Runs the steps you define. Predictable and repeatable.” · **Agent** — “Figures out the steps on its own. Adapts as it goes.” |

### 1.2 Tabs

**Overview** · **Agents** · **Workflows** · **Needs attention** · **Context**  
(Narrow viewport collapses trailing tabs into **More** ▾.)  
Agent Inbox is a separate top action (also reachable as its own app surface).

### 1.3 Overview (Intro)

| Surface | Exact labels |
|---|---|
| Hero | **Run your AI team by outcome** · “Data from the last 30 days” |
| Outcome cards | **Build demand** / Increase brand visibility · **Win deals** · **Delight customers** · **Scale growth** |
| Per card | **Manage featured agents** |
| Featured agents (examples) | Nurture agent · Campaign agent · Content creation · Prospecting agent · Deal progression · Customer agent · Knowledge base agent · Data agent · Revenue agent |
| Per agent | Metric chip (e.g. `20% CTR`) · **About this agent** (i) · status chip **Connected** when linked |
| CTA semantics (docs + landings) | Inactive → **Activate** · Active → **Manage** |
| Suggestions | **Use an automation built from your account data** · cards labeled **Workflow** |

### 1.4 Agents

| Control | Exact labels / options |
|---|---|
| Sub-views | **All agents** · **Created by me** · **Recently deleted** · **+ Add view (n/50)** · **All views** · Folders |
| Filters | **Status** ▾ · **More** ▾ · **Advanced filters** |
| Status ▾ | **Published** · **Unpublished** · **Unassigned** |
| Search | **Search agents** |
| Columns | **Name** · **Status** · **Created by** · **Updated On** · **Health** · **Total Runs/Month** · **Last Run** · **Credits/Month** |
| Row actions | **Edit** · **More** ▾ |
| More ▾ | **Run** · **Clone** · **Open run history** · **View performance** · **Delete** |
| Empty / marketplace | Marketplace install via Agent Marketplace / Activate-Open landings |

### 1.5 Agent Builder (create + edit)

| Control | Exact labels / options |
|---|---|
| Chrome | **Exit** · **Edit** / **Test** · **Unpublished** / Published · **Publish** · Undo · Redo · **Version history** · **Saved** |
| Access / limits | **Only admins can run** · **Add run limit** · **No reports** · **Set permissions** |
| Access panel options (docs) | Owners and super admins can edit and run · Owners and super admins can edit, everyone can run · Everyone can edit and run · Custom team and user access |
| **Run from** | **Inbox** · **Breeze Assistant** · **Automate** · **CRM cards** |
| Sections | **Actions** · **Context** · **Inputs** · **Instructions** (Role / Goal / Method / Desired Output) |
| **+ Add action** panel tabs | **HubSpot** · **Default** · **Connectors Beta** |
| Types ▾ | **Generate** · **Get Data** · **Utilities** · **Take Action** |
| HubSpot action groups (sampled) | Generate: Analyze file and generate tags, Create a form, Create blog post, Create video clips, Generate alternative content title · Get data: Analyze keyword using SemRush, Find videos to clip, Get eCommerce knowledge base context, Get eCommerce metrics, Get information about a portal · Take action: Discover companies using firmographic data, Update HubSpot form style |
| Default actions (docs) | Browse the web · Read your HubSpot CRM records · Write to your HubSpot CRM records |
| Approval chip | **Approval required** on write actions |
| **+ Add context** tabs | **Custom** · **Default** · **Integrations** |
| Custom | **Custom Knowledge Vaults** · **Create** · empty: “No knowledge vaults found” / “Create a Knowledge Vault to add it here.” · Search: “Search by vault name or description” |
| Default Knowledge Vaults | **Brand Kits** · **Ideal Customer Profiles** · **Products and Services** · **Sales Methodology** · **Email Personality** · **Custom Company Context** |
| **+ Add input** · Input type ▾ | Call · Campaign · Company · Contact · Deal · Meeting · Marketing event · Segment · Note · Task · Ticket · User · Custom input |
| Test | Free tests · estimated credits · run history |
| Breeze side panel | Ask Breeze Assistant or @ mention · New chat / Chats / Artifacts / Projects / Memories / Prompts |

### 1.6 Workflows (docs + Account UI)

| Control | Exact labels |
|---|---|
| Entry | Create ▾ → **Workflow** · Workflows tab |
| Add panel tabs | **Popular** · **HubSpot** · **AI** · **Apps** |
| Quick-add | **Action** · **Branch** · **Delay** |
| AI / agentic | **Add an agentic step** · select existing agent · **Create new agent** · “Describe what this agent does” · **Create agent** |
| Lifecycle | Save draft · **Publish changes** · Unpublish · Duplicate / Rename / Delete |

> Note: In this trial portal, `/manage-agents/workflows` soft-redirected to Overview; inventory for the canvas is completed from HubSpot knowledge docs + Create flow entry.

### 1.7 Needs attention

| Control | Exact labels |
|---|---|
| Summary chips | **APPROVALS** · **ISSUES** · **HIGH SEVERITY** · **MEDIUM SEVERITY** · **RESOLVED** |
| View tabs | **Approvals (n)** · **Issues (n)** · **All** |
| Filters | **Reset filters** · **Severity** · Sort by |
| Empty | “No issues currently need review.” |

### 1.8 Context

| Control | Exact labels |
|---|---|
| Left nav | **Summary** · **Business** · **Customers** · **Team & process** · **Personal** · **Custom** · **External tools** · **Recommendations** · **All activity** · **Context vaults** |
| Search | **Find a context item** |
| Summary | **Context summary** · Context coverage % · Business knowledge · Customer knowledge · Knowledge about you · Custom context · **Why coverage matters** · **Add custom context** |
| Actions | **Manage** · **Import now** · **Upload file(s)** · **Write free-form text** · **View custom context** · Learn more about context |

### 1.9 Agent Inbox

| Control | Exact labels / options |
|---|---|
| Header | **Agent Inbox** · breadcrumb Agent Hub > Agent Inbox · **Run Agents** ▾ |
| Run Agents ▾ | Search agents… · **Your Agents** · **More Agents** → **Browse the marketplace** |
| Filters ▾ | Search · **Unread messages** · **Status** · **Agents** · **Source** · **Owners** · **Clear** · **Apply** |
| Status options | **Needs Approval** · **Completed** · **Running** · **Failed** · **Waiting...** · **Cancelled** |
| Owners (docs) | All agent runs · Shared with me · Me |
| Source (docs) | Breeze Studio / Automation (and similar trigger sources) |
| Empty | **Welcome to your Agent Inbox** · “Your agent runs and their results will show up here…” · “No agent executions found.” |
| Detail (docs + product) | Run title · source · status · user · estimated credits · **Output** ▾ (Readable / Text Output) · thinking steps · sources · refine chat · ⋯ **Export** / **Share** / **Rename** |

### 1.10 Agent Marketplace

| Control | Exact labels |
|---|---|
| Marketplace chrome | Home · **Apps** · **Agents** · **Workflows** · **Templates** · Solutions Partners |
| Listing sections (sampled) | Getting attention today · New arrivals · Optimize your pipeline strategy · Suggestions from how you’re using HubSpot · Based on your recent Marketplace activity · Most popular · Explore all apps |
| Actions | Add / Open / Get started / Explore more apps |

---

## 2) BizVoice current vs missing

| Surface | BizVoice today | Gap |
|---|---|---|
| Header Create ▾ | Workflow / From template / Agent / Campaign agent | Extra items vs HubSpot’s 2-item Create; copy partially aligned |
| Tabs | Overview, Agents, Workflows, Needs attention, Context, **Agent Inbox as tab** | HubSpot keeps Inbox as header button; BV also tabs it (acceptable dual entry) |
| Overview | Outcome cards, metrics, suggestions, i tooltips | Missing explicit **Activate** / **Manage** buttons on featured rows |
| Agents | All / Created by me / Recently inactive / Marketplace; Status; Search; Edit+Test | Missing Recently deleted, Health/Credits columns, row **More** (Run/Clone/History/Performance/Delete), Unassigned status |
| Builder | Instructions + prompt()-based Add action/context/input; stub permissions | Missing HubSpot/Default/Connectors panels, Types ▾, Default vaults list, Input type ▾, Run from toggles, access panel |
| Workflows hub | Name/trigger create + list + Open canvas | Missing Popular/HubSpot/AI/Apps add panel, quick-add Branch/Delay, **Add an agentic step** / inline create agent |
| Needs attention | Chips + Resolve/Dismiss | Filter param mismatch (`approval` vs `approvals`); severity sort polish |
| Context | Summary / Business / Knowledge / Recommendations only | Missing Customers, Team & process, Personal, Custom, External tools, All activity, Context vaults CRUD UI |
| Agent Inbox | Status chips + Approve/Reject drafts | Missing Run Agents ▾, Filters ▾ (Unread/Status/Agents/Source/Owners), split-pane run console, Output ▾, thinking steps, Export/Share/Rename |
| Marketplace | In-hub tab + landings Activate/Deactivate | Missing Explore-all listing sections polish |
| Executions wiring | Test creates `AgentExecution`; simulated tests skip inbox | Need inbox **Run** → execution + inbox item; filters over execution statuses; approvals → attention |

---

## 3) Acceptance criteria per control

### P0

| Control | Pass when |
|---|---|
| Inbox **Run Agents** ▾ | Lists hub agents; selecting one opens run inputs and creates an execution; includes **Browse the marketplace** |
| Inbox **Filters** ▾ | Unread + Status (Needs Approval / Completed / Running / Failed / Waiting… / Cancelled) + Agents + Source + Owners; Clear/Apply |
| Inbox split pane | Left run list, right detail with status, source, output, thinking steps, sources, refine chat stub, ⋯ menu (Rename/Share/Export—Export PDF may defer) |
| Builder **Add action** | Side panel with HubSpot / Default / Connectors; Types ▾ Generate/Get Data/Utilities/Take Action; selecting adds chip; Approval required on write |
| Builder **Add context** | Custom / Default / Integrations; Default vaults checklist (Brand Kits, ICPs, …) |
| Builder **Add input** | Input type ▾ with CRM + Custom input options; Label field |
| Builder **Run from** | Toggles for Inbox / Breeze Assistant / Automate / CRM cards persisted on plan |
| Executions / approvals | Run from inbox writes `AgentExecution` + `AgentInboxItem`; approval-gated actions surface in Needs attention / inbox Needs Approval |

### P1

| Control | Pass when |
|---|---|
| Context nav | All 10 HubSpot sections present; vaults list CRUD (create/rename/delete) over knowledge sources; Brand/ICP editors or clear links |
| Agent health / credits | Agents table shows Health + Credits/Month columns (even if heuristic) |
| Permissions / access | Set permissions + Only admins can run open panels with HubSpot option labels (persisted in tools_json) |
| Overview Activate/Manage | Featured rows show Activate or Manage based on install status |
| Workflows agentic step | Workflows hub exposes Add AI / agentic step → pick or create agent |

### P2

| Control | Pass when |
|---|---|
| Create ▾ | Exactly Workflow + Agent (marketplace discoverability elsewhere) |
| Marketplace explore | Sectioned listing + Add/Open parity |
| Agents Recently deleted | Soft-delete view + Restore |
| AEO | Marketplace featured + activate + landing |

### P3

| Control | Pass when |
|---|---|
| Export PDF | Real PDF of run output (`GET .../export`) |
| Share visibility | Shared with me / owners filter + visibility / shared_with_user_ids |
| Run limits | Monthly run caps enforced (429) + only-admins (403) |

---

## 4) Implementation status (this pass)

### Shipped (P0 + P1 + P2 + P3)

| Area | Done |
|---|---|
| Inbox run console | **Run Agents** ▾, **Filters** ▾ (Unread/Status/Agents/Source/Owners), split pane, Output Readable/Text, thinking steps, sources, refine stub, ⋯ Rename/Share/Export PDF |
| Executions API | `GET /executions` (owner=me\|shared\|all), `POST /agents/{id}/run`, `PATCH /executions/{id}` visibility + shared_with_*, `GET .../export?format=pdf\|txt` |
| Builder panels | Add action (HubSpot/Default/Connectors + Types), Add context, Add input, Run from, permissions (`only_admins_can_run`, `run_limit`) |
| Create ▾ | Workflow + Agent (+ Browse marketplace secondary) |
| Overview | **Activate** / **Manage**; AEO featured when marketplace present |
| Agents table | Health + Credits/Month from live rollups; More ▾ Run/Clone/History/Performance/Delete; **Recently deleted** + Restore |
| Context | Full left-nav; Brand kit + ICP editors; vaults CRUD; External tools connectors catalog (MCP connect stub) |
| Marketplace | Sectioned explore + AEO featured landing + activate |
| Workflows | Agentic step panel creates workflow with agent node → `/app/workflows/{id}` |
| Version history | Agent builder Version history drawer (save / list versions) |
| Run limits | Monthly `run_limit` enforced with HTTP 429; only-admins gate with 403 |

### Remaining / deferred

| Item | Status |
|---|---|
| Live MCP OAuth installs | Catalog + Connect stubs only; real OAuth stays Integrations follow-up |
| Full HubSpot workflow canvas IA inside Agent Hub | Agentic step ships; Popular/HubSpot/AI/Apps canvas remains `/app/workflows` |
| Multi-user share picker ACL | Visibility + `shared_with_user_ids` + Shared with me filter shipped; rich teammate picker deferred |

---

## 5) Deferred (explicit)

| HubSpot control | Status |
|---|---|
| Connectors Beta MCP live installs | Catalog + Connect stubs; OAuth wiring deferred to Integrations |
| Full Agent Hub workflow canvas (Popular/HubSpot/AI/Apps) | Agentic step creates real workflow; canvas stays `/app/workflows` |
| Teammate share picker UI | ACL fields + Shared with me filter live; picker UX deferred |
