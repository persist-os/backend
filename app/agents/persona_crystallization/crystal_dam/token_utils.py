"""
Token estimation utilities for content analysis.
Each function has a single, focused responsibility.

Note: Update with proper tokenization logic later. 
"""
import re
from typing import Dict

# Token estimation constants
TOKEN_TO_WORD_RATIO = 1.3  # Tokens are typically 1.3x word count


def count_words(text: str) -> int:
    """Count words in text using regex pattern."""
    if not text:
        return 0
    return len(re.findall(r'\b\w+\b', text))


def count_characters(text: str) -> int:
    """Count total characters in text."""
    return len(text) if text else 0


def count_lines(text: str) -> int:
    """Count lines in text."""
    if not text:
        return 0
    return len(text.split('\n'))


def estimate_tokens(text: str) -> int:
    """
    Estimate token count using word count heuristic.
    Uses 1.3x factor for GPT-style tokenization.
    """
    if not text:
        return 0
    words = count_words(text)
    return int(words * TOKEN_TO_WORD_RATIO)


def get_content_stats(text: str) -> Dict[str, int]:
    """Get comprehensive content statistics for a text."""
    return {
        "characters": count_characters(text),
        "words": count_words(text),
        "estimated_tokens": estimate_tokens(text),
        "lines": count_lines(text)
    }


def validate_content_length(content: str, min_length: int) -> bool:
    """Check if content meets minimum length requirement."""
    if not content or not content.strip():
        return False
    return len(content.strip()) >= min_length
