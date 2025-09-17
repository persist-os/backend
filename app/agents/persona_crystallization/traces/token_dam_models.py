"""
Token Dam Models for Persona Crystallization System.

This module contains dataclasses, enums, and exceptions for the token dam system,
following established patterns from the codebase for clean separation of concerns.
"""

import time
import threading
from dataclasses import dataclass, field
from typing import Dict, List, Any, Optional, Set
from enum import Enum

from app.agents.persona_crystallization.utils.token_estimation_utils import get_token_limit


class DamStatus(Enum):
    """Status of token dam accumulation."""
    EMPTY = "empty"
    ACCUMULATING = "accumulating"
    THRESHOLD_REACHED = "threshold_reached"
    PROCESSING = "processing"
    ERROR = "error"


@dataclass
class DamState:
    """
    Represents the current state of the token dam for a conversation.
    
    Attributes:
        conversation_id: Unique identifier for the conversation
        accumulated_tokens: Current number of tokens accumulated
        accumulated_messages: List of messages in the dam
        message_count: Number of messages accumulated
        last_checkpoint: Timestamp of last checkpoint or reset
        last_message_timestamp: Timestamp of most recent message
        status: Current dam status
        token_limit: Token limit for triggering
        error_count: Number of consecutive errors
        last_error: Most recent error message
        user_id: User identifier for this conversation (for cleanup processing)
    """
    conversation_id: str
    accumulated_tokens: int = 0
    accumulated_messages: List[Dict[str, Any]] = field(default_factory=list)
    message_count: int = 0
    last_checkpoint: float = field(default_factory=time.time)
    last_message_timestamp: float = field(default_factory=time.time)
    status: DamStatus = DamStatus.EMPTY
    token_limit: int = field(default_factory=get_token_limit)
    error_count: int = 0
    last_error: Optional[str] = None
    processing_history: List[Dict[str, Any]] = field(default_factory=list)
    user_id: Optional[str] = None


@dataclass
class DamMetrics:
    """
    Metrics for monitoring dam performance and health.
    
    Attributes:
        total_messages_processed: Total number of messages processed
        total_tokens_processed: Total number of tokens processed
        triggers_count: Number of times dam has triggered
        average_accumulation_time: Average time between reset and trigger
        error_rate: Percentage of failed operations
        last_trigger_timestamp: Timestamp of last successful trigger
        memory_usage_mb: Current memory usage
    """
    total_messages_processed: int = 0
    total_tokens_processed: int = 0
    triggers_count: int = 0
    average_accumulation_time: float = 0.0
    error_rate: float = 0.0
    last_trigger_timestamp: Optional[float] = None
    memory_usage_mb: float = 0.0


class TokenDamError(Exception):
    """Custom exception for token dam operations."""
    
    def __init__(self, message: str, conversation_id: str, operation: str,
                 recoverable: bool = True, original_error: Optional[Exception] = None):
        super().__init__(message)
        self.conversation_id = conversation_id
        self.operation = operation
        self.recoverable = recoverable
        self.original_error = original_error
        self.timestamp = time.time()


def create_dam_state(conversation_id: str, token_limit: Optional[int] = None) -> DamState:
    """Create a new dam state with default configuration."""
    return DamState(
        conversation_id=conversation_id,
        token_limit=token_limit or get_token_limit()
    )


def update_dam_metrics(metrics: DamMetrics, messages_processed: int, tokens_processed: int) -> None:
    """Update dam metrics with new processing data."""
    metrics.total_messages_processed += messages_processed
    metrics.total_tokens_processed += tokens_processed


def calculate_error_rate(dam_states: Dict[str, DamState]) -> float:
    """Calculate overall error rate across all dam states."""
    if not dam_states:
        return 0.0
    
    total_operations = sum(
        dam.message_count + dam.error_count 
        for dam in dam_states.values()
    )
    
    if total_operations == 0:
        return 0.0
    
    error_operations = sum(dam.error_count for dam in dam_states.values())
    return (error_operations / total_operations) * 100


def estimate_memory_usage(dam_states: Dict[str, DamState]) -> float:
    """Estimate memory usage of dam states in MB."""
    import sys
    
    total_size = sum(
        sys.getsizeof(dam.accumulated_messages) + 
        sys.getsizeof(dam.processing_history)
        for dam in dam_states.values()
    )
    
    return total_size / (1024 * 1024)  # Convert to MB
