"""
Cognitive Convex API - CRUD operations for cognitive fields.
This module ONLY handles Convex API calls, no business logic.
Follows the same patterns as other convex_toolkit API modules.
"""

import time
from typing import Dict, Any, Optional, List, Union
from app.convex_toolkit.api.base import call_convex_api
from app.convex_toolkit.convex_response_handler import unwrap_convex_response, StandardConvexResponse
from app.models.cognitive_field_models import CognitiveFieldCreate, CognitiveFieldUpdate
import logging

logger = logging.getLogger(__name__)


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
) -> StandardConvexResponse[str]:
    """
    Create a new cognitive field using the CognitiveFieldCreate model.
    
    Args:
        create_data: CognitiveFieldCreate model with all required field data
        
    Returns:
        StandardConvexResponse with created field ID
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
        logger.error(f"create_cognitive_field failed: {e}", exc_info=True)
        return StandardConvexResponse(
            success=False,
            error=f"Failed to create cognitive field for user {create_data.user_id} field {create_data.field_id}: {str(e)}"
        )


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
        update_data_dict = update_data.model_dump(by_alias=True, exclude_none=True)
        
        # Build args matching Convex mutation signature exactly (LAW II)
        args = {
            "operation": "update",  # REQUIRED field
            "id": field_id,         # Correct field name (camelCase in JSON)
            "updateData": update_data_dict  # Nested structure
        }
        
        response = await call_convex_api(
            path="api/cognative/mutate",
            method="POST",
            args=args,
        )
        return unwrap_convex_response(response, context="mutate_cognitive_field")
    except Exception as e:
        return {
            "success": False,
            "error": f"Failed to mutate cognitive field {field_id}: {str(e)}"
        }


async def archive_cognitive_field(
    field_id: str,
    primary_field_id: str
) -> Dict[str, Any]:
    """
    Archive a cognitive field and link it to a primary survivor.
    
    Args:
        field_id: Field to archive
        primary_field_id: Survivor field ID
    
    Returns:
        Convex mutation response
    """
    update_model = create_cognitive_field_update_model(
        archived=True,
        archived_at=time.time(),
        related_fields=[primary_field_id]
    )
    return await mutate_cognitive_field(field_id, update_model)


async def update_primary_field_relations(
    field_id: str,
    related_fields: List[str]
) -> Dict[str, Any]:
    """
    Update primary field relationships after merging.
    
    Args:
        field_id: Primary field ID
        related_fields: Fields merged into the primary field
    
    Returns:
        Convex mutation response
    """
    update_model = create_cognitive_field_update_model(
        related_fields=related_fields
    )
    return await mutate_cognitive_field(field_id, update_model)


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
        return {
            "success": False,
            "error": f"Failed to delete cognitive field {field_id}: {str(e)}"
        }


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
        return {
            "success": False,
            "error": f"Failed to query cognitive fields for user {user_id}: {str(e)}"
        }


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
# PER-CONVERSATION FUNCTIONS
# ====================

async def get_cognitive_field_by_conversation(
    conversation_id: str,
    user_id: str
) -> StandardConvexResponse[Optional[Dict[str, Any]]]:
    """
    Get cognitive field by conversation ID (1:1 relationship).
    
    Args:
        conversation_id: Conversation ID to query
        user_id: User ID for ownership validation
        
    Returns:
        StandardConvexResponse with cognitive field or None
    """
    try:
        response = await call_convex_api(
            path="api/cognative/getByConversation",
            method="POST",
            args={"conversationId": conversation_id, "userId": user_id},
        )
        return unwrap_convex_response(response, context="get_cognitive_field_by_conversation")
    except Exception as e:
        logger.error(f"get_cognitive_field_by_conversation failed: {e}", exc_info=True)
        return StandardConvexResponse(
            success=False,
            error=f"Failed to get cognitive field for conversation {conversation_id}: {str(e)}"
        )


async def update_cognitive_field_layer(
    conversation_id: str,
    user_id: str,
    layer_number: int,
    layer_data: Dict[str, Any]
) -> StandardConvexResponse[bool]:
    """
    Update a specific layer of a cognitive field.
    
    PHILOSOPHY: Update one layer at a time, not all layers.
    
    Args:
        conversation_id: Conversation ID to identify cognitive field
        user_id: User ID for ownership validation
        layer_number: Layer to update (1-5)
        layer_data: Layer-specific data
        
    Returns:
        StandardConvexResponse with success status
    """
    try:
        # Map layer number → camelCase Convex field name (for API calls)
        layer_field_map = {
            1: "coreField",
            2: "semanticMetadata",
            3: "transparencyLayer",
            4: "crossDomainLayer",
            5: "userPreferences"
        }
        
        # Map camelCase Convex field name → snake_case Python parameter name (for function calls)
        # LAW III: Proper camelCase ↔ snake_case bridge
        convex_to_python_field_map = {
            "coreField": "core_field",
            "semanticMetadata": "semantic_metadata",
            "transparencyLayer": "transparency_layer",
            "crossDomainLayer": "cross_domain_layer",
            "userPreferences": "user_preferences"
        }
        
        if layer_number not in layer_field_map:
            raise ValueError(f"Invalid layer_number: {layer_number}. Must be 1-5.")
        
        field_name_convex = layer_field_map[layer_number]  # camelCase (for Convex API)
        field_name_python = convex_to_python_field_map[field_name_convex]  # snake_case (for Python function)
        
        # Create update model with single layer using snake_case parameter name
        update_model = create_cognitive_field_update_model(
            **{field_name_python: layer_data}
        )
        
        # Get cognitive field by conversation
        field_response = await get_cognitive_field_by_conversation(conversation_id, user_id)
        if not field_response.success or not field_response.data:
            return StandardConvexResponse(
                success=False,
                error=f"Cognitive field not found for conversation {conversation_id}"
            )
        
        field_id = field_response.data.get("_id")
        if not field_id:
            return StandardConvexResponse(
                success=False,
                error="Cognitive field missing _id"
            )
        
        # Update the specific layer
        response = await mutate_cognitive_field(field_id, update_model)
        return unwrap_convex_response(response, context="update_cognitive_field_layer")
        
    except Exception as e:
        logger.error(f"update_cognitive_field_layer failed: {e}", exc_info=True)
        return StandardConvexResponse(
            success=False,
            error=f"Failed to update layer {layer_number}: {str(e)}"
        )