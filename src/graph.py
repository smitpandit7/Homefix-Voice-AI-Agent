"""LangGraph StateGraph wiring Calling, Detail, RAG, Decision, and Human Handoff agents."""

from __future__ import annotations

from typing import Any, Literal

from langgraph.graph import END, START, StateGraph

from src.agents.calling_agent import IVR_PROMPT, run_calling_agent
from src.agents.decision_agent import run_decision_agent
from src.agents.detail_agent import run_detail_agent
from src.agents.human_handoff import build_human_handoff_packet
from src.rag import FAQRAGService
from src.repositories.postgres_repo import ScheduleRepository
from src.schemas import AgentState, CustomerDetailExtraction


def build_voice_agent_graph(repo: ScheduleRepository, rag_service: FAQRAGService):
    """Compile and return the LangGraph workflow with conditional routing and human handoff."""

    def calling_node(state: AgentState) -> dict[str, Any]:
        transcript = list(state.get("transcript", []))
        transcript.append({"speaker": "agent", "text": IVR_PROMPT})

        dtmf = state.get("dtmf_key")
        follow_up = state.get("follow_up_text", "")
        attempt = state.get("attempt_number", 1)

        if dtmf is not None and str(dtmf).strip() != "":
            transcript.append({"speaker": "customer", "text": f"DTMF: {dtmf}"})
        elif follow_up:
            transcript.append({"speaker": "customer", "text": follow_up})
        else:
            transcript.append({"speaker": "customer", "text": "(no answer)"})

        result = run_calling_agent(
            dtmf_key=dtmf,
            follow_up_text=follow_up,
            attempt_number=attempt,
            already_dnd=state.get("already_dnd", False),
        )
        transcript.append({"speaker": "agent", "text": result.bot_reply})

        # Handle one polite retry on wrong key if a retry DTMF was supplied
        retry_dtmf = state.get("retry_dtmf_key")
        if result.call_outcome == "wrong_key" and retry_dtmf is not None:
            transcript.append({"speaker": "customer", "text": f"DTMF: {retry_dtmf}"})
            result = run_calling_agent(
                dtmf_key=retry_dtmf,
                follow_up_text=follow_up,
                attempt_number=attempt + 1,
                already_dnd=state.get("already_dnd", False),
            )
            transcript.append({"speaker": "agent", "text": result.bot_reply})

        return {
            "calling_result": result.model_dump(),
            "call_outcome": result.call_outcome,
            "transcript": transcript,
            "route_next": "detail" if result.should_collect_details else "decision",
        }

    def detail_node(state: AgentState) -> dict[str, Any]:
        # Intentional failure path for LangSmith failed-trace demonstration
        if state.get("force_failure"):
            raise RuntimeError(
                "Simulated LLM structured-output failure: malformed JSON returned during Hindi detail extraction."
            )

        transcript = list(state.get("transcript", []))
        customer_text = state.get("follow_up_text", "")
        if customer_text:
            transcript.append({"speaker": "customer", "text": customer_text})

        calling_res = state.get("calling_result", {})
        extracted = run_detail_agent(
            customer_text=customer_text,
            appliance_type=state.get("appliance_type", ""),
            original_slot=state.get("original_slot", "09:00-11:00"),
            initial_outcome=calling_res.get("call_outcome", "confirmed"),
            default_problem=state.get("default_problem"),
            default_landmark=state.get("default_landmark"),
        )

        # Compute refined call_outcome (intent flip, safety, DND)
        call_outcome = calling_res.get("call_outcome", "confirmed")
        if extracted.do_not_call:
            call_outcome = "do_not_call"
        elif extracted.safety_hazard:
            call_outcome = "urgent_safety"
            transcript.append(
                {
                    "speaker": "agent",
                    "text": (
                        "Safety alert: Please turn off and unplug the appliance immediately "
                        "(or switch off the MCB breaker) and keep clear. I am escalating this "
                        "urgently to our human emergency coordinator right now."
                    ),
                }
            )
        elif call_outcome == "confirmed" and extracted.final_intent == "cancel":
            call_outcome = "cancelled_after_confirm"
            transcript.append(
                {
                    "speaker": "agent",
                    "text": (
                        "Thanks for letting us know you won't be home. I have cancelled tomorrow's visit "
                        "and freed the slot for our waiting list."
                    ),
                }
            )

        route_next = "faq_rag" if extracted.customer_question else "decision"
        return {
            "extracted_details": extracted.model_dump(),
            "call_outcome": call_outcome,
            "transcript": transcript,
            "route_next": route_next,
        }

    def faq_rag_node(state: AgentState) -> dict[str, Any]:
        transcript = list(state.get("transcript", []))
        extracted_dict = state.get("extracted_details", {})
        question = extracted_dict.get("customer_question") or state.get("follow_up_text", "")
        rag_ans = rag_service.answer(question)
        transcript.append({"speaker": "agent", "text": rag_ans.answer})
        return {
            "rag_result": rag_ans.model_dump(),
            "transcript": transcript,
        }

    def decision_node(state: AgentState) -> dict[str, Any]:
        extracted_dict = state.get("extracted_details")
        extracted = CustomerDetailExtraction(**extracted_dict) if extracted_dict else None
        calling_res = state.get("calling_result", {})

        decision = run_decision_agent(
            repo=repo,
            visit_id=state["visit_id"],
            customer_id=state["customer_id"],
            customer_name=state["customer_name"],
            visit_date=state["visit_date"],
            original_slot=state["original_slot"],
            appliance_type=state["appliance_type"],
            initial_outcome=calling_res.get("call_outcome", "no_answer"),
            extracted=extracted,
            rag_result=state.get("rag_result"),
        )

        # Keep final message crisp and aligned with the customer outcome
        transcript = list(state.get("transcript", []))
        if decision.action == "schedule_confirmed":
            msg = f"Your visit is confirmed for {decision.assigned_slot} with technician {decision.assigned_technician_name}."
            transcript.append({"speaker": "agent", "text": msg})
        elif decision.action == "schedule_rescheduled":
            msg = f"Your visit has been rescheduled to {decision.assigned_slot} with technician {decision.assigned_technician_name}."
            transcript.append({"speaker": "agent", "text": msg})
        elif decision.action == "cancel_and_backfill":
            msg = f"Visit cancelled. Freed slot {decision.assigned_slot} backfilled by {decision.waitlist_backfill_customer}."
        elif decision.action == "dnd_stopped":
            msg = "Number marked Do Not Call. No further automated calls will be placed."
            if state.get("extracted_details", {}).get("do_not_call"):
                transcript.append({"speaker": "agent", "text": msg})
        elif decision.action == "human_handoff" and not state.get("extracted_details", {}).get("safety_hazard"):
            if decision.alternative_slots:
                msg = (
                    f"Slot {state.get('extracted_details', {}).get('preferred_slot') or state['original_slot']} is full. "
                    f"Available alternatives: {', '.join(decision.alternative_slots[:2])}. Escalated to a human agent."
                )
            elif state.get("rag_result", {}).get("escalate_to_human"):
                msg = state["rag_result"]["answer"]
            else:
                msg = f"I am passing this to a human team member: {decision.human_handoff_reason}"
            transcript.append({"speaker": "agent", "text": msg})
        else:
            msg = decision.reason

        final_call_outcome = state.get("call_outcome", "needs_human")
        if decision.action == "human_handoff" and final_call_outcome not in ("wrong_key", "no_answer", "urgent_safety"):
            final_call_outcome = "needs_human"

        return {
            "decision_result": decision.model_dump(),
            "call_outcome": final_call_outcome,
            "final_message": msg,
            "sent_to_human": decision.sent_to_human,
            "transcript": transcript,
            "route_next": "human_handoff" if decision.sent_to_human else "end",
        }

    def human_handoff_node(state: AgentState) -> dict[str, Any]:
        decision = state.get("decision_result", {})
        packet = build_human_handoff_packet(
            case_id=state.get("case_id", f"VISIT-{state['visit_id']}"),
            visit_id=state["visit_id"],
            customer_name=state["customer_name"],
            customer_phone=state["customer_phone"],
            urgency=decision.get("urgency", "normal"),
            reason=decision.get("human_handoff_reason") or decision.get("reason", "Escalated to human"),
            extracted_details=state.get("extracted_details", {}),
            transcript=state.get("transcript", []),
            rag_result=state.get("rag_result"),
        )
        return {"human_handoff_packet": packet, "sent_to_human": True}

    def route_after_calling(state: AgentState) -> Literal["detail", "decision"]:
        return "detail" if state.get("route_next") == "detail" else "decision"

    def route_after_detail(state: AgentState) -> Literal["faq_rag", "decision"]:
        return "faq_rag" if state.get("route_next") == "faq_rag" else "decision"

    def route_after_decision(state: AgentState) -> Literal["human_handoff", "__end__"]:
        return "human_handoff" if state.get("route_next") == "human_handoff" else END

    workflow = StateGraph(AgentState)
    workflow.add_node("calling", calling_node)
    workflow.add_node("detail", detail_node)
    workflow.add_node("faq_rag", faq_rag_node)
    workflow.add_node("decision", decision_node)
    workflow.add_node("human_handoff", human_handoff_node)

    workflow.add_edge(START, "calling")
    workflow.add_conditional_edges("calling", route_after_calling)
    workflow.add_conditional_edges("detail", route_after_detail)
    workflow.add_edge("faq_rag", "decision")
    workflow.add_conditional_edges("decision", route_after_decision)
    workflow.add_edge("human_handoff", END)

    return workflow.compile()
