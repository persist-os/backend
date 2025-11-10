"""
Cognitive Field Merge Executor

Performs lightweight merging by archiving secondary cognitive fields and linking
them to a primary survivor. Uses existing Convex APIs only—no custom storage logic.
"""

import logging
import time
from typing import Dict, Any, List, Optional

from app.background_jobs.executors import register_executor
from app.background_jobs.types.job_types import JobType
from app.convex_toolkit.api.cognitive_convex import (
    get_cognitive_fields_needing_optimization,
    archive_cognitive_field,
    update_primary_field_relations,
)

logger = logging.getLogger(__name__)


def _extract_ids(candidates: List[Dict[str, Any]]) -> List[str]:
    """Extract Convex IDs from candidate records."""
    ids = []
    for candidate in candidates:
        field_id = candidate.get("_id")
        if field_id:
            ids.append(field_id)
    return ids


async def _resolve_candidates(
    user_id: str,
    candidate_ids: Optional[List[str]],
    fetch_limit: int
) -> List[str]:
    """Determine which cognitive fields should participate in merge evaluation."""
    if candidate_ids:
        return candidate_ids

    response = await get_cognitive_fields_needing_optimization(user_id, limit=fetch_limit)
    if not response.get("success") or not response.get("data"):
        return []

    return _extract_ids(response["data"])


async def _archive_secondary_fields(primary_id: str, secondary_ids: List[str]) -> int:
    """Archive secondary fields and link them to the primary survivor."""
    archived = 0

    for field_id in secondary_ids:
        result = await archive_cognitive_field(field_id, primary_id)
        if result.get("success"):
            archived += 1
        else:
            logger.warning(
                "[COGNITIVE_FIELD_MERGE] Failed to archive %s: %s",
                field_id,
                result.get("error"),
            )

    if archived and primary_id:
        await update_primary_field_relations(primary_id, secondary_ids)

    return archived


@register_executor(JobType.COGNITIVE_FIELD_MERGE)
async def execute_cognitive_field_merge(user_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    """
    Merge cognitive fields by selecting a primary field and archiving the rest.

    Args:
        user_id: User identifier
        payload: {
            "candidate_field_ids": Optional[List[str]],
            "limit": Optional[int],
            "trigger_source": Optional[str]
        }

    Returns:
        Dict with merge summary.
    """
    candidate_field_ids = payload.get("candidate_field_ids") or []
    limit = payload.get("limit", 5)
    trigger_source = payload.get("trigger_source", "usage_scheduler")

    field_ids = await _resolve_candidates(user_id, candidate_field_ids, limit)
    if len(field_ids) < 2:
        return {
            "success": True,
            "merged": 0,
            "message": "Not enough cognitive fields to merge",
            "trigger_source": trigger_source,
        }

    primary_field_id = field_ids[0]
    secondary_ids = field_ids[1:]
    archived_count = await _archive_secondary_fields(primary_field_id, secondary_ids)

    logger.info(
        "[COGNITIVE_FIELD_MERGE] user=%s primary=%s archived=%s source=%s",
        user_id,
        primary_field_id,
        archived_count,
        trigger_source,
    )

    return {
        "success": True,
        "primary_field_id": primary_field_id,
        "merged": archived_count,
        "archived_field_ids": secondary_ids[:archived_count],
        "trigger_source": trigger_source,
    }
