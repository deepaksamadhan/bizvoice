# Prospecting Workspace Parity — Live HubSpot Audit

**Audit source:** https://app-na2.hubspot.com/prospecting/248116298 (portal `248116298`, workspace “Sales | Techies Flock”)  
**Audited:** 2026-12-01 (session authenticated)  
**HubSpot surface:** Updated Sales Workspace (Suggested tasks; drag-reorder Summary cards; CRM task queues)

Screenshots captured during audit live under the Cursor screenshots temp folder for this session (`page-2026-12-01T10-*.png`). Key frames: Summary, Tasks, Schedule iframe, Sequences create/editor, Companies, Dashboard, Target Accounts, Start All associate modal.

---

## A) Top tabs (exact labels)

| Label | Live URL / behavior | Notes |
| --- | --- | --- |
| **Summary** | `/prospecting/{id}/` | Default; current |
| **Companies** | `/prospecting/{id}/objects/0-2` | Object index inside workspace |
| **Deals** | `/prospecting/{id}/objects/0-3` | Object index inside workspace |
| **Tasks** | `/prospecting/{id}/tasks` | Full tasks app |
| **Schedule** | `/prospecting/{id}/schedule` | Content in iframe `schedule-workspace-iframe/{id}` |
| **Dashboard** | `/prospecting/{id}/dashboards` | Empty → **Add dashboard** |
| **More ▾** | Overflow for above when narrow | Live overflow listed Tasks / Schedule / Dashboard — **not** Leads/Feed/Insights |
| **Leads** | *Not present* on this portal’s tab bar | Docs: Super Admin can enable record tabs; this account has no Leads tab |
| **Feed / Insights** | **Not** top tabs | Live as **Summary right-panel tabs**: Schedule \| Insights \| Feed |

**Global chrome (relevant):** Create new ▾ (Contact, Company, Deal, Ticket, Task), **Calling** / **Calls**, Breeze Assistant, stopwatch badge **13** (trial days left in this account — not queue depth).

---

## B) Summary cards (exact)

Cards are **drag-reorderable** (a11y: “Press tab… drag…”) and **collapsible** via card title chevron.

### 1. Tasks
- Filters (segmented): **All tasks** · **Due today** · **Overdue** · **Due tomorrow**
- CTAs: **Create task** · **Start tasks** (when tasks exist) · **View all** / **Manage tasks** (empty due-today)
- Category count tiles (clickable → queue): **All tasks**, **High priority**, **To-dos**, **Calls**, **Emails**, **LinkedIn**
- Empty due-today copy: “You're all caught up on tasks due today.” / empty shell: “Keep track of your to-do list in HubSpot.”
- Live after creating Call task: All tasks **1**, Calls **1**

### 2. Outreach activities
- Empty: “Automate outreach with your contacts.”
- CTA: **Manage sequences** → `/sequences/{id}`
- (When enrolled: docs/product: Step X carousel + All tasks — not populated in this trial)

### 3. Suggested tasks (N)
- Copy: “You're all caught up on your suggested tasks.” / “Recommended actions based on your recent activity to boost pipeline and close faster.”
- CTA: **View other tasks**
- Renamed from Guided Actions in updated workspace; **not configurable** (per HubSpot switching guide)

### 4. Follow up on meetings (N)
- Copy: “You're all caught up on meetings.” / “Take immediate follow-up actions after meetings to secure opportunities.”
- CTA: **View schedule**

### 5. Recently stalled Deals (N)
- Copy: stalled in past **14 days**
- CTA: **View deals**

### Right panel (Summary)
- Tabs: **Schedule** | **Insights** | **Feed**
- **Schedule:** “Today, December 1”, prev/next, day events (e.g. Coursera learning time)
- **Insights:** Revenue attainment / Sales Pipeline / This month; CLOSED WON; ATTAINMENT; Meetings delivered; Pipeline created; Your activities this week — Calls made, Calls connected
- **Feed:** timeline of activities (filters documented below; empty/light in trial)

---

## C) Guided / suggested action types

- Product name live: **Suggested tasks** (not “Guided actions”)
- Empty state only in this account — no live type list or ⋯ feedback menu samples
- Docs + migration guide: recommendations expire when stale; feedback/config removed in new workspace
- BizVoice should still support complete / dismiss / feedback APIs for parity with older guided-actions UX and Agent Hub hooks

---

## D) Prospecting queue / guided execution

**Entry points:** Summary **Start tasks**, category count clicks, Tasks tab **Start All**, sequence step / suggested task clicks.

**Observed (Start All on unassociated Call task):**
- Interstitial modal: **Associate task with a record**
- Copy: “The next task … isn't associated with a supported record yet. Complete this task below or return to tasks.”
- Controls: Associate with records picker (Selected / Calls / Campaigns / Carts / **Companies** / Contacts / Contracts / Deals / Marketing events / Meetings / Orders / Tickets), **Add associations**, **Mark complete**, **Return to tasks**

**From HubSpot KB (queue / guided execution) — target UX when associated:**
- 3 panes: Queue | Activity | Record preview
- Left filters ▾ for tasks / guided / sequence / step
- **Auto-open action** (email composer / dialer)
- Complete, Edit, Delete, bulk Select action ▾
- Follow-up task prompt on complete

---

## E) Tasks tab

- Sidebar views: **Due today**, **Overdue**, **Upcoming**, **Most engaged**, **Completed**, **All**
- **Create view**, **Saved views**
- **Create Task**, **Start All**, **Save view**, **Edit columns**
- Filters: **Company**, **Task type**, **Due date**, **Priority**, **Queue**, **Advanced filters**
- Task type options: **Call**, **Email**, **Sales Navigator - Connection Request**, **Sales Navigator - InMail**, **To Do**, **Unassigned**
- List/board toggle (list pressed by default)
- Columns observed: Status, Task Title, Associated Contact, Associated Company, Task Type, Due date
- Create task fields: Task Title, Task Type, Priority, Associate with records, Assigned to, Queue, Due date, time, Set to repeat, Reminder, Notes; **Create** / **Create and add another** / **Cancel**

---

## F) Schedule (iframe)

- Left: **Upcoming meetings (N)**, **Past meetings (N)** (docs also mention Follow-up opportunities — 7-day window; live label here was Past meetings)
- **Meetings scheduler** link · **Schedule a meeting** (dialog did not open in this trial/beta state)
- **Today** · timeframe ▾ **Day / Week / Month** · **Key** ▾ (**HubSpot meetings**, **Calendar events**, **All tasks**) · **Hide weekends** · timezone (**UTC +05:30 New Delhi, Mumbai, Calcutta**)
- Week range heading e.g. “Nov 30 - Dec 4, 2026”
- Banner: “Turn conversations into actions” / enable transcripts…

---

## G) Feed filters (docs + Summary Feed tab)

- Filter icon → **Activity type** ▾ · **Sequence enrollment** ▾ · **Apply**
- BizVoice today: Activity type chips already on `/app/sales/activity`; missing Sequence enrollment filter

---

## H) Companies / Deals workspace tabs

**Companies** (`objects/0-2`):
- Views: **All companies**, **My companies**, **Prospecting Agent companies** (+ More / Add view)
- **Actions**, **Add companies**, Filter, Sort by, Board/Table, View settings, **Edit columns**, Advanced filters
- Columns: Company name, Company owner, Create Date, Phone Number, Last Activity Date, City, Country/Region, Industry
- Prospecting Agent hook: saved view **Prospecting Agent companies**

**Deals:** same object-index pattern (not fully deep-clicked; treat like Companies for filters/Edit columns/side panel)

**Leads:** not enabled on this portal’s Sales Workspace tabs

---

## I) Target Accounts

- App: `/target-accounts/{id}/view/all` (not a Sales Workspace tab; global nav)
- Empty state CTAs: **Add target accounts**, **Choose target accounts**
- Nav chips: **Manage**, **Analyze**, **More**
- Value props: AI-driven insights / align sales+marketing / measure account performance

---

## J) Sequences

- Index: `/sequences/{id}` — empty → **Create a sequence** / **Build a Sequence**
- Create chooser: Start from scratch · Create a dynamic sequence · pre-mades (Recent Conversion, Event Follow-Up, Product or Demo Request, Post call/meeting follow up, Prospecting Call/Email Heavy, Left voicemail, Reschedule Meeting, Re-Engage Cold Prospect)
- Editor tabs: **Steps** · **Settings** · **Automate**
- Step types: **Automated email**, **Manual email task**, **Call task**, **General task** (+ **LinkedIn Sales Navigator** InMail / Connection reminders)
- Stats: Total steps, Days to complete, Automated Steps %, Unenroll criteria
- Automate: unenroll on reply ON · unenroll on meeting booked ON · Custom automations / Create an automation
- Settings: Follow-up emails — Execute steps on business days only; Automated email send window 8:00 AM–6:00 PM; Tasks section

---

## K) Calling UI

- Global **Calling** / **Calls**; remote iframe `calling-cross-tab-embed`
- Queue Auto-open action should launch dialer for Call tasks (blocked in trial until association)

---

## L) Prospecting Agent / Buyer Intent

- Companies view: **Prospecting Agent companies**
- Agent Hub / Breeze Assistant entry points in chrome
- Target Accounts AI copy; Buyer Intent Visitors UI **not** observed from Prospecting home in this pass

---

## BizVoice current vs missing

| Area | BizVoice now | Gap |
| --- | --- | --- |
| Tabs | Summary, Feed, Companies, Deals, Tasks, Schedule | Missing Leads, Insights, Dashboard, Queue, Sequences, Target Accounts; Feed is top-tab vs HS right-panel (keep both) |
| Summary | Stat tiles + Tasks/Pipeline/Meetings/Attention | Missing HS cards: Tasks filters+Start tasks+type counts, Outreach/sequences, Suggested tasks, Follow-up meetings, Stalled deals, drag layout, Insights/Feed/Schedule preview panel |
| Queue | None | Full 3-pane guided execution |
| Tasks tab | Simple due today/overdue lists | Saved views, filters, Edit columns, board, Start All, bulk |
| Sequences | None | Full product |
| Schedule | List of upcoming events | Day/Week/Month, Key, Hide weekends, timezone, follow-ups, Schedule a meeting |
| Feed | Activity type filters | Sequence enrollment filter |
| Target accounts | `prospecting_recommended` only | `target_account` / ICP / signals index |
| Insights/Dashboard | Partial via Agent Hub / analytics | Dedicated tabs |
| Dialer-in-queue | Voice stack exists | Not wired from queue |

---

## Acceptance criteria (per control)

1. **Summary** visually matches HS card set; reorder persists per user; Start tasks / count clicks open `/app/sales/queue` with filter.
2. **Suggested/guided actions** generate from CRM rules; complete/dismiss; expire.
3. **Queue** 3-pane; Auto-open email/call stubs; complete + optional follow-up task.
4. **Tasks** sidebar views + Start All → queue; Edit columns scaffold; board optional.
5. **Sequences** CRUD + steps + enroll; delays; unenroll on reply/meeting flags; Summary Outreach card.
6. **Schedule** Day/Week/Month + Key + Hide weekends + timezone + upcoming/past(follow-up).
7. **Feed** Activity type + sequence enrollment filters.
8. **Leads/Companies/Deals** usable inside Sales HubShell.
9. **Target accounts** list with owner, last activity, open deals, prospecting_recommended.
10. **Prospecting Agent** deep-link from recommended/target companies to Agent Hub.
11. Existing `/v1/sales/summary` + `/attention` remain green.

---

## HubSpot → BizVoice mapping

| HubSpot | BizVoice route | API / component |
| --- | --- | --- |
| Summary | `/app/sales` | `sales/page.tsx`, GET/PATCH layout, expanded summary |
| Companies | `/app/sales/companies/views/{view}/{list\|board}` | `CompaniesIndexClient` (`surface=sales`) |
| Leads | `/app/sales/leads` | embeds CRM `LeadsPage` |
| Deals | `/app/sales/deals` | embeds CRM `DealsPage` |
| Tasks | `/app/sales/tasks/views/{view}/{list\|board}` | `TasksIndexClient` (`surface=sales`) |
| Schedule | `/app/sales/schedule` | `ScheduleClient` + calendar API |
| Feed | `/app/sales/activity` | `ActivityClient` |
| Insights | `/app/sales/insights` | GET `/v1/sales/insights` |
| Dashboard | `/app/sales/dashboard` | Sales overview widgets |
| Queue / Start tasks | `/app/sales/queue` | `QueueClient` + GET `/v1/sales/queue` |
| Sequences | `/app/sales/sequences/views/{view}/{list\|board}`, `/[id]` editor | `SequencesIndexClient`, GET/POST `/v1/sequences*` |
| Target Accounts | `/app/sales/target-accounts/views/{view}/{list\|board}` | `TargetAccountsIndexClient`, GET `/v1/sales/target-accounts` |
| Prospecting Agent | `/app/agent-hub` (+ company flags) | existing marketplace agent |
| Suggested tasks | Summary card | GET `/v1/sales/guided-actions` |

---

## OSS accelerators (adopted vs remaining)

| Lib / engine | Status |
| --- | --- |
| `@dnd-kit/*` (card reorder / board) | **Already in** `BizVoice/web` — use for Summary cards + task board |
| `@fullcalendar/*` | **Already in** — deepen Schedule |
| `@tanstack/react-table` | **Already in** — Tasks/Companies columns |
| OpenSequence / Cooks-like runner | **Reimplement** thin step runner inside BizVoice (sequences API + job stub) |
| Twilio / Telnyx + BizVoice voice | Wire click-to-call from queue (P2) |
| Cal.com | Optional meeting links in sequence emails (P2/P3) |
| Reacher | Email verify before enroll (P2) |
| Activepieces | Optional enrichment glue — skip for MVP |
| Twenty / Mautic | Ideas only — do not replace BizVoice |

---

## Delivery status (2026-12-01)

### Shipped in this pass
- Live HubSpot audit documented above
- Summary cards (drag reorder via `@dnd-kit`, collapse, HS labels, Start tasks → queue)
- Guided/suggested actions APIs + Summary card (falls back to attention)
- `/app/sales/queue` 3-pane guided execution (email/call stubs, complete + follow-up prompt)
- Tasks full index (`TasksIndexClient` + CRM/Sales `/views/{view}/{layout}`): All / Due today / Overdue / Upcoming / Completed, filters/columns/bulk, Sales **Start All** + row **Start in queue**
- Sequences MVP UI + `/v1/sequences` CRUD/enroll + migration `0049_sales_prospecting_workspace`
- Sequences full index (`SequencesIndexClient`): views all/active/draft, list/board, Actions (Export, Data quality lite, Edit columns), Add ▾ (blank + Outbound intro / Nurture templates), editable columns (`bizvoice.sequences.columns.v1`), enroll/duplicate/queue row actions, `/app/sales/sequences/[id]` editor
- Target Accounts full index (`TargetAccountsIndexClient`): views all/recommended/my, Actions (Companies, Prospecting Agent, Export, Edit columns, Data quality), owner/ICP/deals/activity filters, bulk mark/unmark target, row company/sequence/queue/agent actions
- Schedule deepen (`ScheduleClient`): URL side/cal params, follow-ups mode, Key filters + task overlay, `createCalendarEvent` modal, Actions export
- Feed deepen (`ActivityClient`): view modes, timeline/table + Edit columns, Apply filters, CSV export, row sequence/queue actions
- Insights: week/month toggle, full KPI grid + deep-links; Dashboard: pin-able Sales overview widgets (KPIs, open deals, due tasks, target accounts)
- Queue deepen: associate-record modal, mailto/tel composer + outcome logging, bulk complete
- Summary: sales deep-links + Feed preview panel
- Company `target_account` / `icp_tier` / `signals_json`
- Expanded `/v1/sales/summary`, layout, guided-actions, queue, target-accounts, insights
- Sales Companies / Deals / Leads full embeds (`*IndexClient` + views routes)

### Remaining gaps
- Queue Auto-open → native BizVoice dialer + inbox composer (mailto/tel lite shipped)
- Sequence automated email send job + reply/meeting unenrollment sync
- Cal.com / meeting assistant prep-recap
- Buyer Intent Visitors / Research UI
- Power dialer multi-line
- Full TanStack DnD task board persistence
- Automated duplicate merge UI (Manage duplicates is lite stub)
- Guided-action ⋯ feedback menu UX polish
