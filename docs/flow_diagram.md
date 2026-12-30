# Voice AI Agent — LangGraph Flow Diagram

```mermaid
flowchart TD
    START(["START (Tomorrow's Pending Visit)"]) --> CALL["Calling Agent Node\nIVR: Press 1 confirm, 2 cancel, 3 reschedule\nChecks DND flag, handles wrong key & no answer"]

    CALL -->|"DTMF 1 (Confirm) or 3 (Reschedule)"| DETAIL["Detail Agent Node\nHindi / Hinglish / English -> Structured JSON\nDetects intent flip, safety hazard, DND & FAQ questions"]
    CALL -->|"DTMF 2 (Cancel) / Wrong Key / No Answer / DND"| DEC["Decision Agent Node\nSkill-match tech, DB slot uniqueness guard,\nwaitlist backfill & 1-line reason"]

    DETAIL -->|"Customer asked a question"| RAG["FAQ & Price List RAG Node\nLangChain Docs + TF-IDF Cosine Retrieval\nStrict threshold + unknown-cost guard"]
    DETAIL -->|"No question"| DEC
    RAG --> DEC

    DEC -->|"Confirmed / Rescheduled / Cancelled+Backfill / DND"| END_OK(["END (Save to PostgreSQL & MongoDB)"])
    DEC -->|"Urgent Safety / Ambiguous / Full Slot /\nRAG Miss / Wrong Key / No Answer"| HANDOFF["Human Handoff Node\nBuilds escalation packet with queue,\nSLA (5m critical / 30m high / 120m normal)"]
    HANDOFF --> END_OK
```

## Conditional Routing Summary

| From Node | Condition | Next Node | Example |
| --- | --- | --- | --- |
| `calling` | `dtmf` in `{"1", "3"}` | `detail` | Confirmed or reschedule -> collect problem, landmark, slot |
| `calling` | `dtmf == "2"`, wrong key, no answer, or DND | `decision` | Cancel frees slot; DND flags DB; wrong key/no answer escalates |
| `detail` | `customer_question` is non-empty | `faq_rag` | `"How much will the repair cost?"` |
| `detail` | No question | `decision` | Intent flip, burning smell, vague slot, or valid JSON |
| `decision` | `sent_to_human == True` | `human_handoff` | Burning smell, ambiguous slot, full slot, RAG miss, invalid key, no answer |
| `decision` | `sent_to_human == False` | `END` | Assigned technician, backfilled waitlist, or DND stopped |

## Shared Graph State (`AgentState`)

- **Input:** `case_id`, `visit_id`, `customer_id`, `visit_date`, `original_slot`, `appliance_type`, `already_dnd`, `dtmf_key`, `follow_up_text`
- **Intermediate:** `transcript`, `calling_result`, `extracted_details`, `rag_result`, `route_next`
- **Output:** `call_outcome`, `decision_result` (with mandatory `reason`), `final_message`, `sent_to_human`, `human_handoff_packet`
