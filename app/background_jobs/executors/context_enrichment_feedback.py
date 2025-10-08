"""
Context Enrichment Feedback Executor

Computes engagement scores and updates MAB arms for context enrichment system.
"""

import logging
from typing import Dict, Any

from app.background_jobs.executors import register_executor
from app.background_jobs.types.job_types import JobType

logger = logging.getLogger(__name__)


@register_executor(JobType.CONTEXT_ENRICHMENT_FEEDBACK)
async def execute_context_enrichment_feedback(user_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    """
    Execute context enrichment feedback job.
    
    Delegates to the dedicated context_enrichment_feedback_executor module.
    """
    from app.background_jobs.context_enrichment_feedback_executor import (
        execute_context_enrichment_feedback as _execute
    )
    
    return await _execute(user_id, payload)

