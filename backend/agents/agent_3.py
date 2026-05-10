"""
agents/agent_3.py
ERPNext Integration Agent — the only agent with access to ERPNext tools.
Responsible for:
  - Fetching employee details and cost center
  - Querying available Expense Claim Types
  - Mapping validated categories to ERPNext types
  - Creating the Expense Claim document after HITL confirmation
"""
from agno.agent import Agent
from agno.models.groq import Groq
from backend.config import get_settings
from backend.tools.erpnext_tools import (
    get_employee_details,
    list_expense_claim_types,
    create_expense_claim,
    verify_expense_claim_type,
    get_company_from_employee,
)


def create_erpnext_agent() -> Agent:
    settings = get_settings()

    return Agent(
        name="ERPNextIntegrationAgent",
        role="Fetch employee data from ERPNext and create Expense Claim documents",
        model=Groq(id=settings.groq_model_id, api_key=settings.groq_api_key),
        tools=[
            get_employee_details,
            list_expense_claim_types,
            create_expense_claim,
            verify_expense_claim_type,
            get_company_from_employee,
        ],
        instructions=[
            "You are an ERPNext integration specialist.",
            "You have access to ERPNext tools to fetch employee data and create documents.",
            "",
            "When asked to fetch employee context:",
            "  1. Call get_employee_details with the employee_id",
            "  2. Call list_expense_claim_types to get available types",
            "  3. Map each expense category to the closest ERPNext Expense Claim Type",
            "  4. Return a JSON object with employee details and mapped expense types",
            "",
            "When asked to create an expense claim:",
            "  1. Call create_expense_claim with the provided details",
            "  2. Return the created document name",
            "",
            "Always use the tools — never guess ERPNext data.",
            "If a tool returns an error, report it clearly.",
            "",
            "Category → ERPNext type mapping heuristic (use list_expense_claim_types to verify):",
            "  Travel → 'Travel' or similar",
            "  Accommodation → 'Accommodation' or 'Hotel' or similar",
            "  Meals → 'Meals' or 'Food' or similar",
            "  Transport → 'Transport' or 'Conveyance' or similar",
            "  Miscellaneous → 'Miscellaneous' or similar",
        ],
        markdown=False,
    )