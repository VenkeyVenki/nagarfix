# 🛠️ NagarFix: The Civic Complaint Agent That Never Gives Up

> Snap a photo of a civic problem. An autonomous AI agent identifies the issue, files a formal complaint with the right authority, tracks it, and escalates it up the authority ladder until it is resolved. If nothing happens, it drafts an RTI application.

**Live app:** `<your-render-url>`
**Demo video (max 3 min):** `<your-video-url>`

---

## 😤 The Problem

India already has civic reporting apps and municipal portals. Citizens can report potholes, garbage, broken streetlights, and waterlogging. The problem is what happens next: complaints are often marked closed without being fixed, or they sit unanswered with no follow-up.

**The overlooked gap is not reporting. It is persistence.** Most citizens do not have the time or knowledge to chase a complaint through escalation levels, and no tool keeps doing that work for them.

---

## 💡 The Solution

NagarFix is an AI agent that acts as a tireless advocate for the citizen:

1. **Perceives** the issue from a photo using Gemini Vision (type, severity, confidence)
2. **Reasons** about which department is responsible
3. **Drafts** a formal complaint with location, severity, and a request for a reference number and timeline
4. **Acts** by filing the complaint by email and issuing a tracking ID
5. **Tracks** the case and checks whether it has been resolved
6. **Escalates** unresolved cases up the authority ladder with a drafted escalation letter
7. **Reports** every step to the citizen and records it in a timeline
8. **Final step:** if all escalations fail, it drafts an RTI application under the RTI Act, 2005

A **human-in-the-loop checkpoint** pauses the agent when its vision confidence is low, so the citizen can confirm or correct the issue type before anything is filed.

---

## 🤖 Why this is an AI agent (not a chatbot)

| Agent capability | How NagarFix implements it |
|---|---|
| **Perceive** | Gemini 2.5 Flash analyzes the uploaded image and returns issue type, severity, and confidence |
| **Reason / plan** | A LangGraph state machine decides the next step: route, confirm, draft, file, or escalate |
| **Use tools** | Vision model, authority routing table, email sender, letter drafting, RTI drafting |
| **Act autonomously** | Files complaints and escalations without further user input |
| **Multi-step workflow** | Three LangGraph flows: filing, resume-after-confirmation, and follow-up/escalation |
| **Verify and adapt** | Checks the authority status on each run and chooses the next escalation level accordingly |
| **Human oversight** | Pauses on low-confidence detections for human confirmation |

### Agent graph

```
Photo upload
   │
   ▼
[1] PERCEIVE ──(confidence < 0.75)──► HUMAN CONFIRMATION ──► [2]
   │ (confident)
   ▼
[2] ROUTE  → responsible department from authorities.json
   │
   ▼
[3] DRAFT  → formal complaint written by Gemini
   │
   ▼
[4] FILE   → emailed to the authority, tracking ID issued
   │
   ▼
[5] REPORT → citizen notified

Follow-up run (repeatable):
[TRACK] → [ESCALATE]
           ├─ level < ladder length → escalation letter to next officer
           └─ ladder exhausted      → RTI application drafted
   │
   ▼
[REPORT] → citizen notified
```

---

## ✨ Features

- 📸 Photo-based issue reporting with optional description, address, ward, and GPS location
- 👁️ AI classification of pothole, garbage, streetlight, waterlogging, fallen tree, open manhole, and other issues
- 🙋 Human confirmation checkpoint for low-confidence detections
- 📮 Automatic formal complaint drafting and filing (email)
- ⏫ Escalation ladder for each department
- ⚖️ Automatic RTI application drafting after the final escalation
- 📊 Kanban dashboard: Filed → Escalated → RTI Ready → Resolved
- 🗺️ City map with color-coded case status
- 🕓 Timeline of every agent action for each complaint
- ⚡ Live agent trace shown in the UI while the agent works

---

## 🧰 Tech Stack

| Layer | Technology |
|---|---|
| Agent orchestration | LangGraph |
| LLM and vision | Google Gemini 2.5 Flash (via `langchain-google-genai`) |
| Backend | FastAPI, Uvicorn |
| Database | SQLite |
| Frontend | HTML, Tailwind CSS, Leaflet.js (served by FastAPI) |
| Email | Python `smtplib` (Gmail SMTP, optional) |
| Deployment | Render (single web service) |

---

## 📁 Project Structure

```
nagarfix/
├── README.md
└── backend/
    ├── main.py                # FastAPI app, API endpoints, serves the frontend
    ├── database.py            # SQLite persistence (complaints and events)
    ├── requirements.txt
    ├── .env.example           # Environment variable template
    ├── .gitignore
    ├── data/
    │   └── authorities.json   # Department routing and escalation ladders
    ├── agent/
    │   ├── state.py           # LangGraph state schema
    │   ├── tools.py           # Gemini Vision, drafting, email, RTI tools
    │   ├── nodes.py           # Agent nodes: perceive, route, draft, file, track, escalate, report
    │   └── graph.py           # LangGraph wiring for the three flows
    └── static/
        └── index.html         # Complete frontend (report form, trace, dashboard, map)
```

---

## ⚙️ Setup and Run Locally

### Prerequisites
- Python 3.10 or newer
- A free Google Gemini API key from https://aistudio.google.com/apikey

### Steps

```bash
git clone https://github.com/VenkeyVenki/nagarfix.git
cd nagarfix/backend

# Create and activate a virtual environment
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Configure environment variables
cp .env.example .env               # Windows: copy .env.example .env
# Open .env and set GOOGLE_API_KEY=your_key

# Run the server
uvicorn main:app --reload --port 8000
```

Open **http://localhost:8000** for the app, or **http://localhost:8000/docs** for the interactive API page.

### Environment variables

| Variable | Required | Description |
|---|---|---|
| `GOOGLE_API_KEY` | Yes | Gemini API key |
| `GEMINI_MODEL` | No | Defaults to `gemini-2.5-flash` |
| `EMAIL_DEV_MODE` | No | `true` (default) logs emails to the console instead of sending them |
| `SMTP_USER` | Only for live email | Gmail address used to send complaints |
| `SMTP_PASS` | Only for live email | Gmail app password |
| `DB_PATH` | No | SQLite file path, defaults to `nagarfix.db` |

---

## 🎬 How to Use the Demo

1. **Report:** Upload a pothole photo, enter your name and email, and click **Deploy the Agent**. Watch the live agent trace.
2. **Dashboard:** Open the Dashboard to see the complaint on the Kanban board and the map.
3. **Simulate time:** Open the complaint and click **⏩ +8 days** to fast-forward time.
4. **Follow-up:** Click **🤖 Run Follow-up Agent**. The agent escalates to the next officer and the card moves to *Escalated*.
5. **RTI:** Repeat steps 3 and 4 until the ladder is exhausted. The agent drafts an RTI application, which appears in the case details.
6. **Resolve:** Click **✅ Mark Resolved**, then run the follow-up agent once more to close the case.

---

## 🔌 API Reference

| Method | Endpoint | Purpose |
|---|---|---|
| `POST` | `/api/complaints` | File a new complaint (multipart form with image) |
| `POST` | `/api/complaints/{id}/confirm` | Human confirms or corrects the issue type |
| `POST` | `/api/complaints/{id}/followup` | Run the track and escalate agent |
| `GET` | `/api/complaints` | List all complaints |
| `GET` | `/api/complaints/{id}` | Get one complaint |
| `GET` | `/api/complaints/{id}/timeline` | Get the agent's event timeline |
| `POST` | `/api/complaints/{id}/simulate-days/{n}` | Demo: fast-forward n days |
| `PATCH` | `/api/complaints/{id}/status` | Demo: simulate an authority status update |

Full interactive documentation is available at `/docs` when the server is running.

---

## ☁️ Deployment (Render)

1. Create a **Web Service** from this GitHub repository.
2. Settings:
   - **Root Directory:** `backend`
   - **Build Command:** `pip install -r requirements.txt`
   - **Start Command:** `uvicorn main:app --host 0.0.0.0 --port $PORT`
3. Environment variables:
   - `GOOGLE_API_KEY` = your key
   - `GEMINI_MODEL` = `gemini-2.5-flash`
   - `EMAIL_DEV_MODE` = `true`

Free-tier instances sleep when idle, so the first request may take about 50 seconds.

---

## ⚠️ Limitations and Honest Notes

- **Demo email mode:** By default, complaints and escalations are logged to the console instead of being sent. Setting `EMAIL_DEV_MODE=false` with valid SMTP credentials sends real emails.
- **Authority contacts are placeholders:** The addresses in `data/authorities.json` are illustrative. A production version would load verified contacts for each municipal body.
- **No live portal integration:** NagarFix does not yet submit to government portals such as Swachhata. Email and an authority ladder are used instead.
- **Follow-ups are triggered manually in this demo:** The agent runs its follow-up flow when triggered through the UI or API. Automatic scheduling (APScheduler) is planned.
- **Ephemeral storage on free hosting:** On Render's free tier, SQLite data and uploaded images can reset when the service restarts or redeploys.
- **Vision accuracy:** Classification depends on the photo quality and the model. Low-confidence results go to a human for confirmation.

---

## 🔮 Future Scope

- Automatic follow-up scheduling with APScheduler
- WhatsApp and voice input for citizens without smartphones or internet access
- Integration with municipal portals and grievance APIs
- Verified authority database for multiple cities
- Hindi and regional language support
- Persistent cloud database (PostgreSQL) and object storage for images

---

## 👥 Team

- `<Your name>`: `<role>`
- `<Teammate name>`: `<role>`

Built for **AI Agent Hackathon 2026** by Cosmicraft Labs.

> *"Every citizen deserves a tireless advocate. NagarFix never forgets and never gives up."*

## 📄 License

`<Choose a license, for example MIT>`
