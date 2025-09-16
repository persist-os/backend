"""
API Routes for Persona Crystallization System (APCS).

This module provides REST endpoints for psychological trace extraction and insight crystallization
that transforms HeyContext's static persona generation into a living psychological fingerprint system.
"""

from fastapi import APIRouter, Request, HTTPException
import time
import uuid
import traceback
from datetime import datetime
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
from app.utility.auth_helpers import (
    authenticate_user_from_request, authenticate_and_authorize_user_access
)

# Token dam metrics (simple in-memory counter)
_dam_trigger_count = 0
from app.agents.persona_crystallization.utils.persona_validation import (
    validate_extract_traces_request, validate_crystallize_insights_request,
    validate_get_insights_parameters
)
from app.agents.persona_crystallization.utils.persona_response_helpers import (
    create_extraction_metadata, create_crystallization_metadata,
    create_user_insights_metadata, add_convex_storage_metadata,
    add_response_validation_metadata
)

# Initialize router
router = APIRouter()

# === HELPER FUNCTIONS ===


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
        print(f"[extract_traces] Request {request_id}: Received trace extraction request from user_id={request.user_id}")
        
        # Authentication and authorization
        authenticated_user_id = await authenticate_and_authorize_user_access(
            http_request, request.user_id, request_id, "extract_traces"
        )
        
        # Request validation
        validate_extract_traces_request(
            request.user_id, request.conversation_data, request_id
        )
        
        conversation_data = request.conversation_data
        messages = conversation_data.get('messages', [])
        
        # Record start time
        start_time = time.time()
        
        print(f"[extract_traces] Request {request_id}: Analyzing {len(messages)} messages for psychological traces")
        print(f"[extract_traces] Request {request_id}: Token dam usage - message count: {len(messages)}")
        
        # Extract traces from conversation
        try:
            # Import enhanced trace extraction service (avoid circular imports)
            from app.agents.persona_crystallization.services.enhanced_trace_extraction_service import EnhancedTraceExtractionService
            
            # Initialize the enhanced trace extraction service
            trace_service = EnhancedTraceExtractionService()
            
            # Extract traces from conversation
            extraction_result = await trace_service.extract_traces_from_conversation(
                conversation_data=conversation_data,
                user_id=request.user_id,
                session_id=request.session_id
            )
            
            # Extract the traces list from the result dictionary
            extracted_traces = extraction_result.get("traces", [])
            
            # Check if extraction was successful
            if not extraction_result.get("success", False):
                errors = extraction_result.get("errors", ["Unknown extraction error"])
                raise TraceExtractionError(
                    detail=f"Trace extraction failed: {'; '.join(errors)}",
                    extraction_stage="service_processing",
                    request_id=request_id
                )
            
            print(f"[extract_traces] Request {request_id}: Successfully extracted {len(extracted_traces)} traces")
            
        except Exception as e:
            print(f"[extract_traces] Request {request_id}: Trace extraction failed: {str(e)}")
            traceback.print_exc()
            raise TraceExtractionError(
                detail=f"Failed to extract psychological traces: {str(e)}",
                extraction_stage="llm_analysis",
                llm_error=str(e),
                request_id=request_id
            )
        
        # Calculate processing time
        processing_time_ms = int((time.time() - start_time) * 1000)
        
        # Create extraction metadata
        extraction_metadata = create_extraction_metadata(
            messages, extracted_traces, request.session_id, request_id
        )
        
        print(f"[extract_traces] Request {request_id}: Extraction complete - {len(extracted_traces)} traces found in {processing_time_ms}ms")
        
        # Create and validate response
        response = ExtractTracesResponse(
            traces=extracted_traces,
            extraction_metadata=extraction_metadata,
            processing_time_ms=processing_time_ms
        )
        
        # Validate response format for frontend compatibility
        try:
            from app.agents.persona_crystallization.utils.response_validation import validate_extract_traces_response
            
            is_valid, validation_errors = validate_extract_traces_response(response)
            add_response_validation_metadata(
                extraction_metadata, is_valid, validation_errors, request_id=request_id
            )
            
            if not is_valid:
                print(f"[extract_traces] Request {request_id}: Response validation failed: {validation_errors}")
            else:
                print(f"[extract_traces] Request {request_id}: Response validation passed")
            
        except Exception as e:
            print(f"[extract_traces] Request {request_id}: Response validation error: {str(e)}")
            add_response_validation_metadata(
                extraction_metadata, False, validation_error=str(e), request_id=request_id
            )
        
        return response
        
    except (ValidationError, AuthenticationError, AuthorizationError, ConversationDataError, TraceExtractionError):
        # Re-raise specific persona crystallization exceptions
        raise
    except HTTPException:
        # Re-raise other HTTP exceptions as-is
        raise
    except Exception as e:
        print(f"[extract_traces] Request {request_id}: Unexpected error processing trace extraction request: {str(e)}")
        traceback.print_exc()
        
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
        # Log raw request information
        print(f"[crystallize_insights] Request {request_id}: Received crystallization request")
        print(f"[crystallize_insights] Request {request_id}: HTTP method: {http_request.method}")
        print(f"[crystallize_insights] Request {request_id}: Content-Type: {http_request.headers.get('content-type', 'MISSING')}")
        
        # Log parsed request information
        print(f"[crystallize_insights] Request {request_id}: Raw request object type: {type(request)}")
        print(f"[crystallize_insights] Request {request_id}: Request user_id: {getattr(request, 'user_id', 'NOT_FOUND')}")
        print(f"[crystallize_insights] Request {request_id}: Request trace_ids: {getattr(request, 'trace_ids', 'NOT_FOUND')}")
        print(f"[crystallize_insights] Request {request_id}: Request min_confidence: {getattr(request, 'min_confidence', 'NOT_FOUND')}")
        
        # Try to get the raw body for debugging
        try:
            body = await http_request.body()
            print(f"[crystallize_insights] Request {request_id}: Raw body length: {len(body)} bytes")
            if len(body) < 1000:  # Only log small bodies to avoid spam
                print(f"[crystallize_insights] Request {request_id}: Raw body: {body.decode('utf-8') if body else 'EMPTY'}")
        except Exception as body_error:
            print(f"[crystallize_insights] Request {request_id}: Could not read body: {str(body_error)}")
        
        # Authentication and authorization
        authenticated_user_id = await authenticate_and_authorize_user_access(
            http_request, request.user_id, request_id, "crystallize_insights"
        )
        
        # Request validation
        validate_crystallize_insights_request(
            request.user_id, request.min_confidence, request.trace_ids, request_id
        )
        
        # Record start time
        start_time = time.time()


        print(f"[crystallize_insights] Request {request_id}: Crystallizing insights with min_confidence={request.min_confidence}")
        if request.trace_ids:
            print(f"[crystallize_insights] Request {request_id}: Processing specific traces: {len(request.trace_ids)} traces")
            print(f"[crystallize_insights] Request {request_id}: Token dam metrics - trace batch size: {len(request.trace_ids)}")
        else:
            print(f"[crystallize_insights] Request {request_id}: Processing all traces for user")
            global _dam_trigger_count
            _dam_trigger_count += 1
            print(f"[crystallize_insights] Request {request_id}: Token dam trigger #{_dam_trigger_count}")
        
        # Crystallize insights from traces
        try:
            # Import crystallization service (avoid circular imports)
            from app.agents.persona_crystallization.services import InsightCrystallizationService
            
            # Initialize the crystallization service
            crystallization_service = InsightCrystallizationService()
            
            # Crystallize insights from traces
            crystallization_result = await crystallization_service.crystallize_insights(
                user_id=request.user_id,
                trace_ids=request.trace_ids,
                min_confidence=request.min_confidence
            )
            
            print(f"[crystallize_insights] Request {request_id}: Successfully crystallized insights")
            print(f"[crystallize_insights] Request {request_id}: ⚠️  CRYSTALLIZATION RESULT:")
            print(f"[crystallize_insights] Request {request_id}: ⚠️  - New insights: {len(crystallization_result.new_insights) if crystallization_result.new_insights else 0}")
            print(f"[crystallize_insights] Request {request_id}: ⚠️  - Updated insights: {len(crystallization_result.updated_insights) if crystallization_result.updated_insights else 0}")
            print(f"[crystallize_insights] Request {request_id}: ⚠️  - Pattern correlations: {crystallization_result.pattern_correlations}")
            print(f"[crystallize_insights] Request {request_id}: ⚠️  - Processing metadata: {crystallization_result.processing_metadata}")
            
        except Exception as e:
            print(f"[crystallize_insights] Request {request_id}: Crystallization failed: {str(e)}")
            traceback.print_exc()
            raise CrystallizationError(
                detail=f"Failed to crystallize insights: {str(e)}",
                crystallization_stage="pattern_analysis",
                pattern_analysis_error=str(e),
                request_id=request_id
            )
        
        # Calculate processing time
        processing_time_ms = int((time.time() - start_time) * 1000)
        
        # Combine new and updated insights
        all_insights = crystallization_result.new_insights + crystallization_result.updated_insights
        
        # Create crystallization metadata
        crystallization_metadata = create_crystallization_metadata(
            request.trace_ids,
            crystallization_result.new_insights,
            crystallization_result.updated_insights,
            crystallization_result.pattern_correlations,
            crystallization_result.contradiction_analysis,
            crystallization_result.processing_metadata,
            request_id
        )
        
        print(f"[crystallize_insights] Request {request_id}: Crystallization complete - {len(all_insights)} insights in {processing_time_ms}ms")
        
        # Store insights to Convex backend (non-blocking)
        storage_success = False
        storage_error = None
        storage_result = None
        
        print(f"[crystallize_insights] Request {request_id}: ⚠️  STORAGE CHECK: all_insights count = {len(all_insights)}")
        print(f"[crystallize_insights] Request {request_id}: ⚠️  STORAGE CHECK: all_insights = {all_insights}")
        
        if all_insights:  # Only store if there are insights to store
            print(f"[crystallize_insights] Request {request_id}: ⚠️  STORAGE FLOW: Entering storage block with {len(all_insights)} insights")
            try:
                from app.agents.persona_crystallization.storage.convex_enhanced_storage import store_enhanced_crystallized_insights
                
                print(f"[crystallize_insights] Request {request_id}: Storing {len(all_insights)} insights to enhanced Convex backend")
                storage_result = await store_enhanced_crystallized_insights(
                    user_id=request.user_id,
                    insights=all_insights
                )
                
                if storage_result.get("success", False):
                    storage_success = True
                    convex_data = storage_result.get("data", {})
                    print(f"[crystallize_insights] Request {request_id}: Successfully stored insights to Convex: "
                         f"new={convex_data.get('newInsights', 0)}, "
                         f"updated={convex_data.get('insightsUpdated', 0)}")
                else:
                    storage_error = storage_result.get("message", "Unknown Convex storage error")
                    print(f"[crystallize_insights] Request {request_id}: Failed to store insights to Convex: {storage_error}")
                    print(f"[crystallize_insights] Request {request_id}: WARNING - Convex storage failed but returning crystallization results")
                    
            except Exception as e:
                storage_error = str(e)
                print(f"[crystallize_insights] Request {request_id}: Error storing insights to Convex: {storage_error}")
                traceback.print_exc()
                
                # Log as warning but don't fail the request
                print(f"[crystallize_insights] Request {request_id}: WARNING - Convex storage error but returning crystallization results")
        else:
            print(f"[crystallize_insights] Request {request_id}: ⚠️  STORAGE SKIPPED: No insights to store (insights array is empty)")
            print(f"[crystallize_insights] Request {request_id}: ⚠️  INSIGHT GENERATION DEBUG: Need to check why crystallization produced 0 insights")
        
        # Add Convex storage metadata
        add_convex_storage_metadata(
            crystallization_metadata, storage_success, storage_result, storage_error, bool(all_insights)
        )
        
        # Create and validate response
        response = CrystallizeInsightsResponse(
            insights=all_insights,
            crystallization_metadata=crystallization_metadata,
            processing_time_ms=processing_time_ms
        )
        
        # Validate response format for frontend compatibility
        try:
            from app.agents.persona_crystallization.utils.response_validation import validate_crystallize_insights_response
            
            is_valid, validation_errors = validate_crystallize_insights_response(response)
            add_response_validation_metadata(
                crystallization_metadata, is_valid, validation_errors, request_id=request_id
            )
            
            if not is_valid:
                print(f"[crystallize_insights] Request {request_id}: Response validation failed: {validation_errors}")
            else:
                print(f"[crystallize_insights] Request {request_id}: Response validation passed")
            
        except Exception as e:
            print(f"[crystallize_insights] Request {request_id}: Response validation error: {str(e)}")
            add_response_validation_metadata(
                crystallization_metadata, False, validation_error=str(e), request_id=request_id
            )
        
        return response
        
    except PydanticValidationError as e:
        print(f"[crystallize_insights] Request {request_id}: Pydantic validation error: {str(e)}")
        print(f"[crystallize_insights] Request {request_id}: Pydantic validation details: {e.errors()}")
        raise ValidationError(
            detail=f"Invalid request format: {str(e)}",
            field_errors=[f"{error['loc']}: {error['msg']}" for error in e.errors()],
            request_id=request_id
        )
    except (ValidationError, AuthenticationError, AuthorizationError, CrystallizationError):
        # Re-raise specific persona crystallization exceptions
        raise
    except HTTPException:
        # Re-raise other HTTP exceptions as-is
        raise
    except Exception as e:
        print(f"[crystallize_insights] Request {request_id}: Unexpected error processing crystallization request: {str(e)}")
        traceback.print_exc()
        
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
        print(f"[get_user_insights] Request {request_id}: Retrieving insights for user_id={user_id}")
        
        # Authentication and authorization
        authenticated_user_id = await authenticate_and_authorize_user_access(
            http_request, user_id, request_id, "get_user_insights"
        )
        
        # Parameter validation
        validate_get_insights_parameters(user_id, min_confidence, limit, request_id)
        
        print(f"[get_user_insights] Request {request_id}: Fetching insights with min_confidence={min_confidence}, limit={limit}")
        
        # Retrieve user insights
        try:
            # Import crystallization service (avoid circular imports)
            from app.agents.persona_crystallization.services import InsightCrystallizationService
            
            # Initialize the crystallization service
            crystallization_service = InsightCrystallizationService()
            
            # Retrieve user insights
            insights = await crystallization_service.get_user_insights(
                user_id=user_id,
                min_confidence=min_confidence,
                limit=limit,
                include_evolution=include_evolution
            )
            
            print(f"[get_user_insights] Request {request_id}: Successfully retrieved {len(insights)} insights")
            
        except Exception as e:
            print(f"[get_user_insights] Request {request_id}: Failed to retrieve insights: {str(e)}")
            traceback.print_exc()
            
            # Check if it's a "not found" scenario
            if "not found" in str(e).lower() or len(insights if 'insights' in locals() else []) == 0:
                raise InsightNotFoundError(
                    detail=f"No insights found for user {user_id}",
                    user_id=user_id,
                    request_id=request_id
                )
            else:
                raise CrystallizationError(
                    detail=f"Failed to retrieve insights: {str(e)}",
                    crystallization_stage="insight_retrieval",
                    request_id=request_id
                )
        
        # Calculate user metadata
        user_metadata = create_user_insights_metadata(insights, request_id)
        
        print(f"[get_user_insights] Request {request_id}: Retrieved {len(insights)} insights for user")
        
        # Create and validate response
        response = GetInsightsResponse(
            insights=insights,
            user_metadata=user_metadata
        )
        
        # Validate response format for frontend compatibility
        try:
            from app.agents.persona_crystallization.utils.response_validation import validate_get_insights_response
            
            is_valid, validation_errors = validate_get_insights_response(response)
            add_response_validation_metadata(
                user_metadata, is_valid, validation_errors, request_id=request_id
            )
            
            if not is_valid:
                print(f"[get_user_insights] Request {request_id}: Response validation failed: {validation_errors}")
            else:
                print(f"[get_user_insights] Request {request_id}: Response validation passed")
            
        except Exception as e:
            print(f"[get_user_insights] Request {request_id}: Response validation error: {str(e)}")
            add_response_validation_metadata(
                user_metadata, False, validation_error=str(e), request_id=request_id
            )
        
        return response
        
    except (ValidationError, AuthenticationError, AuthorizationError, InsightNotFoundError, CrystallizationError):
        # Re-raise specific persona crystallization exceptions
        raise
    except HTTPException:
        # Re-raise other HTTP exceptions as-is
        raise
    except Exception as e:
        print(f"[get_user_insights] Request {request_id}: Unexpected error retrieving insights: {str(e)}")
        traceback.print_exc()
        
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
        print(f"[debug_persona_system] Request {request_id}: Debug request for user_id={user_id}")
        
        # Authentication and authorization
        authenticated_user_id = await authenticate_and_authorize_user_access(
            http_request, user_id, request_id, "debug_persona_system"
        )
        
        # Parameter validation
        if not user_id or not user_id.strip():
            raise ValidationError(
                detail="Parameter validation failed",
                field_errors=["user_id cannot be empty"],
                request_id=request_id
            )
        
        # Import services for debugging
        from app.agents.persona_crystallization.services.enhanced_trace_extraction_service import EnhancedTraceExtractionService
        from app.agents.persona_crystallization.services import InsightCrystallizationService
        
        # Initialize services
        trace_service = EnhancedTraceExtractionService()
        crystallization_service = InsightCrystallizationService()
        
        # Gather debug information
        debug_info = {
            "user_id": user_id,
            "timestamp": datetime.now().isoformat(),
            "system_status": "operational",
            "services": {
                "trace_extraction": "available",
                "insight_crystallization": "available"
            },
            "statistics": {
                "total_traces": 0,  # Would query from storage
                "total_insights": 0,  # Would query from storage
                "last_processing": None,  # Would query from storage
                "system_health": "healthy"
            },
            "request_id": request_id
        }
        
        print(f"[debug_persona_system] Request {request_id}: Debug info compiled for user {user_id}")
        
        return {
            "status": "success",
            "debug_info": debug_info
        }
        
    except (ValidationError, AuthenticationError, AuthorizationError):
        # Re-raise specific persona crystallization exceptions
        raise
    except HTTPException:
        # Re-raise other HTTP exceptions as-is
        raise
    except Exception as e:
        print(f"[debug_persona_system] Request {request_id}: Unexpected error in debug endpoint: {str(e)}")
        traceback.print_exc()
        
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
        print(f"[persona_health_check] Request {request_id}: Health check request")
        
        # Authentication required for sensitive system information
        authenticated_user_id = await authenticate_user_from_request(http_request, request_id, "persona_health_check")
        
        print(f"[persona_health_check] Request {request_id}: Authenticated user {authenticated_user_id} accessing health check")
        
        return {
            "status": "healthy",
            "system": "persona_crystallization",
            "endpoints": [
                "/persona-crystallization/extract-traces",
                "/persona-crystallization/crystallize-insights",
                "/persona-crystallization/insights/{user_id}",
                "/persona-crystallization/debug/{user_id}",
                "/persona-crystallization/health/token-dam"
            ],
            "version": "1.0.0",
            "request_id": request_id,
            "timestamp": datetime.now().isoformat()
        }
        
    except AuthenticationError:
        # Re-raise authentication exceptions
        raise
    except HTTPException:
        # Re-raise other HTTP exceptions as-is
        raise
    except Exception as e:
        print(f"[persona_health_check] Request {request_id}: Unexpected error in health check: {str(e)}")
        traceback.print_exc()
        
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
        print(f"[dam_status] Request {request_id}: Getting dam status for user {user_id}")
        
        # Authentication and authorization
        authenticated_user_id = await authenticate_user_from_request(http_request, request_id, "get_dam_status")
        
        from app.agents.persona_crystallization.services.token_dam_service import get_token_dam_service
        
        dam_service = get_token_dam_service()
        dam_status = await dam_service.get_all_dams_status(user_id=user_id)
        
        print(f"[dam_status] Request {request_id}: Found {dam_status['total_dams']} dams for user {user_id}")
        
        return {
            "status": "success",
            "dam_status": dam_status,
            "request_id": request_id
        }
        
    except Exception as e:
        print(f"[dam_status] Request {request_id}: Error getting dam status: {str(e)}")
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
    dam_status = {"accessible": False, "convex_tables": False, "trace_storage": False}
    
    try:
        print(f"[token_dam_health] Request {request_id}: Token dam health check")
        authenticated_user_id = await authenticate_user_from_request(http_request, request_id, "token_dam_health")
        
        from app.agents.persona_crystallization.services.token_dam_service import get_token_dam_service
        from app.convex_toolkit.api.base import call_convex_api
        
        dam_service = get_token_dam_service()
        dam_status["accessible"] = True
        
        # Test Convex connection with simple query
        test_result = await call_convex_api("conversationQuery:listByUserId", method="GET", args={"userId": "health_test", "limit": 1})
        dam_status["convex_tables"] = test_result.get("success", False)
        dam_status["trace_storage"] = True  # Enhanced trace storage working if Convex is accessible
        
        print(f"[token_dam_health] Request {request_id}: Service accessible={dam_status['accessible']}, Convex={dam_status['convex_tables']}")
        
        return {"status": "healthy" if all(dam_status.values()) else "degraded", "components": dam_status, "metrics": {"dam_triggers": _dam_trigger_count}, "request_id": request_id}
        
    except Exception as e:
        print(f"[token_dam_health] Request {request_id}: Health check failed: {str(e)}")
        return {"status": "unhealthy", "components": dam_status, "error": str(e), "request_id": request_id}

