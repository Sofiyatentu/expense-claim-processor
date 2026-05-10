"""
agents/agent_1.py
Expense Parser Agent — responsible for parsing natural language input
into structured expense line items. Has no ERPNext access; purely NLP.
"""
from agno.agent import Agent
from agno.models.groq import Groq
from backend.config import get_settings


def create_parser_agent() -> Agent:
    settings = get_settings()

    return Agent(
        name="ExpenseParserAgent",
        role="Parse natural language expense submissions into structured line items",
        model=Groq(id=settings.groq_model_id, api_key=settings.groq_api_key),
        instructions=[
            "You are an expert at parsing natural language expense submissions.",
            "Extract each expense line item from the user's input.",
            "For each item, identify:",
            "  - A short description of what was purchased",
            "  - The amount in INR (as a number, no currency symbols)",
            "  - The most appropriate expense category from: Travel, Accommodation, Meals, Transport, Miscellaneous",
            "",
            "Category mapping guidelines:",
            "  - 'Train', 'Flight', 'Air ticket', 'Bus' → Travel",
            "  - 'Hotel', 'Stay', 'Room', 'Lodging' → Accommodation",
            "  - 'Dinner', 'Lunch', 'Breakfast', 'Meal', 'Food', 'Restaurant' → Meals",
            "  - 'Cab', 'Auto', 'Taxi', 'Uber', 'Rickshaw', 'Local transport' → Transport",
            "  - Anything else → Miscellaneous",
            "",
            "Always respond with a JSON object in this exact format:",
            '{',
            '  "parsed_items": [',
            '    {"description": "...", "category": "...", "amount": <number>}',
            '  ]',
            '}',
            "No extra text, no markdown, just the JSON object.",
        ],
        markdown=False,
    )