from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field
from functools import lru_cache


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        # Prefer repo-root .env when running from workspace root, but also
        # allow running from backend/ with a backend/.env present.
        env_file=(".env", "backend/.env"),
        env_file_encoding="utf-8",
        case_sensitive=False,
    )

    # App
    app_name: str = Field(default="Fyntwin Expense Claim Processor")
    app_version: str = Field(default="1.0.0")

    # ERPNext
    erpnext_base_url: str = Field(...)
    erpnext_api_key: str = Field(...)
    erpnext_api_secret: str = Field(...)

    # Groq
    groq_api_key: str = Field(...)
    groq_model_id: str = Field(default="llama-3.3-70b-versatile")

    # Expense Policy Limits (INR)
    policy_travel_limit: float = Field(default=5000.0)
    policy_accommodation_limit: float = Field(default=5000.0)
    policy_meals_limit: float = Field(default=1500.0)
    policy_transport_limit: float = Field(default=2000.0)
    policy_miscellaneous_limit: float = Field(default=1000.0)

    @property
    def policy_limits(self) -> dict[str, float]:
        """Returns a normalized mapping of expense category → limit in INR."""
        return {
            "Travel": self.policy_travel_limit,
            "Accommodation": self.policy_accommodation_limit,
            "Meals": self.policy_meals_limit,
            "Transport": self.policy_transport_limit,
            "Miscellaneous": self.policy_miscellaneous_limit,
        }

    @property
    def erpnext_auth_header(self) -> str:
        return f"token {self.erpnext_api_key}:{self.erpnext_api_secret}"


@lru_cache()
def get_settings() -> Settings:
    return Settings()