"""
Project Discovery Router - Live Fingerprint Discovery System

Super clean route that handles the unified project discovery conversation
with live fingerprint updates. All business logic is delegated to agents.

This route replaces the old project discovery system with a two-agent approach:
- Discovery Agent: Conducts natural conversations 
- Extraction Agent: Extracts fingerprint fields from conversations
"""

from fastapi import APIRouter, HTTPException, Request, status
from typing import Dict, Any
import logging

from app.models.project_discovery_models import ProjectDiscoveryRequest, ProjectDiscoveryResponse
from app.agents.project_discovery.runner import run_project_discovery
from app.convex_toolkit.api.projects import get_or_create_project_for_discovery
from app.auth.auth_service import auth_service

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1", tags=["Project Discovery"])

# Reuse the existing auth service
get_current_user = auth_service.authenticate_request


@router.post("/project-discovery", response_model=ProjectDiscoveryResponse)
async def project_discovery_conversation(
    request: Request,
    discovery_request: ProjectDiscoveryRequest
) -> ProjectDiscoveryResponse:
    """
    🎯 UNIFIED PROJECT DISCOVERY WITH LIVE FINGERPRINT UPDATES
    
    Conducts discovery conversations that gradually build comprehensive 
    project fingerprints through natural dialogue. Each conversation turn
    updates the fingerprint with newly discovered insights.
    
    Flow:
    1. Authenticate user
    2. Get/create real Convex project 
    3. Run discovery conversation with context
    4. Extract & apply fingerprint updates
    5. Link fingerprint to project
    6. Return response with suggestions
    
    Args:
        request: FastAPI request object
        discovery_request: Project discovery request matching frontend format
        
    Returns:
        ProjectDiscoveryResponse with AI response, suggestions, and metadata
        
    Raises:
        HTTPException: For authentication or validation errors
    """
    try:
        logger.info(f"[project_discovery_conversation] Starting discovery for user {discovery_request.user_id}")
        
        # Step 1: Authenticate user (thin layer - no business logic)
        try:
            user_data = await get_current_user(request)
            if not user_data or user_data.get("user_id") != discovery_request.user_id:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Authentication failed or user ID mismatch"
                )
        except Exception as auth_error:
            logger.error(f"[project_discovery_conversation] Auth error: {str(auth_error)}")
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authentication required"
            )
        
        # Step 2: Get or create real Convex project
        project_result = await _get_or_create_project(discovery_request)
        if not project_result.get('success'):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Failed to get/create project: {project_result.get('error')}"
            )
        
        project_data = project_result['data']
        project_id = project_data['project_id']
        
        logger.info(f"[project_discovery_conversation] Using project: {project_id} (created: {project_data.get('created', False)})")
        
        # Step 3: Delegate ALL business logic to the agent runner
        response = await run_project_discovery(
            request=discovery_request,
            project_id=project_id
        )
        
        # Step 4: Add project metadata to response
        response.metadata.update({
            "project_id": project_id,
            "project_created": project_data.get('created', False),
            "project_name": project_data.get('project', {}).get('name', 'Unknown')
        })
        
        logger.info(f"[project_discovery_conversation] Discovery completed for user {discovery_request.user_id}")
        return response
        
    except HTTPException:
        # Re-raise HTTP exceptions as-is
        raise
    except Exception as e:
        logger.error(f"[project_discovery_conversation] Unexpected error: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error during project discovery"
        )


async def _get_or_create_project(request: ProjectDiscoveryRequest) -> Dict[str, Any]:
    """
    Get or create real Convex project for discovery.
    
    This function ensures we always work with real Convex project IDs,
    never fake or generated IDs.
    
    Args:
        request: The discovery request
        
    Returns:
        Dict with success status and project data
    """
    try:
        # Step 1: Check if project ID is explicitly provided in content_context
        if request.content_context and isinstance(request.content_context, dict):
            explicit_project_id = request.content_context.get("project_id")
            if explicit_project_id:
                logger.info(f"[_get_or_create_project] Using explicit project ID: {explicit_project_id}")
                return {
                    "success": True,
                    "data": {
                        "project_id": explicit_project_id,
                        "created": False
                    }
                }
        
        # Step 2: Determine project name for get/create
        project_name = request.project_name
        if not project_name:
            # Generate a default name based on timestamp or use a generic name
            import datetime
            timestamp = datetime.datetime.now().strftime("%Y-%m-%d")
            project_name = f"Discovery Project {timestamp}"
            logger.info(f"[_get_or_create_project] Generated project name: {project_name}")
        
        # Step 3: Use the optimized get_or_create function
        logger.info(f"[_get_or_create_project] Getting/creating project '{project_name}' for user {request.user_id}")
        
        result = await get_or_create_project_for_discovery(
            user_id=request.user_id,
            project_name=project_name,
            project_description=request.project_description
        )
        
        if result.get('success'):
            logger.info(f"[_get_or_create_project] Success: {result['data']}")
            return result
        else:
            logger.error(f"[_get_or_create_project] Failed: {result.get('error')}")
            return result
            
    except Exception as e:
        logger.error(f"[_get_or_create_project] Exception: {str(e)}")
        return {
            "success": False,
            "error": f"Failed to get/create project: {str(e)}"
        }