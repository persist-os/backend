"""
Safeguard Configuration

Centralized configuration for all safeguard patterns in the Unified Safeguard Service.
All safeguard behaviors are controlled via this configuration file.
"""

import os
from typing import Dict, Any

# Rate Limiting Configuration
RATE_LIMIT_CONFIG = {
    "http_request": {
        "window_seconds": int(os.getenv("RATE_LIMIT_WINDOW_MINUTES", "15")) * 60,  # 900 seconds (15 minutes)
        "max_requests": int(os.getenv("RATE_LIMIT_REQUESTS", "100")),
    },
    "job_creation": {
        "window_seconds": 3600,  # 1 hour (NEW feature)
        "max_requests": 100,  # 100 jobs per hour per user
    },
    "mutation": {
        "window_seconds": 60,  # 1 minute (NEW feature)
        "max_requests": 10,  # 10 mutations per minute per resource
    },
    "widget_execution": {
        "window_seconds": 3600,  # 1 hour
        "max_requests": 10,  # 10 executions per hour per user
    },
}

# Retry Configuration
RETRY_CONFIG = {
    "default_max_retries": 3,
    "default_base_delay": 1.0,  # 1 second base delay
    "default_max_delay": 10.0,  # 10 seconds max delay
    "jitter": True,  # Add jitter to prevent thundering herd
    "convex_api": {
        "max_retries": 3,
        "base_delay": 1.0,
        "max_delay": 10.0,
        "jitter": True,
        "honor_retry_after": True,  # Honor Retry-After headers
    },
    "redis_operations": {
        "max_retries": 2,  # Reduced from 3 (existing behavior)
        "base_delay": 0.1,  # 100ms base delay
        "max_delay": 0.5,  # 500ms max delay
        "jitter": True,
        "backoff_multiplier": 1.5,  # 0.1-0.5s * 1.5^attempt
    },
    "embedding_api": {
        "max_retries": 3,
        "base_delay": 1.0,
        "max_delay": 10.0,
        "jitter": True,
        "backoff_multiplier": 2.0,  # 2^attempt
    },
}

# Circuit Breaker Configuration
CIRCUIT_BREAKER_CONFIG = {
    "default_failure_threshold": 5,  # Open after 5 consecutive failures
    "default_recovery_timeout": 60,  # 60 seconds recovery timeout
    "default_success_threshold": 1,  # Close after 1 success in HALF_OPEN
    "shared_state": True,  # Redis-backed shared state (NEW feature)
    "redis": {
        "failure_threshold": 5,
        "recovery_timeout": 60,
        "success_threshold": 1,
    },
    "general": {
        "failure_threshold": 5,
        "recovery_timeout": 30,  # 30 seconds (can be configurable)
        "success_threshold": 1,
    },
}

# Concurrency Control Configuration
CONCURRENCY_CONFIG = {
    "default_max_concurrent": 3,
    "default_batch_size": 100,
    "batch_processor": {
        "batch_size": 100,
        "max_concurrent_batches": 3,
        "memory_check_interval": 10,  # Check memory every 10 batches
    },
    "embedding_service": {
        "batch_size": 20,  # Memory limit (existing behavior)
        "max_concurrent": 5,  # Capped at 5 (existing behavior)
    },
    "event_logger": {
        "usage_logging_semaphore": 20,  # 20 concurrent usage logs
        "event_persistence_semaphore": 10,  # 10 concurrent event batches
    },
}

# Distributed Locking Configuration
LOCKING_CONFIG = {
    "default_timeout_seconds": 30,  # 30 seconds default timeout
    "max_timeout_seconds": 1800,  # 30 minutes max (for long AI jobs)
    "default_max_retries": 10,
    "default_retry_delay": 0.1,  # 100ms between retries
    "artifact": {
        "timeout_seconds": 30,
        "max_retries": 50,  # Max 5 seconds of retries (50 * 0.1s)
        "retry_delay": 0.1,
    },
    "distributed": {
        "default_timeout_seconds": 600,  # 10 minutes default
        "max_timeout_seconds": 1800,  # 30 minutes max
        "max_retries": 10,
        "retry_delay": 1.0,  # 1 second between retries
    },
}

# Deduplication Configuration
DEDUPLICATION_CONFIG = {
    "default_window_seconds": 60,  # 60 second window
    "default_max_duplicates": 3,  # Max 3 duplicates within window
    "tool_calls": {
        "window_seconds": 60,
        "max_duplicates": 3,
    },
    "stardust": {
        "window_seconds": 60,  # Frequency-based dedup only (semantic similarity separate)
        "max_duplicates": 3,
    },
}

# Mutation Locking Configuration (NEW)
MUTATION_LOCKING_CONFIG = {
    "default_timeout_seconds": 30,  # 30 seconds default
    "max_timeout_seconds": 60,  # 1 minute max
    "default_max_retries": 3,
    "default_retry_delay": 0.5,  # 500ms between retries
}

# Unified Safeguard Service Configuration
SAFEGUARD_CONFIG = {
    "rate_limits": RATE_LIMIT_CONFIG,
    "retry": RETRY_CONFIG,
    "circuit_breaker": CIRCUIT_BREAKER_CONFIG,
    "concurrency": CONCURRENCY_CONFIG,
    "locking": LOCKING_CONFIG,
    "deduplication": DEDUPLICATION_CONFIG,
    "mutation_locking": MUTATION_LOCKING_CONFIG,
}

