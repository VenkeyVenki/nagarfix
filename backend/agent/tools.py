import base64
import json
import mimetypes
import os
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

from dotenv import load_dotenv
from langchain_core.messages import HumanMessage
from langchain_google_genai import ChatGoogleGenerativeAI

load_dotenv()

_llm = None


def _get_llm():
    global _llm
    if _llm is not None:
        return _llm

    api_key = os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY")
    if not api_key:
        return None

    _llm = ChatGoogleGenerativeAI(
        model=os.getenv("GEMINI_MODEL", "gemini-2.0-flash"),
        temperature=0.2,
        google_api_key=api_key,
    )
    return _llm


def gemini_configured() -> bool:
    return bool(os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY"))


def _offline_image_analysis(user_hint: str) -> dict:
    """Classify only explicit text clues when Gemini is not configured."""
    hint = (user_hint or "").strip()
    text = hint.lower()
    categories = {
        "pothole": ("pothole", "road hole", "crater", "broken road"),
        "garbage": ("garbage", "trash", "rubbish", "litter", "waste dump"),
        "streetlight": ("streetlight", "street light", "lamp post", "light pole"),
        "waterlogging": ("waterlogging", "water logging", "flooding", "flooded", "stagnant water"),
        "fallen_tree": ("fallen tree", "tree fell", "tree branch", "fallen branch"),
        "open_manhole": ("open manhole", "uncovered manhole", "open drain", "uncovered drain"),
    }
    issue_type = next(
        (kind for kind, phrases in categories.items()
         if any(phrase in text for phrase in phrases)),
        "other",
    )
    severity = 8 if any(
        word in text for word in ("dangerous", "urgent", "injury", "accident")
    ) else 5
    summary = (
        f"User description: {hint}. The photo was not analyzed; please verify the issue type."
        if hint else
        "The photo was uploaded but not analyzed. Please inspect it and select the issue type."
    )
    return {
        "issue_type": issue_type,
        "severity": severity,
        "confidence": 0.45 if issue_type != "other" else 0.15,
        "summary": summary,
        "mode": "offline",
    }

AUTH_PATH = os.path.join(os.path.dirname(__file__), "..", "data", "authorities.json")
with open(AUTH_PATH) as f:
    _AUTHORITIES = json.load(f)["city_default"]

DEV_EMAIL = os.getenv("EMAIL_DEV_MODE", "true").lower() == "true"


# ─────────────────────────────────────────────────────
# TOOL 1: Vision classification
# ─────────────────────────────────────────────────────
def analyze_image(image_path: str, user_hint: str = "") -> dict:
    client = _get_llm()
    if client is None:
        return _offline_image_analysis(user_hint)

    with open(image_path, "rb") as f:
        img_b64 = base64.b64encode(f.read()).decode()
    mime_type = mimetypes.guess_type(image_path)[0] or "image/jpeg"
    if mime_type not in {"image/jpeg", "image/png", "image/webp", "image/gif"}:
        raise ValueError(f"Unsupported image type: {mime_type}")

    prompt = f"""You are a civic-issue classification agent for an Indian city.
Classify this image into EXACTLY one of:
pothole, garbage, streetlight, waterlogging, fallen_tree, open_manhole, other

Rate severity 1-10 (10 = life-threatening).
Give your confidence 0.0-1.0.
Write a 2-sentence factual summary (visible damage, risk to public).

User description (may be empty): {user_hint}

Respond with ONLY valid JSON, no markdown:
{{"issue_type": "...", "severity": 7, "confidence": 0.9, "summary": "..."}}"""

    msg = HumanMessage(content=[
        {"type": "text", "text": prompt},
        {"type": "image_url",
         "image_url": {"url": f"data:{mime_type};base64,{img_b64}"}},
    ])
    resp = client.invoke([msg])
    try:
        return _parse_json(resp.content)
    except Exception:
        return {"issue_type": "other", "severity": 5,
                "confidence": 0.5, "summary": resp.content[:300]}


# ─────────────────────────────────────────────────────
# TOOL 2: Authority routing
# ─────────────────────────────────────────────────────
def lookup_authority(issue_type: str, ward: str | None = None) -> dict:
    auth = dict(_AUTHORITIES.get(issue_type, _AUTHORITIES["other"]))
    auth["ward"] = ward or "N/A"
    return auth


# ─────────────────────────────────────────────────────
# TOOL 3: Draft the formal complaint
# ─────────────────────────────────────────────────────
def draft_complaint(issue_type, severity, summary, location, user, authority) -> str:
    client = _get_llm()
    if client is None:
        return (
            f"To: {authority['name']} <{authority['email']}>\n"
            f"Subject: Civic complaint: {issue_type.replace('_', ' ').title()}\n\n"
            f"Dear {authority['name']},\n\n"
            f"I am reporting a {issue_type.replace('_', ' ')} issue at "
            f"{location.get('address') or 'the location shown in the attached photo'} "
            f"(Ward {location.get('ward') or 'N/A'}). Reported severity: {severity}/10.\n\n"
            f"Description: {summary}\n\n"
            "Please acknowledge this complaint, provide a reference number and expected "
            "resolution date, and arrange an inspection and necessary action.\n\n"
            f"Regards,\n{user.get('name', '')}\n{user.get('email', '')}\n"
            f"{user.get('phone') or ''}"
        )

    prompt = f"""Write a formal civic complaint email (under 200 words, plain text) to: {authority['name']}.

Issue: {issue_type} (Severity {severity}/10)
Observed: {summary}
Location: {location.get('address', '')}, Ward {location.get('ward', 'N/A')}
GPS: {location.get('lat')}, {location.get('lng')}
Complainant: {user.get('name')} | {user.get('email')} | {user.get('phone', 'N/A')}

Requirements:
- Cite exact location and severity
- Request a reference/acknowledgement number
- Request a resolution timeline
- Formal, firm, respectful tone. No placeholders."""

    return client.invoke(prompt).content


# ─────────────────────────────────────────────────────
# TOOL 4: Send real email (or log in dev mode)
# ─────────────────────────────────────────────────────
def send_email(to: str, subject: str, body: str) -> dict:
    if DEV_EMAIL:
        print(f"\n[DEV EMAIL] To: {to}\nSubject: {subject}\n{body[:250]}...\n")
        return {"sent": True, "dev": True}

    msg = MIMEMultipart()
    msg["From"] = os.environ["SMTP_USER"]
    msg["To"] = to
    msg["Subject"] = subject
    msg.attach(MIMEText(body, "plain"))
    with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
        server.login(os.environ["SMTP_USER"], os.environ["SMTP_PASS"])
        server.send_message(msg)
    return {"sent": True, "dev": False}


# ─────────────────────────────────────────────────────
# TOOL 5: Draft escalation letter
# ─────────────────────────────────────────────────────
def draft_escalation(tracking_id, issue_type, days_open, original_draft,
                     target, authority) -> str:
    client = _get_llm()
    if client is None:
        return (
            f"To: {target['name']} <{target['email']}>\n"
            f"Subject: Escalation: unresolved complaint {tracking_id}\n\n"
            f"Dear {target['name']},\n\n"
            f"I request your intervention regarding complaint {tracking_id}, concerning "
            f"{issue_type.replace('_', ' ')}. It was submitted to {authority['name']} "
            f"and remains unresolved after {days_open} days.\n\n"
            "Please review this complaint and arrange prompt action. Kindly provide its "
            "current status and an expected resolution date.\n\nRegards,\nThe complainant"
        )

    prompt = f"""Write a formal ESCALATION letter (plain text, under 200 words) to {target['name']}.

Context: Complaint {tracking_id} regarding a {issue_type} was filed with
{authority['name']} and remains UNRESOLVED after {days_open} days despite follow-up.

Original complaint summary:
{original_draft[:400]}

Requirements:
- Reference complaint ID and filing history
- Express urgency, request immediate intervention
- Mention that continued inaction will lead to an RTI application
- Formal, firm tone. No placeholders."""

    return client.invoke(prompt).content


# ─────────────────────────────────────────────────────
# TOOL 6: Draft RTI application (final escalation)
# ─────────────────────────────────────────────────────
def draft_rti(tracking_id, issue_type, location, user, days_open) -> str:
    client = _get_llm()
    if client is None:
        return (
            "To: The Public Information Officer, Municipal Corporation\n"
            f"Subject: Information request regarding complaint {tracking_id}\n\n"
            f"Applicant: {user.get('name', '')}\nEmail: {user.get('email', '')}\n\n"
            f"Please provide information about complaint {tracking_id}, regarding "
            f"{issue_type.replace('_', ' ')} at {location.get('address') or 'the reported location'}, "
            f"unresolved for {days_open} days:\n"
            "1. What action has been taken since it was filed?\n"
            "2. Which officers are responsible for handling it?\n"
            "3. What caused the delay, and what is the expected resolution date?\n"
            "4. What budget was allocated and used for this type of repair in this ward this year?\n\n"
            "Please provide the requested information under the Right to Information Act, 2005.\n\n"
            "Date: ______________\nPlace: ______________\n"
            f"Applicant signature: ______________\n{user.get('name', '')}"
        )

    prompt = f"""Draft a complete RTI application under the Right to Information Act, 2005.

Addressed to: The Public Information Officer, Municipal Corporation.
Complainant: {user.get('name')}, {user.get('email')}
Subject: Information sought regarding inaction on civic complaint {tracking_id}
({issue_type} at {location.get('address', '')}, unresolved for {days_open} days)

Questions to include:
1. What action has been taken on complaint {tracking_id} since filing?
2. Names and designations of officers responsible for handling it?
3. Reasons for delay and expected resolution date?
4. Budget allocated/utilized for such repairs in this ward this year?

Proper RTI format with declaration and applicant signature block. Plain text."""

    return client.invoke(prompt).content


# ─────────────────────────────────────────────────────
# TOOL 7: Notify citizen (plug Twilio/WhatsApp later)
# ─────────────────────────────────────────────────────
def notify_citizen(contact: dict, message: str) -> bool:
    print(f"[NOTIFY → {contact.get('email')}] {message}")
    return True


def _parse_json(text: str) -> dict:
    text = text.strip()
    if text.startswith("```"):
        text = text.split("```")[1]
        if text.startswith("json"):
            text = text[4:]
    return json.loads(text.strip())
