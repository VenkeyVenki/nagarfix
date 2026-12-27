import os
import shutil
import uuid
import logging
from typing import Optional

from dotenv import load_dotenv
from fastapi import FastAPI, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from agent.graph import filing_graph, followup_graph, resume_graph
from database import (bump_days, get_complaint, get_events, init_db,
                      list_complaints, log_event, save_complaint, update_fields)

load_dotenv()
logger = logging.getLogger(__name__)

app = FastAPI(title="NagarFix - The Civic Complaint Agent")
app.add_middleware(CORSMiddleware, allow_origins=["*"],
                   allow_methods=["*"], allow_headers=["*"])

UPLOAD_DIR = "uploads"
os.makedirs(UPLOAD_DIR, exist_ok=True)
os.makedirs("static", exist_ok=True)


@app.on_event("startup")
def startup():
    init_db()


# ── Serve the frontend ─────────────────────────────────
app.mount("/static", StaticFiles(directory="static"), name="static")


@app.get("/")
def root():
    return FileResponse("static/index.html")


# ── File a new complaint (photo + details) ───────────
@app.post("/api/complaints")
async def create_complaint(
    image: UploadFile,
    description: str = Form(""),
    lat: float = Form(0.0),
    lng: float = Form(0.0),
    address: str = Form(""),
    ward: str = Form(""),
    name: str = Form(...),
    email: str = Form(...),
    phone: str = Form(""),
):
    cid = uuid.uuid4().hex[:12]
    image_path = os.path.join(UPLOAD_DIR, f"{cid}_{image.filename}")
    with open(image_path, "wb") as f:
        shutil.copyfileobj(image.file, f)

    try:
        result = filing_graph.invoke({
            "complaint_id": cid,
            "image_path": image_path,
            "user_description": description,
            "location": {"lat": lat, "lng": lng, "address": address, "ward": ward},
            "user_contact": {"name": name, "email": email, "phone": phone},
            "follow_up_count": 0,
            "escalation_level": 0,
            "trace": [],
            "citizen_updates": [],
        })
    except Exception as exc:
        logger.exception("Complaint agent failed for %s", cid)
        raise HTTPException(
            status_code=502,
            detail="The agent could not process this complaint. Check the backend terminal for the specific error.",
        ) from exc

    # Persist pending complaints so /confirm can find them later
    if result.get("status") == "AWAITING_CONFIRMATION":
        save_complaint(result, "PENDING-" + cid[:6].upper())
        log_event(cid, "PENDING",
                  "Low vision confidence — awaiting human confirmation")

    return result


# ── Human confirms/corrects low-confidence detection ──
class ConfirmBody(BaseModel):
    issue_type: Optional[str] = None


@app.post("/api/complaints/{cid}/confirm")
def confirm_complaint(cid: str, body: ConfirmBody):
    c = get_complaint(cid)
    if not c:
        raise HTTPException(404, "Complaint not found")
    result = resume_graph.invoke({
        "complaint_id": cid,
        "issue_type": body.issue_type or c["issue_type"],
        "severity": c["severity"],
        "issue_summary": c["summary"],
        "location": c["location"],
        "user_contact": c["user_contact"],
        "follow_up_count": 0,
        "escalation_level": 0,
        "trace": [f"HUMAN CONFIRMED: issue type = {body.issue_type or c['issue_type']}"],
        "citizen_updates": [],
    })
    return result


# ── THE MONEY ENDPOINT: autonomous follow-up ─────────
@app.post("/api/complaints/{cid}/followup")
def run_followup(cid: str):
    c = get_complaint(cid)
    if not c:
        raise HTTPException(404, "Complaint not found")
    result = followup_graph.invoke({
        "complaint_id": cid,
        "tracking_id": c["tracking_id"],
        "issue_type": c["issue_type"],
        "severity": c["severity"],
        "status": c["status"],
        "days_open": c["days_open"],
        "follow_up_count": c["follow_up_count"],
        "escalation_level": c["escalation_level"],
        "authority": c["authority"],
        "location": c["location"],
        "user_contact": c["user_contact"],
        "complaint_draft": c["draft"],
        "trace": [],
        "citizen_updates": [],
    })
    return result


# ── Dashboard data ───────────────────────────────────
@app.get("/api/complaints")
def all_complaints():
    return list_complaints()


@app.get("/api/complaints/{cid}")
def one_complaint(cid: str):
    c = get_complaint(cid)
    if not c:
        raise HTTPException(404, "Complaint not found")
    return c


@app.get("/api/complaints/{cid}/timeline")
def timeline(cid: str):
    return get_events(cid)


# ── DEMO HELPERS (judge magic ✨) ────────────────────
@app.post("/api/complaints/{cid}/simulate-days/{n}")
def simulate_days(cid: str, n: int):
    """Fast-forward time so judges see escalation live."""
    bump_days(cid, n)
    log_event(cid, "SIM", f"[demo] Simulated {n} days passing")
    return get_complaint(cid)


class StatusBody(BaseModel):
    status: str   # ACKED / IN_PROGRESS / RESOLVED


@app.patch("/api/complaints/{cid}/status")
def set_status(cid: str, body: StatusBody):
    """Simulate authority updating complaint status."""
    update_fields(cid, status=body.status)
    log_event(cid, body.status, f"Authority updated status -> {body.status}")
    return get_complaint(cid)
