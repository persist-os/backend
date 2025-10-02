from .base import call_convex_api
from typing import Union, List, Optional, Dict, Any
from app.models.crystal_models import CrystalShard, Crystal
from app.convex_toolkit.models.base import ConvexResponse
from app.convex_toolkit.convex_response_handler import unwrap_convex_id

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

async def consume_shards(shard_ids: List[str], crystal_id: str) -> dict:
    """
    Mark shards as consumed by a crystal.
    
    Permanently associates shards with a crystal, preventing reuse. Accepts
    shards from both reserved and unprocessed states.
    
    Args:
        shard_ids: List of shard IDs to consume
        crystal_id: Crystal ID that will use these shards
        
    Returns:
        ConvexResponse with consumption results
    """
    path = "api/shard-status/consume"
    response = await call_convex_api(path, method="POST", args={
        "shardIds": shard_ids,
        "crystalId": crystal_id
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