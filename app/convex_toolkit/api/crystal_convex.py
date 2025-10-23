from .base import call_convex_api
from typing import Union, List, Optional, Dict, Any
from app.models.crystal_models import CrystalShard, Crystal
from app.convex_toolkit.models.base import ConvexResponse
from app.convex_toolkit.convex_response_handler import unwrap_convex_id, unwrap_convex_list

async def query_crystal_data(user_id: str, table: str, **kwargs):
    """
    Query crystal data from the database.
    """
    path = f"api/crystal/query"
    response = await call_convex_api(path, method="POST", args={"userId": user_id, "table": table, **kwargs})
    return response
  
async def mutate_crystal_data(table: str, operation: str, **kwargs):
    """
    Mutate crystal data in the database.
    
    NOTE: userId is now included in the data object, not as a separate parameter.
    """
    path = f"api/crystal/mutate"
    response = await call_convex_api(path, method="POST", args={"table": table, "operation": operation, **kwargs})
    return response
  
async def get_persona_data(user_id: str, operation: str, **kwargs):
    """
    Get persona data from the database.
    """
    path = f"api/crystal/persona"
    response = await call_convex_api(path, method="POST", args={"userId": user_id, "operation": operation, **kwargs})
    return response
  
async def save_shard_response(user_id: str, shard: CrystalShard) -> ConvexResponse[str]:
    """
    Save a shard response to the database using the mutate_crystal_data function.
    
    IMPORTANT: The userId is now included IN the data object, not passed separately.
    Returns the Convex-generated ID for the created shard.
    """
    try:
        # Use the new method that includes userId in the data object
        shard_data = shard.to_convex_dict()
        
        # NO longer pass user_id as a separate parameter - it's included in shard_data
        # Only pass table, operation, and data
        response = await mutate_crystal_data("crystal_shards", "create", data=shard_data)
        
        # Use centralized response handler to extract the Convex ID
        convex_id = unwrap_convex_id(response, context="shard_creation")
        
        if convex_id:
            return ConvexResponse.success_response(convex_id, "Shard saved successfully")
        else:
            return ConvexResponse.error_response(f"Shard creation failed or no valid ID returned. Response: {response}")
            
    except Exception as e:
        return ConvexResponse.error_response(f"Failed to save shard: {str(e)}")
  
async def save_crystal_response(user_id: str, crystal: Crystal) -> ConvexResponse[Crystal]:
    """
    Save a crystal response to the database using the mutate_crystal_data function.
    """
    try:
        # Get the crystal data payload (userId is already included via alias)
        crystal_data = crystal.to_convex_payload()
        
        # Ensure userId is present (should be included via alias from user_id field)
        if "userId" not in crystal_data:
            crystal_data["userId"] = user_id
        
        response = await mutate_crystal_data("crystals", "create", data=crystal_data)
        
        if response.get("success", False):
            return ConvexResponse.success_response(crystal, "Crystal saved successfully")
        else:
            return ConvexResponse.error_response(response.get("error", "Unknown error occurred"))
            
    except Exception as e:
        return ConvexResponse.error_response(f"Failed to save crystal: {str(e)}")
  
async def get_shards(user_id: str, limit: int = 10):
    """
    Get shards for a user.
    """
    response = await query_crystal_data(user_id, "crystal_shards", limit=limit, orderBy="desc")
    
    # Handle nested response structure from HTTP API
    if isinstance(response, dict) and response.get("success") and "data" in response:
        nested_data = response["data"]
        if isinstance(nested_data, dict) and "data" in nested_data:
            # Extract the actual array from nested structure
            response["data"] = nested_data["data"]
    
    return response


async def get_shards_by_ids(user_id: str, shard_ids: list) -> Dict[str, Any]:
    """
    Get specific shards by their IDs.
    
    Args:
        user_id: User ID
        shard_ids: List of shard Convex IDs
    
    Returns:
        Formatted response with list of shards
    """
    from app.convex_toolkit.api.base import call_convex_api
    
    if not shard_ids:
        return {"success": True, "data": []}
    
    return await call_convex_api(
        path="api/crystals/getShardsByIds",
        method="POST",
        args={
            "userId": user_id,
            "shardIds": shard_ids
        },
        timeout=10
    )


async def search_shards_for_inline_writing(
    user_id: str,
    dimensions: Optional[List[str]] = None,
    tags: Optional[List[str]] = None,
    keywords: Optional[List[str]] = None,
    min_confidence: Optional[str] = None,
    limit: int = 50
) -> List[Dict[str, Any]]:
    """
    Search through ALL user shards for inline writing with contextual filtering.
    
    This function queries Convex to search across all 2000+ shards efficiently
    using dimension indexes and keyword matching.
    
    Args:
        user_id: User ID
        dimensions: List of dimensions to filter by (e.g., ["career", "creativity"])
        tags: List of tags to filter by
        keywords: List of keywords to search in text fields
        min_confidence: Minimum confidence level ("low", "medium", "high")
        limit: Maximum number of results (default 50)
        
    Returns:
        List of matching shards (empty list on error)
    """
    import logging
    logger = logging.getLogger(__name__)
    
    logger.info(f"🔍 [ShardSearch] ENTERING search_shards_for_inline_writing for user {user_id}")
    
    args = {"userId": user_id}
    if dimensions:
        args["dimensions"] = dimensions
    if tags:
        args["tags"] = tags
    if keywords:
        args["keywords"] = keywords
    if min_confidence:
        args["minConfidence"] = min_confidence
    if limit:
        args["limit"] = limit
    
    logger.info(f"📤 [ShardSearch] Calling Convex with args: {args}")
    
    try:
        response = await call_convex_api(
            "api/query/searchShardsForInlineWriting",
            method="POST",
            args=args
        )
        
        logger.info(f"📥 [ShardSearch] Got response from Convex: {type(response)}")
        
        # Use the standard response handler to unwrap the response
        shards = unwrap_convex_list(response, context="shard_search_inline_writing")
        
        logger.info(f"✅ [ShardSearch] Unwrapped {len(shards)} shards successfully")
        
        return shards
        
    except Exception as e:
        logger.error(f"❌ [ShardSearch] ERROR in search_shards_for_inline_writing: {str(e)}", exc_info=True)
        return []
  
async def get_crystals(user_id: str, limit: int = 10):
    """
    Get crystals for a user.
    """
    response = await query_crystal_data(user_id, "crystals", limit=limit)
    
    # Handle nested response structure from HTTP API
    if isinstance(response, dict) and response.get("success") and "data" in response:
        nested_data = response["data"]
        if isinstance(nested_data, dict) and "data" in nested_data:
            # Extract the actual array from nested structure
            response["data"] = nested_data["data"]
    
    return response


# === ATOMIC CRYSTAL OPERATIONS ===
# These functions ensure crystal creation and shard consumption happen atomically

async def create_crystal_with_shards_atomic(
    user_id: str, 
    crystal: Crystal,
    shard_ids: List[str]
) -> dict:
    """
    Atomically create a crystal and mark its shards as consumed.
    
    This is the RECOMMENDED way to create crystals. It ensures that:
    1. Crystal is inserted into the database
    2. All specified shards are marked as consumed by this crystal
    3. Both operations happen in a single atomic transaction
    
    Benefits:
    - No "already consumed" errors on retry
    - No race conditions between concurrent formations  
    - If crystal save fails, shards remain unchanged
    - Emergency saves can safely retry the entire operation
    
    Args:
        user_id: User identifier
        crystal: Crystal object to save
        shard_ids: List of shard Convex IDs to mark as consumed
        
    Returns:
        ConvexResponse with crystal ID and consumption results
    """
    path = "api/crystal/atomic-create"
    
    # Prepare crystal data
    crystal_data = crystal.to_convex_payload()
    if "userId" not in crystal_data:
        crystal_data["userId"] = user_id
    
    args = {
        "crystalData": crystal_data,
        "shardIds": shard_ids
    }
    
    response = await call_convex_api(path, method="POST", args=args)
    return response


async def update_crystal_with_shards_atomic(
    crystal_id: str,
    updates: dict,
    add_shard_ids: Optional[List[str]] = None,
    remove_shard_ids: Optional[List[str]] = None
) -> dict:
    """
    Atomically update a crystal and adjust its shard associations.
    
    This handles crystal evolution/updates while maintaining shard integrity:
    1. Update the crystal data
    2. Add new shards to the crystal
    3. Optionally remove shards from the crystal
    
    Args:
        crystal_id: ID of crystal to update
        updates: Dictionary of crystal field updates
        add_shard_ids: Optional list of shard IDs to add to this crystal
        remove_shard_ids: Optional list of shard IDs to remove from this crystal
        
    Returns:
        ConvexResponse with update results
    """
    path = "api/crystal/atomic-update"
    
    args = {
        "crystalId": crystal_id,
        "updates": updates
    }
    
    if add_shard_ids:
        args["addShardIds"] = add_shard_ids
    if remove_shard_ids:
        args["removeShardIds"] = remove_shard_ids
    
    response = await call_convex_api(path, method="POST", args=args)
    return response


async def delete_crystal_and_release_shards_atomic(
    crystal_id: str,
    release_shards: bool = False
) -> dict:
    """
    Delete a crystal and optionally release its shards back to unprocessed.
    
    Args:
        crystal_id: ID of crystal to delete
        release_shards: If True, shards become unprocessed again
        
    Returns:
        ConvexResponse with deletion results
    """
    path = "api/crystal/atomic-delete"
    
    args = {
        "crystalId": crystal_id,
        "releaseShards": release_shards
    }
    
    response = await call_convex_api(path, method="POST", args=args)
    return response


# === NEW SHARD LIFECYCLE FUNCTIONS ===

async def get_unprocessed_shards(user_id: str, limit: int = None) -> dict:
    """
    Get only unprocessed shards for a user (critical for shard lifecycle management).
    
    Args:
        user_id: User identifier
        limit: Maximum number of shards to return
        
    Returns:
        ConvexResponse with unprocessed shards
    """
    path = "api/shard-lifecycle/unprocessed"
    
    args = {"userId": user_id}
    if limit:
        args["limit"] = limit
    
    response = await call_convex_api(path, method="POST", args=args)
    return response


# === CONSOLIDATED SHARD STATUS MANAGEMENT ===

async def update_shard_status(
    shard_ids: List[str],
    target_status: str,
    context: Optional[Dict[str, Any]] = None,
    allowed_from: Optional[List[str]] = None,
    skip_if_already_in_state: bool = False
) -> dict:
    """
    Update shard status with validation and context-specific metadata.
    
    Unified function for all shard status transitions with proper validation
    rules and context-specific field updates.
    
    Args:
        shard_ids: List of shard IDs to update
        target_status: Desired status ('unprocessed', 'reserved', 'used_for_crystal', 'archived')
        context: Status-specific metadata (formationRunId, crystalId, etc.)
        allowed_from: Optional list of valid source states for this transition
        skip_if_already_in_state: If True, skip shards already in target state
        
    Returns:
        ConvexResponse with update results
    """
    path = "api/shard-status/update"
    
    args = {
        "shardIds": shard_ids,
        "targetStatus": target_status,
    }
    
    if context:
        args["context"] = context
    if allowed_from:
        args["allowedFrom"] = allowed_from
    if skip_if_already_in_state:
        args["skipIfAlreadyInState"] = skip_if_already_in_state
    
    response = await call_convex_api(path, method="POST", args=args)
    return response

async def reserve_shards(shard_ids: List[str], formation_run_id: str) -> dict:
    """
    Atomically reserve shards for crystal formation.
    
    Marks shards as reserved to prevent concurrent formation runs from using
    the same shards. Only transitions shards from unprocessed state.
    
    Args:
        shard_ids: List of shard IDs to reserve
        formation_run_id: Formation run ID claiming these shards
        
    Returns:
        ConvexResponse with reservation results
    """
    path = "api/shard-status/reserve"
    response = await call_convex_api(path, method="POST", args={
        "shardIds": shard_ids,
        "formationRunId": formation_run_id
    })
    return response

async def release_reserved_shards(shard_ids: List[str], formation_run_id: str) -> dict:
    """
    Release reserved shards back to unprocessed state.
    
    Safely returns reserved shards to the available pool when formation fails
    or is cancelled. Only releases shards still reserved by the specified
    formation run.
    
    Args:
        shard_ids: List of shard IDs to release
        formation_run_id: Formation run that reserved these shards
        
    Returns:
        ConvexResponse with release results
    """
    path = "api/shard-status/release"
    response = await call_convex_api(path, method="POST", args={
        "shardIds": shard_ids,
        "formationRunId": formation_run_id
    })
    return response

async def archive_shards(shard_ids: List[str]) -> dict:
    """
    Archive shards to remove from active use.
    
    Moves shards to archived state, removing them from queries and formation
    processing while preserving their data for audit purposes.
    
    Args:
        shard_ids: List of shard IDs to archive
        
    Returns:
        ConvexResponse with archive results
    """
    path = "api/shard-status/archive"
    response = await call_convex_api(path, method="POST", args={
        "shardIds": shard_ids
    })
    return response

# === SHARD QUERIES ===

async def get_shard_consumption_stats(user_id: str) -> dict:
    """
    Get shard consumption statistics for a user.
    
    Args:
        user_id: User identifier
        
    Returns:
        ConvexResponse with consumption statistics
    """
    path = "api/shard-lifecycle/stats"
    
    response = await call_convex_api(path, method="POST", args={
        "userId": user_id
    })
    
    return response

async def initialize_legacy_shard_status(user_id: str) -> dict:
    """
    Initialize shard status for legacy shards that don't have explicit status.
    
    Args:
        user_id: User identifier
        
    Returns:
        ConvexResponse with initialization results
    """
    path = "api/shard-lifecycle/initialize-legacy"
    
    response = await call_convex_api(path, method="POST", args={
        "userId": user_id,
        "confirmInitialization": True
    })
    
    return response

async def validate_shard_allocation(user_id: str, shard_ids: list) -> dict:
    """
    Validate that proposed shards can be used for crystal creation.
    
    Args:
        user_id: User identifier
        shard_ids: List of shard IDs to validate
        
    Returns:
        ConvexResponse with validation results
    """
    path = "api/shard-lifecycle/validate"
    
    response = await call_convex_api(path, method="POST", args={
        "userId": user_id,
        "shardIds": shard_ids
    })
    
    return response

async def get_batch_crystal_data(
    user_id: str, 
    crystal_ids: list, 
    include_shards: bool = False,
    include_related: bool = False
) -> ConvexResponse[dict]:
    """
    Batch fetch multiple crystals by their IDs.
    
    Args:
        user_id: User ID for authorization
        crystal_ids: List of crystal IDs to fetch
        include_shards: Whether to include associated shards
        include_related: Whether to include related crystals
    
    Returns:
        ConvexResponse with batch crystal data containing:
        - crystals: Dict mapping crystal_id to crystal data
        - shards: Optional dict mapping crystal_id to shard list
        - notFound: List of crystal IDs that weren't found
    """
    from ..convex_response_handler import unwrap_convex_response
    
    path = "api/crystal/getBatch"
    
    args = {
        "userId": user_id,
        "crystalIds": crystal_ids
    }
    
    if include_shards is not None:
        args["includeShards"] = include_shards
    if include_related is not None:
        args["includeRelated"] = include_related
    
    raw_response = await call_convex_api(path, method="POST", args=args, timeout=10)
    return unwrap_convex_response(raw_response, context="get_batch_crystal_data")


async def evolve_crystal_lifecycle(
    crystal_id: str,
    new_stage: str,
    health_delta: Optional[float] = None,
    energy_delta: Optional[float] = None
) -> Dict[str, Any]:
    """
    Evolve crystal lifecycle stage.
    Parallel to stardust lifecycle evolution - crystals now have lifecycle management.
    
    Args:
        crystal_id: Crystal Convex ID
        new_stage: New lifecycle stage (embryo|juvenile|mature|elder)
        health_delta: Optional health change (-1 to +1)
        energy_delta: Optional energy change (-1 to +1)
    
    Returns:
        Dict with structure: {"success": bool, "data": Dict, "error": Optional[str]}
    """
    path = "api/crystal/evolveLifecycle"
    
    args = {
        "crystalId": crystal_id,
        "newStage": new_stage,
    }
    
    if health_delta is not None:
        args["healthDelta"] = health_delta
    
    if energy_delta is not None:
        args["energyDelta"] = energy_delta
    
    response = await call_convex_api(path, method="POST", args=args)
    unwrapped = unwrap_convex_response(response, context="evolve_crystal_lifecycle")
    
    if unwrapped.success:
        return {"success": True, "data": unwrapped.data}
    else:
        return {"success": False, "error": unwrapped.error or "Failed to evolve crystal lifecycle"}