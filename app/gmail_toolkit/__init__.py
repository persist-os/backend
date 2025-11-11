"""
Gmail Toolkit - Modular Gmail processing for HeyContent.

This package provides a clean, modular architecture for Gmail functionality:

Core Components:
- GmailToolkit: Agno framework wrapper for AI agents
- GmailService: Main orchestration service with caching and workflows  
- fetch_threads: Pure thread fetching functionality
- email_sender: Pure email sending functionality
- credentials: Google OAuth credential management
- token_handler: Token normalization and validation
- clean_threads: Thread data cleaning utilities
- gmail_labeling: Gmail label management

Architecture follows main.md guidelines:
- Clear separation of concerns
- Reusable, modular components
- No code duplication
- Proper error handling and logging
"""

# Main interfaces
from .core import GmailToolkit
from .gmail_service import GmailService

# Focused utilities  
from .clean_threads import clean_threads, clean_thread, clean_message, get_cleaning_stats
from .token_handler import get_validated_gmail_tokens, normalize_gmail_tokens, validate_gmail_tokens
from .email_sender import send_gmail_message, send_gmail_reply
from .credentials import get_gmail_credentials, create_credentials_from_tokens
from .fetch_threads import fetch_threads
from .fetch_attachments import fetch_attachments

# Data models (from centralized models)
from app.models.gmail import EmailMessage, EmailResponse

# Main service class for external usage
__all__ = [
    # Primary interfaces
    "GmailToolkit",
    "GmailService", 
    
    # Utility functions
    "get_gmail_credentials",
    "get_validated_gmail_tokens",
    "send_gmail_message",
    "send_gmail_reply",
    "fetch_threads",
    "fetch_attachments",
    "clean_threads",
    
    # Data models
    "EmailMessage", 
    "EmailResponse"
]