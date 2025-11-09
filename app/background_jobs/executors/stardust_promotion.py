"""
Stardust Promotion Executor - Promotes Ready Stardust to Projects

Checks for stardust ready for promotion and moves them to ghost state for user review.
Uses MAB-learned thresholds and the stardust lifecycle manager.
"""

import logging
from typing import Dict, Any

from app.background_jobs.executors import register_executor
from app.background_jobs.types.job_types import JobType
from app.utility.log_sanitizer import sanitize_user_id_for_log

logger = logging.getLogger(__name__)


@register_executor(JobType.STARDUST_PROMOTION)
async def execute_stardust_promotion(user_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    """
    Execute stardust consolidation and promotion.
    
    TWO-PHASE PROCESS:
    1. CONSOLIDATION: Merge duplicate embryo/juvenile stardust (gather dust balls)
    2. PROMOTION: Move mature stardust to ghost state for user review
    
    Args:
        user_id: User ID
        payload: {
            trigger_source: str,  # What triggered this promotion check
            force_check: bool     # Force check even if recently checked
        }
    
    Returns:
        {consolidated_count: int, ghost_transitions: int, success: bool}
    """
    trigger_source = payload.get("trigger_source", "scheduled")
    force_check = payload.get("force_check", False)
    user_hash = sanitize_user_id_for_log(user_id)
    
    logger.info(f"[EXECUTOR:STARDUST_PROMOTION] Starting consolidation + promotion for user {user_hash} (trigger: {trigger_source})")
    
    try:
        # PHASE 1: Consolidate existing stardust BEFORE promotion
        consolidated_count = await _consolidate_existing_stardust(user_id)
        logger.info(f"[EXECUTOR:STARDUST_PROMOTION] ✨ Consolidated {consolidated_count} duplicate stardust")
        
        # PHASE 2: Check for stardust ready for promotion
        from app.agents.persona_crystallization.stardust.stardust_lifecycle_manager import stardust_lifecycle_manager
        
        result = await stardust_lifecycle_manager.check_stardust_promotion(user_id)
        
        if result.get("success"):
            ghost_transitions = result.get("ghost_transitions", 0)
            ghost_stardust = result.get("ghost_stardust", [])
            threshold_used = result.get("threshold_used", 0.0)
            
            logger.info(f"[EXECUTOR:STARDUST_PROMOTION] Promotion check complete: {ghost_transitions} stardust moved to ghost state (threshold: {threshold_used:.2f})")
            
            return {
                "success": True,
                "consolidated_count": consolidated_count,
                "ghost_transitions": ghost_transitions,
                "ghost_stardust": ghost_stardust,
                "threshold_used": threshold_used,
                "trigger_source": trigger_source
            }
        else:
            logger.error(f"[EXECUTOR:STARDUST_PROMOTION] Promotion check failed: {result.get('error')}")
            return {
                "success": False,
                "consolidated_count": consolidated_count,
                "ghost_transitions": 0,
                "ghost_stardust": [],
                "error": result.get("error")
            }
        
    except Exception as e:
        logger.error(f"[EXECUTOR:STARDUST_PROMOTION] Stardust promotion check failed: {e}", exc_info=True)
        return {
            "success": False,
            "consolidated_count": 0,
            "ghost_transitions": 0,
            "ghost_stardust": [],
            "error": str(e)
        }


async def _consolidate_existing_stardust(user_id: str) -> int:
    """
    AGGRESSIVE consolidation of existing embryo/juvenile stardust.
    
    Strategy:
    1. Fetch all embryo/juvenile stardust
    2. Try vector similarity FIRST (if embeddings exist)
    3. FALLBACK to keyword similarity (aggressive, works without embeddings)
    4. Merge duplicates (absorb into highest confidence)
    5. Delete absorbed stardust
    
    Returns:
        Number of stardust consolidated
    """
    try:
        from app.convex_toolkit.api.stardust_convex import get_stardust, batch_update_stardust, batch_delete_stardust
        
        # Fetch embryo/juvenile stardust only
        result = await get_stardust(user_id, include_promoted=False)
        if not result.success:
            logger.warning(f"[STARDUST_CONSOLIDATION] Failed to fetch stardust: {result.error}")
            return 0
        
        all_stardust = result.data or []
        consolidatable = [
            s for s in all_stardust 
            if s.get("lifecycleStage") in ["embryo", "juvenile"]
        ]
        
        if len(consolidatable) < 2:
            logger.info(f"[STARDUST_CONSOLIDATION] Only {len(consolidatable)} stardust, skipping")
            return 0
        
        logger.info(f"[STARDUST_CONSOLIDATION] 🔍 AGGRESSIVE mode: Checking {len(consolidatable)} stardust for duplicates")
        
        # Track which stardust have been absorbed
        absorbed_ids = set()
        updates = []
        consolidated_count = 0
        
        # Check each stardust for duplicates using DIRECT keyword matching
        for i, stardust in enumerate(consolidatable):
            stardust_id = stardust.get("_id")
            if stardust_id in absorbed_ids:
                continue  # Already absorbed
            
            stardust_name = stardust.get("name", "").lower().strip()
            stardust_desc = stardust.get("description", "").lower().strip()
            stardust_keywords = set(k.lower().strip() for k in stardust.get("keywords", []) if k)
            
            # Compare against all other stardust directly (no API calls)
            duplicates = []
            for j, other in enumerate(consolidatable):
                if i >= j:  # Skip self and already checked pairs
                    continue
                
                other_id = other.get("_id")
                if other_id in absorbed_ids or other_id == stardust_id:
                    continue
                
                other_name = other.get("name", "").lower().strip()
                other_desc = other.get("description", "").lower().strip()
                other_keywords = set(k.lower().strip() for k in other.get("keywords", []) if k)
                
                # AGGRESSIVE MATCHING: Check name similarity, description overlap, keyword overlap
                is_duplicate = False
                match_reason = ""
                
                # 1. Exact or very similar names
                if stardust_name and other_name and stardust_name == other_name:
                    is_duplicate = True
                    match_reason = f"EXACT NAME: '{stardust_name}'"
                
                # 2. Name contained in other name (e.g., "website" in "build a website")
                elif stardust_name and other_name:
                    if stardust_name in other_name or other_name in stardust_name:
                        if len(stardust_name) > 5 or len(other_name) > 5:  # Avoid tiny matches
                            is_duplicate = True
                            match_reason = f"NAME CONTAINS: '{stardust_name}' <-> '{other_name}'"
                
                # 3. Significant keyword overlap (>50% shared keywords)
                if not is_duplicate and stardust_keywords and other_keywords:
                    shared = stardust_keywords & other_keywords
                    if shared:  # Only if there are shared keywords
                        total = stardust_keywords | other_keywords
                        overlap = len(shared) / len(total) if total else 0
                        if overlap > 0.5:  # >50% keyword overlap
                            is_duplicate = True
                            match_reason = f"KEYWORD OVERLAP {int(overlap*100)}%: {list(shared)[:3]}"
                
                # 4. Description similarity (simple word overlap)
                if not is_duplicate and stardust_desc and other_desc:
                    # Filter out common words
                    common_words = {'the', 'a', 'an', 'and', 'or', 'but', 'in', 'on', 'at', 'to', 'for', 'of', 'with', 'by', 'from', 'as', 'is', 'was', 'are', 'been', 'be', 'this', 'that', 'it'}
                    desc_words = set(w for w in stardust_desc.split() if w not in common_words and len(w) > 2)
                    other_words = set(w for w in other_desc.split() if w not in common_words and len(w) > 2)
                    
                    if len(desc_words) > 3 and len(other_words) > 3:  # Need substantial descriptions
                        shared_words = desc_words & other_words
                        if shared_words:
                            total_words = desc_words | other_words
                            desc_overlap = len(shared_words) / len(total_words) if total_words else 0
                            if desc_overlap > 0.6:  # >60% word overlap in descriptions
                                is_duplicate = True
                                match_reason = f"DESCRIPTION OVERLAP {int(desc_overlap*100)}%"
                
                if is_duplicate:
                    logger.info(f"[STARDUST_CONSOLIDATION] 🎯 {match_reason}")
                    duplicates.append(other)
            
            if duplicates:
                # Absorb duplicates into this stardust
                for dup in duplicates:
                    dup_id = dup.get("_id")
                    absorbed_ids.add(dup_id)
                    consolidated_count += 1
                    logger.info(f"[STARDUST_CONSOLIDATION] 🌟 MERGING '{dup.get('name', '')}' into '{stardust.get('name', '')}'")
                
                # Update primary stardust with boosted confidence
                new_confidence = min(1.0, stardust.get("confidence", 0.5) + (len(duplicates) * 0.1))
                updates.append({
                    "id": stardust_id,
                    "data": {
                        "confidence": new_confidence,
                        "shardCount": stardust.get("shardCount", 0) + len(duplicates),
                        "evidenceStrength": "strong" if new_confidence > 0.7 else "moderate"
                    }
                })
        
        # Apply updates and deletions
        if updates:
            update_result = await batch_update_stardust(updates)
            logger.info(f"[STARDUST_CONSOLIDATION] ✅ Updated {len(updates)} stardust with boosted confidence")
        
        if absorbed_ids:
            delete_result = await batch_delete_stardust(list(absorbed_ids))
            logger.info(f"[STARDUST_CONSOLIDATION] ✅ Deleted {len(absorbed_ids)} duplicate stardust")
        
        if consolidated_count > 0:
            logger.info(f"[STARDUST_CONSOLIDATION] ✨ TOTAL CONSOLIDATED: {consolidated_count} duplicates merged")
        else:
            logger.info(f"[STARDUST_CONSOLIDATION] ✨ No duplicates found (all stardust are unique)")
        
        return consolidated_count
        
    except Exception as e:
        logger.error(f"[STARDUST_CONSOLIDATION] Consolidation failed: {e}", exc_info=True)
        return 0



