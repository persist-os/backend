"""
Usage Logger Service - Log LLM usage to Convex for Stripe billing.

🔮 ORACLE PHASE 2: Centralized usage tracking for all agent runs.

This service bridges agent execution metrics to Stripe billing by logging
all LLM usage to the Convex `usageEvents` table.
"""
import logging
from typing import Optional, Dict, Any
from datetime import datetime

logger = logging.getLogger(__name__)


async def log_agent_usage(
    user_id: str,
    agent_type: str,
    metrics: Dict[str, int],
    provider: str,
    model_id: str,
    session_id: Optional[str] = None,
    project_id: Optional[str] = None,
) -> bool:
    """
    Log LLM usage from an agent run to Convex for Stripe billing.
    
    🔮 ORACLE: This is called automatically by agent_factory after every agent run.
    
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
    try:
        # Import here to avoid circular dependency
        from app.convex_toolkit.api.stripe_convex_usage import log_usage_event
        
        # Calculate total tokens for qty
        total_tokens = metrics.get("total_tokens", 0)
        
        # Format model string for tracking (includes provider + model_id + agent_type)
        model_string = f"{provider}/{model_id}/{agent_type}"
        
        # Prepare usage event data matching log_usage_event signature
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
        
        # Log success
        logger.info(
            f"[ORACLE] Logged usage: {metrics['input_tokens']} in, "
            f"{metrics['output_tokens']} out ({total_tokens} total) "
            f"for {user_id}/{agent_type}"
        )
        return True
    
    except Exception as e:
        # Non-blocking: Don't fail the agent run if usage logging fails
        logger.error(f"[ORACLE] Exception logging usage: {e}", exc_info=True)
        return False

