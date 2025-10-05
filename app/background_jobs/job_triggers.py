"""
Job Triggers - Helper functions for enqueueing jobs.

Simple interface for triggering background jobs from anywhere in the codebase.
Handles both Redis enqueueing and Convex tracking.

ATOMIC JOB CREATION PATTERN:
1. Create Convex record first (get Convex-generated job ID)
2. Enqueue to Redis with that job_id (worker-safe)

This prevents race conditions where worker picks up job before Convex record exists.
Convex is the single source of truth for job IDs.
"""

import logging
from typing import Dict, Any, Optional, List, Union

from app.background_jobs.redis_job_queue import get_redis_job_queue
from app.background_jobs.types.job_types import (
    JobType,
    JobPriority,
    ShardExtractionPayload,
    CrystalFormationPayload,
    IntelligenceAnalysisPayload,
    ChatGPTImportPayload
)
from app.convex_toolkit.api import background_jobs_convex
from app.convex_toolkit.convex_response_handler import unwrap_convex_response
from app.models.crystal_dam_models import DamContent

logger = logging.getLogger(__name__)


async def trigger_shard_extraction(
    user_id: str,
    batch_content: Union[List[Dict], List[DamContent]],
    priority: JobPriority = JobPriority.NORMAL,
    enable_formation_check: bool = True,
    validate_convex_ids: bool = True
) -> Optional[str]:
    """
    Trigger shard extraction job using atomic creation pattern.
    
    ATOMIC PATTERN:
    1. Create Convex record first (get Convex-generated job ID)
    2. Enqueue to Redis with that job_id (worker-safe)
    
    Args:
        user_id: User ID
        batch_content: List of DamContent objects or dicts to process
        priority: Job priority
        enable_formation_check: Whether to trigger formation after extraction
        validate_convex_ids: Whether to validate shard IDs
    
    Returns:
        job_id if successfully enqueued, None otherwise
    """
    queue = get_redis_job_queue()
    
    # Serialize DamContent to dicts if needed
    if batch_content and isinstance(batch_content[0], DamContent):
        serialized_content = [
            {
                "content": item.content,
                "timestamp": item.timestamp,
                "source": item.source.value if hasattr(item.source, 'value') else item.source,
                "project_id": item.project_id,
                "widget_id": item.widget_id,
                "conversation_id": item.conversation_id
            }
            for item in batch_content
        ]
    else:
        serialized_content = batch_content
    
    payload = ShardExtractionPayload(
        batch_content=serialized_content,
        batch_size=len(serialized_content)
    )
    
    # Add extra context to payload dict
    payload_dict = payload.__dict__.copy()
    payload_dict["enable_formation_check"] = enable_formation_check
    payload_dict["validate_convex_ids"] = validate_convex_ids
    
    # STEP 1: Create Convex record FIRST to get job_id
    try:
        raw_response = await background_jobs_convex.create_job(
            user_id=user_id,
            job_type=JobType.SHARD_EXTRACTION.value,
            payload=payload_dict,
            priority=priority.value
        )
        
        # Use response handler to properly unwrap nested Convex response
        response = unwrap_convex_response(raw_response, context="create_job")
        
        if not response.success:
            logger.error(
                f"[TRIGGER] Failed to create Convex job record: "
                f"{response.error or response.message}"
            )
            return None
        
        # Extract jobId from unwrapped data
        data = response.data or {}
        job_id = data.get("jobId")
        
        if not job_id:
            logger.error(
                f"[TRIGGER] Convex record created but no jobId in response: {data}"
            )
            return None
            
    except Exception as e:
        logger.error(
            f"[TRIGGER] Exception creating Convex job record: {e}",
            exc_info=True
        )
        return None
    
    # STEP 2: Enqueue to Redis with Convex-generated job_id
    # Worker can now safely update the Convex record that exists
    redis_success = await queue.enqueue_job(
        job_type=JobType.SHARD_EXTRACTION,
        user_id=user_id,
        payload=payload_dict,
        priority=priority,
        job_id=job_id
    )
    
    if not redis_success:
        logger.error(
            f"[TRIGGER] Failed to enqueue to Redis for job {job_id}, "
            f"Convex record exists but job won't execute"
        )
        return None
    
    logger.info(
        f"[TRIGGER] ✅ Atomically created shard extraction job {job_id} "
        f"for user {user_id} with {len(serialized_content)} items"
    )
    return job_id


async def trigger_crystal_formation(
    user_id: str,
    trigger_source: str = "manual",
    priority: JobPriority = JobPriority.NORMAL
) -> Optional[str]:
    """
    Trigger crystal formation job using atomic creation pattern.
    
    ATOMIC PATTERN:
    1. Create Convex record first (get Convex-generated job ID)
    2. Enqueue to Redis with that job_id (worker-safe)
    
    Args:
        user_id: User ID
        trigger_source: What triggered formation
        priority: Job priority
    
    Returns:
        job_id if successfully enqueued, None otherwise
    """
    queue = get_redis_job_queue()
    payload = CrystalFormationPayload(trigger_source=trigger_source)
    
    # STEP 1: Create Convex record FIRST to get job_id
    try:
        raw_response = await background_jobs_convex.create_job(
            user_id=user_id,
            job_type=JobType.CRYSTAL_FORMATION.value,
            payload=payload.__dict__,
            priority=priority.value
        )
        
        # Use response handler to properly unwrap nested Convex response
        response = unwrap_convex_response(raw_response, context="create_job")
        
        if not response.success:
            logger.error(
                f"[TRIGGER] Failed to create Convex job record: "
                f"{response.error or response.message}"
            )
            return None
        
        # Extract jobId from unwrapped data
        data = response.data or {}
        job_id = data.get("jobId")
        
        if not job_id:
            logger.error(
                f"[TRIGGER] Convex record created but no jobId in response: {data}"
            )
            return None
            
    except Exception as e:
        logger.error(
            f"[TRIGGER] Exception creating Convex job record: {e}",
            exc_info=True
        )
        return None
    
    # STEP 2: Enqueue to Redis with Convex-generated job_id
    redis_success = await queue.enqueue_job(
        job_type=JobType.CRYSTAL_FORMATION,
        user_id=user_id,
        payload=payload.__dict__,
        priority=priority,
        job_id=job_id
    )
    
    if not redis_success:
        logger.error(
            f"[TRIGGER] Failed to enqueue to Redis for job {job_id}"
        )
        return None
    
    logger.info(
        f"[TRIGGER] ✅ Atomically created crystal formation job {job_id} for user {user_id}"
    )
    return job_id


async def trigger_intelligence_analysis(
    user_id: str,
    analysis_depth: str = "standard",
    decision_id: Optional[str] = None,
    priority: JobPriority = JobPriority.NORMAL
) -> Optional[str]:
    """
    Trigger intelligence analysis job using atomic creation pattern.
    
    ATOMIC PATTERN:
    1. Create Convex record first (get Convex-generated job ID)
    2. Enqueue to Redis with that job_id (worker-safe)
    
    Args:
        user_id: User ID
        analysis_depth: fast, standard, or deep
        decision_id: Optional MAB decision ID
        priority: Job priority
    
    Returns:
        job_id if successfully enqueued, None otherwise
    """
    queue = get_redis_job_queue()
    
    payload = IntelligenceAnalysisPayload(
        analysis_depth=analysis_depth,  # type: ignore
        decision_id=decision_id,
        trigger_source="manual"
    )
    
    # STEP 1: Create Convex record FIRST to get job_id
    try:
        raw_response = await background_jobs_convex.create_job(
            user_id=user_id,
            job_type=JobType.INTELLIGENCE_ANALYSIS.value,
            payload=payload.__dict__,
            priority=priority.value
        )
        
        # Use response handler to properly unwrap nested Convex response
        response = unwrap_convex_response(raw_response, context="create_job")
        
        if not response.success:
            logger.error(
                f"[TRIGGER] Failed to create Convex job record: "
                f"{response.error or response.message}"
            )
            return None
        
        # Extract jobId from unwrapped data
        data = response.data or {}
        job_id = data.get("jobId")
        
        if not job_id:
            logger.error(
                f"[TRIGGER] Convex record created but no jobId in response: {data}"
            )
            return None
            
    except Exception as e:
        logger.error(
            f"[TRIGGER] Exception creating Convex job record: {e}",
            exc_info=True
        )
        return None
    
    # STEP 2: Enqueue to Redis with Convex-generated job_id
    redis_success = await queue.enqueue_job(
        job_type=JobType.INTELLIGENCE_ANALYSIS,
        user_id=user_id,
        payload=payload.__dict__,
        priority=priority,
        job_id=job_id
    )
    
    if not redis_success:
        logger.error(
            f"[TRIGGER] Failed to enqueue to Redis for job {job_id}"
        )
        return None
    
    logger.info(
        f"[TRIGGER] ✅ Atomically created intelligence analysis job {job_id} for user {user_id}"
    )
    return job_id


async def trigger_chatgpt_import(
    user_id: str,
    file_path: str,
    filename: str,
    priority: JobPriority = JobPriority.NORMAL
) -> Optional[str]:
    """
    Trigger ChatGPT import job using atomic creation pattern.
    
    ATOMIC PATTERN:
    1. Create Convex record first (get Convex-generated job ID)
    2. Enqueue to Redis with that job_id (worker-safe)
    
    Args:
        user_id: User ID
        file_path: Path to uploaded .zip file
        filename: Original filename
        priority: Job priority
    
    Returns:
        job_id if successfully enqueued, None otherwise
    """
    queue = get_redis_job_queue()
    payload = ChatGPTImportPayload(file_path=file_path, filename=filename)
    
    # STEP 1: Create Convex record FIRST to get job_id
    try:
        raw_response = await background_jobs_convex.create_job(
            user_id=user_id,
            job_type=JobType.CHATGPT_IMPORT.value,
            payload=payload.__dict__,
            priority=priority.value
        )
        
        # Use response handler to properly unwrap nested Convex response
        response = unwrap_convex_response(raw_response, context="create_job")
        
        if not response.success:
            logger.error(
                f"[TRIGGER] Failed to create Convex job record: "
                f"{response.error or response.message}"
            )
            return None
        
        # Extract jobId from unwrapped data
        data = response.data or {}
        job_id = data.get("jobId")
        
        if not job_id:
            logger.error(
                f"[TRIGGER] Convex record created but no jobId in response: {data}"
            )
            return None
            
    except Exception as e:
        logger.error(
            f"[TRIGGER] Exception creating Convex job record: {e}",
            exc_info=True
        )
        return None
    
    # STEP 2: Enqueue to Redis with Convex-generated job_id
    redis_success = await queue.enqueue_job(
        job_type=JobType.CHATGPT_IMPORT,
        user_id=user_id,
        payload=payload.__dict__,
        priority=priority,
        job_id=job_id
    )
    
    if not redis_success:
        logger.error(
            f"[TRIGGER] Failed to enqueue to Redis for job {job_id}"
        )
        return None
    
    logger.info(
        f"[TRIGGER] ✅ Atomically created ChatGPT import job {job_id} for user {user_id}, file: {filename}"
    )
    return job_id

