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
                "source_id": item.source_id,  # CRITICAL: Include source_id for shard linkage
                "project_id": item.project_id,
                "widget_id": item.widget_id,
                "conversation_id": item.conversation_id
            }
            for item in batch_content
        ]
    else:
        serialized_content = batch_content
    
    # Calculate content stats for Convex (lightweight metadata only)
    total_chars = sum(len(str(item.get("content", ""))) for item in serialized_content)
    total_words = sum(len(str(item.get("content", "")).split()) for item in serialized_content)
    
    # LIGHTWEIGHT payload for Convex (NO batch_content - just metadata!)
    convex_payload = {
        "batch_size": len(serialized_content),
        "total_chars": total_chars,
        "total_words": total_words,
        "validate_convex_ids": validate_convex_ids,
        "content_preview": serialized_content[0].get("content", "")[:200] if serialized_content else ""
    }
    
    # FULL payload for Redis (includes actual content)
    redis_payload = {
        "batch_content": serialized_content,
        "batch_size": len(serialized_content),
        "validate_convex_ids": validate_convex_ids
    }
    
    # STEP 1: Create Convex record FIRST with LIGHTWEIGHT payload
    try:
        raw_response = await background_jobs_convex.create_job(
            user_id=user_id,
            job_type=JobType.SHARD_EXTRACTION.value,
            payload=convex_payload,  # Only metadata, NOT full content!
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
    
    # STEP 2: Enqueue to Redis with FULL payload (Redis can handle large data)
    # Worker can now safely update the Convex record that exists
    redis_success = await queue.enqueue_job(
        job_type=JobType.SHARD_EXTRACTION,
        user_id=user_id,
        payload=redis_payload,  # Full content goes to Redis, not Convex!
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
    file_content: bytes,
    filename: str,
    file_size_mb: float,
    priority: JobPriority = JobPriority.NORMAL
) -> Optional[str]:
    """
    Trigger ChatGPT import job (STREAMING VERSION - NO GCS).
    
    ATOMIC PATTERN:
    1. Create Convex record first (get Convex-generated job ID)
    2. Enqueue to Redis with that job_id (worker-safe)
    
    SIMPLIFIED: Passes file content directly in payload (no GCS storage).
    Works because files are <150MB and Redis can handle it.
    
    Args:
        user_id: User ID
        file_content: Raw file bytes (ZIP file)
        filename: Original filename
        file_size_mb: File size in MB
        priority: Job priority
    
    Returns:
        job_id if successfully enqueued, None otherwise
    """
    queue = get_redis_job_queue()
    
    # STEP 1: Create Convex record FIRST to get job_id
    try:
        # Create initial payload (without job_id yet)
        # Encode file content as base64 for JSON serialization
        import base64
        file_content_base64 = base64.b64encode(file_content).decode('utf-8')
        
        logger.info(
            f"[TRIGGER] Encoded file content: {file_size_mb:.1f}MB → "
            f"{len(file_content_base64) / (1024*1024):.1f}MB base64"
        )
        
        initial_payload = ChatGPTImportPayload(
            file_content_base64=file_content_base64,
            filename=filename,
            file_size_mb=file_size_mb
        )
        
        raw_response = await background_jobs_convex.create_job(
            user_id=user_id,
            job_type=JobType.CHATGPT_IMPORT.value,
            payload=initial_payload.__dict__,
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
    # Add job_id to payload so executor can use it
    final_payload = initial_payload.__dict__.copy()
    final_payload["job_id"] = job_id
    
    redis_success = await queue.enqueue_job(
        job_type=JobType.CHATGPT_IMPORT,
        user_id=user_id,
        payload=final_payload,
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


async def trigger_convergence_optimization(
    user_id: str,
    system_name: str,
    config_type: str = "mab_params",
    generations: int = 3,
    population_size: int = 10,
    top_n: int = 3,
    mock_mode: bool = False,
    algorithm: str = "mab_evolution",
    priority: JobPriority = JobPriority.NORMAL
) -> Optional[str]:
    """
    Trigger convergence optimization job using atomic creation pattern.
    
    Args:
        user_id: User ID
        system_name: System to optimize (e.g., "context_enrichment")
        config_type: Type of config to optimize
        generations: Number of evolution generations
        population_size: Population size for evolution
        top_n: Number of top configs to save
        mock_mode: Whether to run in mock mode
        algorithm: Optimization algorithm to use
        priority: Job priority
    
    Returns:
        Job ID if successful, None if failed
    """
    from app.convex_toolkit.api import background_jobs_convex
    from app.background_jobs.redis_job_queue import get_redis_job_queue
    from app.background_jobs.types.job_types import JobType
    from app.convex_toolkit.convex_response_handler import unwrap_convex_response
    
    queue = get_redis_job_queue()
    
    payload = {
        "system_name": system_name,
        "config_type": config_type,
        "generations": generations,
        "population_size": population_size,
        "top_n": top_n,
        "mock_mode": mock_mode,
        "algorithm": algorithm
    }
    
    # Reddit-specific payload adjustments
    if system_name == "reddit_agent":
        payload.update({
            "timeout_seconds": 120,  # Reddit API can be slow
            "max_retries": 3,        # Reddit API rate limits
            "parallel_workers": 1,   # Respect Reddit rate limits
            "retry_delay_seconds": 2  # Wait between Reddit calls
        })
        logger.info(f"[TRIGGER:Convergence] Applied Reddit-specific settings: timeout=120s, workers=1, retries=3")
    
    logger.info(
        f"[TRIGGER:Convergence] Creating convergence optimization job | "
        f"user: {user_id} | system: {system_name} | "
        f"generations: {generations} | population: {population_size}"
    )
    
    # STEP 1: Create Convex record FIRST to get job_id
    try:
        raw_response = await background_jobs_convex.create_job(
            user_id=user_id,
            job_type=JobType.CONVERGENCE_OPTIMIZATION.value,
            payload=payload,
            priority=priority.value
        )
        
        # Use response handler to properly unwrap nested Convex response
        response = unwrap_convex_response(raw_response, context="create_job")
        
        if not response.success:
            logger.error(
                f"[TRIGGER:Convergence] Failed to create Convex job record: "
                f"{response.error or response.message}"
            )
            return None
        
        # Extract jobId from unwrapped data
        data = response.data or {}
        job_id = data.get("jobId")
        
        if not job_id:
            logger.error(
                f"[TRIGGER:Convergence] Convex record created but no jobId in response: {data}"
            )
            return None
            
    except Exception as e:
        logger.error(
            f"[TRIGGER:Convergence] Exception creating Convex job record: {e}",
            exc_info=True
        )
        return None
    
    # STEP 2: Enqueue to Redis with Convex-generated job_id
    logger.info(
        f"[TRIGGER:Convergence:DEBUG] Enqueueing job | "
        f"job_id: {job_id} | system: {system_name}"
    )
    
    redis_success = await queue.enqueue_job(
        job_type=JobType.CONVERGENCE_OPTIMIZATION,
        user_id=user_id,
        payload=payload,
        priority=priority,
        job_id=job_id
    )
    
    if not redis_success:
        logger.error(
            f"[TRIGGER:Convergence] Failed to enqueue to Redis | "
            f"job_id: {job_id} | user: {user_id}"
        )
        return None
    
    logger.info(
        f"[TRIGGER:Convergence] ✅ Atomically created convergence optimization job {job_id} "
        f"for user {user_id}, system: {system_name}"
    )
    return job_id


async def trigger_context_enrichment_feedback(
    user_id: str,
    decision_id: str,
    conversation_id: str,
    message_index: int,
    agent_type: str = "chat",
    delay_seconds: int = 300,
    priority: JobPriority = JobPriority.NORMAL
) -> Optional[str]:
    """
    Trigger context enrichment feedback job using atomic creation pattern.
    
    This job computes engagement score and updates MAB arm performance
    after user has had time to respond (default 5 minutes delay).
    
    ATOMIC PATTERN:
    1. Create Convex record first (get Convex-generated job ID)
    2. Enqueue to Redis with that job_id + delay (worker-safe)
    
    Args:
        user_id: User ID
        decision_id: Convex MAB decision record ID
        conversation_id: Convex conversation ID
        message_index: Index of assistant message in conversation
        agent_type: Type of agent ("chat", "widget", "discovery")
        delay_seconds: Delay before processing (default 300 = 5 minutes)
        priority: Job priority
    
    Returns:
        job_id if successfully enqueued, None otherwise
    """
    queue = get_redis_job_queue()
    
    # Build payload
    payload = {
        "decision_id": decision_id,
        "conversation_id": conversation_id,
        "message_index": message_index,
        "agent_type": agent_type
    }
    
    # STEP 1: Create Convex record FIRST to get job_id
    try:
        raw_response = await background_jobs_convex.create_job(
            user_id=user_id,
            job_type=JobType.CONTEXT_ENRICHMENT_FEEDBACK.value,
            payload=payload,
            priority=priority.value
        )
        
        # Use response handler to properly unwrap nested Convex response
        response = unwrap_convex_response(raw_response, context="create_job")
        
        if not response.success:
            logger.error(
                f"[TRIGGER:ContextFeedback] Failed to create Convex job record: "
                f"{response.error or response.message}"
            )
            return None
        
        # Extract jobId from unwrapped data
        data = response.data or {}
        job_id = data.get("jobId")
        
        if not job_id:
            logger.error(
                f"[TRIGGER:ContextFeedback] Convex record created but no jobId in response: {data}"
            )
            return None
            
    except Exception as e:
        logger.error(
            f"[TRIGGER:ContextFeedback] Exception creating Convex job record: {e}",
            exc_info=True
        )
        return None
    
    # STEP 2: Enqueue to Redis with Convex-generated job_id + delay
    import time
    process_after_timestamp = time.time() + delay_seconds
    
    logger.info(
        f"[TRIGGER:ContextFeedback:DEBUG] Enqueueing job | "
        f"job_id: {job_id} | delay: {delay_seconds}s | "
        f"process_after: {process_after_timestamp} | "
        f"decision: {decision_id}"
    )
    
    redis_success = await queue.enqueue_job(
        job_type=JobType.CONTEXT_ENRICHMENT_FEEDBACK,
        user_id=user_id,
        payload=payload,
        priority=priority,
        job_id=job_id,
        delay_seconds=delay_seconds
    )
    
    if not redis_success:
        logger.error(
            f"[TRIGGER:ContextFeedback] ❌ Failed to enqueue to Redis for job {job_id}"
        )
        return None
    
    logger.info(
        f"[TRIGGER:ContextFeedback] ✅ Atomically created feedback job {job_id} for user {user_id}, "
        f"decision {decision_id}, delay {delay_seconds}s (process_after: {process_after_timestamp})"
    )
    return job_id

