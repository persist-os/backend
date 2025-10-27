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
        """Create stardust with embedding generation."""
        from app.convex_toolkit.api.stardust_convex import create_stardust
        from app.models.stardust_models import StardustCreate
        from app.agents.shared_services.embedding_service import generate_content_embedding
        
        # Convert entity to StardustCreate model
        if hasattr(entity, 'to_stardust_create'):
            stardust_create = entity.to_stardust_create()
        else:
            # Fallback to dict conversion
            entity_dict = entity.to_dict()
            stardust_create = StardustCreate(**entity_dict)
        
        # Generate embedding BEFORE creating stardust
        content = _prepare_stardust_content_for_embedding(entity)
        title = f"Stardust: {entity.name or 'Unknown'}"
        
        logger.info(f"[STARDUST STORAGE] Generating embedding for stardust: {entity.name}")
        
        embedding_result = await generate_content_embedding(
            user_id=entity.user_id,
            content_id=None,  # Will be set after stardust creation
            content_type="stardust",
            title=title,
            content=content,
            store_in_db=False,  # Don't store yet - we'll store with stardust
            metadata={"name": entity.name, "domain": getattr(entity, 'suggested_domain', 'unknown')}
        )
        
        if not embedding_result.success:
            logger.error(f"[STARDUST STORAGE] Failed to generate embedding for stardust: {embedding_result.error}")
            raise ValueError(f"Embedding generation failed: {embedding_result.error}")
        
        # Add embedding to stardust data
        stardust_data = stardust_create.model_dump(by_alias=False, exclude_none=True)
        embedding_data = embedding_result.data
        if embedding_data and "embedding" in embedding_data:
            stardust_data["embedding"] = embedding_data["embedding"]
        else:
            logger.error(f"[STARDUST STORAGE] No embedding data found in response: {embedding_result.data}")
            raise ValueError("No embedding data found in response")
        
        # Create StardustCreate with embedding
        stardust_with_embedding = StardustCreate(**stardust_data)
        
        result = await create_stardust(entity.user_id, stardust_with_embedding)
        
        if result.get("success", False):
            logger.info(f"[STARDUST STORAGE] ✅ Created stardust {result.get('data')} with embedding")
            return result.get("data")
        else:
            raise Exception(f"Failed to create stardust: {result.get('error')}")
    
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
        """Create multiple stardust with embeddings."""
        from app.convex_toolkit.api.stardust_convex import save_stardust_batch
        from app.models.stardust_models import StardustCreate
        from app.agents.shared_services.embedding_service import generate_content_embedding
        
        if not entities:
            return []
        
        # Convert entities to StardustCreate models with embeddings
        stardust_creates = []
        for entity in entities:
            try:
                # Convert entity to StardustCreate model
                if hasattr(entity, 'to_stardust_create'):
                    stardust_create = entity.to_stardust_create()
                else:
                    # Fallback to dict conversion
                    entity_dict = entity.to_dict()
                    stardust_create = StardustCreate(**entity_dict)
                
                # Generate embedding for this stardust
                content = _prepare_stardust_content_for_embedding(entity)
                title = f"Stardust: {entity.name or 'Unknown'}"
                
                logger.info(f"[STARDUST STORAGE] Generating embedding for stardust: {entity.name}")
                
                embedding_result = await generate_content_embedding(
                    user_id=entity.user_id,
                    content_id=None,  # Will be set after stardust creation
                    content_type="stardust",
                    title=title,
                    content=content,
                    store_in_db=False,  # Don't store yet - we'll store with stardust
                    metadata={"name": entity.name, "domain": getattr(entity, 'suggested_domain', 'unknown')}
                )
                
                if not embedding_result.success:
                    logger.error(f"[STARDUST STORAGE] Failed to generate embedding for stardust: {embedding_result.error}")
                    raise ValueError(f"Embedding generation failed: {embedding_result.error}")
                
                # Add embedding to stardust data
                stardust_data = stardust_create.model_dump(by_alias=False, exclude_none=True)
                embedding_data = embedding_result.data
                if embedding_data and "embedding" in embedding_data:
                    stardust_data["embedding"] = embedding_data["embedding"]
                else:
                    logger.error(f"[STARDUST STORAGE] No embedding data found in response: {embedding_result.data}")
                    raise ValueError("No embedding data found in response")
                
                # Create StardustCreate with embedding
                stardust_with_embedding = StardustCreate(**stardust_data)
                stardust_creates.append(stardust_with_embedding)
                
            except Exception as e:
                logger.error(f"[STARDUST STORAGE] Failed to prepare stardust '{entity.name}': {str(e)}")
                raise ValueError(f"Stardust preparation failed: {str(e)}")
        
        result = await save_stardust_batch(entities[0].user_id if entities else "", stardust_creates)
        
        if result.get("success", False):
            logger.info(f"[STARDUST STORAGE] ✅ Created {len(result.get('stardust_ids', []))} stardust with embeddings")
            return result.get("stardust_ids", [])
        else:
            logger.error(f"[STARDUST STORAGE] ❌ Batch creation failed: {result.get('error')}")
            return []
    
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
