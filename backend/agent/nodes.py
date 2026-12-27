import uuid

from . import tools
from database import log_event, save_complaint, update_fields

CONFIDENCE_THRESHOLD = 0.75


# ── NODE 1: PERCEIVE ─────────────────────────────────
def perceive(state: dict) -> dict:
    result = tools.analyze_image(
        state["image_path"], state.get("user_description", ""))
    needs_confirmation = result["confidence"] < CONFIDENCE_THRESHOLD

    trace = [
        f"👁️ PERCEIVE: Analyzed photo → '{result['issue_type']}' "
        f"(severity {result['severity']}/10, confidence {result['confidence']:.0%})"
    ]
    if result.get("mode") == "offline":
        trace = [
            f"PERCEIVE: Gemini key is not configured; description clues suggest "
            f"'{result['issue_type']}'. The photo was not analyzed."
        ]
    if needs_confirmation:
        trace.append("⚠️ Low confidence — requesting human confirmation before acting")

    return {
        "issue_type": result["issue_type"],
        "severity": result["severity"],
        "confidence": result["confidence"],
        "issue_summary": result["summary"],
        "needs_confirmation": needs_confirmation,
        "status": "AWAITING_CONFIRMATION" if needs_confirmation else "PERCEIVED",
        "trace": trace,
    }


# ── NODE 2: REASON / ROUTE ───────────────────────────
def route(state: dict) -> dict:
    auth = tools.lookup_authority(
        state["issue_type"], state.get("location", {}).get("ward"))
    return {
        "authority": auth,
        "status": "ROUTED",
        "trace": [f"🧭 REASON: Jurisdiction determined → {auth['name']}"],
    }


# ── NODE 3: DRAFT ────────────────────────────────────
def draft(state: dict) -> dict:
    body = tools.draft_complaint(
        state["issue_type"], state["severity"], state["issue_summary"],
        state["location"], state["user_contact"], state["authority"])
    return {
        "complaint_draft": body,
        "status": "DRAFTED",
        "trace": ["✍️ DRAFT: Formal complaint composed"],
    }


# ── NODE 4: ACT (file it) ────────────────────────────
def file_complaint(state: dict) -> dict:
    tracking_id = "NF-" + uuid.uuid4().hex[:8].upper()
    subject = (f"Civic Complaint [{tracking_id}] — "
               f"{state['issue_type'].title()} (Severity {state['severity']}/10)")
    tools.send_email(state["authority"]["email"], subject, state["complaint_draft"])

    save_complaint(state, tracking_id)
    log_event(state["complaint_id"], "FILED",
              f"Complaint filed with {state['authority']['name']}")

    return {
        "tracking_id": tracking_id,
        "status": "FILED",
        "trace": [f"📮 ACT: Emailed to {state['authority']['name']} "
                  f"→ Tracking ID {tracking_id}"],
        "citizen_updates": [
            f"✅ Your complaint {tracking_id} has been filed with "
            f"{state['authority']['name']}. I'll keep tracking it for you."
        ],
    }


# ── NODE 5: TRACK ────────────────────────────────────
def track(state: dict) -> dict:
    trace = [f"🔍 TRACK: Status = {state['status']}, "
             f"open for {state.get('days_open', 0)} days, "
             f"follow-ups sent: {state.get('follow_up_count', 0)}"]
    return {"trace": trace}


# ── NODE 6: ESCALATE ─────────────────────────────────
def escalate(state: dict) -> dict:
    cid = state["complaint_id"]

    if state["status"] == "RESOLVED":
        log_event(cid, "RESOLVED", "Authority marked issue resolved. Case closed.")
        return {
            "trace": ["✅ TRACK: Resolved by authority. Closing case."],
            "citizen_updates": [
                f"🎉 Great news! Your complaint {state['tracking_id']} "
                "has been marked resolved. Thank you for being an active citizen!"
            ],
        }

    level = state.get("escalation_level", 0)
    ladder = state["authority"].get("escalation", [])

    # Levels 1..N: escalate up the ladder
    if level < len(ladder):
        target = ladder[level]
        letter = tools.draft_escalation(
            state["tracking_id"], state["issue_type"], state.get("days_open", 0),
            state.get("complaint_draft", ""), target, state["authority"])
        tools.send_email(
            target["email"],
            f"ESCALATION — Unresolved Complaint {state['tracking_id']} "
            f"({state.get('days_open', 0)} days)", letter)

        update_fields(cid, status="ESCALATED",
                      escalation_level=level + 1,
                      follow_up_count=state.get("follow_up_count", 0) + 1)
        log_event(cid, "ESCALATED",
                  f"Escalated to {target['name']} (level {level + 1})")

        return {
            "status": "ESCALATED",
            "escalation_level": level + 1,
            "follow_up_count": state.get("follow_up_count", 0) + 1,
            "escalation_letter": letter,
            "trace": [f"⏫ ESCALATE L{level + 1}: No action in "
                      f"{state.get('days_open', 0)} days → escalated to {target['name']}"],
            "citizen_updates": [
                f"⏫ Update on {state['tracking_id']}: No response from "
                f"{state['authority']['name']}, so I've escalated your case "
                f"to {target['name']}."
            ],
        }

    # Final level: RTI
    rti = tools.draft_rti(
        state["tracking_id"], state["issue_type"], state["location"],
        state["user_contact"], state.get("days_open", 0))
    update_fields(cid, status="RTI_READY", rti_draft=rti)
    log_event(cid, "RTI_READY", "RTI application drafted (final escalation)")

    return {
        "status": "RTI_READY",
        "rti_draft": rti,
        "trace": ["⚖️ ESCALATE FINAL: Ladder exhausted → RTI application drafted "
                  "under RTI Act 2005"],
        "citizen_updates": [
            f"⚖️ Update on {state['tracking_id']}: All escalations exhausted. "
            "I've drafted an RTI application demanding accountability — "
            "review and sign to file it."
        ],
    }


# ── NODE 7: REPORT ───────────────────────────────────
def report(state: dict) -> dict:
    updates = state.get("citizen_updates", [])
    if updates:
        tools.notify_citizen(state["user_contact"], updates[-1])
    return {"trace": ["📣 REPORT: Citizen notified"]}
