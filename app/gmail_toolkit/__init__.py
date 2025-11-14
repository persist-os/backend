"""
Gmail Toolkit - Email sending and authentication for HeyContext.

This package provides Gmail functionality for artifact integration:
- email_sender: Email sending functionality
- credentials: Google OAuth credential management
- token_handler: Token normalization and validation
- email_formatting: Email formatting utilities

Architecture follows main.md guidelines:
- Clear separation of concerns
- Reusable, modular components
- No code duplication
- Proper error handling and logging
"""

# Core utilities for artifact integration
from .token_handler import get_validated_gmail_tokens, normalize_gmail_tokens, validate_gmail_tokens
from .email_sender import send_gmail_message, send_gmail_reply
from .credentials import get_gmail_credentials, create_credentials_from_tokens

# Data models (from centralized models)
from app.models.gmail import EmailMessage, EmailResponse

# Main exports for artifact integration
__all__ = [
    # Utility functions
    "get_gmail_credentials",
    "get_validated_gmail_tokens",
    "send_gmail_message",
    "send_gmail_reply",
    
    # Data models
    "EmailMessage", 
    "EmailResponse"
]