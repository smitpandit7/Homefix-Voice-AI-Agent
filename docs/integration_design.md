# Integration Design — Plugging the Voice AI Agent into an Existing Booking Platform (1 Page)

## Architecture Diagram

```mermaid
flowchart LR
    BP["Existing Booking Platform\n(CRM / Dispatch App)"]
    API["Voice Agent API Gateway\n(FastAPI + Auth + Idempotency)"]
    Q["Task Queue\n(Redis / Celery / SQS)"]
    LG["LangGraph Agent Worker\n(Calling -> Detail -> RAG -> Decision)"]
    TEL["Telephony Provider\n(Twilio / Exotel + STT/TTS)"]
    PG[("PostgreSQL\nCustomers, Visits, Techs,\nWaitlist, Final Schedule")]
    MG[("MongoDB\nTranscripts, Extracted JSON,\nDecision & Handoff Logs")]
    DESK["Human Support Desk\n(Zendesk / Freshdesk / Ops UI)"]

    BP -->|"1. POST /campaigns/confirm-tomorrow"| API
    API --> Q
    Q --> LG
    LG -->|"2. Place call / play IVR"| TEL
    TEL -->|"3. Webhooks: DTMF, audio, status"| API
    API --> LG
    LG <-->|"4. Transactional slot lock"| PG
    LG -->|"5. Audit transcript & logs"| MG
    LG -->|"6. Webhook: visit.updated"| BP
    LG -->|"7. Urgent / unclear ticket"| DESK
```

## 1. REST APIs

| Endpoint | Caller | Purpose |
| --- | --- | --- |
| `POST /api/v1/campaigns/confirm-tomorrow` | Booking Platform (daily 6 PM cron) | Starts outbound confirmation batch for tomorrow's pending visits (idempotent via `campaign_date + visit_id`). |
| `GET /api/v1/schedule/{date}` | Ops / Booking Platform | Returns tomorrow's finalized schedule grouped by technician from PostgreSQL. |
| `POST /api/v1/visits/{visit_id}/override` | Human Support Desk | Records manual agent override (new slot, cancel, or assigned technician) with reason. |
| `GET /api/v1/handoffs?status=open` | Human Support Desk | Lists urgent, ambiguous, RAG-miss, and full-slot cases requiring callback. |
| `GET /api/v1/customers/{id}/dnd` | Compliance / Dialer | Checks `do_not_call` flag before any outbound call is placed. |

## 2. Webhooks

| Webhook Event | Direction | Payload Highlights |
| --- | --- | --- |
| `telephony.call.answered` / `dtmf` / `transcript` | Telephony -> Voice Agent | `call_sid`, `visit_id`, `dtmf_key`, `speech_text`, `language` |
| `telephony.call.no_answer` / `failed` | Telephony -> Voice Agent | `call_sid`, `visit_id`, `attempt_number`, `failure_code` |
| `booking.visit.confirmed` / `rescheduled` | Voice Agent -> Booking Platform | `visit_id`, `technician_id`, `slot_label`, `reason` |
| `booking.visit.cancelled_and_backfilled` | Voice Agent -> Booking Platform | `cancelled_visit_id`, `freed_slot`, `backfilled_waitlist_id`, `new_visit_id` |
| `booking.customer.dnd_updated` | Voice Agent -> Booking Platform | `customer_id`, `do_not_call: true`, `timestamp` |
| `support.handoff.created` | Voice Agent -> Human Desk | `visit_id`, `urgency`, `sla_minutes`, `reason`, `mongo_log_id` |

## 3. Database Tables & Ownership

- **PostgreSQL (System of Record — ACID):** `customers` (incl. `do_not_call`), `technicians` (`skills[]`), `visits`, `waiting_list`, `call_responses`, `final_schedule` (**enforces `UNIQUE (technician_id, visit_date, slot_start)`** so two concurrent calls can never double-book a technician).
- **MongoDB (Conversation & Audit Store):** `call_logs` collection storing full Hindi/English transcripts, extracted JSON, RAG confidence scores, decision logs, and human handoff packets (`indexed on { sent_to_human: 1, urgency: 1 }`).

## 4. Failure Handling & Safeguards

- **Idempotency keys** on all inbound webhooks and outbound `booking.*` callbacks prevent duplicate cancellations or double waitlist assignments on retries.
- **Retry with exponential backoff** for transient telephony timeouts (`no_answer` / `busy` -> max 2 retries inside allowed calling hours 9 AM–9 PM; never retry DND numbers).
- **Dead-letter queue (DLQ) + circuit breaker** if the LLM, STT, or Booking Platform API is down -> fall back to a deterministic IVR-only path and alert ops.
- **DB-level concurrency safety** using `UNIQUE (technician_id, visit_date, slot_start)` + transaction rollback catches race conditions when two customers request the same last slot simultaneously.
- **Safety-first & honesty guardrails:** Electrical hazards bypass booking immediately with a 5-minute SLA escalation; RAG answers below threshold never guess prices and route to a human with full transcript context.
- **Observability:** Every graph run is traced in LangSmith (latency, tokens, node errors) with structured correlation IDs (`visit_id`, `call_sid`, `mongo_log_id`).
