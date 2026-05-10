# Fyntwin Expense Claim Processor

**Assignment ID:** 07 | **Module:** HR — Expense Management

An intelligent ERP automation assistant that parses natural language expense submissions, validates them against company policy, and creates Expense Claims in ERPNext — with a Human-in-the-Loop confirmation step before any data is written.

---

## What This System Does

An employee types something like:

> _"I'm submitting my expenses for last week's client visit to Mumbai: ₹4,200 for train tickets, ₹8,500 for hotel (2 nights), ₹1,100 for client dinner."_

The system:

1. **Parses** each expense line item and amount from natural language
2. **Validates** each item against configurable policy limits
3. **Fetches** the employee record from ERPNext and retrieves the cost center
4. **Pauses** and shows a detailed HITL confirmation screen
5. On confirmation: **Creates** the Expense Claim in ERPNext (compliant items only)
6. On cancellation: **Aborts** cleanly with no changes to ERPNext

---

## Expense Policy Limits

Defined in `.env` and loaded via `pydantic-settings` (never hardcoded in agent logic):

| Category      | Policy Limit (INR)           | Default |
| ------------- | ---------------------------- | ------- |
| Travel        | `POLICY_TRAVEL_LIMIT`        | ₹5,000  |
| Accommodation | `POLICY_ACCOMMODATION_LIMIT` | ₹5,000  |
| Meals         | `POLICY_MEALS_LIMIT`         | ₹1,500  |
| Transport     | `POLICY_TRANSPORT_LIMIT`     | ₹2,000  |
| Miscellaneous | `POLICY_MISCELLANEOUS_LIMIT` | ₹1,000  |

For the Mumbai example: Train (₹4,200) → Within Policy; Hotel (₹8,500) → **Exceeds Policy** by ₹3,500; Dinner (₹1,100) → Within Policy.

---

## Agno Team Mode: Sequential Coordination

**Mode chosen: Coordinate (Sequential Routing)**

The expense processing pipeline is strictly sequential — each step depends entirely on the previous step's output: you cannot validate items you haven't parsed, and you cannot enrich with ERPNext data items you haven't validated. A coordinate mode where the workflow delegates to specialist agents in a fixed order is the cleanest and most readable fit. A parallel/collaborate mode would be wasteful and incorrect here since no two pipeline stages can run concurrently — the pipeline is a DAG with a single chain, not a fan-out.

---

## HITL Flow

**What triggers the pause:** After the ERPNextIntegrationAgent fetches employee details and maps expense types, the workflow checks if at least one item is within policy. If yes, it saves session state to an in-memory store and returns `status: awaiting_confirmation` with a full `hitl_payload`.

**What the user sees:**

- Employee name and cost center
- Itemized table: description | category | claimed | policy limit | status | excess
- Summary cards: total claimable vs. total flagged
- Confirmation prompt: _"Create Expense Claim for ₹[X] (N items within policy). M item(s) flagged. Confirm?"_
- Two buttons: **Yes, Create Claim** / **Cancel**

**How confirmation resumes:** Clicking Confirm sends `POST /api/v1/confirm {"session_id": "...", "confirmed": true}`. The backend looks up the saved session, calls `erpnext.create_document("Expense Claim", ...)` with only the compliant items, and returns the created document name.

**Cancellation:** `confirmed: false` returns `"Expense Claim not submitted. No changes made in ERPNext."` and sets session status to `cancelled`.

**Conditional Branch:** If ALL items exceed policy → workflow returns `cancelled` immediately (no HITL needed, nothing to claim).

---

## Project Structure

```
fyntwin-expense-processor/
├── backend/
│   ├── main.py                    # FastAPI app entry point, CORS, router mounting
│   ├── config.py                  # pydantic-settings — all config from .env
│   ├── routes/
│   │   ├── agent.py               # POST /api/v1/run | POST /api/v1/confirm
│   │   └── health.py              # GET /api/v1/health | GET /api/v1/history
│   ├── agents/
│   │   ├── team.py                # Workflow orchestration + session store
│   │   ├── agent_1.py             # ExpenseParserAgent — NLP extraction
│   │   ├── agent_2.py             # PolicyValidatorAgent — policy compliance
│   │   └── agent_3.py             # ERPNextIntegrationAgent — ERP tools
│   ├── tools/
│   │   └── erpnext_tools.py       # 5 @tool-decorated ERPNext functions
│   ├── schemas/
│   │   └── models.py              # All Pydantic request/response models
│   └── services/
│       └── erpnext_client.py      # Reusable ERPNext HTTP client
├── frontend/
│   └── index.html                 # Single-file HTML/CSS/JS UI
├── .env.example
├── requirements.txt
└── README.md
```

---

## ERPNext Tools (5 total)

| Tool                        | Purpose                                      |
| --------------------------- | -------------------------------------------- |
| `get_employee_details`      | Fetch employee name, department, cost center |
| `list_expense_claim_types`  | Query all available Expense Claim Types      |
| `create_expense_claim`      | Create the Expense Claim document            |
| `verify_expense_claim_type` | Check if a specific type exists              |
| `get_company_from_employee` | Get company name from employee record        |

---

## Setup & Run (under 5 minutes)

### Prerequisites

- Python 3.11+
- ERPNext instance (cloud or local) with API credentials
- Groq API key

### Step 1 — Clone and set up Python environment

```bash
git clone <your-repo-url>
cd fyntwin-expense-processor
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

### Step 2 — Configure environment

```bash
cp .env.example .env
```

Edit `.env` with your actual values:

```env
ERPNEXT_BASE_URL=https://your-instance.erpnext.com
ERPNEXT_API_KEY=your_api_key
ERPNEXT_API_SECRET=your_api_secret
GROQ_API_KEY=gsk_...
# Optional: defaults to llama-3.3-70b-versatile
GROQ_MODEL_ID=llama-3.3-70b-versatile
```

**Generate ERPNext API keys:**
ERPNext → Top-right avatar → My Profile → API Access → Generate Keys

### Step 3 — Set up ERPNext test data

1. Go to **HR → Employee** → open an employee record → **Accounts** tab → ensure **Cost Center** is filled
2. Go to **HR → Expense Claim Type** → ensure types like `Travel`, `Accommodation`, `Meals` exist

### Step 4 — Run the backend

```bash
cd fyntwin-expense-processor
uvicorn backend.main:app --reload --port 8000
```

API docs available at: http://localhost:8000/docs

### Step 5 — Open the frontend

Simply open `frontend/index.html` in your browser (double-click or use Live Server).

> The frontend calls `http://localhost:8000` by default. If your backend runs on a different port, edit the `const API = ''` line at the top of the `<script>` block in `frontend/index.html`.

### Step 6 — Test with the example

1. Employee ID: `EMP-00001` (or your actual employee ID)
2. Click **↗ Fill example: Mumbai client visit**
3. Click **Process Expense**
4. Review the HITL confirmation screen
5. Click **Yes, Create Claim** to create the document in ERPNext

---

## API Reference

| Method | Endpoint          | Description                                         |
| ------ | ----------------- | --------------------------------------------------- |
| `GET`  | `/api/v1/health`  | Service health check                                |
| `POST` | `/api/v1/run`     | Submit expense prompt, returns result or HITL pause |
| `POST` | `/api/v1/confirm` | Resume paused session (confirm or cancel)           |
| `GET`  | `/api/v1/history` | Past session runs                                   |

### Example: POST /api/v1/run

```json
{
  "prompt": "I'm submitting expenses for Mumbai trip: ₹4200 train, ₹8500 hotel, ₹1100 dinner",
  "employee_id": "EMP-00001"
}
```

Response (HITL pause):

```json
{
  "session_id": "abc-123",
  "status": "awaiting_confirmation",
  "message": "Create Expense Claim for ₹5,300 (2 items within policy). 1 item(s) flagged. Confirm?",
  "hitl_payload": { ... }
}
```

### Example: POST /api/v1/confirm

```json
{
  "session_id": "abc-123",
  "confirmed": true
}
```

---

## Agents

| Agent                     | Role                                    | Tools           |
| ------------------------- | --------------------------------------- | --------------- |
| `ExpenseParserAgent`      | Parses NL input into structured items   | None (pure LLM) |
| `PolicyValidatorAgent`    | Validates items against policy limits   | None (pure LLM) |
| `ERPNextIntegrationAgent` | Fetches ERPNext data, creates documents | 5 ERPNext tools |

---

## Notes

- Session state is in-memory for simplicity. In production, use Redis or a database.
- Expense Claims are created in **Draft** (`docstatus: 0`) status — approval workflow continues in ERPNext.
- The HITL `session_id` must be used within the same server session (no persistence across restarts).
