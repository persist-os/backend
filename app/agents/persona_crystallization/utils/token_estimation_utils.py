"""
Token estimation utilities for Persona Crystallization System.

This module provides robust token counting utilities with exact tokenization
and fallback mechanisms for managing token limits in persona trace processing.
"""

import os
import re
import logging
from typing import List, Optional
from dataclasses import dataclass

# Configure logging
logger = logging.getLogger(__name__)

# Environment variable for token limit
PERSONA_TRACE_TOKEN_LIMIT = int(os.getenv('PERSONA_TRACE_TOKEN_LIMIT', 8000))

# Try to import tiktoken for exact tokenization
try:
    import tiktoken
    TIKTOKEN_AVAILABLE = True
    logger.info("tiktoken library available for exact tokenization")
except ImportError:
    tiktoken = None
    TIKTOKEN_AVAILABLE = False
    logger.warning("tiktoken library not available. Using word-count estimation fallback.")


@dataclass
class TokenEstimation:
    """
    Represents the result of token estimation.
    
    Attributes:
        tokens: The estimated number of tokens
        estimated: True if using word-count fallback, False if exact count
        method: The method used for estimation ("exact" or "word_count_fallback")
    """
    tokens: int
    estimated: bool
    method: str = "exact"
    
    def __post_init__(self):
        if self.estimated and self.method == "exact":
            self.method = "word_count_fallback"


@dataclass
class TokenDistribution:
    """
    Represents token distribution across different text components.
    
    Attributes:
        summary_tokens: Number of tokens in summary text
        message_tokens: List of token counts for each message
        total_tokens: Total tokens across all components
        summary_percentage: Percentage of tokens from summary
        messages_percentage: Percentage of tokens from messages
    """
    summary_tokens: int
    message_tokens: List[int]
    total_tokens: int = 0
    summary_percentage: float = 0.0
    messages_percentage: float = 0.0
    
    def __post_init__(self):
        self.total_tokens = self.summary_tokens + sum(self.message_tokens)
        if self.total_tokens > 0:
            self.summary_percentage = (self.summary_tokens / self.total_tokens) * 100
            self.messages_percentage = (sum(self.message_tokens) / self.total_tokens) * 100


def _get_word_count(text: str) -> int:
    """
    Get word count using regex pattern matching.
    
    Args:
        text: Input text to count words in
        
    Returns:
        Number of words found
    """
    if not text or not isinstance(text, str):
        return 0
    
    # Use regex to find word boundaries (handles punctuation and whitespace)
    words = re.findall(r'\b\w+\b', text.strip())
    return len(words)


def estimate_tokens(text: str) -> int:
    """
    Estimate tokens using exact tokenization.
    
    Args:
        text: Input text to tokenize
        
    Returns:
        Exact number of tokens
        
    Raises:
        ImportError: If tiktoken library is not available
        ValueError: If text is not a valid string
    """
    if not isinstance(text, str):
        raise ValueError("Input text must be a string")
    
    if not TIKTOKEN_AVAILABLE:
        raise ImportError("tiktoken library is required for exact tokenization")
    
    try:
        # Use cl100k_base encoding (GPT-4, GPT-3.5-turbo)
        encoding = tiktoken.get_encoding("cl100k_base")
        tokens = encoding.encode(text)
        return len(tokens)
    except Exception as e:
        logger.error(f"Error during exact tokenization: {e}")
        raise


def estimate_tokens_with_fallback(text: str) -> TokenEstimation:
    """
    Estimate tokens with fallback to word-count estimation.
    
    This function first attempts exact tokenization using tiktoken.
    If that fails or tiktoken is unavailable, it falls back to
    word count * 1.3 estimation.
    
    Args:
        text: Input text to estimate tokens for
        
    Returns:
        TokenEstimation object with count and method used
    """
    if not text or not isinstance(text, str):
        return TokenEstimation(tokens=0, estimated=True, method="word_count_fallback")
    
    # Try exact tokenization first
    try:
        if TIKTOKEN_AVAILABLE:
            exact_tokens = estimate_tokens(text)
            return TokenEstimation(
                tokens=exact_tokens,
                estimated=False,
                method="exact"
            )
    except Exception as e:
        logger.warning(f"Exact tokenization failed, using fallback: {e}")
    
    # Fallback to word count estimation
    try:
        word_count = _get_word_count(text)
        estimated_tokens = int(word_count * 1.3)
        
        logger.debug(f"Using word-count fallback: {word_count} words -> {estimated_tokens} tokens")
        
        return TokenEstimation(
            tokens=estimated_tokens,
            estimated=True,
            method="word_count_fallback"
        )
    except Exception as e:
        logger.error(f"Token estimation failed completely: {e}")
        return TokenEstimation(tokens=0, estimated=True, method="error_fallback")


def calculate_token_distribution(summary_text: str, messages: List[str]) -> TokenDistribution:
    """
    Calculate token distribution across summary and messages.
    
    Args:
        summary_text: The summary text to analyze
        messages: List of message strings to analyze
        
    Returns:
        TokenDistribution object with detailed breakdown
    """
    if not isinstance(summary_text, str):
        summary_text = ""
    
    if not isinstance(messages, list):
        messages = []
    
    # Estimate tokens for summary
    summary_estimation = estimate_tokens_with_fallback(summary_text)
    
    # Estimate tokens for each message
    message_estimations = []
    for i, message in enumerate(messages):
        if not isinstance(message, str):
            logger.warning(f"Message at index {i} is not a string, skipping")
            message_estimations.append(0)
            continue
        
        estimation = estimate_tokens_with_fallback(message)
        message_estimations.append(estimation.tokens)
    
    return TokenDistribution(
        summary_tokens=summary_estimation.tokens,
        message_tokens=message_estimations
    )


def check_token_limit(text: str, limit: Optional[int] = None) -> tuple[bool, int, int]:
    """
    Check if text exceeds the token limit.
    
    Args:
        text: Text to check
        limit: Token limit to check against (defaults to PERSONA_TRACE_TOKEN_LIMIT)
        
    Returns:
        Tuple of (within_limit, actual_tokens, limit_used)
    """
    if limit is None:
        limit = PERSONA_TRACE_TOKEN_LIMIT
    
    estimation = estimate_tokens_with_fallback(text)
    within_limit = estimation.tokens <= limit
    
    if not within_limit:
        logger.warning(
            f"Text exceeds token limit: {estimation.tokens} > {limit} "
            f"(method: {estimation.method})"
        )
    
    return within_limit, estimation.tokens, limit


def get_token_limit() -> int:
    """
    Get the current persona trace token limit.
    
    Returns:
        Current token limit from environment variable
    """
    return PERSONA_TRACE_TOKEN_LIMIT


def log_token_usage(description: str, estimation: TokenEstimation) -> None:
    """
    Log token usage for monitoring and debugging.
    
    Args:
        description: Description of what was tokenized
        estimation: TokenEstimation result to log
    """
    logger.info(
        f"Token usage - {description}: {estimation.tokens} tokens "
        f"(method: {estimation.method}, estimated: {estimation.estimated})"
    )
