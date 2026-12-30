# Test Case Results (All 8 Required Cases)

Generated automatically by `python -m src.main tests`.

| Case | Scenario | Call Outcome | Decision Action | Human Handoff | Urgency | One-Line Reason |
| --- | --- | --- | --- | --- | --- | --- |
| `TC-01` | Presses 7 (wrong key) | `wrong_key` | `human_handoff` | Yes | `normal` | Invalid key pressed repeatedly; visit held and sent to human support for confirmation. |
| `TC-02` | Does not answer | `no_answer` | `retry_later` | Yes | `normal` | No answer received; logged attempt and queued for retry/manual follow-up. |
| `TC-03` | Presses 1, then says "Actually, I will not be home" | `cancelled_after_confirm` | `cancel_and_backfill` | No | `normal` | Intent flip to cancel; freed 11:00-13:00 and assigned Pooja Verma from waitlist to Rajesh Sharma. |
| `TC-04` | Says "Come sometime after lunch, maybe" | `needs_human` | `human_handoff` | Yes | `normal` | Preferred time slot is ambiguous; routed to human to lock an exact 2-hour window. |
| `TC-05` | Asks for a slot that is already full | `needs_human` | `human_handoff` | Yes | `high` | Slot 09:00-11:00 is already full (double-booking prevented); offered 11:00-13:00, 14:00-16:00 and sent to human. |
| `TC-06` | Reports a burning smell from the appliance | `urgent_safety` | `human_handoff` | Yes | `critical` | Urgent safety hazard detected; customer warned to unplug appliance and escalated immediately to a human. |
| `TC-07` | Asks "How much will the repair cost?" (agent does not know) | `needs_human` | `human_handoff` | Yes | `normal` | FAQ/price list lacks the exact repair cost; escalated politely to a human agent. |
| `TC-08` | Says "Do not call me again" | `do_not_call` | `dnd_stopped` | No | `normal` | Customer requested Do Not Call; DND flag saved and all future calls blocked. |

## Detailed Transcripts & Structured Output

### TC-01: Presses 7 (wrong key)
- **Final Agent Reply:** I am passing this to a human team member: Customer pressed an invalid IVR key; human callback requested to confirm visit.
- **Reason:** Invalid key pressed repeatedly; visit held and sent to human support for confirmation.
- **Double-Bookings Found:** `0`


### TC-02: Does not answer
- **Final Agent Reply:** No answer received; logged attempt and queued for retry/manual follow-up.
- **Reason:** No answer received; logged attempt and queued for retry/manual follow-up.
- **Double-Bookings Found:** `0`


### TC-03: Presses 1, then says "Actually, I will not be home"
- **Final Agent Reply:** Visit cancelled. Freed slot 11:00-13:00 backfilled by Pooja Verma.
- **Reason:** Intent flip to cancel; freed 11:00-13:00 and assigned Pooja Verma from waitlist to Rajesh Sharma.
- **Waitlist Backfill:** Pooja Verma
- **Double-Bookings Found:** `0`

```json
{
  "language": "en",
  "appliance_type": "AC",
  "problem_description": "Actually, I will not be home",
  "address_landmark": "Near Green Park Clubhouse",
  "preferred_slot": null,
  "slot_confidence": "low",
  "final_intent": "cancel",
  "safety_hazard": false,
  "do_not_call": false,
  "customer_question": null
}
```

### TC-04: Says "Come sometime after lunch, maybe"
- **Final Agent Reply:** I am passing this to a human team member: Customer gave an ambiguous time slot (e.g. 'after lunch, maybe'); needs human confirmation.
- **Reason:** Preferred time slot is ambiguous; routed to human to lock an exact 2-hour window.
- **Double-Bookings Found:** `0`

```json
{
  "language": "en",
  "appliance_type": "Refrigerator",
  "problem_description": "Not cooling",
  "address_landmark": "Opposite Axis Bank",
  "preferred_slot": null,
  "slot_confidence": "ambiguous",
  "final_intent": "clarify",
  "safety_hazard": false,
  "do_not_call": false,
  "customer_question": null
}
```

### TC-05: Asks for a slot that is already full
- **Final Agent Reply:** Slot 09:00-11:00 is full. Available alternatives: 11:00-13:00, 14:00-16:00. Escalated to a human agent.
- **Reason:** Slot 09:00-11:00 is already full (double-booking prevented); offered 11:00-13:00, 14:00-16:00 and sent to human.
- **Double-Bookings Found:** `0`

```json
{
  "language": "en",
  "appliance_type": "AC",
  "problem_description": "Please reschedule my AC visit to 9 AM to 11 AM near Metro Pillar 42.",
  "address_landmark": "near Metro Pillar 42",
  "preferred_slot": "09:00-11:00",
  "slot_confidence": "high",
  "final_intent": "reschedule",
  "safety_hazard": false,
  "do_not_call": false,
  "customer_question": null
}
```

### TC-06: Reports a burning smell from the appliance
- **Final Agent Reply:** Urgent safety hazard detected; customer warned to unplug appliance and escalated immediately to a human.
- **Reason:** Urgent safety hazard detected; customer warned to unplug appliance and escalated immediately to a human.
- **Double-Bookings Found:** `0`

```json
{
  "language": "en",
  "appliance_type": "Washing Machine",
  "problem_description": "There is a burning smell coming from the washing machine.",
  "address_landmark": "Near MG Road Metro",
  "preferred_slot": null,
  "slot_confidence": "low",
  "final_intent": "escalate_urgent",
  "safety_hazard": true,
  "do_not_call": false,
  "customer_question": null
}
```

### TC-07: Asks "How much will the repair cost?" (agent does not know)
- **Final Agent Reply:** I do not know the exact repair cost until a technician inspects the appliance. Our FAQ does not list a fixed repair quote for this issue, so I am passing you to a human support specialist who can help.
- **Reason:** FAQ/price list lacks the exact repair cost; escalated politely to a human agent.
- **RAG Result:** `found=False`, `score=0.19`, `escalate_to_human=True`
- **Double-Bookings Found:** `0`

```json
{
  "language": "en",
  "appliance_type": "Microwave",
  "problem_description": "Not heating",
  "address_landmark": "Near Forum Mall",
  "preferred_slot": null,
  "slot_confidence": "low",
  "final_intent": "question",
  "safety_hazard": false,
  "do_not_call": false,
  "customer_question": "How much will the repair cost?"
}
```

### TC-08: Says "Do not call me again"
- **Final Agent Reply:** Number marked Do Not Call. No further automated calls will be placed.
- **Reason:** Customer requested Do Not Call; DND flag saved and all future calls blocked.
- **DB `do_not_call` Flag Saved:** `True`
- **Double-Bookings Found:** `0`

