from langgraph.graph import END, StateGraph

from . import nodes
from .state import ComplaintState


def _confirmation_gate(state: dict) -> str:
    """Human-in-the-loop: pause if the agent isn't confident."""
    return "wait" if state.get("needs_confirmation") else "continue"


# ── Graph 1: full filing flow (perceive → … → report) ──
filing_builder = StateGraph(ComplaintState)
filing_builder.add_node("perceive", nodes.perceive)
filing_builder.add_node("route", nodes.route)
filing_builder.add_node("draft", nodes.draft)
filing_builder.add_node("file", nodes.file_complaint)
filing_builder.add_node("report", nodes.report)

filing_builder.set_entry_point("perceive")
filing_builder.add_conditional_edges(
    "perceive", _confirmation_gate,
    {"wait": END, "continue": "route"})
filing_builder.add_edge("route", "draft")
filing_builder.add_edge("draft", "file")
filing_builder.add_edge("file", "report")
filing_builder.add_edge("report", END)
filing_graph = filing_builder.compile()

# ── Graph 2: resume after human confirmation ──
resume_builder = StateGraph(ComplaintState)
resume_builder.add_node("route", nodes.route)
resume_builder.add_node("draft", nodes.draft)
resume_builder.add_node("file", nodes.file_complaint)
resume_builder.add_node("report", nodes.report)
resume_builder.set_entry_point("route")
resume_builder.add_edge("route", "draft")
resume_builder.add_edge("draft", "file")
resume_builder.add_edge("file", "report")
resume_builder.add_edge("report", END)
resume_graph = resume_builder.compile()

# ── Graph 3: autonomous follow-up flow ──
followup_builder = StateGraph(ComplaintState)
followup_builder.add_node("track", nodes.track)
followup_builder.add_node("escalate", nodes.escalate)
followup_builder.add_node("report", nodes.report)
followup_builder.set_entry_point("track")
followup_builder.add_edge("track", "escalate")
followup_builder.add_edge("escalate", "report")
followup_builder.add_edge("report", END)
followup_graph = followup_builder.compile()