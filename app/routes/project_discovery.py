"""
Project Discovery Router - Live Fingerprint Discovery System

Super clean route that handles the unified project discovery conversation
with live fingerprint updates. All business logic is delegated to agents.

This route replaces the old project discovery system with a two-agent approach:
- Discovery Agent: Conducts natural conversations 
- Extraction Agent: Extracts fingerprint fields from conversations

Minimal changes (2025-09-29):
- Hardened metadata enrichment to avoid NoneType crashes by initializing
  response.metadata when missing and safely unwrapping nested project data.
- Added optional suggest-only mode: when request includes suggest_only=true
  (read from raw body to avoid model changes), we run discovery+extraction
  but skip all Convex writes. Suggested field updates are returned inside
  response.metadata["field_updates"]. Public path and response shape unchanged.
"""

from fastapi import APIRouter, HTTPException, Request, status
from typing import Dict, Any, List, Optional
import logging

from app.models.project_discovery_models import ProjectDiscoveryRequest, ProjectDiscoveryResponse
from app.agents.project_discovery.runner import run_project_discovery
from app.convex_toolkit.api.projects import get_or_create_project_for_discovery
from app.auth.auth_service import auth_service

# For suggest-only path (no writes), reuse agents directly and suggestion helper
from app.agents.project_discovery.discovery_agent import run_discovery_conversation
from app.agents.project_discovery.extraction_agent import (
    extract_fingerprint_fields,
    filter_high_quality_updates,
)
from app.agents.project_discovery.runner import _generate_follow_up_suggestions
from app.models.project_discovery_models import DiscoveryAgentContext, ExtractionAgentContext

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

        # Detect optional suggest-only flag from raw JSON (model is strict)
        suggest_only: bool = False
        try:
            raw_body: Dict[str, Any] = await request.json()
            suggest_only = bool(raw_body.get("suggest_only", False))
        except Exception:
            suggest_only = False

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
        # Step 2: Suggest-only fast path (no Convex writes)
        if suggest_only:
            # Try to use provided project_id if present to enrich context, but do not create
            explicit_project_id: Optional[str] = None
            if discovery_request.content_context and isinstance(discovery_request.content_context, dict):
                explicit_project_id = discovery_request.content_context.get("project_id")

            # Build minimal contexts
            session_id = discovery_request.session_id or "suggest-only"
            discovery_context = DiscoveryAgentContext(
                user_id=discovery_request.user_id,
                session_id=session_id,
                project_name=discovery_request.project_name,
                project_description=discovery_request.project_description,
                current_fingerprint=None,
                is_first_message=bool(discovery_request.is_first_message),
                conversation_history=[],
            )

            ai_response = await run_discovery_conversation(
                user_id=discovery_request.user_id,
                session_id=session_id,
                user_message=discovery_request.query,
                context=discovery_context,
            )

            # Build extraction context using available info
            conversation_history = [
                {"role": "user", "content": discovery_request.query},
                {"role": "assistant", "content": ai_response},
            ]
            extraction_context = ExtractionAgentContext(
                user_id=discovery_request.user_id,
                project_id=explicit_project_id or "suggest-only",
                project_name=discovery_request.project_name,
                current_fingerprint=None,
                conversation_history=conversation_history,
                latest_exchange={
                    "user": discovery_request.query,
                    "assistant": ai_response,
                },
            )

            field_updates = await extract_fingerprint_fields(
                user_id=discovery_request.user_id,
                context=extraction_context,
            )
            high_quality_updates = filter_high_quality_updates(field_updates)
            suggestions = await _generate_follow_up_suggestions(
                None, 
                field_updates, 
                discovery_request.user_id, 
                session_id, 
                conversation_history
            )

            response = ProjectDiscoveryResponse(
                response=ai_response,
                status="success",
                session_id=session_id,
                user_message=discovery_request.query,
                suggestions=suggestions,
                metadata={
                    "suggest_only": True,
                    "project_id": explicit_project_id,
                    "field_updates": [
                        {
                            "field": fu.field,
                            "value": fu.value,
                            "confidence": fu.confidence,
                            "reasoning": fu.reasoning,
                        }
                        for fu in high_quality_updates
                    ],
                    "total_extractions": len(field_updates),
                    "field_updates_suggested": len(high_quality_updates),
                },
            )

            logger.info("[project_discovery_conversation] Suggest-only mode completed (no writes)")
            return response

        # Step 2 (normal mode): Get or create real Convex project
        project_result = await _get_or_create_project(discovery_request)
        if not project_result or not project_result.get('success'):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Failed to get/create project: {project_result.get('error') if isinstance(project_result, dict) else 'Unknown error'}"
            )

        project_data = project_result.get('data') or {}
        project_id = project_data.get('project_id') or ""
        if not project_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Project ID missing from get/create response"
            )

        logger.info(f"[project_discovery_conversation] Using project: {project_id} (created: {project_data.get('created', False)})")

        # Step 3: Delegate ALL business logic to the agent runner
        response = await run_project_discovery(
            request=discovery_request,
            project_id=project_id
        )

        # Step 4: Add project metadata to response (hardened)
        if response.metadata is None or not isinstance(response.metadata, dict):
            response.metadata = {}
        project_obj = project_data.get('project') or {}
        project_name = project_obj.get('name') if isinstance(project_obj, dict) else None
        response.metadata.update({
            "project_id": project_id,
            "project_created": bool(project_data.get('created', False)),
            "project_name": project_name or 'Unknown',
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