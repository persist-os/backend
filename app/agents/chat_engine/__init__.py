from .chat_orchestrator import ChatOrchestrator

# Shared instance used across the app for handling chat sessions
chat_agent = ChatOrchestrator()

# Explicit export list for imports like: from app.agents.chat_engine import chat_agent
__all__ = [
    "ChatOrchestrator",
    "chat_agent"
]
