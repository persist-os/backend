"""
Widget Outputs Convex API
Handles widget execution outputs (notes + conversation prompts)
"""

from typing import Dict, Any, List, Optional
from .base import call_convex_api
from app.convex_toolkit.models.base import ConvexResponse
from app.convex_toolkit.convex_response_handler import unwrap_convex_response


async def query_widget_output_data(user_id: str, **kwargs) -> Dict[str, Any]:
    """
    Query widget output data from Convex.
    
    Uses generic parameterized query pattern for flexible data access.
    
    Args:
        user_id: User ID for privacy isolation
        **kwargs: Additional query parameters (filters, limit, orderBy, etc.)
    
    Returns:
        Query result from Convex
    """
    path = "api/widgetOutputs/query"
    response = await call_convex_api(
        path,
        method="POST",
        args={
            "userId": user_id,
            **kwargs
        }
    )
    return response


async def mutate_widget_output_data(operations: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Perform batch mutations on widget output data.
    
    Uses batch mutation pattern for efficient multi-operation support.
    
    Args:
        operations: List of operations to perform
            Each operation: {
                "type": "create" | "update" | "delete",
                "data": {...},  # For create/update
                "id": ...,      # For update/delete
                "outputId": ... # For delete by outputId
            }
    
    Returns:
        Batch mutation result from Convex
    """
    path = "api/widgetOutputs/mutate"
    response = await call_convex_api(
        path,
        method="POST",
        args={"operations": operations}
    )
    return response


# Convenience functions with proper error handling

async def get_widget_output_by_id(
    user_id: str,
    output_id: str
) -> ConvexResponse:
    """
    Get a specific widget output by ID.
    
    Args:
        user_id: User ID for ownership verification
        output_id: Widget output ID
    
    Returns:
        ConvexResponse with widget output data or error
    """
    try:
        response = await query_widget_output_data(
            user_id,
            filters={"outputId": output_id},
            limit=1
        )
        wrapped = unwrap_convex_response(response, context="widget_output_by_id")
        if wrapped.success:
            return ConvexResponse.success_response(wrapped.data)
        else:
            return ConvexResponse.error_response(wrapped.error)
    except Exception as e:
        return ConvexResponse.error_response(str(e))


async def get_widget_outputs_by_widget(
    user_id: str,
    widget_id: str,
    limit: int = 10
) -> ConvexResponse:
    """
    Get widget outputs for a specific widget.
    
    Args:
        user_id: User ID for ownership verification
        widget_id: Widget ID
        limit: Max number of outputs to return
    
    Returns:
        ConvexResponse with array of widget outputs or error
    """
    try:
        response = await query_widget_output_data(
            user_id,
            filters={"widgetId": widget_id},
            limit=limit,
            orderBy="desc"
        )
        wrapped = unwrap_convex_response(response, context="widget_outputs_by_widget")
        if wrapped.success:
            return ConvexResponse.success_response(wrapped.data)
        else:
            return ConvexResponse.error_response(wrapped.error)
    except Exception as e:
        return ConvexResponse.error_response(str(e))


async def get_latest_widget_output(
    user_id: str,
    widget_id: str
) -> ConvexResponse:
    """
    Get the most recent output for a widget.
    
    Args:
        user_id: User ID for ownership verification
        widget_id: Widget ID
    
    Returns:
        ConvexResponse with latest widget output or error
    """
    try:
        response = await query_widget_output_data(
            user_id,
            filters={"widgetId": widget_id},
            limit=1,
            orderBy="desc"
        )
        wrapped = unwrap_convex_response(response, context="latest_widget_output")
        if wrapped.success:
            data = wrapped.data
            # Return single item if it's an array
            if isinstance(data, list) and len(data) > 0:
                return ConvexResponse.success_response(data[0])
            return ConvexResponse.success_response(data)
        else:
            return ConvexResponse.error_response(wrapped.error)
    except Exception as e:
        return ConvexResponse.error_response(str(e))


async def create_widget_output(
    output_id: str,
    widget_id: str,
    project_id: str,
    user_id: str,
    note_id: str,
    prompts: List[Dict[str, Any]],
    opening_message: Optional[str] = None,
    execution_prompt: Optional[str] = None
) -> ConvexResponse[str]:
    """
    Create a new widget output.
    
    Args:
        output_id: Unique output ID
        widget_id: Widget ID that generated this
        project_id: Project ID
        user_id: User ID
        note_id: ID of generated note
        prompts: List of conversation prompts
        opening_message: Optional AI's first conversational message to start the dialogue
        execution_prompt: Optional user's custom prompt for widget execution
    
    Returns:
        ConvexResponse with created output ID or error
    """
    import logging
    logger = logging.getLogger(__name__)
    
    try:
        data = {
            "outputId": output_id,
            "widgetId": widget_id,
            "projectId": project_id,
            "userId": user_id,
            "noteId": note_id,
            "prompts": prompts
        }
        
        # Add optional fields if provided
        if opening_message:
            data["openingMessage"] = opening_message
        if execution_prompt:
            data["executionPrompt"] = execution_prompt
            
        response = await mutate_widget_output_data([
            {
                "type": "create",
                "data": data
            }
        ])
        
        logger.info(f"[create_widget_output] Raw response: {response}")
        
        # Use response handler to properly unwrap nested response
        wrapped = unwrap_convex_response(response, context="create_widget_output")
        
        if wrapped.success and wrapped.data:
            result = wrapped.data
            logger.info(f"[create_widget_output] Unwrapped result: {result}")
            
            if result.get("success") and result.get("successfulOperations") == 1:
                # Extract the created ID from results
                created_id = result.get("results", [{}])[0].get("id")
                logger.info(f"[create_widget_output] Created widget output with ID: {created_id}")
                return ConvexResponse.success_response(created_id or output_id)
            else:
                error_msg = result.get("results", [{}])[0].get("error", "Unknown error")
                logger.error(f"[create_widget_output] Mutation failed: {error_msg}")
                return ConvexResponse.error_response(error_msg)
        else:
            logger.error(f"[create_widget_output] Response unwrapping failed: {wrapped.error}")
            return ConvexResponse.error_response(wrapped.error or "Unknown error")
    except Exception as e:
        logger.error(f"[create_widget_output] Exception: {str(e)}")
        return ConvexResponse.error_response(str(e))


async def delete_widget_output(
    user_id: str,
    output_id: str
) -> ConvexResponse[bool]:
    """
    Delete a widget output.
    
    Args:
        user_id: User ID for ownership verification
        output_id: Output ID to delete
    
    Returns:
        ConvexResponse with success boolean or error
    """
    try:
        response = await mutate_widget_output_data([
            {
                "type": "delete",
                "outputId": output_id,
                "data": {
                    "userId": user_id
                }
            }
        ])
        
        wrapped = unwrap_convex_response(response, context="delete_widget_output")
        if wrapped.success:
            result = wrapped.data or {}
            success = result.get("success", False)
            return ConvexResponse.success_response(success)
        else:
            return ConvexResponse.error_response(wrapped.error)
    except Exception as e:
        return ConvexResponse.error_response(str(e))


async def rate_widget_output(
    user_id: str,
    output_id: str,
    rating: int,
    feedback_text: Optional[str] = None
) -> ConvexResponse[bool]:
    """
    Rate a widget output with thumbs up/down and optional feedback.
    
    Args:
        user_id: User ID for ownership verification
        output_id: Output ID to rate
        rating: 1 for thumbs up, 0 for thumbs down
        feedback_text: Optional text feedback (typically for thumbs down)
    
    Returns:
        ConvexResponse with success boolean or error
    """
    import logging
    logger = logging.getLogger(__name__)
    
    try:
        # Get the widget output by outputId first
        query_response = await query_widget_output_data(
            user_id,
            filters={"outputId": output_id},
            limit=1
        )
        
        wrapped_query = unwrap_convex_response(query_response, context="rate_widget_output_query")
        if not wrapped_query.success:
            return ConvexResponse.error_response(f"Output not found: {wrapped_query.error}")
        
        outputs = wrapped_query.data if isinstance(wrapped_query.data, list) else [wrapped_query.data]
        if not outputs or len(outputs) == 0:
            return ConvexResponse.error_response("Output not found")
        
        output = outputs[0]
        output_db_id = output.get("_id")
        
        if not output_db_id:
            return ConvexResponse.error_response("Invalid output ID")
        
        # Update with rating
        data = {
            "userId": user_id,
            "userRating": rating
        }
        if feedback_text:
            data["feedbackText"] = feedback_text
        
        response = await mutate_widget_output_data([
            {
                "type": "update",
                "id": output_db_id,
                "data": data
            }
        ])
        
        wrapped = unwrap_convex_response(response, context="rate_widget_output")
        if wrapped.success:
            result = wrapped.data or {}
            success = result.get("success", False)
            logger.info(f"[rate_widget_output] Rated output {output_id}: rating={rating}, has_feedback={bool(feedback_text)}")
            return ConvexResponse.success_response(success)
        else:
            logger.error(f"[rate_widget_output] Failed: {wrapped.error}")
            return ConvexResponse.error_response(wrapped.error)
    except Exception as e:
        logger.error(f"[rate_widget_output] Exception: {str(e)}")
        return ConvexResponse.error_response(str(e))

