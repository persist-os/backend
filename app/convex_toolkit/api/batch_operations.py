"""
Batch Operations API for Crystal System
Provides optimized batch processing for crystal formation and vector operations
"""

import asyncio
import logging
from typing import List, Dict, Optional, Tuple, Any
from app.convex_toolkit.api.base import call_convex_api
from app.convex_toolkit.models.base import ConvexResponse
from app.models.crystal_models import Crystal
from app.models.shard_models import CrystalShard

logger = logging.getLogger(__name__)


async def batch_generate_embeddings(
    user_id: str,
    items: List[Dict[str, str]],
    max_concurrency: int = 5
) -> ConvexResponse:
    """
    Generate embeddings for multiple content items in batch.
    
    Args:
        user_id: User identifier
        items: List of items with contentId, contentType, title, content
        max_concurrency: Maximum concurrent embedding generations
        
    Returns:
        ConvexResponse with batch processing results
    """
    try:
        logger.info(f"🚀 [BATCH EMBEDDINGS] Processing {len(items)} items for user {user_id}")
        
        path = "api/vector/batch-embeddings"
        response = await call_convex_api(
            path, 
            method="POST", 
            args={
                "userId": user_id,
                "items": items,
                "maxConcurrency": max_concurrency
            }
        )
        
        if response.get("success", False):
            data = response.get("data", {})
            logger.info(f"✅ [BATCH EMBEDDINGS] Completed: {data.get('succeeded', 0)}/{data.get('processed', 0)} successful")
            return ConvexResponse.success_response(data, "Batch embeddings generated successfully")
        else:
            error_msg = response.get("error", "Unknown error occurred")
            logger.error(f"❌ [BATCH EMBEDDINGS] Failed: {error_msg}")
            return ConvexResponse.error_response(error_msg)
            
    except Exception as e:
        error_msg = f"Failed to generate batch embeddings: {str(e)}"
        logger.error(f"❌ [BATCH EMBEDDINGS] Exception: {error_msg}")
        return ConvexResponse.error_response(error_msg)


async def batch_vector_search(
    user_id: str,
    queries: List[Dict[str, Any]]
) -> ConvexResponse:
    """
    Perform multiple vector searches in batch for improved performance.
    
    Args:
        user_id: User identifier
        queries: List of search queries with queryId, query, limit, etc.
        
    Returns:
        ConvexResponse with search results for each query
    """
    try:
        logger.info(f"🔍 [BATCH VECTOR SEARCH] Processing {len(queries)} queries for user {user_id}")
        
        path = "api/vector/batch-search"
        response = await call_convex_api(
            path,
            method="POST",
            args={
                "userId": user_id,
                "queries": queries
            }
        )
        
        if response.get("success", False):
            data = response.get("data", {})
            results_count = len(data.get("results", {}))
            errors_count = len(data.get("errors", {}))
            
            logger.info(f"✅ [BATCH VECTOR SEARCH] Completed: {results_count} successful, {errors_count} failed")
            return ConvexResponse.success_response(data, "Batch vector search completed")
        else:
            error_msg = response.get("error", "Unknown error occurred")
            logger.error(f"❌ [BATCH VECTOR SEARCH] Failed: {error_msg}")
            return ConvexResponse.error_response(error_msg)
            
    except Exception as e:
        error_msg = f"Failed to perform batch vector search: {str(e)}"
        logger.error(f"❌ [BATCH VECTOR SEARCH] Exception: {error_msg}")
        return ConvexResponse.error_response(error_msg)


async def batch_crystal_context_retrieval(
    user_id: str,
    context_queries: List[Dict[str, Any]]
) -> ConvexResponse:
    """
    Retrieve crystal context for multiple clusters in batch.
    
    Args:
        user_id: User identifier
        context_queries: List of context queries with clusterId, contextQuery, limit
        
    Returns:
        ConvexResponse with context data for each cluster
    """
    try:
        logger.info(f"🔍 [BATCH CRYSTAL CONTEXT] Retrieving context for {len(context_queries)} clusters")
        
        path = "api/crystal/batch-context"
        response = await call_convex_api(
            path,
            method="POST",
            args={
                "userId": user_id,
                "contextQueries": context_queries
            }
        )
        
        if response.get("success", False):
            data = response.get("data", {})
            contexts_count = len(data.get("contexts", {}))
            errors_count = len(data.get("errors", {}))
            
            logger.info(f"✅ [BATCH CRYSTAL CONTEXT] Retrieved context for {contexts_count} clusters")
            return ConvexResponse.success_response(data, "Batch crystal context retrieved")
        else:
            error_msg = response.get("error", "Unknown error occurred")
            logger.error(f"❌ [BATCH CRYSTAL CONTEXT] Failed: {error_msg}")
            return ConvexResponse.error_response(error_msg)
            
    except Exception as e:
        error_msg = f"Failed to retrieve batch crystal context: {str(e)}"
        logger.error(f"❌ [BATCH CRYSTAL CONTEXT] Exception: {error_msg}")
        return ConvexResponse.error_response(error_msg)


async def get_optimized_crystal_context(
    user_id: str,
    context_queries: List[Dict[str, Any]],
    include_related: bool = False,
    cache_key: Optional[str] = None
) -> ConvexResponse:
    """
    Get optimized crystal context with caching and batch operations.
    
    Args:
        user_id: User identifier
        context_queries: List of context queries
        include_related: Whether to include related crystals
        cache_key: Optional cache key for caching results
        
    Returns:
        ConvexResponse with optimized context data
    """
    try:
        logger.info(f"🔍 [OPTIMIZED CRYSTAL CONTEXT] Processing {len(context_queries)} queries")
        
        path = "api/crystal/optimized-context"
        response = await call_convex_api(
            path,
            method="POST",
            args={
                "userId": user_id,
                "contextQueries": context_queries,
                "includeRelated": include_related,
                "cacheKey": cache_key
            }
        )
        
        if response.get("success", False):
            data = response.get("data", {})
            total_crystals = data.get("totalCrystals", 0)
            cache_hit = data.get("cacheHit", False)
            
            logger.info(f"✅ [OPTIMIZED CRYSTAL CONTEXT] Retrieved {total_crystals} crystals (cache hit: {cache_hit})")
            return ConvexResponse.success_response(data, "Optimized crystal context retrieved")
        else:
            error_msg = response.get("error", "Unknown error occurred")
            logger.error(f"❌ [OPTIMIZED CRYSTAL CONTEXT] Failed: {error_msg}")
            return ConvexResponse.error_response(error_msg)
            
    except Exception as e:
        error_msg = f"Failed to get optimized crystal context: {str(e)}"
        logger.error(f"❌ [OPTIMIZED CRYSTAL CONTEXT] Exception: {error_msg}")
        return ConvexResponse.error_response(error_msg)


async def get_batch_crystal_data(
    user_id: str,
    crystal_ids: List[str],
    include_shards: bool = False,
    include_related: bool = False
) -> ConvexResponse:
    """
    Retrieve multiple crystals' data in a single optimized query.
    
    Args:
        user_id: User identifier
        crystal_ids: List of crystal IDs to retrieve
        include_shards: Whether to include associated shards
        include_related: Whether to include related crystals
        
    Returns:
        ConvexResponse with batch crystal data
    """
    try:
        logger.info(f"📦 [BATCH CRYSTAL DATA] Fetching data for {len(crystal_ids)} crystals")
        
        path = "api/crystal/batch-data"
        response = await call_convex_api(
            path,
            method="POST",
            args={
                "userId": user_id,
                "crystalIds": crystal_ids,
                "includeShards": include_shards,
                "includeRelated": include_related
            }
        )
        
        if response.get("success", False):
            data = response.get("data", {})
            crystals_count = len(data.get("crystals", {}))
            not_found_count = len(data.get("notFound", []))
            
            logger.info(f"✅ [BATCH CRYSTAL DATA] Found {crystals_count} crystals, {not_found_count} not found")
            return ConvexResponse.success_response(data, "Batch crystal data retrieved")
        else:
            error_msg = response.get("error", "Unknown error occurred")
            logger.error(f"❌ [BATCH CRYSTAL DATA] Failed: {error_msg}")
            return ConvexResponse.error_response(error_msg)
            
    except Exception as e:
        error_msg = f"Failed to get batch crystal data: {str(e)}"
        logger.error(f"❌ [BATCH CRYSTAL DATA] Exception: {error_msg}")
        return ConvexResponse.error_response(error_msg)


async def get_formation_context(
    user_id: str,
    shard_count: int,
    dimensions: List[str]
) -> ConvexResponse:
    """
    Get optimized formation context for crystal formation process.
    
    Args:
        user_id: User identifier
        shard_count: Number of shards being processed
        dimensions: List of dimensions involved in formation
        
    Returns:
        ConvexResponse with formation context data
    """
    try:
        logger.info(f"🔮 [FORMATION CONTEXT] Getting context for {shard_count} shards across {len(dimensions)} dimensions")
        
        path = "api/crystal/formation-context"
        response = await call_convex_api(
            path,
            method="POST",
            args={
                "userId": user_id,
                "shardCount": shard_count,
                "dimensions": dimensions
            }
        )
        
        if response.get("success", False):
            data = response.get("data", {})
            existing_crystals = len(data.get("existingCrystals", []))
            dimension_stats = len(data.get("dimensionStats", {}))
            
            logger.info(f"✅ [FORMATION CONTEXT] Retrieved context: {existing_crystals} crystals, {dimension_stats} dimensions")
            return ConvexResponse.success_response(data, "Formation context retrieved")
        else:
            error_msg = response.get("error", "Unknown error occurred")
            logger.error(f"❌ [FORMATION CONTEXT] Failed: {error_msg}")
            return ConvexResponse.error_response(error_msg)
            
    except Exception as e:
        error_msg = f"Failed to get formation context: {str(e)}"
        logger.error(f"❌ [FORMATION CONTEXT] Exception: {error_msg}")
        return ConvexResponse.error_response(error_msg)


class BatchOperationsManager:
    """
    Manager class for coordinating batch operations in crystal formation.
    Provides high-level interfaces for optimized batch processing.
    """
    
    def __init__(self, user_id: str):
        self.user_id = user_id
        self.logger = logging.getLogger(f"{__name__}.{self.__class__.__name__}")
    
    async def optimize_crystal_formation_context(
        self,
        shard_clusters: Dict[str, List[CrystalShard]]
    ) -> Dict[str, List[Crystal]]:
        """
        Optimize context retrieval for crystal formation by batching operations.
        
        Args:
            shard_clusters: Dictionary of cluster_name -> [shards]
            
        Returns:
            Dictionary of cluster_name -> [relevant_crystals]
        """
        try:
            self.logger.info(f"🔮 [BATCH FORMATION] Optimizing context for {len(shard_clusters)} clusters")
            
            # Extract dimensions from all clusters
            all_dimensions = set()
            total_shards = 0
            
            for cluster_shards in shard_clusters.values():
                total_shards += len(cluster_shards)
                for shard in cluster_shards:
                    if hasattr(shard, 'dimension') and shard.dimension:
                        all_dimensions.add(shard.dimension)
            
            # Get formation context in one optimized call
            context_response = await get_formation_context(
                self.user_id,
                total_shards,
                list(all_dimensions)
            )
            
            if not context_response.success:
                self.logger.error(f"❌ [BATCH FORMATION] Failed to get formation context: {context_response.error}")
                return {}
            
            existing_crystals = context_response.data.get("existingCrystals", [])
            
            # Distribute crystals to relevant clusters
            cluster_contexts = {}
            for cluster_name, cluster_shards in shard_clusters.items():
                cluster_dimensions = set()
                for shard in cluster_shards:
                    if hasattr(shard, 'dimension') and shard.dimension:
                        cluster_dimensions.add(shard.dimension)
                
                # Filter crystals relevant to this cluster
                relevant_crystals = []
                for crystal_data in existing_crystals:
                    crystal_dimension = crystal_data.get("dimension")
                    secondary_dimensions = crystal_data.get("secondary_dimensions", [])
                    
                    if (crystal_dimension in cluster_dimensions or 
                        any(dim in cluster_dimensions for dim in secondary_dimensions)):
                        try:
                            crystal = Crystal(**crystal_data)
                            relevant_crystals.append(crystal)
                        except Exception as e:
                            self.logger.warning(f"Failed to parse crystal data: {str(e)}")
                            continue
                
                cluster_contexts[cluster_name] = relevant_crystals
                self.logger.info(f"✅ [BATCH FORMATION] Cluster '{cluster_name}': {len(relevant_crystals)} relevant crystals")
            
            return cluster_contexts
            
        except Exception as e:
            self.logger.error(f"❌ [BATCH FORMATION] Exception optimizing context: {str(e)}")
            return {}
    
    async def batch_shard_embedding_generation(
        self,
        shards: List[CrystalShard],
        max_concurrency: int = 5
    ) -> Dict[str, List[float]]:
        """
        Generate embeddings for multiple shards in batch.
        
        Args:
            shards: List of crystal shards
            max_concurrency: Maximum concurrent embedding generations
            
        Returns:
            Dictionary of shard_id -> embedding_vector
        """
        try:
            self.logger.info(f"🎯 [BATCH SHARD EMBEDDINGS] Generating embeddings for {len(shards)} shards")
            
            # Prepare shard data for embedding generation
            shard_items = []
            for shard in shards:
                # Create content for embedding
                content_parts = []
                
                if hasattr(shard, 'exact_quote') and shard.exact_quote:
                    content_parts.append(f"Quote: {shard.exact_quote}")
                
                if hasattr(shard, 'what_it_reveals') and shard.what_it_reveals:
                    content_parts.append(f"Reveals: {shard.what_it_reveals}")
                    
                if hasattr(shard, 'situation_context') and shard.situation_context:
                    content_parts.append(f"Context: {shard.situation_context}")
                
                content = " | ".join(content_parts) if content_parts else "Empty shard"
                
                shard_id = getattr(shard, 'convex_id', None) or getattr(shard, '_id', None) or getattr(shard, 'id', None)
                if shard_id:
                    shard_items.append({
                        "shardId": str(shard_id),
                        "content": content
                    })
            
            if not shard_items:
                self.logger.warning("❌ [BATCH SHARD EMBEDDINGS] No valid shards found for embedding generation")
                return {}
            
            # Call batch embedding generation
            path = "api/vector/batch-shard-embeddings"
            response = await call_convex_api(
                path,
                method="POST",
                args={
                    "userId": self.user_id,
                    "shards": shard_items,
                    "maxConcurrency": max_concurrency
                }
            )
            
            if response.get("success", False):
                data = response.get("data", {})
                embeddings = data.get("embeddings", {})
                failed = data.get("failed", [])
                
                self.logger.info(f"✅ [BATCH SHARD EMBEDDINGS] Generated {len(embeddings)} embeddings, {len(failed)} failed")
                return embeddings
            else:
                error_msg = response.get("error", "Unknown error occurred")
                self.logger.error(f"❌ [BATCH SHARD EMBEDDINGS] Failed: {error_msg}")
                return {}
                
        except Exception as e:
            self.logger.error(f"❌ [BATCH SHARD EMBEDDINGS] Exception: {str(e)}")
            return {}
