"""
Shared Services Module

Contains unified services that can be used across different agents and components.
These services follow clean patterns established in the crystal system.
"""

import logging
import time
from threading import Lock
from typing import Any, Dict, List, Optional

from .vector_search_service import (
    vector_search_service,
    VectorSearchService,
    VectorSearchRequest,
    VectorSearchResult,
    search_similar_content
)

from .embedding_service import (
    embedding_service,
    EmbeddingService,
    EmbeddingRequest,
    EmbeddingResult,
    generate_text_embedding,
    generate_content_embedding,
    batch_generate_content_embeddings
)
from app.agents.agent_factory import get_provider_credentials

logger = logging.getLogger(__name__)

_legacy_manager = None
_legacy_manager_lock = Lock()


def _get_legacy_manager():
    """Lazily initialize LegacyManager with thread safety."""
    global _legacy_manager
    if _legacy_manager is not None:
        return _legacy_manager

    with _legacy_manager_lock:
        if _legacy_manager is None:
            from convergence.storage.legacy_manager import LegacyManager

            _legacy_manager = LegacyManager()
    return _legacy_manager


async def record_cognitive_field_episode(
    user_id: str,
    source: str,
    cognitive_fields: List[Dict[str, Any]],
    reward_score: Optional[float],
    metadata: Dict[str, Any]
) -> None:
    """
    Record a lightweight RL episode capturing cognitive field usage.
    
    Args:
        user_id: User identifier
        source: Where the usage originated (e.g., context_enrichment)
        cognitive_fields: List of cognitive field documents
        reward_score: Optional reward (0-1). Defaults to 0 if not provided.
        metadata: Additional enrichment metadata for diagnostics
    """
    if not cognitive_fields:
        return

    try:
        from convergence.storage.rl_models import (
            RLEpisode,
            RLState,
            RLAction,
            StationType,
        )

        manager = _get_legacy_manager()
        episode_id = f"cf_{user_id}_{int(time.time() * 1000)}"
        station = getattr(StationType, "COLLAB_SPACE", StationType.WEB_PLAYGROUND).value

        reward = reward_score if reward_score is not None else 0.0
        reward = max(0.0, min(1.0, reward))

        state = RLState(
            agent_level=1,
            station_mastery={station: reward},
            overall_mastery=reward,
            current_station=station,
            total_challenges_completed=0,
            recent_performance=[reward],
        )

        action = RLAction(
            strategy="cognitive_field_usage",
            confidence=0.5,
            decision_method=source,
        )

        episode = RLEpisode(
            episode_id=episode_id,
            agent_id=f"cognitive_field:{user_id}",
            station=station,
            challenge_level=1,
            state=state,
            action=action,
            reward=reward,
            next_state=state,
            success=reward >= 0.5,
            fitness_score=reward,
            duration_seconds=0.0,
            strategy_effectiveness={
                "cognitive_fields_used": len(cognitive_fields),
                "reward": reward,
            },
            insights=[
                f"fields={len(cognitive_fields)}",
                f"metadata_keys={sorted(metadata.keys())}",
            ],
        )

        await manager.record_episode(episode)
    except Exception as exc:
        logger.debug(
            "[SharedServices] Skipped cognitive field episode recording: %s",
            exc,
        )


__all__ = [
    # Vector Search Service
    "vector_search_service",
    "VectorSearchService", 
    "VectorSearchRequest",
    "VectorSearchResult",
    "search_similar_content",
    
    # Embedding Service
    "embedding_service",
    "EmbeddingService",
    "EmbeddingRequest", 
    "EmbeddingResult",
    "generate_text_embedding",
    "generate_content_embedding",
    "batch_generate_content_embeddings",

    # Provider credentials helper
    "get_provider_credentials",

    # Cognitive field RL helper
    "record_cognitive_field_episode",
]
