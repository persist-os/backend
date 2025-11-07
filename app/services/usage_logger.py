"""
Usage Logger Service - Log LLM usage to Convex for Stripe billing.

🔮 ORACLE PHASE 2: Centralized usage tracking for all agent runs.

This service bridges agent execution metrics to Stripe billing by logging
all LLM usage to the Convex `usageEvents` table.

✅ DEDUPLICATION: Prevents exponential tracking via time-windowed dedup cache.
"""
import logging
import time
import asyncio
from typing import Optional, Dict, Any
from datetime import datetime

logger = logging.getLogger(__name__)

# Deduplication tracking (prevent exponential usage logs)
_recent_usage_logs: Dict[str, float] = {}
_usage_log_lock = asyncio.Lock()
_DEDUP_WINDOW_SECONDS = 2.0  # Dedupe identical logs within 2 seconds


async def log_agent_usage(
    user_id: str,
    agent_type: str,
    metrics: Dict[str, int],
    provider: str,
    model_id: str,
    session_id: Optional[str] = None,
    project_id: Optional[str] = None,
    run_id: Optional[str] = None,
) -> bool:
    """
    Log LLM usage from an agent run to Convex AND sync with Stripe.
    
    🔮 ORACLE: This is called automatically by agent_factory after every agent run.
    
    This function does TWO things:
    1. Logs usage to Convex usageEvents table (with token counts)
    2. Reports usage to Stripe for billing (overage only)
    
    Args:
        user_id: User ID (for billing)
        agent_type: Type of agent (e.g., "chat", "widget_generator")
        metrics: Token counts from RunOutput.metrics
            {
                'input_tokens': int,
                'output_tokens': int,
                'total_tokens': int
            }
        provider: LLM provider (e.g., "azure", "google")
        model_id: Model identifier (e.g., "llama-4-scout-17b-16e")
        session_id: Optional session ID for tracking
        project_id: Optional project ID for context
        
    Returns:
        bool: True if logged successfully, False otherwise
    """
    # ✅ DEDUPLICATION: Create unique key for this usage event
    # Use run_id (stable) instead of token count (varies slightly on retries)
    # This prevents exponential tracking when agents call each other or stream internally
    dedup_key = f"{user_id}:{agent_type}:{session_id or 'none'}:{run_id or 'unknown'}"
    
    async with _usage_log_lock:
        now = time.time()
        
        # Check if we recently logged identical usage (within dedup window)
        if dedup_key in _recent_usage_logs:
            last_log_time = _recent_usage_logs[dedup_key]
            if now - last_log_time < _DEDUP_WINDOW_SECONDS:
                logger.warning(
                    f"[ORACLE] ⏭️  DEDUPED: Skipping duplicate usage log (within {_DEDUP_WINDOW_SECONDS}s window): "
                    f"{user_id}/{agent_type}/{metrics.get('total_tokens', 0)} tokens | "
                    f"Time since last: {now - last_log_time:.2f}s"
                )
                return False
        
        # Update dedup tracking
        _recent_usage_logs[dedup_key] = now
        
        # Cleanup old entries (keep memory bounded)
        cutoff = now - (_DEDUP_WINDOW_SECONDS * 2)  # Keep 2x window for safety
        expired_keys = [k for k, v in _recent_usage_logs.items() if v < cutoff]
        for key in expired_keys:
            del _recent_usage_logs[key]
        
        if expired_keys:
            logger.debug(f"[ORACLE] 🧹 Cleaned {len(expired_keys)} expired dedup entries")
    
    try:
        # Import here to avoid circular dependency
        from app.convex_toolkit.api.stripe_convex_usage import log_usage_event
        from app.subscription.usage.stripe_usage import report_usage
        
        # Calculate total tokens for qty
        total_tokens = metrics.get("total_tokens", 0)
        
        # Format model string for tracking (includes provider + model_id + agent_type)
        model_string = f"{provider}/{model_id}/{agent_type}"
        
        # STEP 1: Log usage event to Convex (for tracking and analytics)
        response = await log_usage_event(
            user_id=user_id,
            timestamp=int(datetime.utcnow().timestamp()),
            model=model_string,  # Format: "azure/llama-4-scout-17b-16e/chat"
            status="success",  # Agent completed successfully
            qty=total_tokens,  # Total token count for billing
            # Optional tracking fields
            endpoint=f"agent/{agent_type}",
            method="RUN",
            path=session_id or project_id or "unknown",
        )
        
        # STEP 2: Report usage to Stripe (for billing - overage only)
        # This checks if user has exceeded their included quota and reports the delta
        try:
            stripe_result = await report_usage(
                user_id=user_id,
                meter_name="api_requests",  # Standard meter for AI requests
                quantity=1,  # Each agent run counts as 1 request
                timestamp=int(datetime.utcnow().timestamp())
            )
            if not stripe_result.get("success", False):
                logger.warning(
                    f"[ORACLE] Stripe reporting returned non-success: {stripe_result.get('error')} "
                    f"(user may have no subscription or no overage)"
                )
        except Exception as stripe_error:
            # Non-blocking: Log but don't fail if Stripe reporting fails
            logger.warning(f"[ORACLE] Stripe reporting failed (non-fatal): {stripe_error}")
        
        # Log success with dedup key for debugging
        logger.info(
            f"[ORACLE] ✅ LOGGED USAGE: {metrics['input_tokens']} in, "
            f"{metrics['output_tokens']} out ({total_tokens} total) | "
            f"user: {user_id} | agent: {agent_type} | session: {session_id or 'none'} | "
            f"dedup_key: {dedup_key}"
        )
        return True
    
    except Exception as e:
        # Non-blocking: Don't fail the agent run if usage logging fails
        logger.error(f"[ORACLE] Exception logging usage: {e}", exc_info=True)
        return False

