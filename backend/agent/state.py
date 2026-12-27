from typing import Annotated, Optional, TypedDict
from operator import add


class ComplaintState(TypedDict, total=False):
    # ── Input ──────────────────────────────────────────
    complaint_id: str
    image_path: Optional[str]
    user_description: str
    location: dict          # {lat, lng, address, ward}
    user_contact: dict      # {name, email, phone}

    # ── 1. PERCEIVE ────────────────────────────────────
    issue_type: Optional[str]
    severity: Optional[int]         # 1–10
    confidence: Optional[float]     # 0–1
    issue_summary: Optional[str]
    needs_confirmation: bool        # human-in-the-loop flag

    # ── 2. REASON / ROUTE ─────────────────────────────
    authority: Optional[dict]       # {name, email, escalation: [...]}

    # ── 3. DRAFT ───────────────────────────────────────
    complaint_draft: Optional[str]

    # ── 4. ACT ─────────────────────────────────────────
    tracking_id: Optional[str]

    # ── 5/6. TRACK + ESCALATE ─────────────────────────
    status: str                     # FILED / ACKED / IN_PROGRESS / ESCALATED / RTI_READY / RESOLVED
    days_open: int
    follow_up_count: int
    escalation_level: int
    escalation_letter: Optional[str]
    rti_draft: Optional[str]

    # ── 7. REPORT (accumulating lists via reducers) ───
    citizen_updates: Annotated[list[str], add]
    trace: Annotated[list[str], add]