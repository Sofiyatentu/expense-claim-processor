"""
routes/agent.py
POST /api/v1/run   — Accept a prompt, run the agent workflow, return result or HITL pause
POST /api/v1/confirm — Resume a paused HITL session
"""
from fastapi import APIRouter
from backend.schemas.models import (
    RunRequest,
    RunResponse,
    ConfirmRequest,
    ConfirmResponse,
    SessionStatus,
    HITLPayload,
)
from backend.agents.team import run_expense_workflow, confirm_expense_workflow

router = APIRouter(prefix="/api/v1", tags=["Agent"])


@router.post("/run", response_model=RunResponse)
async def run_agent(request: RunRequest) -> RunResponse:
    """
    Accept a natural language expense submission and run the full
    multi-agent workflow. Returns either a completed result or an
    AWAITING_CONFIRMATION state with HITL payload.
    """
    result = await run_expense_workflow(
        prompt=request.prompt,
        employee_id=request.employee_id,
        session_id=request.session_id,
    )

    hitl_payload = result.get("hitl_payload")
    if hitl_payload and not isinstance(hitl_payload, HITLPayload):
        hitl_payload = HITLPayload(**hitl_payload)

    return RunResponse(
        session_id=result["session_id"],
        status=result["status"],
        message=result["message"],
        hitl_payload=hitl_payload,
        result=result.get("result"),
        agents_involved=result.get("agents_involved", []),
    )


@router.post("/confirm", response_model=ConfirmResponse)
async def confirm_action(request: ConfirmRequest) -> ConfirmResponse:
    """
    Resume a HITL-paused session. User confirms or cancels the pending action.
    If confirmed: creates the Expense Claim in ERPNext.
    If cancelled: returns without making any changes.
    """
    result = await confirm_expense_workflow(
        session_id=request.session_id,
        confirmed=request.confirmed,
    )

    return ConfirmResponse(
        session_id=result["session_id"],
        status=result["status"],
        message=result["message"],
        expense_claim_name=result.get("expense_claim_name"),
        result=result.get("result"),
    )