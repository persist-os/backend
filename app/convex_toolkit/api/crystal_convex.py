from .base import call_convex_api
from typing import Union, List, Optional
from app.models.crystal_models import CrystalShard, Crystal
from app.convex_toolkit.models.base import ConvexResponse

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
        
        if response.get("success", False):
            # Extract the Convex ID from the response
            # The mutateCrystalData mutation returns the ID directly from ctx.db.insert()
            # Handle nested response structure: response.data.data contains the actual ID
            data = response.get("data")
            if isinstance(data, dict) and data.get("success", False):
                convex_id = data.get("data")
            else:
                convex_id = data
                
            if convex_id and isinstance(convex_id, str):
                return ConvexResponse.success_response(convex_id, "Shard saved successfully")
            else:
                return ConvexResponse.error_response(f"Shard created but no valid ID returned. Response: {response}")
        else:
            return ConvexResponse.error_response(response.get("error", "Unknown error occurred"))
            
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