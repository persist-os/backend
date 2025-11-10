"""
Usage Logger Service - Log LLM usage to Convex for Stripe billing.

🔮 ORACLE PHASE 2: Centralized usage tracking for all agent runs.

This service bridges agent execution metrics to Stripe billing by logging
all LLM usage to the Convex `usageEvents` table.

✅ SIMPLE: One call to agent_factory.run_agent() = one usage log.
No deduplication complexity - tracking happens at entry point only.
"""
import logging
from typing import Optional, Dict, Any
from datetime import datetime

from app.utility.log_sanitizer import sanitize_user_id_for_log

logger = logging.getLogger(__name__)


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
    
    🔥 BRUTAL IDEMPOTENCY: Checks if run_id already exists before logging.
    Prevents duplicate logs from retries or recursive calls.
    
    **SINGLE SOURCE OF TRUTH:** This is the ONLY place that logs usage and syncs with Stripe.
    Called ONCE per LLM call completion (non-chat, non-streaming only).
    
    **Idempotency:** Uses `run_id` to prevent duplicates. If `run_id` already exists, skips logging.
    
    Args:
        user_id: User ID (required for billing and analytics)
        agent_type: Type of agent (e.g., "orchestrator", "widget_generator")
        metrics: Token counts from RunOutput.metrics
        provider: LLM provider (e.g., "azure", "google", "grok", "aws")
        model_id: Model identifier
        session_id: Optional session/conversation ID for tracking
        project_id: Optional project ID for context
        run_id: REQUIRED run ID for idempotency (prevents duplicates)
        
    Returns:
        bool: True if logged successfully, False if duplicate or error occurred
    """
    # 🔥 FREE AGENT TYPES: Skip usage logging for free services
    # Translations are FREE - users don't pay for them
    FREE_AGENT_TYPES = ["translation", "chat"]
    if agent_type in FREE_AGENT_TYPES:
        user_hash = sanitize_user_id_for_log(user_id)
        logger.debug(f"[UsageLogger] ⏭️ SKIPPED (free service): agent_type={agent_type} | user: {user_hash} | run_id: {run_id}")
        return False
    
    # 🔥 BRUTAL IDEMPOTENCY CHECK: Skip if run_id already exists
    if run_id:
        try:
            from app.convex_toolkit.api.stripe_convex_usage import check_usage_event_exists
            exists = await check_usage_event_exists(run_id)
            if exists:
                logger.info(f"[UsageLogger] ⏭️ SKIPPED (duplicate): run_id={run_id} already logged")
                return False
        except Exception as e:
            # If check fails, log warning but continue (allow logging)
            logger.warning(f"[UsageLogger] Idempotency check failed: {e}. Continuing...")
    
    try:
        # Import here to avoid circular dependency
        from app.convex_toolkit.api.stripe_convex_usage import log_usage_event
        from app.subscription.usage.stripe_usage import report_usage
        
        # Format model identifier for tracking: "provider/model_id/agent_type"
        # Example: "azure/llama-4-scout-17b-16e/orchestrator"
        model_string = f"{provider}/{model_id}/{agent_type}"
        
        # 🔥 BRUTAL FIX: Track REQUESTS, not tokens
        # Quota is in requests (50, 100, 1000), so we count each LLM call as 1 request
        
        # STEP 1: Log usage event to Convex (for tracking and analytics)
        # 🔥 BRUTAL: Pass run_id as request_id for idempotency
        # qty=1 because each LLM call = 1 request (quota is in requests, not tokens)
        convex_response = await log_usage_event(
            user_id=user_id,
            timestamp=int(datetime.utcnow().timestamp()),
            model=model_string,  # Model identifier for analytics
            status="success",  # Agent completed successfully
            qty=1,  # 🔥 CRITICAL: Each LLM call = 1 request (quota is in requests)
            request_id=run_id,  # 🔥 CRITICAL: Use run_id for idempotency
            # Optional tracking fields
            endpoint=f"agent/{agent_type}",
            method="RUN",
            path=session_id or project_id or "unknown",
        )
        
        # Verify Convex logging succeeded
        if not convex_response.get("success", True):
            user_hash = sanitize_user_id_for_log(user_id)
            logger.error(
                f"[UsageLogger] ❌ Convex logging failed: {convex_response.get('error', 'Unknown error')} | "
                f"user: {user_hash} | agent: {agent_type} | run_id: {run_id}"
            )
            return False
        
        # # STEP 2: Report usage to Stripe (for billing - overage only)
        # # This checks if user has exceeded their included quota and reports the delta
        # # Note: Stripe reporting uses Convex's request count sum, not this quantity parameter
        # try:
        #     stripe_result = await report_usage(
        #         user_id=user_id,
        #         meter_name="api_requests",  # Standard meter for AI requests
        #         quantity=1,  # Each agent run counts as 1 request (for Stripe meter event)
        #         timestamp=int(datetime.utcnow().timestamp())
        #     )
        #     if not stripe_result.get("success", False):
        #         logger.warning(
        #             f"[ORACLE] Stripe reporting returned non-success: {stripe_result.get('error')} "
        #             f"(user may have no subscription or no overage)"
        #         )
        # except Exception as stripe_error:
        #     # Non-blocking: Log but don't fail if Stripe reporting fails
        #     logger.warning(f"[ORACLE] Stripe reporting failed (non-fatal): {stripe_error}")
        
        # Log success
        total_tokens = metrics.get("total_tokens", 0)
        user_hash = sanitize_user_id_for_log(user_id)
        logger.info(
            f"[ORACLE] ✅ LOGGED USAGE: 1 request | "
            f"{metrics.get('input_tokens', 0)} in, {metrics.get('output_tokens', 0)} out ({total_tokens} tokens) | "
            f"user: {user_hash} | agent: {agent_type} | session: {session_id or 'none'} | run_id: {run_id}"
        )
        return True
    
    except Exception as e:
        # Non-blocking: Don't fail the agent run if usage logging fails
        logger.error(f"[ORACLE] Exception logging usage: {e}", exc_info=True)
        return False

