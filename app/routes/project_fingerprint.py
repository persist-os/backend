"""
Project Fingerprint API Routes.

Handles HTTP endpoints for project fingerprint generation and management.
"""

import logging
from typing import Dict, Any, Optional, List
from datetime import datetime
from fastapi import APIRouter, HTTPException, Depends, Request
from pydantic import BaseModel, Field

from app.agents.project_fingerprint.runner import generate_project_fingerprint
from app.auth.api_keys.jwt_utils import validate_firebase_jwt
from app.convex_toolkit.api.project_fingerprint_convex import (
    create_fingerprint as convex_create_fingerprint,
    get_fingerprint as convex_get_fingerprint
)


logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/project-fingerprint", tags=["project-fingerprint"])


# Authentication dependency
async def verify_firebase_token(request: Request) -> str:
    """Extract and verify Firebase token from request."""
    auth_header = request.headers.get("Authorization", "")
    if not auth_header.startswith("Bearer "):
        raise HTTPException(
            status_code=401,
            detail="Missing or invalid Authorization header. Bearer token required."
        )
    
    token = auth_header.split(" ", 1)[1]
    
    # Use the validate_firebase_jwt function
    is_valid, user_id = await validate_firebase_jwt(token)
    
    if not is_valid or not user_id:
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired token"
        )
            
    return user_id


class ConversationMessage(BaseModel):
    """Represents a single message in a conversation."""
    role: str = Field(..., description="Role of the message sender (user, assistant, system)")
    content: str = Field(..., description="Content of the message")
    timestamp: Optional[float] = Field(None, description="Timestamp of the message")


class GenerateFingerprintRequest(BaseModel):
    """Request model for generating a project fingerprint."""
    project_id: str = Field(..., description="ID of the project")
    project_name: str = Field(..., description="Name of the project")
    project_description: Optional[str] = Field(None, description="Description of the project")
    conversation_transcript: List[ConversationMessage] = Field(..., description="Conversation transcript")
    user_context: Optional[Dict[str, Any]] = Field(None, description="Additional user context")


class GenerateFingerprintResponse(BaseModel):
    """Response model for fingerprint generation."""
    success: bool = Field(..., description="Whether the generation was successful")
    fingerprint_id: Optional[str] = Field(None, description="ID of the created fingerprint")
    fingerprint_data: Optional[Dict[str, Any]] = Field(None, description="Generated fingerprint data")
    error: Optional[str] = Field(None, description="Error message if generation failed")
    metadata: Optional[Dict[str, Any]] = Field(None, description="Generation metadata")


@router.post("/generate", response_model=GenerateFingerprintResponse)
async def generate_fingerprint(
    request: GenerateFingerprintRequest,
    user_id: str = Depends(verify_firebase_token)
):
    """
    Generate a project fingerprint from conversation transcript.
    
    This endpoint analyzes a conversation transcript from a project discovery session
    and generates a comprehensive project fingerprint that captures the user's
    working style, intentions, and project characteristics.
    """
    try:
        logger.info(f"Generating fingerprint for project {request.project_id} by user {user_id}")
        
        # Validate conversation transcript
        if not request.conversation_transcript:
            raise HTTPException(
                status_code=400, 
                detail="Conversation transcript cannot be empty"
            )
        
        # Convert conversation messages to the format expected by the agent
        conversation_data = [
            {
                "role": msg.role,
                "content": msg.content,
                "timestamp": msg.timestamp
            }
            for msg in request.conversation_transcript
        ]
        
        # Debug logging
        logger.info(f"Fingerprint generation request details:")
        logger.info(f"  Project ID: {request.project_id}")
        logger.info(f"  Project Name: {request.project_name}")
        logger.info(f"  Project Description: {request.project_description}")
        logger.info(f"  Conversation Length: {len(conversation_data)}")
        logger.info(f"  User ID: {user_id}")
        logger.info(f"  First few messages: {conversation_data[:3] if conversation_data else 'No messages'}")
        
        # Prepare user context
        user_context = {
            "user_id": user_id,
            "project_id": request.project_id,
            **(request.user_context or {})
        }
        
        # Generate the fingerprint
        result = await generate_project_fingerprint(
            conversation_transcript=conversation_data,
            project_name=request.project_name,
            project_description=request.project_description,
            user_context=user_context
        )
        
        if not result["success"]:
            logger.error(f"Fingerprint generation failed: {result.get('error')}")
            return GenerateFingerprintResponse(
                success=False,
                error=result.get("error", "Unknown error occurred"),
                metadata=result.get("metadata")
            )
        
        # Update the project with the fingerprint ID
        fingerprint_id = result.get("fingerprint_id")
        if fingerprint_id:
            await _update_project_with_fingerprint(request.project_id, user_id, fingerprint_id)
        
        # Return the generated fingerprint data
        logger.info(f"Successfully generated fingerprint for project {request.project_id} with ID {fingerprint_id}")
        
        return GenerateFingerprintResponse(
            success=True,
            fingerprint_id=fingerprint_id,
            fingerprint_data=result["fingerprint"],
            metadata=result.get("metadata")
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Unexpected error in fingerprint generation: {str(e)}")
        raise HTTPException(
            status_code=500,
            detail="Internal server error during fingerprint generation"
        )


async def _save_fingerprint_to_convex(
    project_id: str,
    user_id: str,
    fingerprint_data: Dict[str, Any]
) -> str:
    """
    Save the generated fingerprint to Convex database.
    
    Args:
        project_id: ID of the project
        user_id: ID of the user
        fingerprint_data: Generated fingerprint data
        
    Returns:
        ID of the created fingerprint record
    """
    try:
        # Prepare the data for Convex insertion
        convex_data = {
            "projectId": project_id,
            "userId": user_id,
            "name": fingerprint_data["name"],
            "description": fingerprint_data.get("description"),
            
            # AI-Discovered Project Nature
            "domain": fingerprint_data["domain"],
            "complexity_level": fingerprint_data["complexity_level"],
            "collaboration_style": fingerprint_data["collaboration_style"],
            "time_horizon": fingerprint_data["time_horizon"],
            
            # AI-Generated Project Archetype
            "primary_pattern": fingerprint_data["primary_pattern"],
            "working_style": fingerprint_data["working_style"],
            "decision_making": fingerprint_data["decision_making"],
            "energy_patterns": fingerprint_data["energy_patterns"],
            
            # Intentions
            "core_intention": fingerprint_data["core_intention"],
            "success_vision": fingerprint_data["success_vision"],
            "value_creation": fingerprint_data["value_creation"],
            "personal_growth": fingerprint_data["personal_growth"],
            
            # Dynamic Timeline
            "natural_rhythm": fingerprint_data["natural_rhythm"],
            "key_phases": fingerprint_data["key_phases"],
            "flexibility_preference": fingerprint_data["flexibility_preference"],
            
            # Output Desires
            "tangible_deliverables": fingerprint_data["tangible_deliverables"],
            "intangible_benefits": fingerprint_data["intangible_benefits"],
            "measurement_approach": fingerprint_data["measurement_approach"],
            "sharing_intention": fingerprint_data["sharing_intention"],
            
            # Interface Preferences
            "cognitive_load_preference": fingerprint_data["cognitive_load_preference"],
            "information_density": fingerprint_data["information_density"],
            "motivation_style": fingerprint_data["motivation_style"],
            "feedback_frequency": fingerprint_data["feedback_frequency"],
            
            # Evolution Intelligence
            "learning_sensitivity": fingerprint_data["learning_sensitivity"],
            "change_triggers": fingerprint_data["change_triggers"],
            "stability_zones": fingerprint_data["stability_zones"],
            "growth_edges": fingerprint_data["growth_edges"],
            
            # AI Agent Coordination
            "morning_persona": fingerprint_data["morning_persona"],
            "evening_persona": fingerprint_data["evening_persona"],
            "event_triggers": fingerprint_data["event_triggers"],
            
            # AI Prompt Generation
            "base_personality": fingerprint_data["base_personality"],
            "project_voice": fingerprint_data["project_voice"],
            "question_generation_style": fingerprint_data["question_generation_style"],
            "suggestion_approach": fingerprint_data["suggestion_approach"],
            "clarification_method": fingerprint_data["clarification_method"],
            
            # Dynamic Intelligence Fields
            "dynamic_dimensions": fingerprint_data["dynamic_dimensions"],
            
            # Contextual Awareness
            "user_constraints": fingerprint_data["user_constraints"],
            "external_dependencies": fingerprint_data["external_dependencies"],
            "support_systems": fingerprint_data["support_systems"],
            "potential_obstacles": fingerprint_data["potential_obstacles"],
            
            # Metadata
            "created_at": int(datetime.now().timestamp() * 1000),
            "last_evolution": int(datetime.now().timestamp() * 1000),
            "intelligence_version": "1.0.0",
            "status": "active"
        }
        
        # Call the real Convex mutation to create the fingerprint
        result = await convex_create_fingerprint(
            project_id=project_id,
            user_id=user_id,
            fingerprint_data=convex_data
        )
        
        if result.get("success"):
            fingerprint_id = result.get("fingerprint_id")
            logger.info(f"Successfully created fingerprint {fingerprint_id} in Convex")
            return fingerprint_id
        else:
            error_msg = result.get("error", "Unknown error from Convex")
            logger.error(f"Failed to create fingerprint in Convex: {error_msg}")
            raise Exception(f"Failed to save fingerprint to Convex: {error_msg}")
        
    except Exception as e:
        logger.error(f"Failed to save fingerprint to Convex: {str(e)}")
        raise Exception(f"Failed to save fingerprint: {str(e)}")


async def _update_project_with_fingerprint(
    project_id: str,
    user_id: str,
    fingerprint_id: str
) -> None:
    """
    Update the project with the generated fingerprint ID.
    
    Args:
        project_id: ID of the project
        user_id: ID of the user
        fingerprint_id: ID of the generated fingerprint
    """
    try:
        from app.convex_toolkit.api.projects import update_project_fingerprint_id
        
        logger.info(f"Updating project {project_id} with fingerprint ID {fingerprint_id}")
        
        # Update the project with the fingerprint ID
        result = await update_project_fingerprint_id(
            project_id=project_id,
            user_id=user_id,
            fingerprint_id=fingerprint_id
        )
        
        if result.get('success'):
            logger.info(f"Successfully updated project {project_id} with fingerprint ID {fingerprint_id}")
        else:
            logger.error(f"Failed to update project {project_id} with fingerprint ID: {result.get('error')}")
            
    except Exception as e:
        logger.error(f"Exception updating project with fingerprint: {str(e)}")
        # Don't raise the exception as the fingerprint was still created successfully


@router.get("/{fingerprint_id}")
async def get_fingerprint(
    fingerprint_id: str,
    user_id: str = Depends(verify_firebase_token)
):
    """
    Retrieve a project fingerprint by ID.
    """
    try:
        # Call the real Convex query to get the fingerprint
        result = await convex_get_fingerprint(
            fingerprint_id=fingerprint_id,
            user_id=user_id
        )
        
        if not result.get("success"):
            error_msg = result.get("error", "Unknown error from Convex")
            raise HTTPException(
                status_code=404,
                detail=error_msg
            )
        
        fingerprint = result.get("fingerprint")
        if not fingerprint:
            raise HTTPException(
                status_code=404,
                detail="Fingerprint not found"
            )
        
        logger.info(f"Successfully retrieved fingerprint: {fingerprint_id}")
        
        return {
            "success": True,
            "fingerprint": fingerprint
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to retrieve fingerprint: {str(e)}")
        raise HTTPException(
            status_code=500,
            detail="Failed to retrieve fingerprint"
        )
