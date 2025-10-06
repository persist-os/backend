from .base import call_convex_api
from typing import Union, List, Optional
from app.convex_toolkit.models.base import ConvexResponse
from app.convex_toolkit.convex_response_handler import unwrap_convex_response

async def query_formation_data(user_id: str, operation: str, **kwargs):
    """
    Query formation data from the database.
    
    Mirrors the formationQueries.queryFormation function which handles:
    - operation: "status", "history", "stats", "eligibility", "get_formation_candidates", 
      "get_recently_active_users", "get_active_formation_candidates"
    - Additional parameters like includeHistory, limit, timeRangeHours, minShards, 
      minDaysSinceLastRun, hoursLookback, etc.
    
    Returns:
        Dict with structure: {"success": bool, "data": Any, "error": Optional[str]}
    """
    path = f"api/formation/query"
    response = await call_convex_api(path, method="POST", args={"userId": user_id, "operation": operation, **kwargs})
    
    # Use the centralized response handler to properly unwrap the response
    # This handles the double-nested response structure from Convex HTTP endpoints
    unwrapped = unwrap_convex_response(response, context=f"query_formation_data_{operation}")
    
    if unwrapped.success:
        return {"success": True, "data": unwrapped.data}
    else:
        return {"success": False, "error": unwrapped.error or "Unknown error occurred"}

async def mutate_formation_data(operation: str, user_id: str, **kwargs):
    """
    Mutate formation data in the database.
    
    Mirrors the formationMutations.mutateFormation function which handles:
    - operation: "start", "complete", "fail", "cancel", or "cleanup"
    - Additional parameters like data, runId, olderThanDays, maxToDelete, reason
    
    NOTE: userId is included as a separate parameter to match the mutation validator.
    """
    path = f"api/formation/mutate"
    response = await call_convex_api(path, method="POST", args={"operation": operation, "userId": user_id, **kwargs})
    return response

# Convenience functions for specific operations

async def get_formation_status(user_id: str, include_history: bool = False, limit: int = 5) -> ConvexResponse:
    """
    Get current formation status for a user.
    Returns information about running formations and eligibility.
    """
    try:
        response = await query_formation_data(
            user_id=user_id, 
            operation="status",
            includeHistory=include_history,
            limit=limit
        )
        
        # Use the centralized response handler to properly unwrap the response
        unwrapped = unwrap_convex_response(response, context="get_formation_status")
        
        if unwrapped.success:
            return ConvexResponse.success_response(unwrapped.data, "Formation status retrieved successfully")
        else:
            return ConvexResponse.error_response(unwrapped.error or "Unknown error occurred")
            
    except Exception as e:
        return ConvexResponse.error_response(f"Failed to get formation status: {str(e)}")

async def get_formation_history(user_id: str, limit: int = 10) -> ConvexResponse:
    """
    Get formation run history for a user.
    """
    try:
        response = await query_formation_data(
            user_id=user_id,
            operation="history", 
            limit=limit
        )
        
        # Use the centralized response handler to properly unwrap the response
        unwrapped = unwrap_convex_response(response, context="get_formation_history")
        
        if unwrapped.success:
            return ConvexResponse.success_response(unwrapped.data, "Formation history retrieved successfully")
        else:
            return ConvexResponse.error_response(unwrapped.error or "Unknown error occurred")
            
    except Exception as e:
        return ConvexResponse.error_response(f"Failed to get formation history: {str(e)}")

async def get_formation_stats(user_id: str, time_range_hours: int = 24) -> ConvexResponse:
    """
    Get formation statistics for a user within a time range.
    """
    try:
        response = await query_formation_data(
            user_id=user_id,
            operation="stats",
            timeRangeHours=time_range_hours
        )
        
        # Use the centralized response handler to properly unwrap the response
        unwrapped = unwrap_convex_response(response, context="get_formation_stats")
        
        if unwrapped.success:
            return ConvexResponse.success_response(unwrapped.data, "Formation stats retrieved successfully")
        else:
            return ConvexResponse.error_response(unwrapped.error or "Unknown error occurred")
            
    except Exception as e:
        return ConvexResponse.error_response(f"Failed to get formation stats: {str(e)}")

async def check_formation_eligibility(user_id: str, min_shards: int = 20, min_days_since_last_run: int = 3) -> ConvexResponse:
    """
    Check if a user is eligible to start a new formation.
    """
    try:
        response = await query_formation_data(
            user_id=user_id,
            operation="eligibility",
            minShards=min_shards,
            minDaysSinceLastRun=min_days_since_last_run
        )
        
        # Use the centralized response handler to properly unwrap the response
        unwrapped = unwrap_convex_response(response, context="check_formation_eligibility")
        
        if unwrapped.success:
            return ConvexResponse.success_response(unwrapped.data, "Formation eligibility checked successfully")
        else:
            return ConvexResponse.error_response(unwrapped.error or "Unknown error occurred")
            
    except Exception as e:
        return ConvexResponse.error_response(f"Failed to check formation eligibility: {str(e)}")

async def start_formation(user_id: str, data: dict) -> ConvexResponse:
    """
    Start a new formation run.
    
    Returns a ConvexResponse containing the formation run ID (string) as the data field.
    """
    try:
        response = await mutate_formation_data(
            operation="start",
            user_id=user_id,
            data=data
        )
        
        # Convex mutation returns the run ID directly as a string
        # Use specialized ID extractor to handle the response properly
        from app.convex_toolkit.convex_response_handler import unwrap_convex_id
        run_id = unwrap_convex_id(response, context="start_formation")
        
        if not run_id:
            unwrapped = unwrap_convex_response(response, context="start_formation")
            error_msg = unwrapped.error or "Failed to get formation run ID from response"
            return ConvexResponse.error_response(error_msg)
        
        return ConvexResponse.success_response(run_id, "Formation started successfully")
            
    except Exception as e:
        return ConvexResponse.error_response(f"Failed to start formation: {str(e)}")

async def complete_formation(user_id: str, run_id: str, data: dict) -> ConvexResponse:
    """
    Complete a formation run.
    """
    try:
        response = await mutate_formation_data(
            operation="complete",
            user_id=user_id,
            runId=run_id,
            data=data
        )
        
        unwrapped = unwrap_convex_response(response, context="complete_formation")
        
        if unwrapped.success:
            return ConvexResponse.success_response(unwrapped.data, "Formation completed successfully")
        else:
            return ConvexResponse.error_response(unwrapped.error or "Unknown error occurred")
            
    except Exception as e:
        return ConvexResponse.error_response(f"Failed to complete formation: {str(e)}")

async def fail_formation(user_id: str, run_id: str, data: dict) -> ConvexResponse:
    """
    Mark a formation run as failed.
    """
    try:
        response = await mutate_formation_data(
            operation="fail",
            user_id=user_id,
            runId=run_id,
            data=data
        )
        
        unwrapped = unwrap_convex_response(response, context="fail_formation")
        
        if unwrapped.success:
            return ConvexResponse.success_response(unwrapped.data, "Formation marked as failed")
        else:
            return ConvexResponse.error_response(unwrapped.error or "Unknown error occurred")
            
    except Exception as e:
        return ConvexResponse.error_response(f"Failed to mark formation as failed: {str(e)}")

async def cancel_formation(user_id: str, reason: str = "Manual cancellation") -> ConvexResponse:
    """
    Cancel a running formation.
    """
    try:
        response = await mutate_formation_data(
            operation="cancel",
            user_id=user_id,
            reason=reason
        )
        
        # Use the centralized response handler to properly unwrap the response
        unwrapped = unwrap_convex_response(response, context="cancel_formation")
        
        if unwrapped.success:
            return ConvexResponse.success_response(unwrapped.data, "Formation cancelled successfully")
        else:
            return ConvexResponse.error_response(unwrapped.error or "Unknown error occurred")
            
    except Exception as e:
        return ConvexResponse.error_response(f"Failed to cancel formation: {str(e)}")

async def cleanup_old_formations(user_id: str, older_than_days: int = 30, max_to_delete: int = 100) -> ConvexResponse:
    """
    Clean up old formation runs.
    """
    try:
        response = await mutate_formation_data(
            operation="cleanup",
            user_id=user_id,
            olderThanDays=older_than_days,
            maxToDelete=max_to_delete
        )
        
        # Use the centralized response handler to properly unwrap the response
        unwrapped = unwrap_convex_response(response, context="cleanup_formations")
        
        if unwrapped.success:
            return ConvexResponse.success_response(unwrapped.data, "Old formations cleaned up successfully")
        else:
            return ConvexResponse.error_response(unwrapped.error or "Unknown error occurred")
            
    except Exception as e:
        return ConvexResponse.error_response(f"Failed to cleanup old formations: {str(e)}")

# Vector Search Functions

async def vector_search_crystals(user_id: str, query: str, limit: Optional[int] = None, min_similarity: Optional[float] = None) -> ConvexResponse:
    """
    Perform vector search on crystal shards to find semantically similar content.
    
    Args:
        user_id: The user ID to search crystals for
        query: The search query text
        limit: Maximum number of results to return (optional, defaults to 10)
        min_similarity: Minimum similarity threshold (optional, defaults to 0.35)
    
    Returns:
        ConvexResponse containing matching crystal shards with similarity scores
    """
    try:
        path = "api/vector-search/crystals"
        
        # Prepare the request body
        request_data = {
            "userId": user_id,
            "query": query
        }
        
        # Add optional parameters if provided
        if limit is not None:
            request_data["limit"] = limit
        if min_similarity is not None:
            request_data["minSimilarity"] = min_similarity
        
        response = await call_convex_api(path, method="POST", args=request_data)
        
        # Use the centralized response handler to properly unwrap the response
        unwrapped = unwrap_convex_response(response, context="vector_search_crystals")
        
        if unwrapped.success:
            data_length = len(unwrapped.data) if isinstance(unwrapped.data, list) else 0
            return ConvexResponse.success_response(
                unwrapped.data, 
                f"Vector search completed successfully. Found {data_length} matching crystal shards."
            )
        else:
            return ConvexResponse.error_response(unwrapped.error or "Unknown error occurred during vector search")
            
    except Exception as e:
        return ConvexResponse.error_response(f"Failed to perform vector search on crystals: {str(e)}")


async def get_relevant_crystals_for_context(user_id: str, context_query: str, limit: int = 20) -> ConvexResponse:
    """
    Get the most relevant existing crystals for context using vector search.
    
    This is used by crystal formation agents to understand what crystals already exist
    before creating new ones, enabling better matching and evolution decisions.
    
    Args:
        user_id: The user ID to search crystals for
        context_query: The context query (e.g., summary of shards being processed)
        limit: Maximum number of relevant crystals to return
    
    Returns:
        ConvexResponse containing the most relevant existing crystals
    """
    try:
        # Use vector search to find the most relevant crystals
        response = await vector_search_crystals(
            user_id=user_id,
            query=context_query,
            limit=limit,
            min_similarity=0.3  # Lower threshold for context gathering
        )
        
        if response.success:
            return ConvexResponse.success_response(
                response.data,
                f"Retrieved {len(response.data)} relevant crystals for context"
            )
        else:
            return ConvexResponse.error_response(response.message)
            
    except Exception as e:
        return ConvexResponse.error_response(f"Failed to get relevant crystals for context: {str(e)}")
