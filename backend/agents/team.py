"""
agents/team.py
Agno Team definition with workflow and HITL logic.

Team Mode: COORDINATE (Sequential Routing)
Rationale: The expense processing pipeline is strictly sequential —
parse → validate → enrich from ERPNext → await HITL → create.
Each step depends on the previous step's output. A coordinate/route
mode where the team leader delegates to specialist agents in order
is the cleanest fit. A parallel/collaborate mode would be wasteful
since no two steps can run concurrently here.

Workflow:
  1. ParserAgent extracts line items from prompt
  2. ValidatorAgent checks each item against policy
  3. ERPNextAgent fetches employee + maps expense types
  4. CONDITIONAL BRANCH:
       - If ALL items exceed policy → abort (no claim possible)
       - Else → pause for HITL confirmation
  5. After confirmation → ERPNextAgent creates Expense Claim
"""
from __future__ import annotations
import json
import uuid
from datetime import datetime, timezone
from typing import Any

from backend.agents.agent_1 import create_parser_agent
from backend.agents.agent_2 import create_validator_agent
from backend.agents.agent_3 import create_erpnext_agent
from backend.schemas.models import (
    HITLPayload,
    ValidatedExpenseItem,
    PolicyStatus,
    SessionStatus,
)
from backend.config import get_settings


# In-memory session store (replace with Redis/DB in production)
_sessions: dict[str, dict[str, Any]] = {}


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _extract_json(text: str) -> dict:
    """Extract JSON from agent response text, stripping any markdown fences."""
    text = text.strip()
    if text.startswith("```"):
        lines = text.split("\n")
        text = "\n".join(lines[1:-1])
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        # Try to find JSON block inside text
        import re
        match = re.search(r'\{.*\}', text, re.DOTALL)
        if match:
            return json.loads(match.group())
        raise ValueError(f"Could not parse JSON from agent response: {text[:200]}")


def _best_match_type(category: str, available_types: list[str]) -> str:
    """Fuzzy-match a category to the closest available ERPNext Expense Claim Type."""
    category_lower = category.lower()
    for t in available_types:
        if category_lower in t.lower() or t.lower() in category_lower:
            return t
    # Common fallback mappings
    fallbacks = {
        "travel": ["Travel", "Travelling"],
        "accommodation": ["Accommodation", "Hotel", "Lodging"],
        "meals": ["Meals", "Food", "Entertainment"],
        "transport": ["Transport", "Conveyance", "Local Conveyance"],
        "miscellaneous": ["Miscellaneous", "Others", "Other"],
    }
    for key, options in fallbacks.items():
        if key in category_lower:
            for opt in options:
                if opt in available_types:
                    return opt
    # Last resort: return first available type or the category itself
    return available_types[0] if available_types else category


async def run_expense_workflow(
    prompt: str, employee_id: str, session_id: str | None = None
) -> dict[str, Any]:
    """
    Main workflow entrypoint. Returns a dict describing the current state.
    """
    # --- Setup agents ---
    parser = create_parser_agent()
    validator = create_validator_agent()
    erpnext_agent = create_erpnext_agent()
    settings = get_settings()

    new_session_id = session_id or str(uuid.uuid4())

    # ================================================================ #
    # STEP 1 — Parse expense line items from natural language          #
    # ================================================================ #
    parse_response = parser.run(
        f"Parse the following expense submission into structured line items:\n\n{prompt}"
    )
    parse_text = parse_response.content if hasattr(parse_response, "content") else str(parse_response)

    try:
        parsed_data = _extract_json(parse_text)
        parsed_items = parsed_data.get("parsed_items", [])
    except Exception as e:
        return {
            "session_id": new_session_id,
            "status": SessionStatus.ERROR,
            "message": f"Failed to parse expense items: {e}",
            "agents_involved": ["ExpenseParserAgent"],
        }

    if not parsed_items:
        return {
            "session_id": new_session_id,
            "status": SessionStatus.ERROR,
            "message": "No expense items found in the submission.",
            "agents_involved": ["ExpenseParserAgent"],
        }

    # ================================================================ #
    # STEP 2 — Validate each item against policy                       #
    # ================================================================ #
    validate_response = validator.run(
        f"Validate these expense items against company policy:\n\n{json.dumps(parsed_items, indent=2)}"
    )
    validate_text = validate_response.content if hasattr(validate_response, "content") else str(validate_response)

    try:
        validated_data = _extract_json(validate_text)
        validated_items_raw = validated_data.get("validated_items", [])
    except Exception as e:
        return {
            "session_id": new_session_id,
            "status": SessionStatus.ERROR,
            "message": f"Policy validation failed: {e}",
            "agents_involved": ["ExpenseParserAgent", "PolicyValidatorAgent"],
        }

    # ================================================================ #
    # STEP 3 — Fetch ERPNext employee context + map expense types      #
    # ================================================================ #
    erp_context_response = erpnext_agent.run(
        f"Fetch employee context and available expense claim types for employee ID: {employee_id}"
    )

    # Extract tool results from ERPNext agent
    from backend.services.erpnext_client import erpnext, ERPNextAPIError

    try:
        emp_doc = erpnext.get_document("Employee", employee_id)
        employee_name = emp_doc.get("employee_name", employee_id)
        cost_center = emp_doc.get("cost_center") or "Main - FECD"
        company = emp_doc.get("company", "")
    except ERPNextAPIError as e:
        return {
            "session_id": new_session_id,
            "status": SessionStatus.ERROR,
            "message": f"Employee not found in ERPNext: {e.message}",
            "agents_involved": ["ExpenseParserAgent", "PolicyValidatorAgent", "ERPNextIntegrationAgent"],
        }

    try:
        type_records = erpnext.get_list("Expense Claim Type", fields=["name"], limit=100)
        available_types = [r.get("name") for r in type_records if r.get("name")]
    except ERPNextAPIError:
        available_types = []

    # Map validated items to ERPNext types
    validated_items: list[ValidatedExpenseItem] = []
    for item in validated_items_raw:
        erpnext_type = _best_match_type(item.get("category", ""), available_types)
        validated_items.append(
            ValidatedExpenseItem(
                description=item.get("description", ""),
                category=item.get("category", ""),
                amount=float(item.get("amount", 0)),
                policy_limit=float(item.get("policy_limit", settings.policy_limits.get(item.get("category", ""), 999999))),
                status=PolicyStatus(item.get("status", "Within Policy")),
                excess_amount=float(item.get("excess_amount", 0)),
                erpnext_expense_type=erpnext_type,
            )
        )

    # ================================================================ #
    # STEP 4 — CONDITIONAL BRANCH                                      #
    # Branch A: ALL items exceed policy → abort                        #
    # Branch B: At least one compliant item → pause for HITL           #
    # ================================================================ #
    compliant = [i for i in validated_items if i.status == PolicyStatus.WITHIN_POLICY]
    flagged = [i for i in validated_items if i.status == PolicyStatus.EXCEEDS_POLICY]

    # CONDITIONAL BRANCH A: nothing to claim
    if not compliant:
        _sessions[new_session_id] = {
            "status": SessionStatus.CANCELLED,
            "prompt": prompt,
            "employee_id": employee_id,
            "created_at": _now_iso(),
            "expense_claim_name": None,
        }
        return {
            "session_id": new_session_id,
            "status": SessionStatus.CANCELLED,
            "message": (
                f"All {len(flagged)} expense item(s) exceed policy limits. "
                "No compliant items to submit. Expense Claim not created."
            ),
            "agents_involved": ["ExpenseParserAgent", "PolicyValidatorAgent", "ERPNextIntegrationAgent"],
        }

    # CONDITIONAL BRANCH B: pause for HITL
    compliant_total = sum(i.amount for i in compliant)
    flagged_total = sum(i.amount for i in flagged)

    flagged_note = (
        f" {len(flagged)} item(s) flagged and excluded." if flagged else ""
    )
    confirmation_prompt = (
        f"Create Expense Claim for ₹{compliant_total:,.0f} "
        f"({len(compliant)} item{'s' if len(compliant) != 1 else ''} within policy)."
        f"{flagged_note} Confirm?"
    )

    hitl_payload = HITLPayload(
        employee_id=employee_id,
        employee_name=employee_name,
        cost_center=cost_center,
        items=validated_items,
        compliant_total=compliant_total,
        flagged_total=flagged_total,
        compliant_count=len(compliant),
        flagged_count=len(flagged),
        confirmation_prompt=confirmation_prompt,
    )

    # Persist session for /confirm endpoint
    _sessions[new_session_id] = {
        "status": SessionStatus.AWAITING_CONFIRMATION,
        "prompt": prompt,
        "employee_id": employee_id,
        "employee_name": employee_name,
        "cost_center": cost_center,
        "company": company,
        "compliant_items": [i.model_dump() for i in compliant],
        "hitl_payload": hitl_payload.model_dump(),
        "created_at": _now_iso(),
        "expense_claim_name": None,
    }

    return {
        "session_id": new_session_id,
        "status": SessionStatus.AWAITING_CONFIRMATION,
        "message": confirmation_prompt,
        "hitl_payload": hitl_payload,
        "agents_involved": ["ExpenseParserAgent", "PolicyValidatorAgent", "ERPNextIntegrationAgent"],
    }


async def confirm_expense_workflow(session_id: str, confirmed: bool) -> dict[str, Any]:
    """
    Resume a paused HITL session. Create or cancel the Expense Claim.
    """
    session = _sessions.get(session_id)
    if not session:
        return {
            "session_id": session_id,
            "status": SessionStatus.ERROR,
            "message": "Session not found. It may have expired.",
        }

    if session["status"] != SessionStatus.AWAITING_CONFIRMATION:
        return {
            "session_id": session_id,
            "status": session["status"],
            "message": f"Session is not awaiting confirmation (current status: {session['status']})",
        }

    # HITL — User cancelled
    if not confirmed:
        session["status"] = SessionStatus.CANCELLED
        return {
            "session_id": session_id,
            "status": SessionStatus.CANCELLED,
            "message": "Expense Claim not submitted. No changes made in ERPNext.",
            "expense_claim_name": None,
        }

    # HITL — User confirmed → create Expense Claim
    from backend.services.erpnext_client import erpnext, ERPNextAPIError
    from datetime import date

    today = date.today().isoformat()
    expense_items = [
        {
            "expense_date": today,
            "expense_type": item["erpnext_expense_type"],
            "description": item["description"],
            "amount": item["amount"],
            "sanctioned_amount": item["amount"],
            "exchange_rate": 1,
        }
        for item in session["compliant_items"]
    ]

    total_claimed = sum(i["amount"] for i in expense_items)

    try:
        result = erpnext.create_document(
            "Expense Claim",
            {
                "employee": session["employee_id"],
                "company": session["company"],
                "posting_date": today,
                "cost_center": session["cost_center"],
                "exchange_rate": 1,
                "expenses": expense_items,
                "total_claimed_amount": total_claimed,
                "total_sanctioned_amount": total_claimed,
                "remark": f"AI Expense Processor — {session['prompt'][:100]}",
                "docstatus": 0,
            },
        )
        doc_name = result.get("name") if isinstance(result, dict) else str(result)
        session["status"] = SessionStatus.COMPLETED
        session["expense_claim_name"] = doc_name

        return {
            "session_id": session_id,
            "status": SessionStatus.COMPLETED,
            "message": f"Expense Claim {doc_name} created successfully for ₹{total_claimed:,.0f}.",
            "expense_claim_name": doc_name,
            "result": {
                "document_name": doc_name,
                "employee": session["employee_id"],
                "employee_name": session["employee_name"],
                "total_claimed": total_claimed,
                "items_count": len(expense_items),
            },
        }
    except ERPNextAPIError as e:
        session["status"] = SessionStatus.ERROR
        return {
            "session_id": session_id,
            "status": SessionStatus.ERROR,
            "message": f"ERPNext error while creating Expense Claim: {e.message}",
        }


def get_session_history() -> list[dict]:
    """Return all stored sessions for the history endpoint."""
    return [
        {
            "session_id": sid,
            "prompt": s.get("prompt", ""),
            "employee_id": s.get("employee_id", ""),
            "status": s.get("status", ""),
            "created_at": s.get("created_at", ""),
            "expense_claim_name": s.get("expense_claim_name"),
        }
        for sid, s in _sessions.items()
    ]