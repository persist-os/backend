"""
Legacy chat routes file - delegates to modular chat engine API.
This file maintains backward compatibility while using the new modular architecture.
"""
from fastapi import APIRouter
from app.agents.chat_engine.api import router as chat_engine_router

# Create router that delegates to the new modular chat engine
router = APIRouter()

# Include all chat engine routes
router.include_router(chat_engine_router)
