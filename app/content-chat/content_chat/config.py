import os
import logging
from typing import Optional
from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import BaseModel, Field
from dotenv import load_dotenv

# Load environment variables from root .env
load_dotenv(os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), ".env"))

logging.basicConfig(level=logging.DEBUG)
logger: logging.Logger = logging.getLogger(__name__)


class AgentModel(BaseModel):
    """Agent model settings."""
    name: str = Field(default="content_chat")
    model: str = Field(default="gemini-2.0-flash-001")


class Config(BaseSettings):
    """Configuration settings for the customer service agent."""

    model_config: SettingsConfigDict = SettingsConfigDict(
        env_file=os.path.join(
            os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), ".env"
        ),
        env_prefix="GOOGLE_",
        case_sensitive=True,
    )
    
    agent_settings: AgentModel = Field(default=AgentModel())
    app_name: str = Field(default=os.getenv("APP_NAME", "content_chat"))
    CLOUD_PROJECT: str = Field(default=os.getenv("GOOGLE_CLOUD_PROJECT", ""))
    CLOUD_LOCATION: str = Field(default=os.getenv("GOOGLE_CLOUD_LOCATION", ""))
    GENAI_USE_VERTEXAI: bool = Field(default=os.getenv("GOOGLE_GENAI_USE_VERTEXAI", "true").lower() == "true")
    API_KEY: str = Field(default=os.getenv("GEMINI_API_KEY", ""))