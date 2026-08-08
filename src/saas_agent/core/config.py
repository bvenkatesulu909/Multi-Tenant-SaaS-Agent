from pydantic_settings import BaseSettings
from functools import lru_cache
from typing import Optional


class Settings(BaseSettings):
    # App
    app_name: str = "Multi-Tenant SaaS Agent"
    environment: str = "development"
    debug: bool = True

    # Supabase
    supabase_url: str
    supabase_key: str
    supabase_service_role_key: str

    # Stripe
    stripe_api_key: str
    stripe_webhook_secret: str
    stripe_publishable_key: str

    # JWT
    jwt_secret: str
    jwt_algorithm: str = "HS256"
    jwt_expiration_hours: int = 24

    # Redis
    redis_url: str = "redis://localhost:6379/0"

    # Database
    database_url: Optional[str] = None  # For migrations, uses Supabase connection string

    # Anthropic / Claude
    anthropic_api_key: str

    # Rate Limiting
    default_rate_limits: dict = {
        "requests_per_minute": 60,
        "requests_per_hour": 3600,
        "tokens_per_day": 1000000,
        "concurrent_runs": 5
    }

    # Pricing
    pricing_config: dict = {
        "input_token_cost_per_1k": 0.02,
        "output_token_cost_per_1k": 0.06,
        "base_monthly_fee": 29.00,
    }

    class Config:
        env_file = ".env"
        case_sensitive = False


@lru_cache()
def get_settings() -> Settings:
    return Settings()
