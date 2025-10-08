"""
Shard Agent - Main interface for crystal shard extraction.

This module provides the core functionality for extracting psychological insights
from conversations and converting them into crystal shards.

Key workflow:
1. AI analyzes content and extracts semantic insights (CrystalShardAI)
2. System programmatically adds metadata fields
3. Complete shards are saved to database

🌟 DUAL-SPECIES EXTRACTION:
Now also extracts stardust candidates (project mentions) in the same LLM call.
- Shards: "Who You Are" (crystals - psychological insights)
- Stardust: "What You Do" (stars - concrete projects/goals)

This separation reduces AI processing load by ~46% while maintaining quality.
"""

import logging
from typing import List, Optional, Tuple, Dict, Any

from app.models.crystal_models import (
    CrystalShard,
    SourceType,
    ExtractionMethod,
    StardustCandidateAI
)

from .shard_agent_factory import create_shard_agent
from .field_utils import insert_programmatic_fields
from .parser_utils import extract_ai_shards_from_response
from .storage_utils import save_shards_and_collect_results
from app.agents.persona_crystallization.crystal_formation.shard_management_system import process_shard_with_management

logger = logging.getLogger(__name__)


async def save_stardust_candidates(
    user_id: str,
    candidates: List[StardustCandidateAI],
    source_ids: Optional[List[str]] = None,
    conversation_id: Optional[str] = None
) -> List[str]:
    """
    Save stardust candidates to database with consolidation.
    
    Similar to crystal deduplication - searches for existing similar stardust
    and strengthens them rather than creating duplicates.
    
    Args:
        user_id: User ID
        candidates: List of stardust candidates from LLM
        source_ids: Source content IDs
        conversation_id: Conversation ID if from chat
        
    Returns:
        List of created/updated stardust IDs
    """
    from app.convex_toolkit.api.stardust_convex import create_stardust, list_stardust, update_stardust
    import uuid
    import time
    
    created_or_updated_ids = []
    
    # Get existing stardust for consolidation check
    existing_result = await list_stardust(user_id, include_promoted=False)
    existing_stardust = existing_result.get("data", []) if existing_result.get("success") else []
    
    logger.info(f"🔍 [STARDUST CONSOLIDATION] Checking {len(candidates)} candidates against {len(existing_stardust)} existing stardust")
    
    for candidate in candidates:
        try:
            # Check for similar existing stardust (keyword overlap)
            similar_existing = await _find_similar_stardust(candidate, existing_stardust)
            
            if similar_existing:
                # STRENGTHEN existing stardust instead of creating duplicate
                existing_id = similar_existing.get("_id") or similar_existing.get("stardustId")
                similarity = similar_existing.get("_similarity_score", 0)
                
                logger.info(
                    f"🔄 [STARDUST CONSOLIDATION] STRENGTHEN: '{candidate.project_name}' → "
                    f"existing '{similar_existing.get('name')}' ({similarity:.0%} similar)"
                )
                
                # Boost confidence and update evidence
                new_confidence = min(1.0, similar_existing.get("confidence", 0.5) + (candidate.confidence * 0.3))
                shard_count = similar_existing.get("shardCount", 0) + 1
                
                # Merge keywords (unique)
                existing_keywords = similar_existing.get("keywords", [])
                merged_keywords = list(set(existing_keywords + candidate.keywords))[:10]  # Cap at 10
                
                # Update evidence strength based on count
                evidence_strength = "weak"
                if shard_count >= 5:
                    evidence_strength = "strong"
                elif shard_count >= 3:
                    evidence_strength = "moderate"
                
                # Update existing stardust
                updates = {
                    "confidence": new_confidence,
                    "shardCount": shard_count,
                    "evidenceStrength": evidence_strength,
                    "keywords": merged_keywords,
                    "updatedAt": time.time(),
                }
                
                # Add new note/conversation references
                if source_ids:
                    related_notes = similar_existing.get("relatedNoteIds", [])
                    updates["relatedNoteIds"] = list(set(related_notes + list(source_ids)))
                
                if conversation_id:
                    related_convos = similar_existing.get("relatedConversationIds", [])
                    updates["relatedConversationIds"] = list(set(related_convos + [conversation_id]))
                
                result = await update_stardust(existing_id, updates)
                
                if result.get("success"):
                    created_or_updated_ids.append(existing_id)
                    logger.info(
                        f"✅ [STARDUST CONSOLIDATION] Strengthened: confidence {similar_existing.get('confidence', 0):.2f} → {new_confidence:.2f}, "
                        f"evidence: {evidence_strength}"
                    )
                else:
                    logger.warning(f"⚠️ [STARDUST CONSOLIDATION] Failed to strengthen: {result.get('error')}")
            else:
                # CREATE new stardust (no similar one found)
                stardust_data = {
                    "stardustId": f"stardust_{uuid.uuid4().hex[:12]}",
                    "name": f"{candidate.project_name} Project",
                    "description": candidate.description,
                    "confidence": candidate.confidence,
                    "keywords": candidate.keywords[:10],  # Cap at 10
                    "dimension": candidate.dimension,
                    "suggestedProjectName": candidate.project_name,
                    "suggestedProjectDescription": candidate.description,
                    "suggestedDomain": candidate.domain,
                    "suggestedComplexity": 5,  # Default medium complexity
                    "suggestedTimeHorizon": candidate.temporal_context,
                    "sourceShardIds": [],  # Will be populated when shards link to this
                    "relatedNoteIds": list(source_ids) if source_ids else [],
                    "relatedConversationIds": [conversation_id] if conversation_id else [],
                    "shardCount": 1,  # First detection
                    "evidenceStrength": "weak",  # Embryonic from single detection
                    "detectedAt": time.time(),
                    "createdAt": time.time(),
                    "updatedAt": time.time(),
                }
                
                result = await create_stardust(user_id, stardust_data)
                
                if result.get("success"):
                    stardust_id = result.get("data")
                    created_or_updated_ids.append(stardust_id)
                    logger.info(
                        f"✅ [STARDUST CONSOLIDATION] CREATED new: '{candidate.project_name}' "
                        f"(confidence: {candidate.confidence:.2f}, domain: {candidate.domain})"
                    )
                else:
                    logger.warning(
                        f"⚠️ [STARDUST CONSOLIDATION] Failed to create '{candidate.project_name}': "
                        f"{result.get('error')}"
                    )
                
        except Exception as e:
            logger.error(f"❌ [STARDUST CONSOLIDATION] Error processing candidate '{candidate.project_name}': {str(e)}")
    
    if created_or_updated_ids:
        logger.info(f"🌟 [STARDUST CONSOLIDATION] Processed {len(created_or_updated_ids)}/{len(candidates)} stardust")
    
    return created_or_updated_ids


async def _find_similar_stardust(
    candidate: StardustCandidateAI,
    existing_stardust: List[Dict[str, Any]]
) -> Optional[Dict[str, Any]]:
    """
    Find existing stardust similar to candidate based on keyword overlap.
    
    Similar to crystal shard deduplication logic - uses keyword similarity
    instead of vector search for simplicity and speed.
    
    Args:
        candidate: New stardust candidate
        existing_stardust: List of existing stardust
        
    Returns:
        Most similar existing stardust if similarity > 70%, else None
    """
    SIMILARITY_THRESHOLD = 0.70  # 70% keyword overlap = same project
    
    candidate_keywords = set(k.lower() for k in candidate.keywords)
    best_match = None
    best_similarity = 0.0
    
    for existing in existing_stardust:
        existing_keywords = set(k.lower() for k in existing.get("keywords", []))
        
        if not existing_keywords:
            continue
        
        # Calculate Jaccard similarity (intersection / union)
        intersection = candidate_keywords & existing_keywords
        union = candidate_keywords | existing_keywords
        
        similarity = len(intersection) / len(union) if union else 0.0
        
        if similarity > best_similarity and similarity >= SIMILARITY_THRESHOLD:
            best_similarity = similarity
            best_match = existing
    
    if best_match:
        best_match["_similarity_score"] = best_similarity
        logger.debug(
            f"🔍 [STARDUST CONSOLIDATION] Found similar: '{candidate.project_name}' ↔ "
            f"'{best_match.get('name')}' ({best_similarity:.0%} overlap)"
        )
    
    return best_match


def extract_stardust_from_response(result: Any) -> List[StardustCandidateAI]:
    """
    Extract stardust candidates from dual-species agent response.
    
    Args:
        result: RunOutput object from agent.run()
        
    Returns:
        List of StardustCandidateAI objects (may be empty if none detected)
    """
    try:
        # Handle RunOutput object
        if hasattr(result, 'content'):
            content = result.content
        else:
            content = result
        
        # Extract stardust_candidates field (defaults to empty list if not present)
        if hasattr(content, 'stardust_candidates'):
            candidates = content.stardust_candidates or []
            if candidates:
                logger.info(f"🌟 [STARDUST EXTRACTION] Found {len(candidates)} project mentions")
            return candidates
        else:
            # Legacy response model (shards only) - no stardust
            return []
            
    except Exception as e:
        logger.warning(f"⚠️ [STARDUST EXTRACTION] Failed to extract stardust: {str(e)}")
        return []


async def process_content_to_shards(
    user_id: str, 
    content: str,
    source_type: SourceType = SourceType.conversation,
    extraction_method: ExtractionMethod = ExtractionMethod.direct_quote,
    source_ids: Optional[List[str]] = None,
    source: Optional[str] = None,
    project_id: Optional[str] = None,
    widget_id: Optional[str] = None,
    conversation_id: Optional[str] = None
) -> List[Tuple[str, CrystalShard]]:
    """
    Process content and extract multiple crystal shards.
    
    Workflow:
    1. AI analyzes content and extracts semantic insights
    2. System adds programmatic metadata fields
    3. Complete shards are saved to database
    
    Args:
        user_id: User identifier
        content: Text content to analyze
        source_type: Type of source (conversation, note, document)
        extraction_method: How shards were extracted
        source_ids: Optional source document IDs
        source: Optional source description
        project_id: Optional project context
        widget_id: Optional widget context
        conversation_id: Optional conversation context
        
    Returns:
        List of tuples containing (convex_id, complete_shard)
    """
    # Get AI-generated semantic content (with dual-species extraction)
    agent = await create_shard_agent(user_id, use_dual_species=True)
    response = agent.run(content)
    
    # Extract both species from response
    ai_shards = extract_ai_shards_from_response(response)
    stardust_candidates = extract_stardust_from_response(response)
    
    # Add programmatic fields to create complete shards
    complete_shards = []
    for ai_shard in ai_shards:
        # First, add basic programmatic fields
        shard_with_basic_fields = insert_programmatic_fields(
            ai_shard=ai_shard,
            user_id=user_id,
            source_type=source_type,
            extraction_method=extraction_method,
            source_ids=source_ids,
            source=source,
            project_id=project_id,
            widget_id=widget_id,
            conversation_id=conversation_id
        )
        
        # Then, process with management system for advanced field management
        managed_shard = await process_shard_with_management(
            user_id=user_id,
            shard=shard_with_basic_fields,
            source_content=content,
            source_id=source_ids[0] if source_ids else None,
            source_type=source_type.value if hasattr(source_type, 'value') else str(source_type)
        )
        
        complete_shards.append(managed_shard)
    
    # Save shards and return results with Convex IDs
    shard_results = await save_shards_and_collect_results(user_id, complete_shards)
    
    # Save stardust candidates
    if stardust_candidates:
        logger.info(f"🌟 [STARDUST] Detected {len(stardust_candidates)} stardust candidates, saving...")
        await save_stardust_candidates(
            user_id=user_id,
            candidates=stardust_candidates,
            source_ids=source_ids,
            conversation_id=conversation_id
        )
    
    return shard_results


async def process_batch_to_shards(
    user_id: str, 
    batch_content: str,
    source_type: SourceType = SourceType.conversation,
    extraction_method: ExtractionMethod = ExtractionMethod.pattern_synthesis,
    source_ids: Optional[List[str]] = None,
    source: Optional[str] = None,
    project_id: Optional[str] = None,
    widget_id: Optional[str] = None,
    conversation_id: Optional[str] = None
) -> List[Tuple[str, CrystalShard]]:
    """
    Process batch content and extract multiple crystal shards.
    
    This is identical to process_content_to_shards but with different default
    extraction method for batch processing scenarios.
    
    Args:
        user_id: User identifier
        batch_content: Batch text content to analyze
        source_type: Type of source (conversation, note, document)
        extraction_method: How shards were extracted (defaults to pattern_synthesis)
        source_ids: Optional source document IDs
        source: Optional source description
        project_id: Optional project context
        widget_id: Optional widget context
        conversation_id: Optional conversation context
        
    Returns:
        List of tuples containing (convex_id, complete_shard)
    """
    return await process_content_to_shards(
        user_id=user_id,
        content=batch_content,
        source_type=source_type,
        extraction_method=extraction_method,
        source_ids=source_ids,
        source=source,
        project_id=project_id,
        widget_id=widget_id,
        conversation_id=conversation_id
    )
