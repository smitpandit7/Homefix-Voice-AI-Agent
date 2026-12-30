# HomeFix Voice AI Agent — AI/ML Intern Assignment

A complete **LangGraph + LangChain + RAG + LangSmith + PostgreSQL + MongoDB** multi-agent system that calls customers to confirm tomorrow's home appliance repair visits, collects details in **Hindi, Hinglish, or English**, prevents double-booking, backfills freed slots from the waiting list, answers FAQs via RAG, and escalates urgent or unclear cases to a human.

---

## Scenario Covered

- **10 booked visits** for tomorrow (`2026-12-31`)
- **3 technicians** with appliance skills and max daily capacity
- **4 waiting list customers** for automatic backfill when visits cancel
- **Mock data only** (`data/mock_scenario.json`)

## Repository Structure

```text
.
├── docker-compose.yml              # PostgreSQL 16 + MongoDB 7 (auto-seeds schema & mock data)
├── .env.example                    # LLM provider, LangSmith, Postgres & MongoDB settings
├── requirements.txt
├── db/
│   ├── postgres/
│   │   ├── schema.sql              # Full DDL with UNIQUE (technician_id, visit_date, slot_start)
│   │   ├── seed.sql                # 3 technicians, 10 visits, 4 waiting list customers
│   │   └── queries.sql             # Schedule-by-technician query & double-booking proof query
│   └── mongo/
│       ├── queries.js              # Indexes + query finding cases sent to a human
│       └── sample_document.json    # Saved transcript, extracted JSON & decision log example
├── data/
│   ├── faq_price_list.md           # Hand-authored FAQ & standard service price list
│   ├── mock_scenario.json          # 10 visits, 3 technicians, 4 waitlist customers
│   └── finetune_samples.jsonl      # 10 Hindi/Hinglish/English -> JSON training samples
├── docs/
│   ├── flow_diagram.md             # Mermaid LangGraph workflow & routing rules
│   ├── integration_design.md       # 1-page no-code integration design (APIs, webhooks, DBs, failures)
│   ├── demo_script.md              # 3-minute demo video script + 20-minute review Q&A
│   ├── sql_mongo_demo.md           # Generated SQL & MongoDB demo outputs
│   └── test_case_results.md        # Generated results for all 8 required test cases
├── src/
│   ├── config.py                   # Env config & slot definitions
│   ├── schemas.py                  # Pydantic structured outputs & LangGraph AgentState
│   ├── llm.py                      # LangChain factory (Gemini / OpenAI / Groq / Anthropic / mock)
│   ├── prompts.py                  # LangChain ChatPromptTemplate prompts
│   ├── rag.py                      # LangChain Document splitter + TF-IDF cosine RAG + miss guard
│   ├── agents/
│   │   ├── calling_agent.py        # IVR prompt, DTMF 1/2/3, wrong key, no answer, DND
│   │   ├── detail_agent.py         # Bilingual extraction -> structured JSON + safety/flip detection
│   │   ├── decision_agent.py       # Slot lock, waitlist backfill, human handoff + 1-line reasons
│   │   └── human_handoff.py        # Escalation packet builder (queue + SLA)
│   ├── repositories/
│   │   ├── postgres_repo.py        # psycopg PostgreSQL repo + SQLite mirror (same UNIQUE guard)
│   │   └── mongo_repo.py           # pymongo MongoDB repo + local JSONL mirror
│   ├── graph.py                    # Compiled LangGraph StateGraph
│   ├── scenarios.py                # 10-visit scenario loader + 8 required test cases
│   ├── runner.py                   # Batch simulation, test runner, LangSmith trace generator
│   └── main.py                     # CLI: simulate | tests | demo-db | traces | interactive
├── scripts/
│   └── run_langsmith_traces.py     # Generates 1 successful + 1 failed LangSmith trace
└── tests/
    └── test_voice_agent.py         # Automated pytest suite
```

---

## Quick Setup & Run

### 1. Install dependencies & configure `.env`

```powershell
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Optional: add any **one** LLM key in `.env` (`GOOGLE_API_KEY`, `OPENAI_API_KEY`, `GROQ_API_KEY`, or `ANTHROPIC_API_KEY`) to switch from offline deterministic fallback to live LangChain structured LLM calls. Add `LANGCHAIN_API_KEY` (with `LANGCHAIN_TRACING_V2=true`) to push traces to LangSmith.

### 2. Start PostgreSQL & MongoDB (via Docker)

```powershell
docker compose up -d
```

> **Note:** If Docker isn't running yet, the app automatically falls back to a **schema-identical local SQLite DB + JSONL document store** enforcing the exact same `UNIQUE (technician_id, visit_date, slot_start)` constraint, so every command and test works immediately out of the box.

### 3. Run the commands

```powershell
# Run tomorrow's 10-visit simulation + waitlist backfill + DB demo report
python -m src.main simulate

# Run all 8 required test cases and write docs/test_case_results.md
python -m src.main tests

# Interactive simulator (type replies in Hindi, Hinglish, or English!)
python -m src.main interactive

# Generate 1 successful + 1 failed LangSmith trace
python -m src.main traces

# Run automated pytest verification
pytest -v
```

---

## Why PostgreSQL vs. MongoDB?

| Database | Data Stored | Why It Belongs Here |
| --- | --- | --- |
| **PostgreSQL** | `customers`, `visits`, `technicians`, `waiting_list`, `call_responses`, `final_schedule` | Highly relational transactional data requiring **foreign keys, ACID transactions, and hard uniqueness constraints**. For example, `do_not_call` must update atomically, and `final_schedule` must prevent two concurrent calls from booking the same technician slot. |
| **MongoDB** | `call_logs` (full transcripts, extracted Hindi/English JSON, RAG scores, decision logs, handoff packets) | Variable-shape, nested, append-heavy documents (e.g., an unanswered call has no extracted JSON, while an escalated call adds a RAG score and safety packet). MongoDB stores complete call context in one document for fast ops queries like `{ sent_to_human: true }`. |

## How Double-Booking Is Prevented

1. **Application check:** `find_available_technician()` only returns active technicians without an existing booking in `(visit_date, slot_start)` and prefers matching appliance skills.
2. **Database hard constraint:** `final_schedule` defines:
   ```sql
   CONSTRAINT uq_technician_date_slot UNIQUE (technician_id, visit_date, slot_start)
   ```
   Even under a race condition, the database rejects the conflicting insert, rolls back the transaction, and escalates to a human with alternative open slots. Verified by `test_double_booking_prevented_by_db_constraint` in `tests/test_voice_agent.py`.

---

## LangSmith Traces (1 Success + 1 Failed)

### Submitted Trace Links

| Trace Type | Run Name | Public LangSmith URL |
| --- | --- | --- |
| Successful run | `assignment_trace_SUCCESS` | [View Success Trace](https://smith.langchain.com/public/d52dcde8-d53a-4ce5-92cf-7e60ce5a3560/r/01a2c6ab-3c06-7573-a22b-e5eb9e691498?start_time=2026-12-30T11%3A17%3A20.516439Z) |
| Failed run | `assignment_trace_FAILED` | [View Failed Trace](https://smith.langchain.com/public/0e36de18-936f-4161-8621-c58746db74d9/r/01a2c6ab-3c55-71e0-b66a-af34f44c48c6?start_time=2026-12-30T11%3A17%3A20.595821Z) |

### How to Reproduce These Traces

1. Sign in to [smith.langchain.com](https://smith.langchain.com) and create an API key.
2. Add `LANGCHAIN_TRACING_V2=true`, `LANGCHAIN_API_KEY=...`, and `LANGCHAIN_PROJECT=voice-ai-repair-agent` to `.env`.
3. Run:
   ```powershell
   python -m src.main traces
   ```
   - `assignment_trace_SUCCESS`: Hinglish confirmation + slot booking
   - `assignment_trace_FAILED`: intentional `RuntimeError` inside `detail_node` simulating malformed JSON output

---

## Assignment Checklist (100 Marks)

- [x] **Calling agent:** exact IVR prompt, handles `1`, `2`, `3`, wrong key (`7`), no answer, and DND (`src/agents/calling_agent.py`)
- [x] **Detail agent:** Hindi / Hinglish / English -> structured JSON via LangChain (`src/agents/detail_agent.py`)
- [x] **Decision agent:** skill-matched schedule, waitlist backfill, human handoff, 1-line reasons (`src/agents/decision_agent.py`)
- [x] **LangGraph:** `StateGraph` with shared state, conditional routing, RAG node & human handoff (`src/graph.py`)
- [x] **RAG:** FAQ & price list with strict threshold + unknown repair cost escalation (`src/rag.py`, `data/faq_price_list.md`)
- [x] **Databases:** PostgreSQL schema/queries + double-booking constraint + MongoDB document/query (`db/`, `docs/sql_mongo_demo.md`)
- [x] **8 Test Cases:** all passing and documented (`docs/test_case_results.md`, `tests/test_voice_agent.py`)
- [x] **Fine-tuning data:** 10 Hindi/Hinglish/English JSONL samples (`data/finetune_samples.jsonl`)
- [x] **Flow diagram & 1-page integration design:** (`docs/flow_diagram.md`, `docs/integration_design.md`)
- [x] **LangSmith traces:** 1 successful + 1 failed public trace linked above (`scripts/run_langsmith_traces.py`)
- [x] **3-minute demo script & Q&A:** (`docs/demo_script.md`)
