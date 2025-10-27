"""
Stardust Storage - Entity-specific storage operations for stardust

Handles all stardust-specific storage logic including embedding generation,
project suggestions, and lifecycle management.
"""

import logging
from typing import List, Optional, Dict, Any
from .base import IntelligenceEntity
from .storage import EntityStorage

logger = logging.getLogger(__name__)


def _prepare_stardust_content_for_embedding(entity: IntelligenceEntity) -> str:
    """
    Prepare stardust content for embedding generation.
    Uses same logic as shards to ensure consistency.
    
    Args:
        entity: StardustEntity object
        
    Returns:
        Formatted content string for embedding
    """
    content_parts = []
    
    if entity.name:
        content_parts.append(f"Project: {entity.name}")
    
    if entity.description:
        content_parts.append(f"Description: {entity.description}")
        
    if hasattr(entity, 'keywords') and entity.keywords:
        content_parts.append(f"Keywords: {', '.join(entity.keywords)}")
    
    if hasattr(entity, 'suggested_domain') and entity.suggested_domain and entity.suggested_domain != "unknown":
        content_parts.append(f"Domain: {entity.suggested_domain}")
    
    # Fall back to entity_id if no content
    if not content_parts:
        content_parts.append(f"Stardust: {entity.entity_id}")
    
    return " | ".join(content_parts)


class StardustStorage(EntityStorage):
    """Storage implementation for stardust using existing stardust_convex toolkit."""
    
    async def create(self, entity: IntelligenceEntity) -> str:
        """Create stardust following atomic pattern: create first, then add embedding."""
        from app.convex_toolkit.api.stardust_convex import create_stardust, update_stardust
        from app.models.stardust_models import StardustCreate, StardustUpdate
        from app.agents.shared_services.embedding_service import generate_content_embedding
        from app.convex_toolkit.convex_response_handler import unwrap_convex_id
        
        # Step 1: Convert entity to StardustCreate model (without embedding)
        if hasattr(entity, 'to_stardust_create'):
            stardust_create = entity.to_stardust_create()
        else:
            # Fallback to dict conversion
            entity_dict = entity.to_dict()
            stardust_create = StardustCreate(**entity_dict)
        
        # Step 2: Create stardust first to get Convex ID
        logger.info(f"[STARDUST STORAGE] Creating stardust: {entity.name}")
        
        result = await create_stardust(entity.user_id, stardust_create)
        
        if not result.get("success", False):
            raise Exception(f"Failed to create stardust: {result.get('error')}")
        
        convex_id = unwrap_convex_id(result, context="stardust_creation")
        if not convex_id:
            raise Exception(f"Failed to get Convex ID from stardust creation: {result}")
        
        logger.info(f"[STARDUST STORAGE] ✅ Created stardust with ID: {convex_id}")
        
        # Step 3: Generate embedding using the Convex ID
        try:
            content = _prepare_stardust_content_for_embedding(entity)
            title = f"Stardust: {entity.name or 'Unknown'}"
            
            logger.info(f"[STARDUST STORAGE] Generating embedding for stardust: {entity.name}")
            
            embedding_result = await generate_content_embedding(
                user_id=entity.user_id,
                content_id=convex_id,  # Use the actual Convex ID
                content_type="stardust",
                title=title,
                content=content,
                store_in_db=True,  # Store with the stardust
                metadata={"name": entity.name, "domain": getattr(entity, 'suggested_domain', 'unknown')}
            )
            
            if embedding_result.success and embedding_result.data and "embedding" in embedding_result.data:
                # Step 4: Update stardust with embedding
                embedding_data = embedding_result.data["embedding"]
                update_data = {"embedding": embedding_data}
                
                update_result = await update_stardust(convex_id, StardustUpdate(**update_data))
                
                if update_result.get("success", False):
                    logger.info(f"[STARDUST STORAGE] ✅ Updated stardust {convex_id} with embedding")
                else:
                    logger.warning(f"[STARDUST STORAGE] ⚠️ Failed to update stardust with embedding: {update_result.get('error')}")
            else:
                logger.warning(f"[STARDUST STORAGE] ⚠️ Failed to generate embedding for stardust: {embedding_result.error if embedding_result else 'No result'}")
                
        except Exception as embedding_error:
            logger.warning(f"[STARDUST STORAGE] ⚠️ Embedding generation failed for stardust '{entity.name}': {str(embedding_error)} - continuing without embedding")
        
        return convex_id
    
    async def update(self, entity_id: str, updates: Dict[str, Any]) -> bool:
        """Update stardust fields."""
        from app.convex_toolkit.api.stardust_convex import update_stardust
        from app.models.stardust_models import StardustUpdate
        
        # Convert updates to StardustUpdate model
        stardust_update = StardustUpdate(**updates)
        
        result = await update_stardust(entity_id, stardust_update)
        return result.get("success", False)
    
    async def get(self, entity_id: str) -> Optional[Dict[str, Any]]:
        """Get stardust by ID."""
        from app.convex_toolkit.api.stardust_convex import get_stardust
        
        result = await get_stardust(entity_id)
        
        if result.get("success", False):
            return result.get("data")
        return None
    
    async def list(self, user_id: str, filters: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
        """List stardust for user with optional filters."""
        from app.convex_toolkit.api.stardust_convex import list_stardust
        
        include_promoted = filters.get("include_promoted", False) if filters else False
        min_confidence = filters.get("min_confidence") if filters else None
        limit = filters.get("limit") if filters else None
        
        result = await list_stardust(user_id, min_confidence=min_confidence, include_promoted=include_promoted, limit=limit)
        
        if result.get("success", False):
            return result.get("data") or []
        return []
    
    async def batch_create(self, entities: List[IntelligenceEntity]) -> List[str]:
        """Create multiple stardust following atomic pattern: create first, then add embeddings."""
        from app.convex_toolkit.api.stardust_convex import save_stardust_batch, update_stardust
        from app.models.stardust_models import StardustCreate, StardustUpdate
        from app.agents.shared_services.embedding_service import generate_content_embedding
        
        if not entities:
            return []
        
        # Step 1: Convert entities to StardustCreate models (without embeddings)
        stardust_creates = []
        for entity in entities:
            try:
                if hasattr(entity, 'to_stardust_create'):
                    stardust_create = entity.to_stardust_create()
                else:
                    entity_dict = entity.to_dict()
                    stardust_create = StardustCreate(**entity_dict)
                
                stardust_creates.append(stardust_create)
                
            except Exception as e:
                logger.error(f"[STARDUST STORAGE] Failed to prepare stardust '{entity.name}': {str(e)}")
                raise ValueError(f"Stardust preparation failed: {str(e)}")
        
        # Step 2: Create all stardust first to get Convex IDs
        logger.info(f"[STARDUST STORAGE] Creating {len(stardust_creates)} stardust in batch")
        
        result = await save_stardust_batch(entities[0].user_id if entities else "", stardust_creates)
        
        if not result.get("success", False):
            logger.error(f"[STARDUST STORAGE] ❌ Batch creation failed: {result.get('error')}")
            return []
        
        convex_ids = result.get("stardust_ids", [])
        if not convex_ids:
            logger.error(f"[STARDUST STORAGE] ❌ No stardust IDs returned from batch creation: {result}")
            return []
        
        logger.info(f"[STARDUST STORAGE] ✅ Created {len(convex_ids)} stardust with IDs: {convex_ids}")
        
        # Step 3: Generate embeddings for each stardust using their Convex IDs
        embeddings_generated = 0
        embeddings_failed = 0
        
        for i, entity in enumerate(entities):
            if i >= len(convex_ids):
                logger.warning(f"[STARDUST STORAGE] No Convex ID available for entity '{entity.name}' at index {i}")
                continue
                
            convex_id = convex_ids[i]
            
            try:
                content = _prepare_stardust_content_for_embedding(entity)
                title = f"Stardust: {entity.name or 'Unknown'}"
                
                logger.info(f"[STARDUST STORAGE] Generating embedding for stardust: {entity.name}")
                
                embedding_result = await generate_content_embedding(
                    user_id=entity.user_id,
                    content_id=convex_id,  # Use the actual Convex ID
                    content_type="stardust",
                    title=title,
                    content=content,
                    store_in_db=True,  # Store with the stardust
                    metadata={"name": entity.name, "domain": getattr(entity, 'suggested_domain', 'unknown')}
                )
                
                if embedding_result.success and embedding_result.data and "embedding" in embedding_result.data:
                    # Step 4: Update stardust with embedding
                    embedding_data = embedding_result.data["embedding"]
                    update_data = {"embedding": embedding_data}
                    
                    update_result = await update_stardust(convex_id, StardustUpdate(**update_data))
                    
                    if update_result.get("success", False):
                        embeddings_generated += 1
                        logger.info(f"[STARDUST STORAGE] ✅ Updated stardust {convex_id} with embedding")
                    else:
                        embeddings_failed += 1
                        logger.warning(f"[STARDUST STORAGE] ⚠️ Failed to update stardust with embedding: {update_result.get('error')}")
                else:
                    embeddings_failed += 1
                    logger.warning(f"[STARDUST STORAGE] ⚠️ Failed to generate embedding for stardust: {embedding_result.error if embedding_result else 'No result'}")
                    
            except Exception as embedding_error:
                embeddings_failed += 1
                logger.warning(f"[STARDUST STORAGE] ⚠️ Embedding generation failed for stardust '{entity.name}': {str(embedding_error)}")
        
        logger.info(f"[STARDUST STORAGE] ✅ Batch complete: {len(convex_ids)} created, {embeddings_generated} embeddings generated, {embeddings_failed} embeddings failed")
        
        return convex_ids
    
    async def delete(self, entity_id: str) -> bool:
        """Delete stardust."""
        from app.convex_toolkit.api.stardust_convex import delete_stardust
        
        result = await delete_stardust(entity_id)
        return result.get("success", False)
    
    async def batch_update(self, updates: List[Dict[str, Any]]) -> List[str]:
        """Batch update multiple stardust."""
        from app.convex_toolkit.api.stardust_convex import batch_update_stardust
        
        if not updates:
            return []
        
        result = await batch_update_stardust(updates)
        
        if result.get("success", False):
            return result.get("data") or []
        else:
            logger.error(f"Batch update failed: {result.get('error')}")
            return []
    
    async def batch_delete(self, stardust_ids: List[str]) -> Dict[str, Any]:
        """Batch delete multiple stardust."""
        from app.convex_toolkit.api.stardust_convex import batch_delete_stardust
        
        if not stardust_ids:
            return {"success": True, "data": {"deleted_count": 0}}
        
        result = await batch_delete_stardust(stardust_ids)
        
        if result.get("success", False):
            return result.get("data")
        else:
            logger.error(f"Batch delete failed: {result.get('error')}")
            return {"success": False, "error": result.get("error")}
    
    async def promote_stardust(self, stardust_id: str, project_id: str, confidence_at_promotion: float) -> bool:
        """Promote stardust to project."""
        from app.convex_toolkit.api.stardust_convex import promote_stardust
        
        result = await promote_stardust(
            stardust_id=stardust_id,
            project_id=project_id,
            confidence_at_promotion=confidence_at_promotion
        )
        
        return result.get("success", False)
    
    async def evolve_lifecycle(self, stardust_id: str, new_stage: str, health_delta: Optional[float] = None, energy_delta: Optional[float] = None) -> bool:
        """Evolve stardust lifecycle stage."""
        from app.convex_toolkit.api.stardust_convex import evolve_stardust_lifecycle
        
        result = await evolve_stardust_lifecycle(
            stardust_id=stardust_id,
            new_stage=new_stage,
            health_delta=health_delta,
            energy_delta=energy_delta
        )
        
        return result.get("success", False)
    
    async def create_symbiotic_pair(self, stardust_id: str, crystal_id: str, pair_description: str) -> bool:
        """Create symbiotic relationship between stardust and crystal."""
        from app.convex_toolkit.api.stardust_convex import create_symbiotic_pair
        
        result = await create_symbiotic_pair(
            stardust_id=stardust_id,
            crystal_id=crystal_id,
            pair_description=pair_description
        )
        
        return result.get("success", False)
    
    async def get_ready_for_promotion(self, user_id: str, confidence_threshold: float) -> List[Dict[str, Any]]:
        """Get stardust ready for promotion."""
        from app.convex_toolkit.api.stardust_convex import get_stardust_ready_for_promotion
        
        result = await get_stardust_ready_for_promotion(
            user_id=user_id,
            confidence_threshold=confidence_threshold
        )
        
        if result.get("success", False):
            return result.get("data") or []
        return []
    
    async def get_statistics(self, user_id: str) -> Dict[str, Any]:
        """Get stardust statistics for user."""
        from app.convex_toolkit.api.stardust_convex import get_stardust_statistics
        
        result = await get_stardust_statistics(user_id)
        
        if result.get("success", False):
            return result.get("data") or {}
        return {}
