from .base import call_convex_api
from typing import Union, List, Optional
from app.convex_toolkit.models.base import ConvexResponse

async def query_formation_data(user_id: str, operation: str, **kwargs):
    """
    Query formation data from the database.
    
    Mirrors the formationQueries.queryFormation function which handles:
    - operation: "status", "history", "stats", or "eligibility"
    - Additional parameters like includeHistory, limit, timeRangeHours, etc.
    """
    path = f"api/formation/query"
    response = await call_convex_api(path, method="POST", args={"userId": user_id, "operation": operation, **kwargs})
    return response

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
        
        if response.get("success", False):
            return ConvexResponse.success_response(response.get("data"), "Formation status retrieved successfully")
        else:
            return ConvexResponse.error_response(response.get("error", "Unknown error occurred"))
            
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
        
        if response.get("success", False):
            return ConvexResponse.success_response(response.get("data"), "Formation history retrieved successfully")
        else:
            return ConvexResponse.error_response(response.get("error", "Unknown error occurred"))
            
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
        
        if response.get("success", False):
            return ConvexResponse.success_response(response.get("data"), "Formation stats retrieved successfully")
        else:
            return ConvexResponse.error_response(response.get("error", "Unknown error occurred"))
            
    except Exception as e:
        return ConvexResponse.error_response(f"Failed to get formation stats: {str(e)}")

async def check_formation_eligibility(user_id: str, min_shards: int = 15, min_days_since_last_run: int = 3) -> ConvexResponse:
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
        
        if response.get("success", False):
            return ConvexResponse.success_response(response.get("data"), "Formation eligibility checked successfully")
        else:
            return ConvexResponse.error_response(response.get("error", "Unknown error occurred"))
            
    except Exception as e:
        return ConvexResponse.error_response(f"Failed to check formation eligibility: {str(e)}")

async def start_formation(user_id: str, data: dict) -> ConvexResponse:
    """
    Start a new formation run.
    """
    try:
        response = await mutate_formation_data(
            operation="start",
            user_id=user_id,
            data=data
        )
        
        if response.get("success", False):
            return ConvexResponse.success_response(response.get("data"), "Formation started successfully")
        else:
            return ConvexResponse.error_response(response.get("error", "Unknown error occurred"))
            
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
        
        if response.get("success", False):
            return ConvexResponse.success_response(response.get("data"), "Formation completed successfully")
        else:
            return ConvexResponse.error_response(response.get("error", "Unknown error occurred"))
            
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
        
        if response.get("success", False):
            return ConvexResponse.success_response(response.get("data"), "Formation marked as failed")
        else:
            return ConvexResponse.error_response(response.get("error", "Unknown error occurred"))
            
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
        
        if response.get("success", False):
            return ConvexResponse.success_response(response.get("data"), "Formation cancelled successfully")
        else:
            return ConvexResponse.error_response(response.get("error", "Unknown error occurred"))
            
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
        
        if response.get("success", False):
            return ConvexResponse.success_response(response.get("data"), "Old formations cleaned up successfully")
        else:
            return ConvexResponse.error_response(response.get("error", "Unknown error occurred"))
            
    except Exception as e:
        return ConvexResponse.error_response(f"Failed to cleanup old formations: {str(e)}")
