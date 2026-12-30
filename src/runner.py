"""Orchestrates batch simulation, 8 test cases, DB demo exports, and LangSmith trace runs."""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from src.config import load_settings
from src.graph import build_voice_agent_graph
from src.rag import FAQRAGService
from src.repositories.mongo_repo import CallLogRepository
from src.repositories.postgres_repo import ScheduleRepository
from src.scenarios import get_eight_test_cases, load_mock_scenario


def _persist_run(
    repo: ScheduleRepository,
    mongo: CallLogRepository,
    state_input: dict[str, Any],
    result: dict[str, Any],
) -> str:
    doc = {
        "case_id": result.get("case_id", state_input["case_id"]),
        "visit_id": state_input["visit_id"],
        "customer_name": state_input["customer_name"],
        "customer_phone": state_input["customer_phone"],
        "call_outcome": result.get("call_outcome"),
        "sent_to_human": bool(result.get("sent_to_human", False)),
        "urgency": (result.get("decision_result") or {}).get("urgency", "normal"),
        "human_handoff_reason": (result.get("decision_result") or {}).get("human_handoff_reason"),
        "transcript": result.get("transcript", []),
        "extracted_json": result.get("extracted_details", {}),
        "rag_result": result.get("rag_result"),
        "decision": {
            "action": (result.get("decision_result") or {}).get("action"),
            "assigned_technician": (result.get("decision_result") or {}).get("assigned_technician_name"),
            "assigned_slot": (result.get("decision_result") or {}).get("assigned_slot"),
            "waitlist_backfill_customer": (result.get("decision_result") or {}).get("waitlist_backfill_customer"),
            "reason": (result.get("decision_result") or {}).get("reason"),
        },
        "human_handoff_packet": result.get("human_handoff_packet"),
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    mongo_id = mongo.insert_call_log(doc)
    calling_res = result.get("calling_result", {})
    repo.save_call_response(
        visit_id=state_input["visit_id"],
        customer_id=state_input["customer_id"],
        attempt_number=int(calling_res.get("attempt_number", 1)),
        raw_dtmf=calling_res.get("raw_dtmf"),
        call_outcome=result.get("call_outcome", "needs_human"),
        bot_reply=result.get("final_message", calling_res.get("bot_reply", "")),
        customer_reply=state_input.get("follow_up_text") or calling_res.get("raw_dtmf") or "",
        mongo_log_id=mongo_id,
    )
    return mongo_id


def run_batch_simulation(force_local: bool = False) -> dict[str, Any]:
    """Run all 10 booked visits for tomorrow + waitlist backfills and save outputs."""
    cfg = load_settings()
    cfg.output_dir.mkdir(parents=True, exist_ok=True)
    scenario = load_mock_scenario()
    service_date = scenario["service_date"]

    repo = ScheduleRepository(force_local=force_local)
    mongo = CallLogRepository(force_local=force_local)
    rag = FAQRAGService()
    graph = build_voice_agent_graph(repo, rag)

    try:
        repo.reset_and_seed(scenario)
        mongo.reset()
        call_results: list[dict[str, Any]] = []

        for visit in scenario["booked_visits"]:
            already_dnd = repo.is_customer_dnd(visit["customer_id"])
            state_input = {
                "case_id": f"VISIT-{visit['visit_id']:02d}",
                "visit_id": visit["visit_id"],
                "customer_id": visit["customer_id"],
                "customer_name": visit["customer_name"],
                "customer_phone": visit["phone_number"],
                "preferred_lang": visit["preferred_lang"],
                "visit_date": service_date,
                "original_slot": visit["requested_slot"],
                "appliance_type": visit["appliance_type"],
                "default_problem": visit["default_problem"],
                "default_landmark": visit["default_landmark"],
                "already_dnd": already_dnd,
                "dtmf_key": visit["dtmf_key"],
                "follow_up_text": visit["follow_up_text"],
                "attempt_number": 1,
                "transcript": [],
            }
            result = graph.invoke(
                state_input,
                config={"run_name": f"visit_{visit['visit_id']}_{visit['customer_name'].replace(' ', '_')}"},
            )
            _persist_run(repo, mongo, state_input, result)
            call_results.append(
                {
                    "case_id": state_input["case_id"],
                    "customer": visit["customer_name"],
                    "slot": visit["requested_slot"],
                    "dtmf": visit["dtmf_key"],
                    "call_outcome": result.get("call_outcome"),
                    "sent_to_human": bool(result.get("sent_to_human")),
                    "decision_action": (result.get("decision_result") or {}).get("action"),
                    "assigned_technician": (result.get("decision_result") or {}).get("assigned_technician_name"),
                    "waitlist_backfill": (result.get("decision_result") or {}).get("waitlist_backfill_customer"),
                    "reason": (result.get("decision_result") or {}).get("reason"),
                }
            )

        schedule = repo.get_schedule_by_technician(service_date)
        human_handoffs = mongo.find_human_handoffs()
        double_bookings = repo.verify_no_double_bookings()
        table_counts = repo.get_table_counts()

        summary = {
            "service_date": service_date,
            "sql_backend": repo.backend,
            "mongo_backend": mongo.backend,
            "table_counts": table_counts,
            "double_bookings_found": double_bookings,
            "calls_processed": call_results,
            "final_schedule_by_technician": schedule,
            "human_handoffs_count": len(human_handoffs),
        }
        (cfg.output_dir / "simulation_summary.json").write_text(
            json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        _write_sql_mongo_demo_md(cfg.docs_dir / "sql_mongo_demo.md", summary, human_handoffs)
        return summary
    finally:
        repo.close()
        mongo.close()


def _write_sql_mongo_demo_md(path: Path, summary: dict[str, Any], human_handoffs: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "# PostgreSQL & MongoDB Demo Outputs",
        "",
        f"- **Service Date:** `{summary['service_date']}`",
        f"- **SQL Backend Used:** `{summary['sql_backend']}` (same schema & `UNIQUE (technician_id, visit_date, slot_start)` constraint as [schema.sql](file:///d:/Internship%20Assignment/db/postgres/schema.sql))",
        f"- **Document Backend Used:** `{summary['mongo_backend']}` (same document structure & query as [queries.js](file:///d:/Internship%20Assignment/db/mongo/queries.js))",
        f"- **Double-Bookings Detected:** `{summary['double_bookings_found']}` (guaranteed `0`)",
        "",
        "## 1. PostgreSQL Table Row Counts",
        "",
        "| Table | Rows |",
        "| --- | ---: |",
    ]
    for tbl, cnt in summary["table_counts"].items():
        lines.append(f"| `{tbl}` | {cnt} |")

    lines.extend(
        [
            "",
            "## 2. SQL Query — Tomorrow's Schedule by Technician",
            "",
            "```sql",
            "SELECT t.full_name AS technician, fs.visit_date, fs.slot_label, c.full_name AS customer,",
            "       v.appliance_type, v.address_landmark, fs.source_type, fs.decision_reason",
            "FROM final_schedule fs",
            "JOIN technicians t ON t.technician_id = fs.technician_id",
            "JOIN customers   c ON c.customer_id   = fs.customer_id",
            "JOIN visits      v ON v.visit_id      = fs.visit_id",
            f"WHERE fs.visit_date = '{summary['service_date']}'",
            "ORDER BY t.full_name, fs.slot_start;",
            "```",
            "",
            "| Technician | Slot | Customer | Appliance | Source | Reason |",
            "| --- | --- | --- | --- | --- | --- |",
        ]
    )
    for row in summary["final_schedule_by_technician"]:
        lines.append(
            f"| {row['technician']} | `{row['slot_label']}` | {row['customer']} | "
            f"{row['appliance_type']} | `{row['source_type']}` | {row['decision_reason']} |"
        )

    lines.extend(
        [
            "",
            "## 3. MongoDB Query — Cases Sent to a Human",
            "",
            "```javascript",
            "db.call_logs.find(",
            "  { sent_to_human: true },",
            "  { _id: 0, case_id: 1, customer_name: 1, call_outcome: 1, urgency: 1, human_handoff_reason: 1 }",
            ").sort({ created_at: -1 });",
            "```",
            "",
            "| Case | Customer | Outcome | Urgency | Handoff Reason |",
            "| --- | --- | --- | --- | --- |",
        ]
    )
    for doc in human_handoffs:
        lines.append(
            f"| `{doc.get('case_id')}` | {doc.get('customer_name')} | `{doc.get('call_outcome')}` | "
            f"`{doc.get('urgency')}` | {doc.get('human_handoff_reason')} |"
        )

    sample_doc = human_handoffs[0] if human_handoffs else {}
    lines.extend(
        [
            "",
            "## 4. Sample Saved MongoDB Document",
            "",
            "```json",
            json.dumps(sample_doc, indent=2, ensure_ascii=False),
            "```",
            "",
        ]
    )
    path.write_text("\n".join(lines), encoding="utf-8")


def run_eight_test_cases(force_local: bool = True) -> list[dict[str, Any]]:
    """Run all 8 required test cases in isolated databases and write docs/test_case_results.md."""
    cfg = load_settings()
    cfg.output_dir.mkdir(parents=True, exist_ok=True)
    scenario = load_mock_scenario()
    service_date = scenario["service_date"]
    test_cases = get_eight_test_cases(service_date)
    rag = FAQRAGService()
    results: list[dict[str, Any]] = []

    for tc in test_cases:
        db_file = cfg.output_dir / f"test_{tc['case_id'].lower()}.db"
        log_file = cfg.output_dir / f"test_{tc['case_id'].lower()}.jsonl"
        if db_file.exists():
            db_file.unlink()
        if log_file.exists():
            log_file.unlink()

        repo = ScheduleRepository(db_path=db_file, force_local=force_local)
        mongo = CallLogRepository(jsonl_path=log_file, force_local=force_local)
        try:
            repo.reset_and_seed(scenario)
            mongo.reset()
            graph = build_voice_agent_graph(repo, rag)

            # For Case 5, deliberately fill all 3 technicians in the 09:00-11:00 slot first
            if tc.get("prefill_slot_full"):
                for idx in range(1, 4):
                    cid, vid = repo.ensure_customer_and_visit(
                        customer_name=f"Already Booked {idx}",
                        phone_number=f"+91-988800000{idx}",
                        preferred_lang="en",
                        visit_date=service_date,
                        requested_slot="09:00-11:00",
                        appliance_type="AC",
                        problem_summary="Routine check",
                        address_landmark="Test area",
                    )
                    repo.book_technician_slot(
                        visit_id=vid,
                        technician_id=idx,
                        customer_id=cid,
                        visit_date=service_date,
                        slot_label="09:00-11:00",
                        source_type="booked",
                        decision_reason="Pre-filled slot to test full-capacity guard.",
                    )

            cid, vid = repo.ensure_customer_and_visit(
                customer_name=tc["customer_name"],
                phone_number=tc["phone_number"],
                preferred_lang=tc["preferred_lang"],
                visit_date=service_date,
                requested_slot=tc["original_slot"],
                appliance_type=tc["appliance_type"],
                problem_summary=tc["default_problem"],
                address_landmark=tc["default_landmark"],
            )

            state_input = {
                "case_id": tc["case_id"],
                "visit_id": vid,
                "customer_id": cid,
                "customer_name": tc["customer_name"],
                "customer_phone": tc["phone_number"],
                "preferred_lang": tc["preferred_lang"],
                "visit_date": service_date,
                "original_slot": tc["original_slot"],
                "appliance_type": tc["appliance_type"],
                "default_problem": tc["default_problem"],
                "default_landmark": tc["default_landmark"],
                "already_dnd": repo.is_customer_dnd(cid),
                "dtmf_key": tc["dtmf_key"],
                "retry_dtmf_key": tc.get("retry_dtmf_key"),
                "follow_up_text": tc["follow_up_text"],
                "attempt_number": 1,
                "transcript": [],
            }
            out = graph.invoke(state_input, config={"run_name": f"test_{tc['case_id']}"})
            _persist_run(repo, mongo, state_input, out)
            decision = out.get("decision_result", {})

            # Extra verification for Case 8: confirm subsequent call is blocked by DND
            dnd_verified = None
            if tc["case_id"] == "TC-08":
                dnd_verified = repo.is_customer_dnd(cid)

            results.append(
                {
                    "case_id": tc["case_id"],
                    "title": tc["title"],
                    "call_outcome": out.get("call_outcome"),
                    "action": decision.get("action"),
                    "sent_to_human": bool(out.get("sent_to_human")),
                    "urgency": decision.get("urgency"),
                    "waitlist_backfill": decision.get("waitlist_backfill_customer"),
                    "dnd_flag_saved": dnd_verified,
                    "agent_reply": out.get("final_message"),
                    "reason": decision.get("reason"),
                    "rag_result": out.get("rag_result"),
                    "extracted_details": out.get("extracted_details"),
                    "double_bookings": repo.verify_no_double_bookings(),
                    "transcript": out.get("transcript", []),
                }
            )
        finally:
            repo.close()
            mongo.close()
            # Clean up per-test temp files
            for p in (db_file, log_file):
                if p.exists():
                    p.unlink()

    (cfg.output_dir / "test_case_results.json").write_text(
        json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    _write_test_case_results_md(cfg.docs_dir / "test_case_results.md", results)
    return results


def _write_test_case_results_md(path: Path, results: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "# Test Case Results (All 8 Required Cases)",
        "",
        "Generated automatically by `python -m src.main tests`.",
        "",
        "| Case | Scenario | Call Outcome | Decision Action | Human Handoff | Urgency | One-Line Reason |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for r in results:
        lines.append(
            f"| `{r['case_id']}` | {r['title']} | `{r['call_outcome']}` | `{r['action']}` | "
            f"{'Yes' if r['sent_to_human'] else 'No'} | `{r['urgency']}` | {r['reason']} |"
        )

    lines.extend(["", "## Detailed Transcripts & Structured Output", ""])
    for r in results:
        lines.append(f"### {r['case_id']}: {r['title']}")
        lines.append(f"- **Final Agent Reply:** {r['agent_reply']}")
        lines.append(f"- **Reason:** {r['reason']}")
        if r.get("waitlist_backfill"):
            lines.append(f"- **Waitlist Backfill:** {r['waitlist_backfill']}")
        if r.get("dnd_flag_saved") is not None:
            lines.append(f"- **DB `do_not_call` Flag Saved:** `{r['dnd_flag_saved']}`")
        if r.get("rag_result"):
            rr = r["rag_result"]
            lines.append(
                f"- **RAG Result:** `found={rr['found']}`, `score={rr['score']}`, `escalate_to_human={rr['escalate_to_human']}`"
            )
        lines.append(f"- **Double-Bookings Found:** `{r['double_bookings']}`")
        lines.append("")
        if r.get("extracted_details"):
            lines.append("```json")
            lines.append(json.dumps(r["extracted_details"], indent=2, ensure_ascii=False))
            lines.append("```")
        lines.append("")

    path.write_text("\n".join(lines), encoding="utf-8")


def run_langsmith_demo_traces() -> dict[str, Any]:
    """Run 1 successful and 1 intentionally failed graph execution for LangSmith tracing."""
    cfg = load_settings()
    if cfg.langchain_api_key:
        os.environ["LANGCHAIN_TRACING_V2"] = "true"
        os.environ["LANGSMITH_TRACING"] = "true"
        os.environ["LANGCHAIN_API_KEY"] = cfg.langchain_api_key
        os.environ["LANGSMITH_API_KEY"] = cfg.langchain_api_key
        os.environ["LANGCHAIN_PROJECT"] = cfg.langchain_project
        os.environ["LANGSMITH_PROJECT"] = cfg.langchain_project

    scenario = load_mock_scenario()
    repo = ScheduleRepository(db_path=cfg.output_dir / "trace_demo.db", force_local=True)
    rag = FAQRAGService()
    graph = build_voice_agent_graph(repo, rag)

    summary: dict[str, Any] = {
        "tracing_enabled": bool(cfg.langchain_api_key),
        "project": cfg.langchain_project,
    }

    try:
        repo.reset_and_seed(scenario)

        # 1. Successful Hindi+English confirmation run
        ok_state = {
            "case_id": "TRACE-SUCCESS-01",
            "visit_id": 1,
            "customer_id": 1,
            "customer_name": "Aarav Mehta",
            "customer_phone": "+91-9810000001",
            "preferred_lang": "hinglish",
            "visit_date": scenario["service_date"],
            "original_slot": "09:00-11:00",
            "appliance_type": "AC",
            "default_problem": "AC not cooling",
            "default_landmark": "Near Metro Gate 2, Indiranagar",
            "dtmf_key": "1",
            "follow_up_text": "Mera split AC cooling nahi kar raha. Near Metro Gate 2, Indiranagar. Subah 9 se 11 baje aa jaiye.",
            "attempt_number": 1,
            "transcript": [],
        }
        ok_out = graph.invoke(ok_state, config={"run_name": "assignment_trace_SUCCESS"})
        summary["success_run"] = {
            "status": "completed",
            "call_outcome": ok_out.get("call_outcome"),
            "reason": (ok_out.get("decision_result") or {}).get("reason"),
        }

        # 2. Failed run (intentionally raises inside detail_node so LangSmith records an error trace)
        fail_state = dict(ok_state)
        fail_state["case_id"] = "TRACE-FAILED-01"
        fail_state["visit_id"] = 2
        fail_state["customer_id"] = 2
        fail_state["force_failure"] = True
        try:
            graph.invoke(fail_state, config={"run_name": "assignment_trace_FAILED"})
        except Exception as exc:
            summary["failed_run"] = {
                "status": "error_captured",
                "error_type": type(exc).__name__,
                "error_message": str(exc),
            }
    finally:
        repo.close()

    cfg.output_dir.mkdir(parents=True, exist_ok=True)
    (cfg.output_dir / "langsmith_trace_summary.json").write_text(
        json.dumps(summary, indent=2), encoding="utf-8"
    )
    return summary
