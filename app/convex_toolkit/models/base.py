"""
Base models for Convex Toolkit with proper field conversion and validation.

This module provides the foundation for all Convex-related models,
handling the conversion between Python snake_case and JavaScript camelCase.
"""

from pydantic import BaseModel, Field, ConfigDict
from typing import TypeVar, Generic, Optional, Dict, Any, Union
from abc import ABC, abstractmethod
from enum import Enum
import time

T = TypeVar('T')

class ConvexModel(BaseModel):
    """
    Base model for all Convex entities with common functionality.
    
    This base class provides:
    - Automatic camelCase conversion for Convex compatibility
    - Consistent field validation
    - Proper serialization methods
    """
    
    model_config = ConfigDict(
        # No automatic conversion - use exact field names that Convex validator expects
        use_enum_values=True,  # Use actual enum values, not enum objects
        validate_assignment=True,  # Validate when fields are assigned
        populate_by_name=True  # Allow population by field name
    )

    def to_convex_payload(self) -> Dict[str, Any]:
        """
        Convert this Python object to a dictionary that Convex can understand.
        
        Returns:
            Dictionary with exact field names that Convex validator expects
        """
        return self.model_dump(by_alias=False, exclude_none=True)
    
    def to_convex_payload_with_user_id(self, user_id: str) -> Dict[str, Any]:
        """
        Convert to Convex payload WITHOUT userId in the data object.
        
        The userId should be provided as a separate parameter to the API call,
        not included in the data object itself.
        
        Args:
            user_id: The user ID (not used in payload, but kept for compatibility)
            
        Returns:
            Dictionary ready for Convex API (without userId field)
        """
        payload = self.to_convex_payload()
        # Do NOT add userId to the payload - it's provided separately to the API
        return payload


class ConvexResponse(BaseModel, Generic[T]):
    """
    Standard wrapper for all API responses.
    
    Provides consistent response format across all Convex operations:
    - success: Boolean indicating if operation succeeded
    - data: The actual response data (if successful)
    - error: Error message (if failed)
    - message: Optional human-readable message
    """
    success: bool
    data: Optional[T] = None
    error: Optional[str] = None
    message: Optional[str] = None
    
    @classmethod
    def success_response(cls, data: T, message: Optional[str] = None) -> 'ConvexResponse[T]':
        """
        Factory method to create a success response.
        
        Args:
            data: The response data
            message: Optional success message
            
        Returns:
            ConvexResponse with success=True
        """
        return cls(success=True, data=data, message=message)
    
    @classmethod
    def error_response(cls, error: str, message: Optional[str] = None) -> 'ConvexResponse[T]':
        """
        Factory method to create an error response.
        
        Args:
            error: The error message
            message: Optional additional message
            
        Returns:
            ConvexResponse with success=False
        """
        return cls(success=False, error=error, message=message)


class ConvexBaseModel(ConvexModel):
    """
    Base model for all Convex entities with common fields.
    
    All Convex entities should inherit from this to get:
    - createdAt timestamp (exact name expected by Convex validator)
    - updatedAt timestamp (exact name expected by Convex validator)
    
    Note: userId is NOT included here because it's provided as a separate parameter
    to the Convex API, not as part of the data object.
    """
    createdAt: float = Field(default_factory=time.time, description="Unix timestamp when created")
    updatedAt: float = Field(default_factory=time.time, description="Unix timestamp when last updated")
