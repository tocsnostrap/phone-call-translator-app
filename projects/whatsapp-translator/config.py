"""
Configuration management for WhatsApp Translator App.
"""

import os
from typing import Optional
from pydantic import BaseSettings, Field


class Settings(BaseSettings):
    """Application settings."""
    
    # WhatsApp API
    whatsapp_api_token: str = Field(..., env="WHATSAPP_API_TOKEN")
    whatsapp_business_account_id: str = Field(..., env="WHATSAPP_BUSINESS_ACCOUNT_ID")
    webhook_verify_token: str = Field("whatsapp-translator-token", env="WEBHOOK_VERIFY_TOKEN")
    
    # Google Cloud Translation
    google_cloud_api_key: str = Field(..., env="GOOGLE_CLOUD_API_KEY")
    
    # Redis
    redis_url: str = Field("redis://localhost:6379", env="REDIS_URL")
    
    # Pricing
    translation_price_per_char: float = Field(0.0001, env="TRANSLATION_PRICE_PER_CHAR")
    
    # Server
    host: str = Field("0.0.0.0", env="HOST")
    port: int = Field(8000, env="PORT")
    debug: bool = Field(False, env="DEBUG")
    
    # Database (optional)
    database_url: Optional[str] = Field(None, env="DATABASE_URL")
    
    # Security
    secret_key: str = Field("your-secret-key-change-in-production", env="SECRET_KEY")
    
    # CORS
    cors_origins: list = Field(["*"], env="CORS_ORIGINS")
    
    # Rate limiting
    rate_limit_per_minute: int = Field(60, env="RATE_LIMIT_PER_MINUTE")
    
    class Config:
        env_file = ".env"
        case_sensitive = False


# Global settings instance
settings = Settings()


def get_settings() -> Settings:
    """Get application settings."""
    return settings


# Pricing tiers for Saudi Arabia market
PRICING_TIERS = {
    "individual": {
        "name": "Individual",
        "price_per_char": 0.0001,  # 0.01 SAR per 100 chars
        "monthly_limit": 100000,  # 100K chars
        "features": [
            "Arabic ↔ English translation",
            "Auto-language detection",
            "WhatsApp integration",
            "Basic support"
        ]
    },
    "business": {
        "name": "Business",
        "price_per_char": 0.00008,  # 20% discount
        "monthly_limit": 1000000,  # 1M chars
        "features": [
            "All Individual features",
            "Bulk translation",
            "Priority support",
            "API access",
            "Custom templates"
        ]
    },
    "enterprise": {
        "name": "Enterprise",
        "price_per_char": 0.00005,  # 50% discount
        "monthly_limit": None,  # Unlimited
        "features": [
            "All Business features",
            "Dedicated support",
            "SLA guarantee",
            "Custom integration",
            "Advanced analytics"
        ]
    }
}


# Language codes supported
SUPPORTED_LANGUAGES = {
    "ar": {
        "name": "Arabic",
        "native_name": "العربية",
        "direction": "rtl"
    },
    "en": {
        "name": "English",
        "native_name": "English",
        "direction": "ltr"
    }
}


# WhatsApp message templates for Saudi Arabia
WHATSAPP_TEMPLATES = {
    "welcome_ar": {
        "name": "welcome_arabic",
        "language": "ar",
        "components": [
            {
                "type": "body",
                "parameters": [
                    {"type": "text", "text": "{{1}}"}  # Customer name
                ]
            }
        ]
    },
    "translation_complete": {
        "name": "translation_complete",
        "language": "ar",
        "components": [
            {
                "type": "body",
                "parameters": [
                    {"type": "text", "text": "{{1}}"},  # Original text length
                    {"type": "text", "text": "{{2}}"},  # Cost
                    {"type": "text", "text": "{{3}}"}   # New balance
                ]
            }
        ]
    },
    "low_balance": {
        "name": "low_balance_alert",
        "language": "ar",
        "components": [
            {
                "type": "body",
                "parameters": [
                    {"type": "text", "text": "{{1}}"}  # Current balance
                ]
            }
        ]
    }
}


def get_pricing_tier(tier_name: str) -> dict:
    """Get pricing tier details."""
    return PRICING_TIERS.get(tier_name, PRICING_TIERS["individual"])


def get_language_info(language_code: str) -> dict:
    """Get language information."""
    return SUPPORTED_LANGUAGES.get(language_code, {
        "name": "Unknown",
        "native_name": "Unknown",
        "direction": "ltr"
    })


def calculate_cost(text_length: int, tier: str = "individual") -> float:
    """Calculate translation cost."""
    tier_info = get_pricing_tier(tier)
    return text_length * tier_info["price_per_char"]