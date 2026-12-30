# PostgreSQL & MongoDB Demo Outputs

- **Service Date:** `2026-12-31`
- **SQL Backend Used:** `sqlite` (same schema & `UNIQUE (technician_id, visit_date, slot_start)` constraint as [schema.sql](file:///d:/Internship%20Assignment/db/postgres/schema.sql))
- **Document Backend Used:** `local_jsonl` (same document structure & query as [queries.js](file:///d:/Internship%20Assignment/db/mongo/queries.js))
- **Double-Bookings Detected:** `0` (guaranteed `0`)

## 1. PostgreSQL Table Row Counts

| Table | Rows |
| --- | ---: |
| `customers` | 14 |
| `technicians` | 3 |
| `visits` | 12 |
| `waiting_list` | 4 |
| `call_responses` | 10 |
| `final_schedule` | 8 |

## 2. SQL Query — Tomorrow's Schedule by Technician

```sql
SELECT t.full_name AS technician, fs.visit_date, fs.slot_label, c.full_name AS customer,
       v.appliance_type, v.address_landmark, fs.source_type, fs.decision_reason
FROM final_schedule fs
JOIN technicians t ON t.technician_id = fs.technician_id
JOIN customers   c ON c.customer_id   = fs.customer_id
JOIN visits      v ON v.visit_id      = fs.visit_id
WHERE fs.visit_date = '2026-12-31'
ORDER BY t.full_name, fs.slot_start;
```

| Technician | Slot | Customer | Appliance | Source | Reason |
| --- | --- | --- | --- | --- | --- |
| Imran Khan | `09:00-11:00` | Priya Nair | Washing Machine | `booked` | Confirmed 09:00-11:00 and assigned to Imran Khan (skill match: Washing Machine). |
| Imran Khan | `11:00-13:00` | Sunita Devi | Microwave | `booked` | Confirmed 11:00-13:00 and assigned to Imran Khan (skill match: Microwave). |
| Imran Khan | `16:00-18:00` | Vikram Singh | Geyser | `rescheduled` | Rescheduled to 16:00-18:00 and assigned to Imran Khan (skill match: Geyser). |
| Rajesh Sharma | `09:00-11:00` | Aarav Mehta | AC | `booked` | Confirmed 09:00-11:00 and assigned to Rajesh Sharma (skill match: AC). |
| Rajesh Sharma | `11:00-13:00` | Pooja Verma | Washing Machine | `waitlist_backfill` | Backfilled slot 11:00-13:00 after Neha Gupta cancelled following confirmation. Assigned to Rajesh Sharma. |
| Suresh Verma | `09:00-11:00` | Arjun Patel | AC | `waitlist_backfill` | Backfilled slot 09:00-11:00 after Rohan Kulkarni cancelled tomorrow's visit. Assigned to Suresh Verma. |
| Suresh Verma | `14:00-16:00` | Karan Malhotra | Refrigerator | `booked` | Confirmed 14:00-16:00 and assigned to Suresh Verma (skill match: Refrigerator). |
| Suresh Verma | `16:00-18:00` | Meera Kapoor | Dishwasher | `booked` | Confirmed 16:00-18:00 and assigned to Suresh Verma (skill match: Dishwasher). |

## 3. MongoDB Query — Cases Sent to a Human

```javascript
db.call_logs.find(
  { sent_to_human: true },
  { _id: 0, case_id: 1, customer_name: 1, call_outcome: 1, urgency: 1, human_handoff_reason: 1 }
).sort({ created_at: -1 });
```

| Case | Customer | Outcome | Urgency | Handoff Reason |
| --- | --- | --- | --- | --- |
| `VISIT-09` | Deepak Joshi | `urgent_safety` | `critical` | Urgent safety hazard reported (e.g. burning smell); routine slot blocked and escalated to emergency coordinator. |
| `VISIT-08` | Ananya Iyer | `no_answer` | `normal` | Customer did not answer the confirmation call; needs retry or manual callback. |

## 4. Sample Saved MongoDB Document

```json
{
  "case_id": "VISIT-09",
  "visit_id": 9,
  "customer_name": "Deepak Joshi",
  "customer_phone": "+91-9810000009",
  "call_outcome": "urgent_safety",
  "sent_to_human": true,
  "urgency": "critical",
  "human_handoff_reason": "Urgent safety hazard reported (e.g. burning smell); routine slot blocked and escalated to emergency coordinator.",
  "transcript": [
    {
      "speaker": "agent",
      "text": "Hello! This is HomeFix Appliance Repair calling about tomorrow's visit. Press 1 to confirm tomorrow's visit, 2 to cancel, 3 to reschedule."
    },
    {
      "speaker": "customer",
      "text": "DTMF: 1"
    },
    {
      "speaker": "agent",
      "text": "Thank you for confirming tomorrow's visit! Please share the appliance problem, a nearby address landmark, and your preferred time slot in Hindi or English."
    },
    {
      "speaker": "customer",
      "text": "RO se bahut kam paani aa raha hai, aur thoda jalne ki boo bhi aa rahi hai power adapter se."
    },
    {
      "speaker": "agent",
      "text": "Safety alert: Please turn off and unplug the appliance immediately (or switch off the MCB breaker) and keep clear. I am escalating this urgently to our human emergency coordinator right now."
    }
  ],
  "extracted_json": {
    "language": "hinglish",
    "appliance_type": "RO Purifier",
    "problem_description": "RO se bahut kam paani aa raha hai, aur thoda jalne ki boo bhi aa rahi hai power adapter se.",
    "address_landmark": "Petrol pump ke peeche, Kothrud",
    "preferred_slot": null,
    "slot_confidence": "low",
    "final_intent": "escalate_urgent",
    "safety_hazard": true,
    "do_not_call": false,
    "customer_question": null
  },
  "rag_result": null,
  "decision": {
    "action": "human_handoff",
    "assigned_technician": null,
    "assigned_slot": null,
    "waitlist_backfill_customer": null,
    "reason": "Urgent safety hazard detected; customer warned to unplug appliance and escalated immediately to a human."
  },
  "human_handoff_packet": {
    "case_id": "VISIT-09",
    "visit_id": 9,
    "customer_name": "Deepak Joshi",
    "customer_phone": "+91-9810000009",
    "queue": "emergency_safety_desk",
    "urgency": "critical",
    "sla_minutes": 5,
    "reason": "Urgent safety hazard reported (e.g. burning smell); routine slot blocked and escalated to emergency coordinator.",
    "extracted_details": {
      "language": "hinglish",
      "appliance_type": "RO Purifier",
      "problem_description": "RO se bahut kam paani aa raha hai, aur thoda jalne ki boo bhi aa rahi hai power adapter se.",
      "address_landmark": "Petrol pump ke peeche, Kothrud",
      "preferred_slot": null,
      "slot_confidence": "low",
      "final_intent": "escalate_urgent",
      "safety_hazard": true,
      "do_not_call": false,
      "customer_question": null
    },
    "rag_question": null,
    "transcript_turns": 5,
    "escalated_at": "2026-12-30T11:12:59.737378+00:00"
  },
  "created_at": "2026-12-30T11:12:59.737378+00:00",
  "_id": "d37c560d-f3a3-45aa-a0c7-2fc0c9736ba7"
}
```
