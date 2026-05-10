"""
agents/agent_2.py
Policy Validation Agent — validates each expense item against company
policy limits loaded from config. Categorizes items as Within Policy
or Exceeds Policy. Has no ERPNext access; purely validation logic.
"""
from agno.agent import Agent
from agno.models.groq import Groq
from backend.config import get_settings


def create_validator_agent() -> Agent:
    settings = get_settings()
    policy_limits = settings.policy_limits

    policy_text = "\n".join(
        f"  - {cat}: ₹{limit:,.0f}" for cat, limit in policy_limits.items()
    )

    return Agent(
        name="PolicyValidatorAgent",
        role="Validate expense items against company policy limits and flag violations",
        model=Groq(id=settings.groq_model_id, api_key=settings.groq_api_key),
        instructions=[
            "You are a strict company expense policy compliance officer.",
            "You receive a list of parsed expense items and validate each against policy limits.",
            "",
            "Current Company Expense Policy Limits (per transaction, in INR):",
            policy_text,
            "",
            "For each item:",
            "  - If amount <= policy_limit: mark status as 'Within Policy', excess_amount = 0",
            "  - If amount > policy_limit: mark status as 'Exceeds Policy', excess_amount = amount - policy_limit",
            "",
            "Respond ONLY with a JSON object in this exact format (no extra text):",
            '{',
            '  "validated_items": [',
            '    {',
            '      "description": "...",',
            '      "category": "...",',
            '      "amount": <number>,',
            '      "policy_limit": <number>,',
            '      "status": "Within Policy" or "Exceeds Policy",',
            '      "excess_amount": <number>',
            '    }',
            '  ],',
            '  "compliant_total": <sum of amounts of Within Policy items>,',
            '  "flagged_total": <sum of amounts of Exceeds Policy items>,',
            '  "compliant_count": <count>,',
            '  "flagged_count": <count>',
            '}',
        ],
        markdown=False,
    )