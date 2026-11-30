# 08 — Agent tools

The voice model should not invent CRM facts. It **calls tools**; your Python code executes them.

## Tool design rules

1. Small number of tools (3–5 in v1)  
2. Clear descriptions (the model reads them)  
3. Strict JSON schemas  
4. Always log tool name, args, result size, latency  
5. Timeouts (e.g. 3–5s) and safe fallbacks  

## v1 tools

### 1. `search_knowledge`

**When:** FAQs, process questions, “how does X work”  
**Args:** `{ "query": string }`  
**Your code:** embed → pgvector search filtered by `tenant_id` → return top 3–5 texts  
**Return example:**

```json
{
  "hits": [
    { "title": "Pending documents", "content": "..." }
  ]
}
```

**Prompt rule:** If hits empty → say you don’t have that info; offer transfer.

---

### 2. `lookup_customer` (Phase 3)

**When:** Caller asks “what is my application status?”  
**Args:** `{ "phone": string }` (prefer from SIP caller id; don’t trust spoken phone blindly)  
**Your code:** HTTP GET to Biz CRM internal API  
**Return:** minimal safe fields only (status, service name, next step) — **no** full PII dump to the model if avoidable  

If CRM disabled for tenant → tool returns `{ "available": false }`.

---

### 3. `transfer_to_human` (Phase 4)

**Args:** `{ "reason": string }`  
**Your code:** OpenAI refer to tenant `transfer_target`  
**Side effect:** mark `transfer_requested=true` on call  

---

### 4. `end_call` (optional)

**Args:** `{ "reason": string }`  
**Your code:** polite goodbye then hangup API  

---

## Realtime loop (you must understand)

```
event: function call completed
  → parse name + arguments
  → run Python handler
  → send conversation.item.create (function_call_output)
  → send response.create
```

If you skip `response.create` after tool output, the agent may stay silent.

## System prompt skeleton (customize per tenant)

```text
You are BizVoice, a phone assistant for {company_name}.
Speak briefly and clearly. Ask one question at a time.
Use search_knowledge for policy/process questions.
Use lookup_customer only for account status.
If the user asks for a person, or you are unsure, call transfer_to_human.
Never invent application IDs, prices, or legal promises.
```

## What not to put in tools in v1

- Direct SQL to CRM MySQL  
- Sending WhatsApp  
- Updating dispositions automatically without human policy  
- Bulk marketing dials  

Those belong to later products / higher autonomy levels.
