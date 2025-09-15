"""
Specific error types for Persona Crystallization System.

This module defines custom exception classes for better error handling
and user feedback in the persona crystallization endpoints.
"""

from typing import Dict, Any, Optional, List
from fastapi import HTTPException, status


class PersonaCrystallizationException(HTTPException):
    """Base exception for persona crystallization errors"""
    
    def __init__(
        self,
        status_code: int,
        detail: str,
        error_type: str,
        error_details: Optional[Dict[str, Any]] = None,
        request_id: Optional[str] = None
    ):
        super().__init__(status_code=status_code, detail=detail)
        self.error_type = error_type
        self.error_details = error_details or {}
        self.request_id = request_id


class ValidationError(PersonaCrystallizationException):
    """Raised when request validation fails"""
    
    def __init__(
        self,
        detail: str,
        field_errors: Optional[List[str]] = None,
        request_id: Optional[str] = None
    ):
        super().__init__(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=detail,
            error_type="validation_error",
            error_details={"field_errors": field_errors or []},
            request_id=request_id
        )


class AuthenticationError(PersonaCrystallizationException):
    """Raised when authentication fails"""
    
    def __init__(
        self,
        detail: str = "Authentication failed",
        request_id: Optional[str] = None
    ):
        super().__init__(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=detail,
            error_type="authentication_error",
            request_id=request_id
        )


class AuthorizationError(PersonaCrystallizationException):
    """Raised when user is not authorized for the operation"""
    
    def __init__(
        self,
        detail: str = "You are not authorized to perform this operation",
        resource_type: Optional[str] = None,
        resource_id: Optional[str] = None,
        request_id: Optional[str] = None
    ):
        super().__init__(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=detail,
            error_type="authorization_error",
            error_details={
                "resource_type": resource_type,
                "resource_id": resource_id
            },
            request_id=request_id
        )


class ConversationDataError(PersonaCrystallizationException):
    """Raised when conversation data is invalid or malformed"""
    
    def __init__(
        self,
        detail: str,
        conversation_issues: Optional[List[str]] = None,
        request_id: Optional[str] = None
    ):
        super().__init__(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=detail,
            error_type="conversation_data_error",
            error_details={"conversation_issues": conversation_issues or []},
            request_id=request_id
        )


class TraceExtractionError(PersonaCrystallizationException):
    """Raised when trace extraction fails"""
    
    def __init__(
        self,
        detail: str,
        extraction_stage: Optional[str] = None,
        llm_error: Optional[str] = None,
        request_id: Optional[str] = None
    ):
        super().__init__(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=detail,
            error_type="trace_extraction_error",
            error_details={
                "extraction_stage": extraction_stage,
                "llm_error": llm_error
            },
            request_id=request_id
        )


class CrystallizationError(PersonaCrystallizationException):
    """Raised when insight crystallization fails"""
    
    def __init__(
        self,
        detail: str,
        crystallization_stage: Optional[str] = None,
        pattern_analysis_error: Optional[str] = None,
        request_id: Optional[str] = None
    ):
        super().__init__(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=detail,
            error_type="crystallization_error",
            error_details={
                "crystallization_stage": crystallization_stage,
                "pattern_analysis_error": pattern_analysis_error
            },
            request_id=request_id
        )


class ConvexStorageError(PersonaCrystallizationException):
    """Raised when Convex storage operations fail"""
    
    def __init__(
        self,
        detail: str,
        storage_operation: Optional[str] = None,
        convex_error: Optional[str] = None,
        request_id: Optional[str] = None
    ):
        super().__init__(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=detail,
            error_type="convex_storage_error",
            error_details={
                "storage_operation": storage_operation,
                "convex_error": convex_error
            },
            request_id=request_id
        )


class InsightNotFoundError(PersonaCrystallizationException):
    """Raised when requested insights are not found"""
    
    def __init__(
        self,
        detail: str = "Requested insights not found",
        user_id: Optional[str] = None,
        request_id: Optional[str] = None
    ):
        super().__init__(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=detail,
            error_type="insight_not_found_error",
            error_details={"user_id": user_id},
            request_id=request_id
        )


class RateLimitError(PersonaCrystallizationException):
    """Raised when rate limits are exceeded"""
    
    def __init__(
        self,
        detail: str = "Rate limit exceeded",
        retry_after: Optional[int] = None,
        request_id: Optional[str] = None
    ):
        super().__init__(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=detail,
            error_type="rate_limit_error",
            error_details={"retry_after": retry_after},
            request_id=request_id
        )


class ServiceUnavailableError(PersonaCrystallizationException):
    """Raised when external services are unavailable"""
    
    def __init__(
        self,
        detail: str = "Service temporarily unavailable",
        service_name: Optional[str] = None,
        request_id: Optional[str] = None
    ):
        super().__init__(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=detail,
            error_type="service_unavailable_error",
            error_details={"service_name": service_name},
            request_id=request_id
        )


# Helper function to create detailed error response
def create_error_response(
    exception: PersonaCrystallizationException
) -> Dict[str, Any]:
    """
    Create a structured error response from an exception.
    
    Args:
        exception: The persona crystallization exception
        
    Returns:
        Dictionary containing detailed error information
    """
    return {
        "error_type": exception.error_type,
        "error_message": exception.detail,
        "error_details": exception.error_details,
        "request_id": exception.request_id,
        "status_code": exception.status_code
    }
