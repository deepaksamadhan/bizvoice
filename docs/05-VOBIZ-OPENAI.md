# 05 — Vobiz + OpenAI Realtime setup

## What each vendor does

| Vendor | Job |
|--------|-----|
| **Vobiz** | Phone number (DID), SIP trunk to OpenAI, PSTN billing |
| **OpenAI** | Voice AI (Realtime), embeddings, tool calling |
| **BizVoice** | Accept call, instructions, tools, DB, CRM webhooks |

## Inbound flow (memorize this)

1. Caller dials your Vobiz DID  
2. Vobiz SIP INVITE → `sip:{OPENAI_PROJECT_ID}@sip.api.openai.com:5061`  
3. OpenAI sends HTTPS webhook `realtime.call.incoming` to BizVoice  
4. BizVoice verifies signature  
5. BizVoice `POST https://api.openai.com/v1/realtime/calls/{call_id}/accept`  
6. BizVoice opens `wss://api.openai.com/v1/realtime?call_id=...`  
7. Media flows **OpenAI ↔ caller** (not through BizVoice)  
8. Tools run on your server when the model requests them  

## Vobiz console checklist

1. Create Origination URI  
   - URI user part = OpenAI Project ID  
   - Host = `sip.api.openai.com`  
   - Port = **5061**  
   - Transport = TLS  
2. Create Inbound Trunk  
   - Attach URI  
   - Transport TLS  
   - **Secure (SRTP) = enabled**  
3. Buy / assign DID to that trunk  
4. Keep Auth ID + Auth Token for API provisioning (optional if using console)

## OpenAI checklist

1. API key with Live + Realtime access  
2. Project ID must **exactly** match SIP URI user part  
3. Webhooks → event **`live.transport.incoming`** (preferred; set `OPENAI_INBOUND_API=live`)  
   - Legacy: `realtime.call.incoming` only if `OPENAI_INBOUND_API=realtime`  
4. URL = `https://<public>/webhooks/openai/realtime`  
5. Save `whsec_…` once  

If accept returns 200 but the control WebSocket is **404**, switch inbound to Live (`live.transport.incoming`) — that symptom is often credits/project mismatch on the legacy Realtime sideband.

## Local development

```text
uvicorn (localhost:8000)
    ▲
  ngrok http 8000
    ▲
OpenAI webhook HTTPS
```

When ngrok restarts, **update** the OpenAI webhook URL.

## Accept payload (conceptual)

You will send something like:

- `type`: realtime  
- `model`: e.g. `gpt-realtime` / current Realtime model from OpenAI docs  
- `instructions`: tenant system prompt  
- `audio.output.voice`: e.g. `alloy`  

Always confirm current model names in OpenAI docs — they change.

## After accept

1. Connect WebSocket with `Authorization: Bearer <API_KEY>`  
2. `session.update` → register tools  
3. Optional: enable input transcription  
4. `response.create` → speak greeting  
5. Loop: handle events (transcripts, function calls, errors)  
6. On end: persist DB + CRM webhook  

## Transfer (Phase 4)

- Tool fires `transfer_to_human`  
- Your code: `POST /v1/realtime/calls/{id}/refer` with `target_uri: tel:+91…`  
- Vobiz bridges to human  

## Outbound (Place call) — OpenAI Live SIP + Vobiz trunk

Inbound uses **Realtime** (`realtime.call.incoming` → accept → `wss://…/realtime?call_id=`).

Outbound uses **Live SIP** (not `POST /v1/realtime/calls` JSON — that endpoint only accepts WebRTC SDP):

1. Create a **Vobiz Outbound Trunk** + SIP credential (username/password).  
2. Copy the trunk SIP domain (e.g. `39a32383.sip.vobiz.ai`) — never a generic `sip.vobiz.ai`.  
3. Set in `backend/.env`:

```env
VOBIZ_SIP_PROVIDER_URL=sips:<trunk-id>.sip.vobiz.ai:5061
VOBIZ_SIP_USERNAME=<credential username>
VOBIZ_SIP_PASSWORD=<credential password>
VOBIZ_PHONE_NUMBER=+91…   # caller ID (also used if no voice number row)
OPENAI_LIVE_MODEL=gpt-live-1
OPENAI_RESPONSES_MODEL=gpt-4.1-mini
```

4. BizVoice `POST /v1/outbound/calls` → OpenAI `POST /v1/live/sessions` with `transport.type=sip`  
5. Sideband: `wss://api.openai.com/v1/live/sessions/{session_id}/attach`  
6. Events: `transport.ringing` → `transport.answered` → greeting + tools via Responses delegation  

Enable **SRTP** on the Vobiz outbound trunk. Restart uvicorn after editing `.env`.

## Debugging table

| Symptom | Likely cause |
|---------|----------------|
| Call refused, never AI | URI missing `:5061` |
| Connected but silence | SRTP / `secure` off on trunk, or OpenAI webhook shows `sip_media_security=rtp` (recreate inbound trunk + reassign DID; URI transport must be TLS; prefer `sip.api.openai.com:5061`) |
| No webhook on live call | Project ID mismatch / DID not on trunk |
| Webhook 400 | Bad `whsec` / signature |
| Test webhook 404 on accept | Normal for synthetic test events — return 200 |
| Place call 400 `application/sdp` / `unsupported_content_type` | Old Realtime JSON dial — use Live SIP + `VOBIZ_SIP_*` |
| Place call 400 missing `VOBIZ_SIP_*` | Create Vobiz Outbound Trunk + credential, restart uvicorn |
