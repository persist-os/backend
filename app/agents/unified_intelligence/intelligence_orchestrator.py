"""
Intelligence Orchestrator - Smart Background Job Coordination

Instead of one massive job, this orchestrates existing job types efficiently:
- Triggers only the jobs needed based on content type
- Manages dependencies (shards → cognitive fields → stardust)
- Uses unified system internally but keeps job separation
- Provides single entry point for all intelligence processing
"""

import logging
import time
from typing import List, Optional
from dataclasses import dataclass

from app.background_jobs.job_trigger import trigger_background_job
from app.background_jobs.types.job_types import JobType, JobPriority
from app.agents.unified_intelligence.intelligence_configs import is_entity_type_supported

logger = logging.getLogger(__name__)


@dataclass
class OrchestrationResult:
    """Result from intelligence orchestration."""
    triggered_jobs: List[str]
    success: bool
    error: Optional[str] = None
    processing_time: Optional[float] = None


class IntelligenceOrchestrator:
    """Orchestrates background jobs for intelligence processing."""
    
    def __init__(self):
        pass
    
    async def process_content(
        self,
        user_id: str,
        content: str,
        entity_types: List[str] = ["shard", "cognitive_field", "stardust"],
        source_type: str = "chat",
        **kwargs
    ) -> OrchestrationResult:
        """
        Process content by orchestrating appropriate background jobs.
        
        Uses dual-species extraction: shard extraction handles both shards and stardust
        in a single LLM call via DualSpeciesResponseAI model.
        
        Args:
            user_id: User identifier
            content: Content to process
            entity_types: List of entity types to create
            source_type: Source of content (chat, note, etc.)
            **kwargs: Additional parameters
            
        Returns:
            OrchestrationResult with triggered job IDs
        """
        start_time = time.time()
        
        logger.info(f"[ORCHESTRATOR] Processing content for user {user_id}, types: {entity_types}")
        
        try:
            triggered_jobs = []
            
            # Validate entity types
            valid_types = [t for t in entity_types if is_entity_type_supported(t)]
            if not valid_types:
                raise ValueError("No valid entity types provided")
            
            # Trigger dual-species extraction job (handles both shards and stardust)
            if "shard" in valid_types or "stardust" in valid_types:
                job_id = await self._trigger_dual_species_extraction(
                    user_id, content, source_type, **kwargs
                )
                triggered_jobs.append(job_id)
            
            # Trigger cognitive field formation job (depends on shards)
            if "cognitive_field" in valid_types:
                job_id = await self._trigger_cognitive_field_formation(
                    user_id, content, source_type, **kwargs
                )
                triggered_jobs.append(job_id)
            
            processing_time = time.time() - start_time
            
            logger.info(f"[ORCHESTRATOR] Triggered {len(triggered_jobs)} jobs in {processing_time:.2f}s")
            
            return OrchestrationResult(
                triggered_jobs=triggered_jobs,
                success=True,
                processing_time=processing_time
            )
            
        except Exception as e:
            logger.error(f"[ORCHESTRATOR] Processing failed: {e}", exc_info=True)
            return OrchestrationResult(
                triggered_jobs=[],
                success=False,
                error=str(e),
                processing_time=time.time() - start_time
            )
    
    async def _trigger_dual_species_extraction(
        self,
        user_id: str,
        content: str,
        source_type: str,
        **kwargs
    ) -> str:
        """
        Trigger dual-species extraction job.
        
        This single job handles both shards and stardust via the DualSpeciesResponseAI model,
        eliminating the need for separate shard and stardust jobs.
        """
        
        payload = {
            "content": content,
            "source_type": source_type,
            "user_id": user_id,
            "enable_formation_check": kwargs.get("enable_formation_check", True),
            "enable_stardust_extraction": kwargs.get("enable_stardust_extraction", True),
            **kwargs
        }
        
        job_id = await trigger_background_job(
            job_type=JobType.SHARD_EXTRACTION,
            user_id=user_id,
            payload=payload,
            priority=JobPriority.NORMAL
        )
        
        logger.info(f"[ORCHESTRATOR] Triggered dual-species extraction job: {job_id}")
        return job_id
    
    async def _trigger_cognitive_field_formation(
        self,
        user_id: str,
        content: str,
        source_type: str,
        **kwargs
    ) -> str:
        """Trigger cognitive field formation job with delay."""
        
        payload = {
            "content": content,
            "source_type": source_type,
            "trigger_source": kwargs.get("trigger_source", "orchestrator"),
            "force_formation": kwargs.get("force_formation", False),
            "max_fields": kwargs.get("max_fields", 10),
            **kwargs
        }
        
        # Add delay for cognitive field formation (similar to chaos generation)
        # This allows shards to be fully processed before forming cognitive fields
        delay_seconds = kwargs.get("delay_seconds", 60)  # Default 1 minute delay
        
        job_id = await trigger_background_job(
            job_type=JobType.COGNITIVE_FIELD_FORMATION,
            user_id=user_id,
            payload=payload,
            priority=JobPriority.LOW,  # DEPRIORITIZED: Cognitive field updates are background work
            delay_seconds=delay_seconds
        )
        
        logger.info(f"[ORCHESTRATOR] Triggered cognitive field formation job: {job_id} (delay: {delay_seconds}s)")
        return job_id

# Global instance
intelligence_orchestrator = IntelligenceOrchestrator()


# Convenience function
async def orchestrate_intelligence_processing(
    user_id: str,
    content: str,
    entity_types: List[str] = ["shard", "cognitive_field", "stardust"],
    source_type: str = "chat",
    **kwargs
) -> OrchestrationResult:
    """
    Orchestrate intelligence processing by triggering appropriate background jobs.
    
    This is the single entry point for all intelligence processing.
    Uses existing job types but coordinates them efficiently.
    """
    return await intelligence_orchestrator.process_content(
        user_id, content, entity_types, source_type, **kwargs
    )
