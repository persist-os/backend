from .base import call_convex_api
from typing import Union, List, Optional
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

async def mark_shards_as_consumed(shard_ids: list, crystal_id: str) -> dict:
    """
    Mark shards as consumed by a specific crystal.
    
    Args:
        shard_ids: List of shard IDs to mark as consumed
        crystal_id: Crystal ID that consumed these shards
        
    Returns:
        ConvexResponse with operation results
    """
    path = "api/shard-lifecycle/mark-consumed"
    
    response = await call_convex_api(path, method="POST", args={
        "shardIds": shard_ids,
        "crystalId": crystal_id,
        "consumptionType": "crystal_creation"
    })
    
    return response

async def reserve_shards_for_formation(shard_ids: List[str], formation_run_id: str) -> dict:
    """
    Reserve shards for a formation run to prevent concurrent use.
    
    CRITICAL: This must be called immediately after getting unprocessed shards
    to create an atomic reservation that prevents race conditions.
    
    Args:
        shard_ids: List of shard IDs to reserve
        formation_run_id: Formation run ID that's reserving these shards
        
    Returns:
        ConvexResponse with reservation results
    """
    path = "api/shard-lifecycle/reserve-shards"
    
    response = await call_convex_api(path, method="POST", args={
        "shardIds": shard_ids,
        "formationRunId": formation_run_id
    })
    
    return response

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