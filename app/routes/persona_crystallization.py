"""
API Routes for Persona Crystallization System (APCS).

This module provides lightweight REST endpoints for psychological trace extraction and insight crystallization
that transforms HeyContext's static persona generation into a living psychological fingerprint system.

All business logic has been extracted to service classes for better maintainability.
"""

from fastapi import APIRouter, Request, HTTPException
import uuid
from pydantic import ValidationError as PydanticValidationError

from app.models.persona_crystallization import (
    ExtractTracesRequest, ExtractTracesResponse,
    CrystallizeInsightsRequest, CrystallizeInsightsResponse,
    GetInsightsResponse
)
from app.models.persona_crystallization_errors import (
    ValidationError, AuthenticationError, AuthorizationError,
    ConversationDataError, TraceExtractionError, CrystallizationError,
    InsightNotFoundError
)
from app.utility.auth_helpers import authenticate_user_from_request
from app.agents.persona_crystallization.services import (
    get_token_dam_validation_service, get_request_processor, get_response_builder
)

# Initialize router
router = APIRouter()

# Initialize services
token_dam_service = get_token_dam_validation_service()
request_processor = get_request_processor()
response_builder = get_response_builder()

# Token dam metrics (for backward compatibility)
_dam_trigger_count = 0


# === TRACE EXTRACTION ENDPOINT ===

@router.post("/persona-crystallization/extract-traces", response_model=ExtractTracesResponse)
async def extract_traces(
    request: ExtractTracesRequest,
    http_request: Request
):
    """
    Extract psychological traces from conversation data using LLM analysis.
    
    This endpoint analyzes conversation messages to identify psychological patterns,
    preferences, behaviors, and other persona-relevant insights.
    """
    request_id = str(uuid.uuid4())
    
    try:
        # Process request using service
        extracted_traces, session_id, processing_time_ms = await request_processor.process_extract_traces_request(
            request, http_request, request_id
        )
        
        # Build and return response
        return response_builder.build_extract_traces_response(
            extracted_traces=extracted_traces,
            messages=request.conversation_data.get('messages', []),
            session_id=session_id,
            processing_time_ms=processing_time_ms,
            request_id=request_id
        )
        
    except (ValidationError, AuthenticationError, AuthorizationError, ConversationDataError, TraceExtractionError):
        # Re-raise specific persona crystallization exceptions
        raise
    except HTTPException:
        # Re-raise other HTTP exceptions as-is
        raise
    except Exception as e:
        # Handle any unexpected exceptions
        raise TraceExtractionError(
            detail=f"Unexpected error during trace extraction: {str(e)}",
            extraction_stage="unknown",
            request_id=request_id
        )


# === INSIGHT CRYSTALLIZATION ENDPOINT ===

@router.post("/persona-crystallization/crystallize-insights", response_model=CrystallizeInsightsResponse)
async def crystallize_insights(
    request: CrystallizeInsightsRequest,
    http_request: Request
):
    """
    Crystallize psychological traces into stable insights through pattern recognition.
    
    This endpoint aggregates multiple traces to identify consistent patterns,
    resolve contradictions, and create stable psychological insights.
    """
    request_id = str(uuid.uuid4())
    
    try:
        # Process request using service
        crystallization_result, processing_time_ms = await request_processor.process_crystallize_insights_request(
            request, http_request, request_id
        )
        
        # Build and return response
        return await response_builder.build_crystallize_insights_response(
            crystallization_result=crystallization_result,
            trace_ids=request.trace_ids,
            processing_time_ms=processing_time_ms,
            user_id=request.user_id,
            request_id=request_id
        )
        
    except PydanticValidationError as e:
        raise response_builder.handle_pydantic_validation_error(e, request_id)
    except (ValidationError, AuthenticationError, AuthorizationError, CrystallizationError):
        # Re-raise specific persona crystallization exceptions
        raise
    except HTTPException:
        # Re-raise other HTTP exceptions as-is
        raise
    except Exception as e:
        # Handle any unexpected exceptions
        raise CrystallizationError(
            detail=f"Unexpected error during insight crystallization: {str(e)}",
            crystallization_stage="unknown",
            request_id=request_id
        )


# === GET INSIGHTS ENDPOINT ===

@router.get("/persona-crystallization/insights/{user_id}", response_model=GetInsightsResponse)
async def get_user_insights(
    user_id: str,
    http_request: Request,
    min_confidence: float = 0.0,
    limit: int = 100,
    include_evolution: bool = False
):
    """
    Retrieve crystallized insights for a specific user.
    
    This endpoint returns the user's psychological insights with optional filtering
    and evolution history.
    """
    request_id = str(uuid.uuid4())
    
    try:
        # Process request using service
        insights = await request_processor.process_get_insights_request(
            user_id, http_request, request_id, min_confidence, limit, include_evolution
        )
        
        # Build and return response
        return response_builder.build_get_insights_response(insights, request_id)
        
    except (ValidationError, AuthenticationError, AuthorizationError, InsightNotFoundError, CrystallizationError):
        # Re-raise specific persona crystallization exceptions
        raise
    except HTTPException:
        # Re-raise other HTTP exceptions as-is
        raise
    except Exception as e:
        # Handle any unexpected exceptions
        raise CrystallizationError(
            detail=f"Unexpected error while retrieving insights: {str(e)}",
            crystallization_stage="insight_retrieval",
            request_id=request_id
        )


# === DEBUG/TESTING ENDPOINT ===

@router.get("/persona-crystallization/debug/{user_id}")
async def debug_persona_system(
    user_id: str,
    http_request: Request
):
    """
    Debug endpoint to inspect the persona crystallization system state.
    
    This endpoint provides debugging information about traces, insights,
    and system performance for troubleshooting.
    """
    request_id = str(uuid.uuid4())
    
    try:
        # Process debug request using service
        return await request_processor.process_debug_request(user_id, http_request, request_id)
        
    except (ValidationError, AuthenticationError, AuthorizationError):
        # Re-raise specific persona crystallization exceptions
        raise
    except HTTPException:
        # Re-raise other HTTP exceptions as-is
        raise
    except Exception as e:
        # Handle any unexpected exceptions
        raise ValidationError(
            detail=f"Unexpected error during debug operation: {str(e)}",
            field_errors=[],
            request_id=request_id
        )


# === HEALTH CHECK ENDPOINT ===

@router.get("/persona-crystallization/health")
async def persona_health_check(http_request: Request):
    """Health check endpoint for persona crystallization system."""
    request_id = str(uuid.uuid4())
    
    try:
        # Process health check using service
        return await request_processor.process_health_check_request(http_request, request_id)
        
    except AuthenticationError:
        # Re-raise authentication exceptions
        raise
    except HTTPException:
        # Re-raise other HTTP exceptions as-is
        raise
    except Exception as e:
        # Handle any unexpected exceptions
        raise AuthenticationError(
            detail=f"Unexpected error during health check: {str(e)}",
            request_id=request_id
        )

# === TOKEN DAM STATUS ENDPOINT ===

@router.get("/persona-crystallization/dam-status/{user_id}")
async def get_user_dam_status(
    user_id: str,
    http_request: Request
):
    """Get token dam status for a specific user."""
    request_id = str(uuid.uuid4())
    
    try:
        # Authentication and authorization
        authenticated_user_id = await authenticate_user_from_request(http_request, request_id, "get_dam_status")
        
        # Use token dam service to get status
        return await token_dam_service.get_dam_status_for_user(user_id, request_id)
        
    except Exception as e:
        return {
            "status": "error", 
            "error": str(e), 
            "request_id": request_id
        }

# === TOKEN DAM HEALTH CHECK ENDPOINT ===

@router.get("/persona-crystallization/health/token-dam")
async def token_dam_health_check(http_request: Request):
    """Health check endpoint for token dam system."""
    request_id = str(uuid.uuid4())
    
    try:
        # Authentication required
        authenticated_user_id = await authenticate_user_from_request(http_request, request_id, "token_dam_health")
        
        # Use token dam service to get health status
        return await token_dam_service.get_dam_health_status(request_id)
        
    except Exception as e:
        return {
            "status": "unhealthy", 
            "components": {"accessible": False, "convex_tables": False, "trace_storage": False}, 
            "error": str(e), 
            "request_id": request_id
        }

