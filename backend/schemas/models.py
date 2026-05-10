"""
schemas/models.py
All Pydantic request and response models for the FastAPI application.
"""
from __future__ import annotations
from enum import Enum
from typing import Any
from pydantic import BaseModel, Field


# ------------------------------------------------------------------ #
# Enums                                                                #
# ------------------------------------------------------------------ #

class SessionStatus(str, Enum):
    COMPLETED = "completed"
    AWAITING_CONFIRMATION = "awaiting_confirmation"
    CANCELLED = "cancelled"
    ERROR = "error"


class PolicyStatus(str, Enum):
    WITHIN_POLICY = "Within Policy"
    EXCEEDS_POLICY = "Exceeds Policy"


# ------------------------------------------------------------------ #
# Expense Item Models                                                  #
# ------------------------------------------------------------------ #

class ParsedExpenseItem(BaseModel):
    description: str = Field(..., description="Original description from user input")
    category: str = Field(..., description="Mapped ERPNext Expense Claim Type")
    amount: float = Field(..., description="Claimed amount in INR")


class ValidatedExpenseItem(BaseModel):
    description: str
    category: str
    amount: float
    policy_limit: float
    status: PolicyStatus
    excess_amount: float = Field(default=0.0)
    erpnext_expense_type: str = Field(default="")


# ------------------------------------------------------------------ #
# HITL Confirmation Payload                                           #
# ------------------------------------------------------------------ #

class HITLPayload(BaseModel):
    employee_id: str
    employee_name: str
    cost_center: str
    items: list[ValidatedExpenseItem]
    compliant_total: float
    flagged_total: float
    compliant_count: int
    flagged_count: int
    confirmation_prompt: str


# ------------------------------------------------------------------ #
# API Request Models                                                   #
# ------------------------------------------------------------------ #

class RunRequest(BaseModel):
    prompt: str = Field(..., description="Natural language expense submission from employee")
    employee_id: str = Field(..., description="ERPNext Employee ID (e.g. EMP-00001)")
    session_id: str | None = Field(default=None, description="Existing session to resume")


class ConfirmRequest(BaseModel):
    session_id: str = Field(..., description="Session ID returned from /run when awaiting confirmation")
    confirmed: bool = Field(..., description="True to proceed, False to cancel")


# ------------------------------------------------------------------ #
# API Response Models                                                  #
# ------------------------------------------------------------------ #

class HealthResponse(BaseModel):
    service: str
    version: str
    status: str


class RunResponse(BaseModel):
    session_id: str
    status: SessionStatus
    message: str
    hitl_payload: HITLPayload | None = None
    result: dict[str, Any] | None = None
    agents_involved: list[str] = Field(default_factory=list)


class ConfirmResponse(BaseModel):
    session_id: str
    status: SessionStatus
    message: str
    expense_claim_name: str | None = None
    result: dict[str, Any] | None = None


class HistoryEntry(BaseModel):
    session_id: str
    prompt: str
    employee_id: str
    status: SessionStatus
    created_at: str
    expense_claim_name: str | None = None


class HistoryResponse(BaseModel):
    sessions: list[HistoryEntry]
    total: int