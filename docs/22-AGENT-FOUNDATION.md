# 22 — Agent Foundation

Extends the existing Agent Studio (M3) so every published agent can declare an **execution mode** and optional **config**, and so WhatsApp inbound uses the same published-agent resolution path as voice.

This is **not** the SaaS M3 RBAC milestone and **not** a flow-builder delivery. Name collision with earlier “M3” docs is intentional: treat this as **Agent Foundation** on top of Agent Studio.

## Scope (shipped)

| Piece | Detail |
|-------|--------|
| Schema | Alembic `0026_agent_execution_mode` — `agent_versions.execution_mode` (`ai`\|`flow`\|`hybrid`, default `ai`), nullable `config_json` JSONB; denormalized `agents.execution_mode` |
| Resolve | `resolve_channel_agent(db, tenant_id, channel)` — voice + WhatsApp; `resolve_voice_agent` delegates to it |
| WhatsApp | `_process_inbound_message` → published WhatsApp agent prompt → else agent shell → else `tenant.system_prompt` → `prepare_bizchat_reply` |
| API / console | Create/update/version payloads accept `execution_mode` + `config_json`; Agents UI mode selector |
| Runtime | `ai` uses tools/RAG; `flow` / `hybrid` run keyword steps from `config_json` (hybrid falls through to AI). See [23-WHATSAPP-BOT-COMPLETION.md](23-WHATSAPP-BOT-COMPLETION.md). |

## Out of scope (still)

- Visual flow / node editor and full graph runtime
- Rewriting WhatsApp transport or OpenAI Realtime / Vobiz voice paths
- Editing old migrations; live DB migrate/stamp without explicit flags

## Key paths

- `backend/alembic/versions/0026_agent_execution_mode.py`
- `backend/app/agents/studio.py` — `normalize_execution_mode`, `effective_reply_mode`, `resolve_channel_agent`
- `backend/app/api/agents.py` — version/agent contract
- `backend/app/api/webhooks_whatsapp.py` — agent prompt wiring
- `web/src/app/app/agent/page.tsx` — mode selector
- Tests: `tests/test_m3_agent_studio.py` (`test_execution_mode_and_whatsapp_resolve`, head assert → `0026_agent_execution_mode`)

## Apply migration (explicit only)

Disposable / local upgrade when approved:

```bash
cd backend && alembic upgrade head
```

Do **not** migrate or stamp the live `bizvoice` database without an explicit ops flag from the owner.
