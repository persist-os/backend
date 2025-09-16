"""
Response Builder Service for Persona Crystallization System.

This service handles response construction and validation logic that was previously 
duplicated across route handlers, including metadata creation, storage operations,
and response validation.

The metadata creation is flexible and aligns with the schemas generated/given to the LLMs.
"""

import logging
import traceback
from typing import Dict, Any, List, Optional
from pydantic import ValidationError as PydanticValidationError

from app.models.persona_crystallization import (
    ExtractTracesResponse, CrystallizeInsightsResponse, GetInsightsResponse,
    PersonaTrace, CrystallizedInsight, CrystallizationResult
)
from app.models.persona_crystallization_errors import ValidationError
from app.agents.persona_crystallization.utils.persona_response_helpers import (
    create_extraction_metadata, create_crystallization_metadata,
    create_user_insights_metadata, add_convex_storage_metadata,
    add_response_validation_metadata
)
from app.agents.persona_crystallization.utils.response_validation import (
    validate_extract_traces_response, validate_crystallize_insights_response,
    validate_get_insights_response
)
from app.convex_toolkit.api.persona_crystallization_convex import (
    store_crystallized_insights
)

logger = logging.getLogger(__name__)


class PersonaCrystallizationResponseBuilder:
    """Service for building and validating persona crystallization responses."""
    
    def __init__(self):
        self.logger = logging.getLogger(f"{__name__}.{self.__class__.__name__}")
    
    def build_extract_traces_response(
        self,
        extracted_traces: List[PersonaTrace],
        messages: List[Dict[str, Any]],
        session_id: str,
        processing_time_ms: int,
        request_id: str
    ) -> ExtractTracesResponse:
        """
        Build and validate extract traces response.
        
        Args:
            extracted_traces: List of extracted traces
            messages: Original conversation messages
            session_id: Session identifier
            processing_time_ms: Processing time in milliseconds
            request_id: Unique request identifier
            
        Returns:
            Validated ExtractTracesResponse
        """
        try:
            # Create extraction metadata
            extraction_metadata = create_extraction_metadata(
                messages, extracted_traces, session_id, request_id
            )
            
            # Create response
            response = ExtractTracesResponse(
                traces=extracted_traces,
                extraction_metadata=extraction_metadata,
                processing_time_ms=processing_time_ms
            )
            
            # Validate response format for frontend compatibility
            self._validate_response(response, "extract_traces", extraction_metadata, request_id)
            
            return response
            
        except Exception as e:
            self.logger.error(f"[build_extract_traces_response] Request {request_id}: Error building response: {str(e)}")
            traceback.print_exc()
            raise
    
    async def build_crystallize_insights_response(
        self,
        crystallization_result: CrystallizationResult,
        trace_ids: List[str],
        processing_time_ms: int,
        user_id: str,
        request_id: str
    ) -> CrystallizeInsightsResponse:
        """
        Build and validate crystallize insights response with storage operations.
        
        Args:
            crystallization_result: Result from crystallization service
            trace_ids: Original trace IDs from request
            processing_time_ms: Processing time in milliseconds
            user_id: User identifier
            request_id: Unique request identifier
            
        Returns:
            Validated CrystallizeInsightsResponse
        """
        try:
            # Combine new and updated insights
            all_insights = crystallization_result.new_insights + crystallization_result.updated_insights
            
            # Create crystallization metadata
            crystallization_metadata = create_crystallization_metadata(
                trace_ids,
                crystallization_result.new_insights,
                crystallization_result.updated_insights,
                crystallization_result.pattern_correlations,
                crystallization_result.contradiction_analysis,
                crystallization_result.processing_metadata,
                request_id
            )
            
            # Store insights to Convex backend (non-blocking)
            storage_success, storage_error, storage_result = await self._store_insights_to_convex(
                all_insights, user_id, request_id
            )
            
            # Add Convex storage metadata
            add_convex_storage_metadata(
                crystallization_metadata, storage_success, storage_result, storage_error, bool(all_insights)
            )
            
            # Create response
            response = CrystallizeInsightsResponse(
                insights=all_insights,
                crystallization_metadata=crystallization_metadata,
                processing_time_ms=processing_time_ms
            )
            
            # Validate response format for frontend compatibility
            self._validate_response(response, "crystallize_insights", crystallization_metadata, request_id)
            
            return response
            
        except Exception as e:
            self.logger.error(f"[build_crystallize_insights_response] Request {request_id}: Error building response: {str(e)}")
            traceback.print_exc()
            raise
    
    def build_get_insights_response(
        self,
        insights: List[CrystallizedInsight],
        request_id: str
    ) -> GetInsightsResponse:
        """
        Build and validate get insights response.
        
        Args:
            insights: List of crystallized insights
            request_id: Unique request identifier
            
        Returns:
            Validated GetInsightsResponse
        """
        try:
            # Calculate user metadata
            user_metadata = create_user_insights_metadata(insights, request_id)
            
            # Create response
            response = GetInsightsResponse(
                insights=insights,
                user_metadata=user_metadata
            )
            
            # Validate response format for frontend compatibility
            self._validate_response(response, "get_insights", user_metadata, request_id)
            
            return response
            
        except Exception as e:
            self.logger.error(f"[build_get_insights_response] Request {request_id}: Error building response: {str(e)}")
            traceback.print_exc()
            raise
    
    def handle_pydantic_validation_error(
        self,
        error: PydanticValidationError,
        request_id: str
    ) -> ValidationError:
        """
        Convert PydanticValidationError to persona crystallization ValidationError.
        
        Args:
            error: Pydantic validation error
            request_id: Unique request identifier
            
        Returns:
            ValidationError for persona crystallization system
        """
        self.logger.error(f"Request {request_id}: Pydantic validation error: {str(error)}")
        self.logger.error(f"Request {request_id}: Pydantic validation details: {error.errors()}")
        
        return ValidationError(
            detail=f"Invalid request format: {str(error)}",
            field_errors=[f"{error['loc']}: {error['msg']}" for error in error.errors()],
            request_id=request_id
        )
    
    async def _store_insights_to_convex(
        self,
        insights: List[CrystallizedInsight],
        user_id: str,
        request_id: str
    ) -> tuple[bool, Optional[str], Optional[Dict[str, Any]]]:
        """
        Store insights to Convex backend with error handling.
        
        Args:
            insights: List of insights to store
            user_id: User identifier
            request_id: Unique request identifier
            
        Returns:
            Tuple of (success, error_message, result)
        """
        if not insights:
            return True, None, {"message": "No insights to store"}
        
        try:
            # Store insights to Convex using the correct function from the convex toolkit
            storage_result = await store_crystallized_insights(
                user_id=user_id,
                insights=insights
            )

            
            if storage_result.get("success", False):
                return True, None, storage_result
            else:
                error_message = storage_result.get("message", "Unknown Convex storage error")
                self.logger.warning(f"[store_insights] Request {request_id}: Failed to store insights to Convex: {error_message}")
                self.logger.warning(f"[store_insights] Request {request_id}: WARNING - Convex storage failed but returning crystallization results")
                return False, error_message, storage_result
                
        except Exception as e:
            error_message = str(e)
            self.logger.error(f"[store_insights] Request {request_id}: Error storing insights to Convex: {error_message}")
            traceback.print_exc()
            
            # Log as warning but don't fail the request
            self.logger.warning(f"[store_insights] Request {request_id}: WARNING - Convex storage error but returning crystallization results")
            return False, error_message, None
    
    def _validate_response(
        self,
        response: Any,
        response_type: str,
        metadata: Dict[str, Any],
        request_id: str
    ) -> None:
        """
        Validate response format for frontend compatibility.
        
        Args:
            response: Response object to validate
            response_type: Type of response for logging
            metadata: Metadata dictionary to update
            request_id: Unique request identifier
        """
        try:
            # Select appropriate validation function
            if response_type == "extract_traces":
                is_valid, validation_errors = validate_extract_traces_response(response)
            elif response_type == "crystallize_insights":
                is_valid, validation_errors = validate_crystallize_insights_response(response)
            elif response_type == "get_insights":
                is_valid, validation_errors = validate_get_insights_response(response)
            else:
                self.logger.warning(f"[validate_response] Request {request_id}: Unknown response type: {response_type}")
                return
            
            # Add validation metadata
            add_response_validation_metadata(
                metadata, is_valid, validation_errors, request_id=request_id
            )
            
            if not is_valid:
                self.logger.warning(f"[{response_type}] Request {request_id}: Response validation failed: {validation_errors}")
            
        except Exception as e:
            self.logger.error(f"[{response_type}] Request {request_id}: Response validation error: {str(e)}")
            add_response_validation_metadata(
                metadata, False, validation_error=str(e), request_id=request_id
            )


# Global service instance
_response_builder = None


def get_response_builder() -> PersonaCrystallizationResponseBuilder:
    """Get singleton instance of PersonaCrystallizationResponseBuilder."""
    global _response_builder
    if _response_builder is None:
        _response_builder = PersonaCrystallizationResponseBuilder()
    return _response_builder
