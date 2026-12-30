# 3-Minute Demo Video Script & 20-Minute Review Guide

## Part A: 3-Minute Demo Script

| Time | What to Show on Screen | What to Say |
| --- | --- | --- |
| **0:00 – 0:25** | Open `README.md` & `docs/flow_diagram.md` | "I built a Voice AI Agent for a home appliance repair service with 10 visits, 3 technicians, and 4 waitlist customers using LangGraph, LangChain, RAG, LangSmith, PostgreSQL, and MongoDB." |
| **0:25 – 1:10** | Run `python -m src.main simulate` in terminal | Show all 10 visits processed (English, Hindi, Hinglish), the intent-flip cancellation backfilling a waitlist customer, the urgent burning-smell escalation, and `Double-bookings found: 0`. Highlight the final schedule table by technician. |
| **1:10 – 1:55** | Run `python -m src.main tests` & open `docs/test_case_results.md` | Briefly walk through the 8 required test cases: wrong key `7`, no answer, press 1 then "not home", vague "after lunch, maybe", full slot blocked, burning smell safety warning, unknown repair cost RAG miss, and DND opt-out saved to DB. |
| **1:55 – 2:25** | Open `docs/sql_mongo_demo.md` & `db/postgres/schema.sql` | Show the `UNIQUE (technician_id, visit_date, slot_start)` double-booking constraint, the SQL schedule-by-technician query, one saved MongoDB transcript/JSON document, and the `sent_to_human: true` query. |
| **2:25 – 2:45** | Open LangSmith dashboard (1 success trace + 1 failed trace) | Show the successful Hinglish run (`assignment_trace_SUCCESS`) and the intentionally failed run (`assignment_trace_FAILED`) captured cleanly in LangSmith. |
| **2:45 – 3:00** | Open `docs/integration_design.md` | Summarize the 1-page architecture: APIs, webhooks, PostgreSQL vs MongoDB split, idempotency, retries, and safety/human-handoff flow. |

## Part B: 20-Minute Review Cheat Sheet (Key Questions & Answers)

1. **Why PostgreSQL for schedules and MongoDB for transcripts?**
   - Schedules, customers, DND flags, waiting lists, and slot locks need **ACID transactions, foreign keys, and `UNIQUE` constraints** so a technician can never be double-booked.
   - Transcripts, extracted Hindi/English JSON, RAG metadata, and decision logs vary in shape across conversations (e.g. a no-answer call has no extracted JSON) — document storage in MongoDB handles evolving schemas cleanly and keeps fast ops queries like `{ sent_to_human: true }`.
2. **How do you guarantee the same technician slot is never booked twice?**
   - Two layers: (1) `find_available_technician()` filters out busy slots and picks a skill-matched technician; (2) **hard DB guard** `CONSTRAINT uq_technician_date_slot UNIQUE (technician_id, visit_date, slot_start)` inside `final_schedule`. Even under a race condition, the DB rejects the second insert and rolls back safely.
3. **Why did you add an explicit guard in RAG for `"How much will the repair cost?"`?**
   - Our FAQ contains the fixed INR 299 inspection fee and routine cleaning prices, NOT custom repair quotes. TF-IDF could partially match words like "cost" or "repair". The threshold + undiagnosed-cost guard guarantees zero hallucinated quotes and cleanly escalates to a human.
4. **How does the graph handle Hindi / Hinglish input?**
   - Both the LangChain structured-output prompt (`src/prompts.py`) and the offline deterministic fallback recognize Devanagari Hindi, Roman Hinglish, and English phrases for slots, landmarks, cancellations, safety hazards, and DND requests.
5. **What happens if a customer presses `1` and then says `"Actually, I will not be home"`?**
   - `calling_node` initially records `confirmed`, routes to `detail_node`, which overrides `final_intent = "cancel"` and `call_outcome = "cancelled_after_confirm"`. `decision_node` frees the visit's slot and immediately promotes a waiting-list customer into it.
6. **What happens in production if Twilio/LLM fails?**
   - Covered in `docs/integration_design.md`: exponential backoff retries (except DND numbers), idempotency keys on webhooks, DLQ, circuit breaker to IVR-only fallback, and LangSmith error tracing.
