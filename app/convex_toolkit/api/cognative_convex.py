"""
Cognitive Convex API - CRUD operations for cognitive fields.
This module ONLY handles Convex API calls, no business logic.
Follows the same patterns as other convex_toolkit API modules.
"""

from typing import Dict, Any, Optional, List, Union
from app.convex_toolkit.api.base import call_convex_api
from app.convex_toolkit.convex_response_handler import unwrap_convex_response
from app.models.cognitive_field_models import CognitiveFieldCreate, CognitiveFieldUpdate


# ====================
# CONVENIENCE FUNCTIONS
# ====================

def create_cognitive_field_model(
    user_id: str,
    field_id: str,
    source_shard_ids: List[str],
    source_stardust_ids: List[str],
    core_field: Any,
    semantic_metadata: Any,
    transparency_layer: Any,
    user_preferences: Optional[Any] = None,
    mab_arms: Optional[List[Any]] = None,
    optimization_strategy: Optional[str] = None,
) -> CognitiveFieldCreate:
    """
    Create a CognitiveFieldCreate model from individual parameters.
    
    Args:
        user_id: User ID
        field_id: Field ID
        source_shard_ids: Source shard IDs
        source_stardust_ids: Source stardust IDs
        core_field: Core field data
        semantic_metadata: Semantic metadata
        transparency_layer: Transparency layer data
        user_preferences: Optional user preferences
        mab_arms: Optional MAB arms
        optimization_strategy: Optional optimization strategy
        
    Returns:
        CognitiveFieldCreate model ready for API call
    """
    return CognitiveFieldCreate(
        user_id=user_id,
        field_id=field_id,
        source_shard_ids=source_shard_ids,
        source_stardust_ids=source_stardust_ids,
        core_field=core_field,
        semantic_metadata=semantic_metadata,
        transparency_layer=transparency_layer,
        user_preferences=user_preferences,
        mab_arms=mab_arms,
        optimization_strategy=optimization_strategy,
    )


def create_cognitive_field_update_model(
    status: Optional[str] = None,
    core_field: Optional[Any] = None,
    semantic_metadata: Optional[Any] = None,
    transparency_layer: Optional[Any] = None,
    user_preferences: Optional[Any] = None,
    mab_arms: Optional[List[Any]] = None,
    optimization_strategy: Optional[str] = None,
    related_fields: Optional[List[str]] = None,
    conflicting_fields: Optional[List[str]] = None,
    usage_count: Optional[Union[int, str]] = None,
    last_used: Optional[float] = None,
    archived: Optional[bool] = None,
    archived_at: Optional[float] = None,
) -> CognitiveFieldUpdate:
    """
    Create a CognitiveFieldUpdate model from individual parameters.
    
    Args:
        status: Optional field status
        core_field: Optional core field updates
        semantic_metadata: Optional semantic metadata updates
        transparency_layer: Optional transparency layer updates
        user_preferences: Optional user preferences updates
        mab_arms: Optional MAB arms updates
        optimization_strategy: Optional optimization strategy
        related_fields: Optional related field IDs
        conflicting_fields: Optional conflicting field IDs
        usage_count: Optional usage count (supports "INCREMENT")
        last_used: Optional last used timestamp
        archived: Optional archived status
        archived_at: Optional archived timestamp
        
    Returns:
        CognitiveFieldUpdate model ready for API call
    """
    return CognitiveFieldUpdate(
        status=status,
        core_field=core_field,
        semantic_metadata=semantic_metadata,
        transparency_layer=transparency_layer,
        user_preferences=user_preferences,
        mab_arms=mab_arms,
        optimization_strategy=optimization_strategy,
        related_fields=related_fields,
        conflicting_fields=conflicting_fields,
        usage_count=usage_count,
        last_used=last_used,
        archived=archived,
        archived_at=archived_at,
    )


# ====================
# MUTATION FUNCTIONS
# ====================

async def create_cognitive_field(
    create_data: CognitiveFieldCreate,
) -> Dict[str, Any]:
    """
    Create a new cognitive field using the CognitiveFieldCreate model.
    
    Args:
        create_data: CognitiveFieldCreate model with all required field data
        
    Returns:
        StandardConvexResponse with created field data
    """
    try:
        # Convert model to Convex-compatible dictionary
        args = create_data.model_dump(by_alias=True, exclude_none=True)
        
        response = await call_convex_api(
            path="api/cognative/create",
            method="POST",
            args=args,
        )
        return unwrap_convex_response(response, context="create_cognitive_field")
    except Exception as e:
        return {"success": False, "error": f"Failed to create cognitive field: {str(e)}"}


async def mutate_cognitive_field(
    field_id: str,
    update_data: CognitiveFieldUpdate,
) -> Dict[str, Any]:
    """
    Mutate a cognitive field using the CognitiveFieldUpdate model.
    
    Args:
        field_id: Field ID to mutate
        update_data: CognitiveFieldUpdate model with fields to update
        
    Returns:
        StandardConvexResponse with updated field data
    """
    try:
        # Convert model to Convex-compatible dictionary
        args = update_data.model_dump(by_alias=True, exclude_none=True)
        args["field_id"] = field_id
        
        response = await call_convex_api(
            path="api/cognative/mutate",
            method="POST",
            args=args,
        )
        return unwrap_convex_response(response, context="mutate_cognitive_field")
    except Exception as e:
        return {"success": False, "error": f"Failed to mutate cognitive field: {str(e)}"}


async def delete_cognitive_field(
    field_id: str,
) -> Dict[str, Any]:
    """
    Delete a cognitive field.
    
    Args:
        field_id: Field ID to delete
        
    Returns:
        StandardConvexResponse with deletion result
    """
    try:
        response = await call_convex_api(
            path="api/cognative/delete",
            method="POST",
            args={"field_id": field_id},
        )
        return unwrap_convex_response(response, context="delete_cognitive_field")
    except Exception as e:
        return {"success": False, "error": f"Failed to delete cognitive field: {str(e)}"}


# ====================
# QUERY FUNCTIONS
# ====================

async def query_cognitive_field(
    user_id: str,
    use_index: Optional[str] = None,
    index_fields: Optional[Dict[str, Any]] = None,
    filters: Optional[Dict[str, Any]] = None,
    limit: Optional[int] = None,
    order_by: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Query cognitive fields with flexible filtering.
    
    Args:
        user_id: User ID to query fields for
        use_index: Optional index to use for querying
        index_fields: Optional index field filters
        filters: Optional additional filters
        limit: Optional result limit
        order_by: Optional ordering ("asc" or "desc")
        
    Returns:
        StandardConvexResponse with field data
    """
    try:
        args = {"userId": user_id}
        
        if use_index:
            args["useIndex"] = use_index
        if index_fields:
            args["indexFields"] = index_fields
        if filters:
            args["filters"] = filters
        if limit:
            args["limit"] = limit
        if order_by:
            args["orderBy"] = order_by
        
        response = await call_convex_api(
            path="api/cognative/query",
            method="POST",
            args=args,
        )
        return unwrap_convex_response(response, context="query_cognitive_field")
    except Exception as e:
        return {"success": False, "error": f"Failed to query cognitive field: {str(e)}"}


async def get_all_cognitive_fields(
    user_id: str,
    limit: Optional[int] = None,
    order_by: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Get all cognitive fields for a user.
    
    Args:
        user_id: User ID to get fields for
        limit: Optional result limit
        order_by: Optional ordering ("asc" or "desc")
        
    Returns:
        StandardConvexResponse with list of fields
    """
    try:
        args = {"userId": user_id}
        
        if limit:
            args["limit"] = limit
        if order_by:
            args["orderBy"] = order_by
        
        response = await call_convex_api(
            path="api/cognative/getAll",
            method="POST",
            args=args,
        )
        return unwrap_convex_response(response, context="get_all_cognitive_fields")
    except Exception as e:
        return {"success": False, "error": f"Failed to get all cognitive fields: {str(e)}"}


async def count_cognitive_fields(
    user_id: str,
    filters: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Count cognitive fields for a user.
    
    Args:
        user_id: User ID to count fields for
        filters: Optional filters to apply
        
    Returns:
        StandardConvexResponse with count data
    """
    try:
        args = {"userId": user_id}
        
        if filters:
            args["filters"] = filters
        
        response = await call_convex_api(
            path="api/cognative/count",
            method="POST",
            args=args,
        )
        return unwrap_convex_response(response, context="count_cognitive_fields")
    except Exception as e:
        return {"success": False, "error": f"Failed to count cognitive fields: {str(e)}"}


async def get_cognitive_fields_needing_optimization(
    user_id: str,
    limit: Optional[int] = None,
) -> Dict[str, Any]:
    """
    Get cognitive fields that need optimization.
    
    Args:
        user_id: User ID to get fields for
        limit: Optional result limit
        
    Returns:
        StandardConvexResponse with list of fields needing optimization
    """
    try:
        args = {"userId": user_id}
        
        if limit:
            args["limit"] = limit
        
        response = await call_convex_api(
            path="api/cognative/getNeedingOptimization",
            method="POST",
            args=args,
        )
        return unwrap_convex_response(response, context="get_cognitive_fields_needing_optimization")
    except Exception as e:
        return {"success": False, "error": f"Failed to get cognitive fields needing optimization: {str(e)}"}


# ====================
# EXAMPLE USAGE FUNCTIONS
# ====================

async def example_create_cognitive_field_with_models(
    user_id: str,
    field_id: str,
    source_shard_ids: List[str],
    source_stardust_ids: List[str],
    core_field_data: Dict[str, Any],
    semantic_metadata_data: Dict[str, Any],
    transparency_layer_data: Dict[str, Any],
) -> Dict[str, Any]:
    """
    Example function showing how to create a cognitive field using the models.
    
    This demonstrates the proper pattern for using CognitiveFieldCreate model
    with the convenience function for backward compatibility.
    """
    try:
        # Create the model using convenience function
        create_model = create_cognitive_field_model(
            user_id=user_id,
            field_id=field_id,
            source_shard_ids=source_shard_ids,
            source_stardust_ids=source_stardust_ids,
            core_field=core_field_data,
            semantic_metadata=semantic_metadata_data,
            transparency_layer=transparency_layer_data,
        )
        
        # Use the model with the API function
        result = await create_cognitive_field(create_model)
        return result
        
    except Exception as e:
        return {"success": False, "error": f"Example creation failed: {str(e)}"}


async def example_update_cognitive_field_with_models(
    field_id: str,
    status: Optional[str] = None,
    usage_count: Optional[Union[int, str]] = None,
    last_used: Optional[float] = None,
) -> Dict[str, Any]:
    """
    Example function showing how to update a cognitive field using the models.
    
    This demonstrates the proper pattern for using CognitiveFieldUpdate model
    with the convenience function for backward compatibility.
    """
    try:
        # Create the update model using convenience function
        update_model = create_cognitive_field_update_model(
            status=status,
            usage_count=usage_count,
            last_used=last_used,
        )
        
        # Use the model with the API function
        result = await mutate_cognitive_field(field_id, update_model)
        return result
        
    except Exception as e:
        return {"success": False, "error": f"Example update failed: {str(e)}"}