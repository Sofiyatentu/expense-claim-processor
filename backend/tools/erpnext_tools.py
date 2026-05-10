"""
tools/erpnext_tools.py
All @tool-decorated ERPNext functions. Each tool does exactly one thing.
Every ERPNext call routes through the shared erpnext client.
"""
from agno.tools import tool
from backend.services.erpnext_client import erpnext, ERPNextAPIError


# ------------------------------------------------------------------ #
# Tool 1: Fetch Employee Details                                       #
# ------------------------------------------------------------------ #

@tool
def get_employee_details(employee_id: str) -> dict:
    """
    Fetch an employee record from ERPNext by employee ID.
    Returns employee name, department, and cost center.
    
    Args:
        employee_id: ERPNext Employee document name (e.g. EMP-00001)
    
    Returns:
        dict with keys: name, employee_name, department, cost_center, company
    """
    try:
        doc = erpnext.get_document("Employee", employee_id)
        return {
            "success": True,
            "name": doc.get("name"),
            "employee_name": doc.get("employee_name"),
            "department": doc.get("department"),
            "cost_center": doc.get("cost_center", ""),
            "company": doc.get("company"),
        }
    except ERPNextAPIError as e:
        return {"success": False, "error": str(e)}


# ------------------------------------------------------------------ #
# Tool 2: Query Expense Claim Types                                    #
# ------------------------------------------------------------------ #

@tool
def list_expense_claim_types() -> dict:
    """
    Fetch all available Expense Claim Types from ERPNext.
    Use this to map natural language expense categories to valid ERPNext types.
    
    Returns:
        dict with 'types' list of available expense claim type names
    """
    try:
        records = erpnext.get_list(
            doctype="Expense Claim Type",
            fields=["name", "description"],
            limit=100,
        )
        types = [r.get("name") for r in records if r.get("name")]
        return {"success": True, "types": types}
    except ERPNextAPIError as e:
        return {"success": False, "error": str(e), "types": []}


# ------------------------------------------------------------------ #
# Tool 3: Create Expense Claim                                         #
# ------------------------------------------------------------------ #

@tool
def create_expense_claim(
    employee_id: str,
    cost_center: str,
    company: str,
    expense_items: list[dict],
    remark: str = "Submitted via AI Expense Processor",
) -> dict:
    """
    Create an Expense Claim document in ERPNext.
    
    Args:
        employee_id: ERPNext Employee ID
        cost_center: Cost center linked to the employee
        company: Company name
        expense_items: List of dicts with keys:
            - expense_date (str, YYYY-MM-DD)
            - expense_type (str, must match ERPNext Expense Claim Type)
            - description (str)
            - amount (float)
        remark: Optional posting remark
    
    Returns:
        dict with created document name and status
    """
    from datetime import date
    today = date.today().isoformat()

    expenses = []
    total_claimed = 0.0
    for item in expense_items:
        amount = float(item.get("amount", 0))
        total_claimed += amount
        expenses.append({
            "expense_date": item.get("expense_date", today),
            "expense_type": item["expense_type"],
            "description": item.get("description", ""),
            "amount": amount,
            "sanctioned_amount": amount,
            "exchange_rate": 1,
        })

    payload = {
        "employee": employee_id,
        "company": company,
        "posting_date": today,
        "cost_center": cost_center,
        "exchange_rate": 1,
        "expenses": expenses,
        "total_claimed_amount": total_claimed,
        "total_sanctioned_amount": total_claimed,
        "remark": remark,
        "docstatus": 0,  # Save as draft
    }

    try:
        result = erpnext.create_document("Expense Claim", payload)
        doc_name = result.get("name") if isinstance(result, dict) else str(result)
        return {
            "success": True,
            "expense_claim_name": doc_name,
            "total_claimed_amount": total_claimed,
        }
    except ERPNextAPIError as e:
        return {"success": False, "error": str(e)}


# ------------------------------------------------------------------ #
# Tool 4: Verify Expense Claim Type Exists                            #
# ------------------------------------------------------------------ #

@tool
def verify_expense_claim_type(expense_type: str) -> dict:
    """
    Verify that a specific Expense Claim Type exists in ERPNext.
    
    Args:
        expense_type: Name of the expense type to verify
    
    Returns:
        dict with 'exists' boolean and type details if found
    """
    try:
        doc = erpnext.get_document("Expense Claim Type", expense_type)
        return {"success": True, "exists": True, "name": doc.get("name")}
    except ERPNextAPIError:
        return {"success": True, "exists": False}


# ------------------------------------------------------------------ #
# Tool 5: Fetch Company Details from Employee                         #
# ------------------------------------------------------------------ #

@tool
def get_company_from_employee(employee_id: str) -> dict:
    """
    Fetch the company name linked to an employee record.
    Required when creating Expense Claims (company is a mandatory field).
    
    Args:
        employee_id: ERPNext Employee ID
    
    Returns:
        dict with company name
    """
    try:
        doc = erpnext.get_document("Employee", employee_id)
        return {
            "success": True,
            "company": doc.get("company", ""),
            "employee_name": doc.get("employee_name", ""),
        }
    except ERPNextAPIError as e:
        return {"success": False, "error": str(e), "company": ""}