# BizVoice ↔ HubSpot navigation parity

Sources:
- [A guide to HubSpot's navigation](https://knowledge.hubspot.com/help-and-resources/a-guide-to-hubspots-navigation) (KB, Sep 15, 2026) — tool catalog labels
- HubSpot **Personalized Navigation** (product screenshot, Dec 1, 2026) — interaction model
- Live `app.hubspot.com` requires auth; customization UX audited from user screenshots

Settings live in TopBar (pages unchanged under `/app/settings*`).

---

## Personalized navigation (interaction parity)

Matches HubSpot Personalized Navigation sidebar behavior:

| Behavior | BizVoice |
| --- | --- |
| Always-visible expanded sidebar (icon + label) | Yes — fixed `260px` rail |
| Home fixed at top | `/app` (not unpinnable) |
| Ungrouped pinned tools | Default: Contacts, Companies, Deals, Tasks, Agent Hub, Automation Overview, Marketing Studio |
| Collapsible named groups | Default: **Sales**, **Platform** |
| Item `⋯` menu → **Move to...** | Top of navigation, existing groups, **+ Create new group** |
| Item `⋯` menu → **Unpin from navigation** | Removes from layout; available under **Add to navigation** |
| Group `⋯` menu → **Rename group** / **Delete group** | Delete moves items back to top |
| Drag handle reorder | Pinned items, items inside groups, group order |
| Persist layout | `localStorage` key `bizvoice.nav.personalizedLayout.v1` |
| Reset | **Reset navigation** restores default layout |

Catalog of all HubSpot-labeled tools remains in `web/src/lib/nav.ts`. Composition/layout is `web/src/lib/navLayout.ts`.

---

## Home

| HubSpot item | BizVoice |
| --- | --- |
| Global Home | `/app` |

## CRM

| HubSpot item | BizVoice |
| --- | --- |
| Contacts | `/app/contacts` |
| Companies | `/app/companies` |
| Deals | `/app/deals` |
| Tickets | `/app/tickets` |
| Lists | Coming soon |
| Inbox | `/app/inbox` |
| Orders | Coming soon |
| Playbooks | Coming soon |
| Products | Coming soon |
| Tasks | `/app/tasks` |
| Templates | Coming soon |
| Snippets | Coming soon |

## Marketing

| HubSpot item | BizVoice |
| --- | --- |
| Campaigns | `/app/campaigns` |
| Marketing email | Coming soon |
| Social | Coming soon |
| Ads | Coming soon |
| Events | Coming soon |
| Forms | Coming soon |
| CTAs | Coming soon |
| SMS | Coming soon |
| Buyer intent | Coming soon |
| Lead scoring | Coming soon |
| Journeys (BETA) | Coming soon |
| Marketing analytics | Coming soon (shared analytics lives under Reporting → Dashboards) |

## Content

| HubSpot item | BizVoice |
| --- | --- |
| Content agent (BETA) | Coming soon |
| Website pages | Coming soon |
| Landing pages | Coming soon |
| Blog | Coming soon |
| Podcasts | Coming soon |
| Case studies (BETA) | Coming soon |
| Embeds | Coming soon |
| HubDB | Coming soon |
| Remix | Coming soon |
| SEO | Coming soon |
| Memberships | Coming soon |
| Design manager | Coming soon |
| Files | Coming soon |

## Sales

| HubSpot item | BizVoice |
| --- | --- |
| Sales workspace | `/app/sales` |
| Target accounts | `/app/companies` |
| Documents | Coming soon |
| Meetings scheduler | `/app/sales/schedule` |
| Sequences | Coming soon |
| Activity feed | `/app/sales/activity` |
| Forecast | Coming soon |
| Coaching playlists | Coming soon |
| Sales analytics | Coming soon |

## Revenue

| HubSpot item | BizVoice |
| --- | --- |
| Revenue overview | Coming soon |
| Buyer portal | Coming soon |
| Closing agent (BETA) | Coming soon |
| Revenue analytics | Coming soon |
| Contracts | Coming soon |
| Invoices | Coming soon |
| Payments | Coming soon |
| Payment links | Coming soon |
| Quotes | Coming soon |
| Subscriptions | Coming soon |

## Service

| HubSpot item | BizVoice |
| --- | --- |
| Help desk | `/app/tickets` |
| Customer success | Coming soon |
| Customer agent | Coming soon |
| Chatflows | `/app/webchat` |
| Knowledge base | `/app/knowledge` |
| Customer portal | Coming soon |
| Feedback surveys | Coming soon |
| Service analytics | Coming soon |

## Data management

| HubSpot item | BizVoice |
| --- | --- |
| Data integration | `/app/integrations` |
| Custom events | Coming soon |
| Data quality command center | Coming soon |
| Datasets | Coming soon |
| Data model explorer | Coming soon |
| Data enrichment | Coming soon |

## Automations

| HubSpot item | BizVoice |
| --- | --- |
| Workflows | `/app/workflows` |

## Reporting

| HubSpot item | BizVoice |
| --- | --- |
| Dashboards | `/app/analytics` |
| Reports | Coming soon |
| Goals | Coming soon |

## Breeze

| HubSpot / BizVoice item | BizVoice |
| --- | --- |
| Breeze AI overview | `/app/agent-hub` |
| Social agent (BETA) | Coming soon |
| Customer agent | Coming soon |
| Content agent (BETA) | Coming soon |
| Agent Hub | `/app/agent-hub` |
| Agent Inbox | `/app/agent-hub/inbox` |
| Agent Marketplace | `/app/agent-hub/marketplace` |
| Voice Agents | `/app/agent` |
| Automation Overview | `/app/automation` (BizVoice) |
| Marketing Studio | `/app/marketing` (BizVoice) |

## Development

| HubSpot item | BizVoice |
| --- | --- |
| Development home | `/app/developers` |

## More

| Item | BizVoice | Notes |
| --- | --- | --- |
| Partners | Coming soon | HubSpot Partners menu |
| Leads | `/app/leads` | BizVoice CRM record (no HubSpot secondary label in KB list) |
| Pipelines | `/app/pipelines` | BizVoice |
| Calendar | `/app/calendar` | BizVoice (Meetings scheduler maps to `/app/sales/schedule`) |
| Business | `/app/business` | BizVoice |
| Calls | `/app/voice` | BizVoice channel |
| Phone Numbers | `/app/numbers` | BizVoice channel |
| WhatsApp | `/app/whatsapp` | BizVoice channel |
| Conversations | `/app/conversations` | BizVoice |
| Tools | `/app/tools` | BizVoice |

## Settings (TopBar — not left rail)

| Item | BizVoice |
| --- | --- |
| Settings | `/app/settings` |
| Voice Engine | `/app/settings/voice` |
| Access | `/app/settings/access` |
| Organization | `/app/settings/organization` |
| Billing | `/app/settings/billing` |
