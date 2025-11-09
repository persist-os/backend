"""
Centralized Convex Response Handler

This module provides a unified way to handle ALL Convex API responses, eliminating the 
scattered response.success, response.data, response.data.data patterns throughout the codebase.

CRITICAL: Every file that touches Convex responses should import and use this handler.
Never manually check response.success or dig into response.data directly.
"""

from typing import Any, Dict, List, Optional, Union, Type, TypeVar, Generic
from dataclasses import dataclass
import json
import logging

logger = logging.getLogger(__name__)

T = TypeVar('T')

@dataclass
class StandardConvexResponse(Generic[T]):
    """
    The ONE TRUE response format for all Convex operations.
    
    Every Convex response gets normalized to this format.
    """
    success: bool
    data: Optional[T] = None
    error: Optional[str] = None
    message: Optional[str] = None
    
    def is_success(self) -> bool:
        """Check if the response indicates success."""
        return self.success
    
    def is_error(self) -> bool:
        """Check if the response indicates an error."""
        return not self.success
    
    def get_data_or_raise(self) -> T:
        """Get data or raise an exception if the response failed."""
        if not self.success:
            raise ValueError(f"Convex operation failed: {self.error or self.message or 'Unknown error'}")
        return self.data
    
    def get_data_or_default(self, default: T) -> T:
        """Get data or return default if the response failed."""
        return self.data if self.success else default


class ConvexResponseHandler:
    """
    The universal handler for ALL Convex API responses.
    
    This class knows how to unwrap all the crazy nested response formats:
    - response.data.data
    - response.success with response.data
    - Direct list responses
    - Wrapped success/error responses
    - Empty responses
    - All the other chaos found in the codebase
    """
    
    @staticmethod
    def unwrap_convex_response(
        response: Any, 
        expected_type: Optional[Type] = None,
        context: str = "unknown"
    ) -> StandardConvexResponse:
        """
        Universal response unwrapper that handles ALL Convex response formats.
        
        Args:
            response: Raw response from Convex API (any format)
            expected_type: Optional type hint for validation
            context: Context for better error messages
            
        Returns:
            StandardConvexResponse: Normalized response object
        """
        try:
            logger.debug(f"[ConvexResponseHandler] Unwrapping {context} response: {type(response)}")
            
            # Handle None/empty responses
            if response is None:
                return StandardConvexResponse(
                    success=False,
                    error="No response received",
                    message=f"API returned no response for {context}"
                )
            
            # Handle string responses (JSON)
            if isinstance(response, str):
                try:
                    response = json.loads(response)
                except json.JSONDecodeError as e:
                    return StandardConvexResponse(
                        success=False,
                        error="Invalid JSON response",
                        message=f"Failed to parse {context} response as JSON: {str(e)}"
                    )
            
            # Handle direct list responses (common in Convex)
            if isinstance(response, list):
                return StandardConvexResponse(
                    success=True,
                    data=response,
                    message=f"Retrieved {len(response)} items for {context}"
                )
            
            # Handle ConvexResponse objects (from our own classes)
            if hasattr(response, 'success') and hasattr(response, 'data'):
                # This covers both dataclass and Pydantic versions
                success = getattr(response, 'success', False)
                data = getattr(response, 'data', None)
                error = getattr(response, 'error', None)
                message = getattr(response, 'message', None)
                
                return StandardConvexResponse(
                    success=success,
                    data=data,
                    error=error,
                    message=message
                )
            
            # Handle dictionary responses (the most complex case)
            if isinstance(response, dict):
                return ConvexResponseHandler._unwrap_dict_response(response, context)
            
            # Handle primitive responses (strings, numbers, booleans)
            if isinstance(response, (str, int, float, bool)):
                return StandardConvexResponse(
                    success=True,
                    data=response,
                    message=f"Retrieved primitive value for {context}"
                )
            
            # Fallback for unknown response types
            logger.warning(f"[ConvexResponseHandler] Unknown response type for {context}: {type(response)}")
            return StandardConvexResponse(
                success=False,
                error="Unknown response format",
                message=f"Unexpected response type for {context}: {type(response)}"
            )
            
        except Exception as e:
            logger.error(f"[ConvexResponseHandler] Error unwrapping {context} response: {str(e)}")
            return StandardConvexResponse(
                success=False,
                error="Response unwrapping failed",
                message=f"Failed to process {context} response: {str(e)}"
            )
    
    @staticmethod
    def _unwrap_dict_response(response: Dict[str, Any], context: str) -> StandardConvexResponse:
        """
        Handle the complex case of dictionary responses with various nesting patterns.
        
        This method knows about all the crazy patterns found in the codebase:
        - response.data.data
        - response.success with response.data
        - response.conversations or response.data.conversations
        - Empty successful responses
        """
        # Pattern 1: Standard success/data/error structure
        if "success" in response:
            success = response.get("success", False)
            error = response.get("error")
            message = response.get("message")
            
            if not success:
                return StandardConvexResponse(
                    success=False,
                    error=error or message or "Unknown error",
                    message=message
                )
            
            # Extract data - this is where the complexity lives
            data = ConvexResponseHandler._extract_data_from_successful_response(response, context)
            
            return StandardConvexResponse(
                success=True,
                data=data,
                message=message or f"Successfully retrieved data for {context}"
            )
        
        # Pattern 2: Check for obvious error indicators
        if response.get("error"):
            return StandardConvexResponse(
                success=False,
                error=response.get("error"),
                message=response.get("message", "Error occurred")
            )
        
        # Pattern 3: Direct data response (no success wrapper)
        # This happens when Convex returns data directly
        # 🔴 CRITICAL FIX (TASK 0.1): Extract data from response if it has a "data" key
        # This fixes the issue where Convex returns {"data": [...]} and we return the entire dict
        # instead of just the list, causing existing_artifacts to be a dict instead of a list
        extracted_data = response
        
        # Special case: Handle get_project_artifacts context to ensure we always return a list
        if context == "get_project_artifacts":
            # Try to extract list from common patterns
            if "data" in response:
                data = response["data"]
                if isinstance(data, list):
                    extracted_data = data
                elif isinstance(data, dict):
                    # Check for nested data
                    if "data" in data and isinstance(data["data"], list):
                        extracted_data = data["data"]
                    else:
                        # If data is a dict but not a list, log warning and return empty list
                        logger.warning(
                            f"[ConvexResponseHandler] get_project_artifacts: Expected list, got dict. "
                            f"Dict keys: {list(data.keys())}. Returning empty list."
                        )
                        extracted_data = []
                else:
                    # If data is not a list or dict, return empty list
                    logger.warning(
                        f"[ConvexResponseHandler] get_project_artifacts: Unexpected data type: {type(data)}. "
                        f"Returning empty list."
                    )
                    extracted_data = []
            elif isinstance(response, list):
                # Response is already a list
                extracted_data = response
            else:
                # Response is a dict without "data" key, return empty list
                logger.warning(
                    f"[ConvexResponseHandler] get_project_artifacts: Response is dict without 'data' key. "
                    f"Dict keys: {list(response.keys())}. Returning empty list."
                )
                extracted_data = []
        elif "data" in response:
            # For other contexts, extract data normally
            extracted_data = response["data"]
            # If extracted data is a dict with its own "data" key, extract that too (double nesting)
            if isinstance(extracted_data, dict) and "data" in extracted_data and not extracted_data.get("success"):
                extracted_data = extracted_data["data"]
        
        return StandardConvexResponse(
            success=True,
            data=extracted_data,
            message=f"Retrieved direct data response for {context}"
        )
    
    @staticmethod
    def _extract_data_from_successful_response(response: Dict[str, Any], context: str) -> Any:
        """
        Extract data from a successful response, handling all the crazy nesting patterns.
        
        Known patterns:
        - response.data
        - response.data.data (the dreaded double nesting)
        - response.conversations
        - response.data.conversations
        - Empty successful responses
        """
        # Special case: Handle get_user_conversations context FIRST
        if context == "get_user_conversations":
            # Try conversations field directly
            if "conversations" in response:
                logger.debug(f"[ConvexResponseHandler] Found conversations field directly for {context}")
                return response["conversations"]
            # Try data.conversations
            if "data" in response:
                data = response["data"]
                if isinstance(data, dict) and "conversations" in data:
                    logger.debug(f"[ConvexResponseHandler] Found conversations in data field for {context}")
                    return data["conversations"]
        
        # First, try the standard 'data' field
        if "data" in response:
            data = response["data"]
            
            # Check for double nesting (response.data.data)
            if isinstance(data, dict):
                # If data has its own success/data structure, unwrap it
                if data.get("success") and "data" in data:
                    logger.debug(f"[ConvexResponseHandler] Found double-nested response for {context}")
                    return data["data"]
                
                # Check for specific named fields like 'conversations'
                if context == "conversations" and "conversations" in data:
                    return data["conversations"]
            
            # Return the data as-is
            return data
        
        # Special case: Look for context-specific fields
        if context == "conversations" and "conversations" in response:
            return response["conversations"]
        
        # Special case: Handle createContentFeedback - returns { success: true, feedbackId }
        if context == "createContentFeedback" and "feedbackId" in response:
            logger.debug(f"[ConvexResponseHandler] Found feedbackId field for {context}")
            return response["feedbackId"]
        
        # Empty successful response
        if not any(key in response for key in ["data", "conversations", "crystals", "shards", "feedbackId"]):
            logger.debug(f"[ConvexResponseHandler] Empty successful response for {context}")
            return None
        
        # Fallback: Look for any reasonable data field
        for possible_data_field in ["crystals", "shards", "items", "results", "feedbackId"]:
            if possible_data_field in response:
                return response[possible_data_field]
        
        # Last resort: return the whole response as data
        logger.warning(f"[ConvexResponseHandler] No clear data field found for {context}, returning full response")
        return response


# Convenience functions for common use cases
def unwrap_convex_response(
    response: Any, 
    expected_type: Optional[Type] = None,
    context: str = "unknown"
) -> StandardConvexResponse:
    """
    Main entry point for unwrapping Convex responses.
    
    Use this function everywhere instead of manually checking response.success
    """
    return ConvexResponseHandler.unwrap_convex_response(response, expected_type, context)


def unwrap_convex_list(response: Any, context: str = "list") -> List[Any]:
    """
    Unwrap a Convex response that should contain a list.
    
    Returns empty list if the response failed or doesn't contain a list.
    """
    wrapped = unwrap_convex_response(response, List, context)
    if not wrapped.success:
        logger.warning(f"[unwrap_convex_list] Failed to get {context}: {wrapped.error}")
        return []
    
    data = wrapped.data
    if isinstance(data, list):
        return data
    elif data is None:
        return []
    else:
        logger.warning(f"[unwrap_convex_list] Expected list for {context}, got {type(data)}")
        return []


def unwrap_convex_dict(response: Any, context: str = "dict") -> Dict[str, Any]:
    """
    Unwrap a Convex response that should contain a dictionary.
    
    Returns empty dict if the response failed or doesn't contain a dict.
    """
    wrapped = unwrap_convex_response(response, Dict, context)
    if not wrapped.success:
        logger.warning(f"[unwrap_convex_dict] Failed to get {context}: {wrapped.error}")
        return {}
    
    data = wrapped.data
    if isinstance(data, dict):
        return data
    elif data is None:
        return {}
    else:
        logger.warning(f"[unwrap_convex_dict] Expected dict for {context}, got {type(data)}")
        return {}


def unwrap_convex_id(response: Any, context: str = "id") -> Optional[str]:
    """
    Unwrap a Convex response that should contain an ID string.
    
    Returns None if the response failed or doesn't contain a valid ID.
    
    Handles multiple response formats:
    - Direct string ID
    - Dictionary with 'id' or 'eventId' key
    - Nested response with 'data' containing the ID
    - Deeply nested response with multiple 'data' fields
    """
    # Log the incoming response for debugging
    logger.info(f"[unwrap_convex_id] Starting with context: {context}")
    logger.info(f"[unwrap_convex_id] Response type: {type(response).__name__}, content: {response}")
    
    # 1. Handle direct string case
    if isinstance(response, str) and len(response) >= 10:  # Basic check for ID-like strings
        logger.info(f"[unwrap_convex_id] Returning direct string ID: {response}")
        return response
    
    # 2. Handle StandardConvexResponse object
    if hasattr(response, 'data') and hasattr(response, 'success'):
        if not response.success:
            logger.warning(f"[unwrap_convex_id] Response indicates failure: {response.error}")
            return None
        logger.info(f"[unwrap_convex_id] Unwrapping StandardConvexResponse, data type: {type(response.data).__name__}")
        return unwrap_convex_id(response.data, f"{context}.data")
    
    # 3. Handle dictionary case
    if isinstance(response, dict):
        # Check for direct ID fields first
        for field in ['id', 'eventId', 'event_id', 'eventID']:
            if field in response and isinstance(response[field], str) and response[field]:
                logger.info(f"[unwrap_convex_id] Found ID in field '{field}': {response[field]}")
                return response[field]
        
        # Check nested 'data' field
        if 'data' in response:
            logger.info("[unwrap_convex_id] Found 'data' field, recursing...")
            return unwrap_convex_id(response['data'], f"{context}.data")
        
        # Check for results array with ID
        if 'results' in response and isinstance(response['results'], list) and response['results']:
            first_result = response['results'][0]
            if isinstance(first_result, dict) and 'id' in first_result:
                logger.info(f"[unwrap_convex_id] Found ID in results[0].id: {first_result['id']}")
                return first_result['id']
    
    # 4. If we have a StandardConvexResponse that wasn't caught above
    try:
        wrapped = unwrap_convex_response(response, str, context)
        if wrapped.success and wrapped.data:
            logger.info(f"[unwrap_convex_id] Successfully unwrapped response: {wrapped.data}")
            return wrapped.data
    except Exception as e:
        logger.warning(f"[unwrap_convex_id] Error during unwrap_convex_response: {e}")
    
    # 5. Last resort: check if the entire response is a valid ID
    if isinstance(response, str) and len(response) >= 10:
        logger.info(f"[unwrap_convex_id] Returning response as direct ID: {response}")
        return response
    
    # If we get here, we couldn't find an ID
    logger.warning(
        f"[unwrap_convex_id] Could not extract ID from response for {context}. "
        f"Response type: {type(response).__name__}, Content: {response}"
    )
    return None


# Migration helpers - these help transition existing code
def check_response_success(response: Any, context: str = "operation") -> bool:
    """
    MIGRATION HELPER: Check if a Convex response indicates success.
    
    Use this to replace manual response.success checks during migration.
    """
    wrapped = unwrap_convex_response(response, context=context)
    return wrapped.success


def get_response_data(response: Any, context: str = "operation") -> Any:
    """
    MIGRATION HELPER: Get data from a Convex response.
    
    Use this to replace manual response.data access during migration.
    """
    wrapped = unwrap_convex_response(response, context=context)
    return wrapped.data if wrapped.success else None


def get_response_error(response: Any, context: str = "operation") -> Optional[str]:
    """
    MIGRATION HELPER: Get error message from a Convex response.
    
    Use this to replace manual response.error access during migration.
    """
    wrapped = unwrap_convex_response(response, context=context)
    return wrapped.error if not wrapped.success else None
