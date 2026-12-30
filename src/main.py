"""CLI entrypoint for the HomeFix Voice AI Agent."""

from __future__ import annotations

import argparse
import json

from rich.console import Console
from rich.table import Table

from src.agents.calling_agent import IVR_PROMPT
from src.config import load_settings
from src.graph import build_voice_agent_graph
from src.llm import resolve_provider
from src.rag import FAQRAGService
from src.repositories.postgres_repo import ScheduleRepository
from src.runner import run_batch_simulation, run_eight_test_cases, run_langsmith_demo_traces
from src.scenarios import load_mock_scenario

console = Console()


def cmd_simulate() -> None:
    summary = run_batch_simulation()
    console.print(f"\n[bold green]Simulation complete[/bold green] (SQL: `{summary['sql_backend']}`, Logs: `{summary['mongo_backend']}`, LLM: `{resolve_provider()}`)")
    console.print(f"Double-bookings found: [bold]{summary['double_bookings_found']}[/bold] | Human handoffs: [bold]{summary['human_handoffs_count']}[/bold]\n")

    table = Table(title=f"Call Outcomes for {summary['service_date']}")
    for col in ("Case", "Customer", "DTMF", "Outcome", "Action", "Human?", "Reason"):
        table.add_column(col)
    for row in summary["calls_processed"]:
        table.add_row(
            row["case_id"],
            row["customer"],
            str(row["dtmf"] if row["dtmf"] is not None else "no_ans"),
            str(row["call_outcome"]),
            str(row["decision_action"]),
            "Yes" if row["sent_to_human"] else "No",
            str(row["reason"]),
        )
    console.print(table)

    sched = Table(title="Final Schedule by Technician")
    for col in ("Technician", "Slot", "Customer", "Appliance", "Source"):
        sched.add_column(col)
    for row in summary["final_schedule_by_technician"]:
        sched.add_row(
            row["technician"],
            row["slot_label"],
            row["customer"],
            row["appliance_type"],
            row["source_type"],
        )
    console.print(sched)
    console.print("\nSaved: `outputs/simulation_summary.json` and `docs/sql_mongo_demo.md`")


def cmd_tests() -> None:
    results = run_eight_test_cases()
    table = Table(title="8 Required Assignment Test Cases")
    for col in ("Case", "Scenario", "Outcome", "Action", "Human?", "One-Line Reason"):
        table.add_column(col)
    for r in results:
        table.add_row(
            r["case_id"],
            r["title"],
            str(r["call_outcome"]),
            str(r["action"]),
            "Yes" if r["sent_to_human"] else "No",
            str(r["reason"]),
        )
    console.print(table)
    console.print("\nSaved: `outputs/test_case_results.json` and `docs/test_case_results.md`")


def cmd_traces() -> None:
    summary = run_langsmith_demo_traces()
    console.print(json.dumps(summary, indent=2))
    if not summary["tracing_enabled"]:
        console.print(
            "\n[yellow]Note:[/yellow] Add `LANGCHAIN_API_KEY` to `.env` (with `LANGCHAIN_TRACING_V2=true`) "
            "and re-run `python -m src.main traces` to upload both traces directly to LangSmith."
        )


def cmd_interactive() -> None:
    cfg = load_settings()
    scenario = load_mock_scenario()
    repo = ScheduleRepository(db_path=cfg.output_dir / "interactive.db", force_local=True)
    repo.reset_and_seed(scenario)
    rag = FAQRAGService()
    graph = build_voice_agent_graph(repo, rag)

    console.print("\n[bold cyan]HomeFix Voice AI Agent — Interactive Simulator[/bold cyan]")
    console.print(f"[dim]LLM provider: {resolve_provider()} | Service date: {scenario['service_date']}[/dim]\n")
    console.print(f"[bold]Agent:[/bold] {IVR_PROMPT}")
    dtmf = input("Enter DTMF key (1/2/3/7 or blank for no answer): ").strip()
    follow_up = ""
    if dtmf in ("1", "3", ""):
        follow_up = input("Enter customer reply in Hindi, Hinglish, or English (or blank): ").strip()

    cid, vid = repo.ensure_customer_and_visit(
        customer_name="Interactive Demo User",
        phone_number="+91-9999999999",
        preferred_lang="hinglish",
        visit_date=scenario["service_date"],
        requested_slot="09:00-11:00",
        appliance_type="AC",
        problem_summary="AC repair visit",
        address_landmark="Near Demo Plaza",
    )
    out = graph.invoke(
        {
            "case_id": "INTERACTIVE-01",
            "visit_id": vid,
            "customer_id": cid,
            "customer_name": "Interactive Demo User",
            "customer_phone": "+91-9999999999",
            "preferred_lang": "hinglish",
            "visit_date": scenario["service_date"],
            "original_slot": "09:00-11:00",
            "appliance_type": "AC",
            "default_problem": "AC repair visit",
            "default_landmark": "Near Demo Plaza",
            "already_dnd": False,
            "dtmf_key": dtmf or None,
            "follow_up_text": follow_up,
            "attempt_number": 1,
            "transcript": [],
        }
    )
    console.print("\n[bold green]Outcome:[/bold green]", out.get("call_outcome"))
    console.print("[bold green]Agent Reply:[/bold green]", out.get("final_message"))
    console.print("[bold green]Reason:[/bold green]", (out.get("decision_result") or {}).get("reason"))
    if out.get("extracted_details"):
        console.print("\n[bold]Extracted JSON:[/bold]")
        console.print(json.dumps(out["extracted_details"], indent=2, ensure_ascii=False))
    if out.get("rag_result"):
        console.print("\n[bold]RAG Result:[/bold]")
        console.print(json.dumps(out["rag_result"], indent=2, ensure_ascii=False))
    repo.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="HomeFix Appliance Repair Voice AI Agent CLI")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("simulate", help="Run all 10 tomorrow visits + waiting list backfill")
    sub.add_parser("tests", help="Run all 8 required assignment test cases")
    sub.add_parser("demo-db", help="Alias for simulate: seeds DBs and writes SQL + Mongo demo outputs")
    sub.add_parser("traces", help="Run 1 successful and 1 failed execution for LangSmith")
    sub.add_parser("interactive", help="Simulate a live customer call in Hindi/English")

    args = parser.parse_args()
    if args.command in ("simulate", "demo-db"):
        cmd_simulate()
    elif args.command == "tests":
        cmd_tests()
    elif args.command == "traces":
        cmd_traces()
    elif args.command == "interactive":
        cmd_interactive()


if __name__ == "__main__":
    main()
