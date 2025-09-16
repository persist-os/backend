"""
Request Processor Service for Persona Crystallization System.

This service handles common request processing patterns that were previously 
duplicated across route handlers, including authentication, validation, 
and business logic coordination.
"""

import time
import uuid
import logging
import traceback
from typing import Dict, Any, List, Optional, Tuple
from datetime import datetime

from app.models.persona_crystallization import (
    ExtractTracesRequest, ExtractTracesResponse,
    CrystallizeInsightsRequest, CrystallizeInsightsResponse,
    GetInsightsResponse, PersonaTrace, CrystallizedInsight
)
from app.models.persona_crystallization_errors import (
    ValidationError, AuthenticationError, AuthorizationError,
    ConversationDataError, TraceExtractionError, CrystallizationError,
    InsightNotFoundError
)
from app.utility.auth_helpers import authenticate_and_authorize_user_access, authenticate_user_from_request
from app.agents.persona_crystallization.utils.persona_validation import (
    validate_extract_traces_request, validate_crystallize_insights_request,
    validate_get_insights_parameters
)
from app.agents.persona_crystallization.services.token_dam_validation_service import get_token_dam_validation_service
from app.agents.persona_crystallization.services import InsightCrystallizationService
from app.agents.persona_crystallization.services.enhanced_trace_extraction_service import EnhancedTraceExtractionService

logger = logging.getLogger(__name__)


class PersonaCrystallizationRequestProcessor:
    """Service for processing common persona crystallization request patterns."""
    
    def __init__(self):
        self.logger = logging.getLogger(f"{__name__}.{self.__class__.__name__}")
        self.token_dam_service = get_token_dam_validation_service()
        # Initialize counters
        self._dam_trigger_count = 0
    
    async def process_extract_traces_request(
        self,
        request: ExtractTracesRequest,
        http_request: Any,
        request_id: str
    ) -> Tuple[List[PersonaTrace], str, int]:
        """
        Process trace extraction request with authentication, validation, and business logic.
        
        Args:
            request: The trace extraction request
            http_request: FastAPI request object
            request_id: Unique request identifier
            
        Returns:
            Tuple of (extracted_traces, session_id, processing_time_ms)
            
        Raises:
            Various persona crystallization exceptions on failure
        """
        try:
            # Authentication and authorization
            authenticated_user_id = await authenticate_and_authorize_user_access(
                http_request, request.user_id, request_id, "extract_traces"
            )
            
            # Request validation
            validate_extract_traces_request(
                request.user_id, request.conversation_data, request_id
            )
            
            # Token dam validation
            await self.token_dam_service.validate_user_token_limits(
                request.user_id, request_id, "extract_traces"
            )
            
            conversation_data = request.conversation_data
            messages = conversation_data.get('messages', [])
            
            # Record start time
            start_time = time.time()
            
            self.logger.info(f"[extract_traces] Request {request_id}: Token dam usage - message count: {len(messages)}")
            
            # Extract traces from conversation
            try:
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
                
            except Exception as e:
                self.logger.error(f"[extract_traces] Request {request_id}: Trace extraction failed: {str(e)}")
                traceback.print_exc()
                raise TraceExtractionError(
                    detail=f"Failed to extract psychological traces: {str(e)}",
                    extraction_stage="llm_analysis",
                    llm_error=str(e),
                    request_id=request_id
                )
            
            # Calculate processing time
            processing_time_ms = int((time.time() - start_time) * 1000)
            
            return extracted_traces, request.session_id, processing_time_ms
            
        except (ValidationError, AuthenticationError, AuthorizationError, ConversationDataError, TraceExtractionError):
            # Re-raise specific persona crystallization exceptions
            raise
        except Exception as e:
            self.logger.error(f"[extract_traces] Request {request_id}: Unexpected error processing trace extraction request: {str(e)}")
            traceback.print_exc()
            
            raise TraceExtractionError(
                detail=f"Unexpected error during trace extraction: {str(e)}",
                extraction_stage="unknown",
                request_id=request_id
            )
    
    async def process_crystallize_insights_request(
        self,
        request: CrystallizeInsightsRequest,
        http_request: Any,
        request_id: str
    ) -> Tuple[Any, int]:  # CrystallizationResult, processing_time_ms
        """
        Process insight crystallization request with authentication, validation, and business logic.
        
        Args:
            request: The crystallization request
            http_request: FastAPI request object
            request_id: Unique request identifier
            
        Returns:
            Tuple of (crystallization_result, processing_time_ms)
            
        Raises:
            Various persona crystallization exceptions on failure
        """
        try:
            # Authentication and authorization
            authenticated_user_id = await authenticate_and_authorize_user_access(
                http_request, request.user_id, request_id, "crystallize_insights"
            )
            
            # Request validation
            validate_crystallize_insights_request(
                request.user_id, request.min_confidence, request.trace_ids, request_id
            )
            
            # Token dam validation
            await self.token_dam_service.validate_user_token_limits(
                request.user_id, request_id, "crystallize_insights"
            )
            
            # Record start time
            start_time = time.time()
            
            # Log token dam metrics
            if request.trace_ids:
                self.logger.info(f"[crystallize_insights] Request {request_id}: Token dam metrics - trace batch size: {len(request.trace_ids)}")
            else:
                self._dam_trigger_count += 1
                self.logger.info(f"[crystallize_insights] Request {request_id}: Token dam trigger #{self._dam_trigger_count}")
            
            # Crystallize insights from traces
            try:
                # Initialize the crystallization service
                crystallization_service = InsightCrystallizationService()
                
                # Crystallize insights from traces
                crystallization_result = await crystallization_service.crystallize_insights(
                    user_id=request.user_id,
                    trace_ids=request.trace_ids,
                    min_confidence=request.min_confidence
                )
                
            except Exception as e:
                self.logger.error(f"[crystallize_insights] Request {request_id}: Crystallization failed: {str(e)}")
                traceback.print_exc()
                raise CrystallizationError(
                    detail=f"Failed to crystallize insights: {str(e)}",
                    crystallization_stage="pattern_analysis",
                    pattern_analysis_error=str(e),
                    request_id=request_id
                )
            
            # Calculate processing time
            processing_time_ms = int((time.time() - start_time) * 1000)
            
            return crystallization_result, processing_time_ms
            
        except (ValidationError, AuthenticationError, AuthorizationError, CrystallizationError):
            # Re-raise specific persona crystallization exceptions
            raise
        except Exception as e:
            self.logger.error(f"[crystallize_insights] Request {request_id}: Unexpected error processing crystallization request: {str(e)}")
            traceback.print_exc()
            
            raise CrystallizationError(
                detail=f"Unexpected error during insight crystallization: {str(e)}",
                crystallization_stage="unknown",
                request_id=request_id
            )
    
    async def process_get_insights_request(
        self,
        user_id: str,
        http_request: Any,
        request_id: str,
        min_confidence: float = 0.0,
        limit: int = 100,
        include_evolution: bool = False
    ) -> List[CrystallizedInsight]:
        """
        Process get insights request with authentication, validation, and business logic.
        
        Args:
            user_id: User ID to get insights for
            http_request: FastAPI request object
            request_id: Unique request identifier
            min_confidence: Minimum confidence threshold
            limit: Maximum number of insights to return
            include_evolution: Whether to include evolution history
            
        Returns:
            List of crystallized insights
            
        Raises:
            Various persona crystallization exceptions on failure
        """
        try:
            # Authentication and authorization
            authenticated_user_id = await authenticate_and_authorize_user_access(
                http_request, user_id, request_id, "get_user_insights"
            )
            
            # Parameter validation
            validate_get_insights_parameters(user_id, min_confidence, limit, request_id)
            
            # Retrieve user insights
            try:
                # Initialize the crystallization service
                crystallization_service = InsightCrystallizationService()
                
                # Retrieve user insights
                insights = await crystallization_service.get_user_insights(
                    user_id=user_id,
                    min_confidence=min_confidence,
                    limit=limit,
                    include_evolution=include_evolution
                )
                
                return insights
                
            except Exception as e:
                self.logger.error(f"[get_user_insights] Request {request_id}: Failed to retrieve insights: {str(e)}")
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
                    
        except (ValidationError, AuthenticationError, AuthorizationError, InsightNotFoundError, CrystallizationError):
            # Re-raise specific persona crystallization exceptions
            raise
        except Exception as e:
            self.logger.error(f"[get_user_insights] Request {request_id}: Unexpected error retrieving insights: {str(e)}")
            traceback.print_exc()
            
            raise CrystallizationError(
                detail=f"Unexpected error while retrieving insights: {str(e)}",
                crystallization_stage="insight_retrieval",
                request_id=request_id
            )
    
    async def process_debug_request(
        self,
        user_id: str,
        http_request: Any,
        request_id: str
    ) -> Dict[str, Any]:
        """
        Process debug request with authentication and validation.
        
        Args:
            user_id: User ID to debug
            http_request: FastAPI request object
            request_id: Unique request identifier
            
        Returns:
            Debug information dictionary
            
        Raises:
            Various persona crystallization exceptions on failure
        """
        try:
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
            
            # Initialize services for debugging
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
            
            return {
                "status": "success",
                "debug_info": debug_info
            }
            
        except (ValidationError, AuthenticationError, AuthorizationError):
            # Re-raise specific persona crystallization exceptions
            raise
        except Exception as e:
            self.logger.error(f"[debug_persona_system] Request {request_id}: Unexpected error in debug endpoint: {str(e)}")
            traceback.print_exc()
            
            raise ValidationError(
                detail=f"Unexpected error during debug operation: {str(e)}",
                field_errors=[],
                request_id=request_id
            )
    
    async def process_health_check_request(
        self,
        http_request: Any,
        request_id: str
    ) -> Dict[str, Any]:
        """
        Process health check request with authentication.
        
        Args:
            http_request: FastAPI request object
            request_id: Unique request identifier
            
        Returns:
            Health status information
            
        Raises:
            Authentication exceptions on failure
        """
        try:
            # Authentication required for sensitive system information
            authenticated_user_id = await authenticate_user_from_request(
                http_request, request_id, "persona_health_check"
            )
            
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
        except Exception as e:
            self.logger.error(f"[persona_health_check] Request {request_id}: Unexpected error in health check: {str(e)}")
            traceback.print_exc()
            
            raise AuthenticationError(
                detail=f"Unexpected error during health check: {str(e)}",
                request_id=request_id
            )
    
    @property
    def dam_trigger_count(self) -> int:
        """Get current dam trigger count."""
        return self._dam_trigger_count


# Global service instance
_request_processor = None


def get_request_processor() -> PersonaCrystallizationRequestProcessor:
    """Get singleton instance of PersonaCrystallizationRequestProcessor."""
    global _request_processor
    if _request_processor is None:
        _request_processor = PersonaCrystallizationRequestProcessor()
    return _request_processor
