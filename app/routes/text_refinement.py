"""
Text Refinement API Routes.

Provides endpoints for surgical text improvements within smart notes:
- Precision text refinement based on specific improvement types
- Context-aware editing that preserves author voice and intent
- Comprehensive validation and error handling
"""
import logging
import time
from fastapi import APIRouter, HTTPException, Request, status
from typing import Dict, Any, Optional, List
from pydantic import BaseModel, Field, ValidationError
from app.models.text_refinement import (
    RefinementRequest, 
    RefinementResponse, 
    RefinementError
)
from app.agents.smart_notes_inline.text_refinement_agent import refine_text
from app.user_persona_toolkit.cognitive_field_service import CognitiveFieldService
from app.utility.refinement_mapping import (
    get_all_refinement_types,
    get_all_note_types,
    get_available_refinement_types,
    get_refinement_metadata,
    normalize_refinement_type  # Add the new function
)

logger = logging.getLogger("text_refinement")

# Additional response models for the API
class TextRefinementApiResponse(BaseModel):
    """API response wrapper for text refinement operations."""
    success: bool = Field(..., description="Whether the refinement was successful")
    data: Optional[RefinementResponse] = Field(None, description="The refinement result data")
    error: Optional[str] = Field(None, description="Error message if refinement failed")
    metadata: Optional[Dict[str, Any]] = Field(None, description="Additional metadata about the operation")

class RefinementHealthCheck(BaseModel):
    """Health check response for refinement system."""
    status: str = Field(..., description="System status")
    supported_types: List[str] = Field(..., description="Supported refinement types")
    supported_note_types: List[str] = Field(..., description="Supported note types")
    version: str = Field(..., description="API version")

# Router setup
router = APIRouter(
    prefix="/api/v1/smart-notes",
    tags=["Text Refinement"],
    responses={404: {"description": "Not found"}},
)

# Load supported types from configuration
SUPPORTED_REFINEMENT_TYPES = get_all_refinement_types()
SUPPORTED_NOTE_TYPES = get_all_note_types()

def get_user_id(request: Request) -> str:
    """Extract user ID from request state with proper error handling."""
    user_id = getattr(request.state, "user_id", None)
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, 
            detail="User ID not found in request state (authentication failed)"
        )
    return user_id

def validate_refinement_type(refinement_type: str) -> str:
    """Validate and normalize refinement type using mapping configuration with fallback."""
    # Use the new normalize function which handles all fallbacks
    normalized_type = normalize_refinement_type(refinement_type)
    
    # Log when we're using a fallback for monitoring purposes
    if normalized_type == "unknown-refinement" and refinement_type.lower().strip() != "unknown-refinement":
        logger.info(f"Using fallback refinement for unknown type: '{refinement_type}' -> '{normalized_type}'")
    
    return normalized_type

def validate_note_type(note_type: str) -> str:
    """Validate and normalize note type using mapping configuration."""
    normalized_type = note_type.lower().strip()
    if normalized_type not in SUPPORTED_NOTE_TYPES:
        logger.warning(f"Unknown note type '{note_type}', defaulting to 'general'")
        return "general"
    return normalized_type

def validate_context_size(request: RefinementRequest) -> None:
    """Validate that context and selected text are within reasonable limits."""
    # Check selected text length
    if len(request.selected_text) > 10000:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Selected text too long (max 10,000 characters)"
        )
    
    if len(request.selected_text.strip()) == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Selected text cannot be empty"
        )
    
    # Check context size
    context = request.surrounding_context
    if len(context.before_text) > 5000 or len(context.after_text) > 5000:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Context text too long (max 5,000 characters per section)"
        )
    
    # Validate selection position
    pos = context.selection_position
    if pos.start_paragraph < 0 or pos.end_paragraph < pos.start_paragraph:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid selection position: start must be >= 0 and end >= start"
        )
    
    if pos.start_paragraph >= pos.paragraph_total or pos.end_paragraph >= pos.paragraph_total:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Selection position exceeds total paragraph count"
        )

@router.get("/refine-text/health", response_model=RefinementHealthCheck)
async def refinement_health_check() -> RefinementHealthCheck:
    """
    Health check endpoint for the text refinement system.
    
    Returns system status and supported refinement/note types.
    """
    return RefinementHealthCheck(
        status="healthy",
        supported_types=SUPPORTED_REFINEMENT_TYPES,
        supported_note_types=SUPPORTED_NOTE_TYPES,
        version="1.0.0"
    )

@router.get("/refine-text/types", response_model=Dict[str, Any])
async def get_refinement_types() -> Dict[str, Any]:
    """
    Get all available refinement types with metadata and note-type availability.
    
    Returns comprehensive information about refinement capabilities.
    """
    return {
        "refinement_types": {
            refinement_type: get_refinement_metadata(refinement_type)
            for refinement_type in SUPPORTED_REFINEMENT_TYPES
        },
        "note_types": {
            note_type: get_available_refinement_types(note_type)
            for note_type in SUPPORTED_NOTE_TYPES
        },
        "total_refinement_types": len(SUPPORTED_REFINEMENT_TYPES),
        "total_note_types": len(SUPPORTED_NOTE_TYPES)
    }

@router.post("/refine-text", response_model=TextRefinementApiResponse)
async def refine_selected_text(
    request: Request,
    body: RefinementRequest
) -> TextRefinementApiResponse:
    """
    Refine selected text with surgical precision while preserving author voice.
    
    This endpoint performs context-aware text refinement based on specific
    improvement types (clarity, concision, tone, etc.) while maintaining
    the author's original meaning and voice.
    
    Features:
    - Surgical editing that makes minimal, targeted improvements
    - Context-aware refinement using surrounding text
    - Note-type sensitivity for appropriate tone and style
    - Comprehensive validation and quality assurance
    - Detailed change statistics for diff visualization
    """
    user_id = get_user_id(request)
    start_time = time.time()
    
    try:
        # Store original refinement type for context
        original_refinement_type = body.refinement_type
        
        # Validate and normalize request parameters
        body.refinement_type = validate_refinement_type(body.refinement_type)
        body.note_type = validate_note_type(body.note_type)
        
        # Validate context size and structure
        validate_context_size(body)
        
        logger.info(
            f"Processing refinement request for user {user_id}: "
            f"type={body.refinement_type}, note_type={body.note_type}, "
            f"intensity={body.refinement_intensity}, "
            f"text_length={len(body.selected_text)}"
        )
        
        # Fetch user context for personalization (optional enhancement)
        user_info = None
        try:
            user_info = await CognitiveFieldService.get_user_cognitive_fields_and_shards(user_id)
        except Exception as e:
            logger.warning(f"Could not fetch user info for {user_id}: {str(e)}")
        
        # Process the refinement request with original type context
        refinement_result = await refine_text(body, original_refinement_type=original_refinement_type, user_id=user_id)
        
        # Calculate processing metrics
        processing_time = time.time() - start_time
        
        logger.info(
            f"Successfully refined text for user {user_id}: "
            f"changes={refinement_result.change_count.total_changes}, "
            f"confidence={refinement_result.confidence_score:.2f}, "
            f"processing_time={processing_time:.2f}s"
        )
        
        # Prepare metadata for response
        metadata = {
            "user_id": user_id,
            "processing_time_seconds": round(processing_time, 3),
            "original_length": len(body.selected_text),
            "refined_length": len(refinement_result.refined_text),
            "refinement_type": body.refinement_type,
            "note_type": body.note_type,
            "refinement_intensity": body.refinement_intensity,
            "has_user_context": user_info is not None,
            "selection_position": {
                "start_paragraph": body.surrounding_context.selection_position.start_paragraph,
                "end_paragraph": body.surrounding_context.selection_position.end_paragraph,
                "is_full_paragraph": body.surrounding_context.selection_position.is_full_paragraph
            }
        }
        
        return TextRefinementApiResponse(
            success=True,
            data=refinement_result,
            metadata=metadata
        )
        
    except RefinementError as e:
        logger.error(
            f"Refinement error for user {user_id}: "
            f"type={e.error_type}, message={e.error_message}, "
            f"recoverable={e.recoverable}"
        )
        
        # Map refinement errors to appropriate HTTP status codes
        if e.error_type == "validation_failure":
            status_code = status.HTTP_400_BAD_REQUEST
        elif e.error_type == "agent_failure":
            status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        elif e.error_type == "parse_failure":
            status_code = status.HTTP_502_BAD_GATEWAY
        else:
            status_code = status.HTTP_500_INTERNAL_SERVER_ERROR
        
        raise HTTPException(
            status_code=status_code,
            detail={
                "error_type": e.error_type,
                "message": e.error_message,
                "recoverable": e.recoverable,
                "suggested_action": e.suggested_action
            }
        )
        
    except ValidationError as e:
        logger.error(f"Validation error for user {user_id}: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Request validation failed: {str(e)}"
        )
        
    except HTTPException:
        raise
        
    except Exception as e:
        processing_time = time.time() - start_time
        logger.error(
            f"Unexpected error in text refinement for user {user_id}: {str(e)}, "
            f"processing_time={processing_time:.2f}s",
            exc_info=True
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "error_type": "internal_error",
                "message": "An unexpected error occurred during text refinement",
                "recoverable": True,
                "suggested_action": "Please try again. If the problem persists, contact support."
            }
        )

@router.post("/refine-text/validate", response_model=Dict[str, Any])
async def validate_refinement_request(
    request: Request,
    body: RefinementRequest
) -> Dict[str, Any]:
    """
    Validate a refinement request without actually performing the refinement.
    
    Useful for frontend validation and cost estimation before processing.
    """
    user_id = get_user_id(request)
    
    try:
        # Validate and normalize request parameters
        normalized_type = validate_refinement_type(body.refinement_type)
        normalized_note_type = validate_note_type(body.note_type)
        
        # Validate context size and structure
        validate_context_size(body)
        
        # Estimate processing metrics
        estimated_processing_time = min(max(len(body.selected_text) / 1000, 0.5), 10.0)
        
        return {
            "valid": True,
            "normalized_refinement_type": normalized_type,
            "normalized_note_type": normalized_note_type,
            "estimated_processing_time_seconds": estimated_processing_time,
            "text_statistics": {
                "selected_text_length": len(body.selected_text),
                "selected_word_count": len(body.selected_text.split()),
                "before_context_length": len(body.surrounding_context.before_text),
                "after_context_length": len(body.surrounding_context.after_text),
                "total_context_length": (
                    len(body.selected_text) + 
                    len(body.surrounding_context.before_text) + 
                    len(body.surrounding_context.after_text)
                )
            },
            "refinement_config": {
                "intensity": body.refinement_intensity,
                "note_type": normalized_note_type,
                "refinement_type": normalized_type
            }
        }
        
    except HTTPException as e:
        return {
            "valid": False,
            "error": e.detail,
            "status_code": e.status_code
        }
    except Exception as e:
        logger.error(f"Error validating refinement request for user {user_id}: {str(e)}")
        return {
            "valid": False,
            "error": "Validation failed due to unexpected error",
            "details": str(e)
        } 