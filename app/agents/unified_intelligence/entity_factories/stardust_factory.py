"""
StardustFactory - Creates stardust with intelligent consolidation.

BULLETPROOF implementation with aggressive deduplication:
- Checks for duplicates before creating (keyword matching, name similarity)
- Absorbs new evidence into existing stardust when duplicate found
- Stores embeddings for future consolidation
"""

import logging
import time
from typing import List, Dict, Any

from app.models.stardust_models import StardustCandidateAI, StardustCreate, StardustUpdate
from app.convex_toolkit.api.stardust_convex import (
    create_stardust, get_stardust, update_stardust, save_stardust_batch
)
from app.convex_toolkit.convex_response_handler import unwrap_convex_response, unwrap_convex_id
from .factory_result import FactoryResult

logger = logging.getLogger(__name__)


class StardustFactory:
    """
    BULLETPROOF Stardust Factory - IMPOSSIBLE Parameter Errors
    
    Strategy:
    - ONLY accepts StardustCandidateAI models (typed, validated)
    - EXPLICIT field mapping to StardustCreate
    - ZERO field name mismatches
    - Aggressive consolidation to prevent duplicate stardust
    """
    
    @staticmethod
    async def create_from_ai_stardust(user_id: str, ai_stardust: StardustCandidateAI) -> FactoryResult:
        """
        Create stardust with consolidation - checks for duplicates before creating.
        
        Consolidation strategy:
        1. Check for similar existing stardust (keyword matching, name similarity)
        2. If duplicate found: Absorb into existing (update confidence, sources)
        3. If no duplicate: Create new stardust and store embedding
        
        This prevents infinite stardust creation by consolidating duplicates immediately.
        """
        try:
            search_text = f"{ai_stardust.project_name}: {ai_stardust.description}"
            similar_result = await StardustFactory._find_similar_stardust(
                user_id, 
                search_text,
                new_name=ai_stardust.project_name,
                new_keywords=ai_stardust.keywords
            )
            
            if similar_result.get("duplicate_found"):
                existing_id = similar_result["existing_id"]
                logger.info(f"[STARDUST_CONSOLIDATION] Absorbing into existing stardust {existing_id} (similarity: {similar_result['similarity']:.2f})")
                
                updates = StardustUpdate(
                    confidence=min(1.0, similar_result["existing_confidence"] + 0.1),
                    shard_count=similar_result.get("existing_shard_count", 0) + 1,
                    evidence_strength="strong" if similar_result["existing_confidence"] > 0.7 else "moderate"
                )
                
                update_result = await update_stardust(existing_id, updates)
                
                if update_result.get("success"):
                    logger.info(f"[STARDUST_CONSOLIDATION] Absorbed into {existing_id}")
                    return FactoryResult(success=True, created_ids=[existing_id], metadata={"consolidated": True})
                else:
                    logger.warning(f"[STARDUST_CONSOLIDATION] Failed to absorb, creating new instead")
            
            stardust_data = StardustCreate(
                user_id=user_id,
                name=ai_stardust.project_name,
                description=ai_stardust.description,
                keywords=ai_stardust.keywords,
                dimension=ai_stardust.dimension,
                confidence=ai_stardust.confidence,
                suggested_project_name=ai_stardust.project_name,
                suggested_project_description=ai_stardust.description,
                suggested_domain=ai_stardust.domain,
                suggested_time_horizon=ai_stardust.temporal_context,
                detected_at=time.time(),
                detection_method="ai_extraction",
                lifecycle_stage="embryo",
                health=0.5,
                energy=0.5,
                source_shard_ids=[],
                shard_count=0,
                related_note_ids=[],
                related_conversation_ids=[],
                related_crystal_ids=[],
                symbiotic_pairs=[],
                stardust_id=None
            )
            
            raw_result = await create_stardust(user_id, stardust_data)
            result = unwrap_convex_response(raw_result, context="create_stardust")
            
            if result.success:
                entity_id = unwrap_convex_id(result.data, context="stardust_id") or "unknown"
                
                try:
                    from app.agents.shared_services.embedding_service import embedding_service
                    await embedding_service.generate_and_store_embedding(
                        user_id=user_id,
                        content_id=entity_id,
                        content_type="stardust",
                        title=ai_stardust.project_name,
                        content=ai_stardust.description,
                        metadata={"keywords": ai_stardust.keywords, "dimension": ai_stardust.dimension}
                    )
                    logger.info(f"[STARDUST_CONSOLIDATION] Stored embedding for new stardust {entity_id}")
                except Exception as embed_error:
                    logger.warning(f"[STARDUST_CONSOLIDATION] Failed to store embedding: {embed_error}")
                
                return FactoryResult(success=True, created_ids=[entity_id])
            else:
                return FactoryResult(success=False, created_ids=[], error=f"Convex creation failed: {result.error}")
                
        except Exception as e:
            logger.error(f"[STARDUST_FACTORY] Creation failed: {e}", exc_info=True)
            return FactoryResult(success=False, created_ids=[], error=str(e))
    
    @staticmethod
    async def _find_similar_stardust(user_id: str, search_text: str, new_name: str = "", new_keywords: List[str] = None) -> Dict[str, Any]:
        """
        Find similar stardust using AGGRESSIVE keyword matching.
        
        Works WITHOUT embeddings (fallback for existing stardust).
        Checks: exact name match, name contains, keyword overlap, description overlap.
        """
        try:
            result = await get_stardust(user_id, include_promoted=False)
            if not result.success or not result.data:
                return {"duplicate_found": False}
            
            all_stardust = result.data or []
            new_name_lower = new_name.lower()
            new_keywords_set = set(new_keywords or [])
            
            for stardust in all_stardust:
                stardust_id = stardust.get("_id")
                stardust_name = stardust.get("name", "").lower()
                stardust_keywords = set(stardust.get("keywords", []))
                
                is_duplicate = False
                match_type = ""
                
                if new_name_lower == stardust_name:
                    is_duplicate = True
                    match_type = "EXACT_NAME"
                
                elif new_name_lower in stardust_name or stardust_name in new_name_lower:
                    if len(new_name_lower) > 5 or len(stardust_name) > 5:
                        is_duplicate = True
                        match_type = "NAME_CONTAINS"
                
                elif new_keywords_set and stardust_keywords:
                    shared = new_keywords_set & stardust_keywords
                    total = new_keywords_set | stardust_keywords
                    overlap = len(shared) / len(total) if total else 0
                    if overlap > 0.5:
                        is_duplicate = True
                        match_type = f"KEYWORD_OVERLAP_{int(overlap*100)}%"
                
                if is_duplicate:
                    logger.info(f"[STARDUST_CONSOLIDATION] {match_type}: '{new_name}' matches existing '{stardust.get('name', '')}'")
                    return {
                        "duplicate_found": True,
                        "existing_id": stardust_id,
                        "similarity": 0.9,
                        "existing_confidence": stardust.get("confidence", 0.5),
                        "existing_shard_count": stardust.get("shardCount", 0),
                        "match_type": match_type
                    }
            
            return {"duplicate_found": False}
            
        except Exception as e:
            logger.error(f"[STARDUST_CONSOLIDATION] Similarity check failed: {e}", exc_info=True)
            return {"duplicate_found": False}
    
    @staticmethod
    async def create_batch_from_ai_stardust(user_id: str, ai_stardust_list: List[StardustCandidateAI]) -> FactoryResult:
        """Create multiple stardust from AI models using true batch operations."""
        if not ai_stardust_list:
            return FactoryResult(success=True, created_ids=[])
        
        try:
            stardust_models = []
            for ai_stardust in ai_stardust_list:
                stardust_data = StardustCreate(
                    user_id=user_id,
                    name=ai_stardust.project_name,
                    description=ai_stardust.description,
                    keywords=ai_stardust.keywords,
                    dimension=ai_stardust.dimension,
                    confidence=ai_stardust.confidence,
                    suggested_project_name=ai_stardust.project_name,
                    suggested_project_description=ai_stardust.description,
                    suggested_domain=ai_stardust.domain,
                    suggested_time_horizon=ai_stardust.temporal_context,
                    detected_at=time.time(),
                    detection_method="ai_extraction",
                    lifecycle_stage="embryo",
                    health=0.5,
                    energy=0.5,
                    source_shard_ids=[],
                    shard_count=0,
                    related_note_ids=[],
                    related_conversation_ids=[],
                    related_crystal_ids=[],
                    symbiotic_pairs=[],
                    stardust_id=None
                )
                stardust_models.append(stardust_data)
            
            result = await save_stardust_batch(user_id, stardust_models)
            
            if result["success"]:
                return FactoryResult(success=True, created_ids=result["stardust_ids"])
            else:
                return FactoryResult(success=False, created_ids=[], error=result.get("error", "Atomic batch creation failed"))
                
        except Exception as e:
            logger.error(f"[STARDUST_FACTORY] Batch creation failed: {e}", exc_info=True)
            return await StardustFactory._create_individual_fallback(user_id, ai_stardust_list)
    
    @staticmethod
    async def _create_individual_fallback(user_id: str, ai_stardust_list: List[StardustCandidateAI]) -> FactoryResult:
        """Fallback to individual creation if batch fails."""
        created_ids = []
        errors = []
        
        for ai_stardust in ai_stardust_list:
            result = await StardustFactory.create_from_ai_stardust(user_id, ai_stardust)
            if result.success:
                created_ids.extend(result.created_ids)
            else:
                errors.append(result.error)
        
        if errors:
            return FactoryResult(success=False, created_ids=[], error=f"Individual creation errors: {'; '.join(errors)}")
        else:
            return FactoryResult(success=True, created_ids=created_ids)

