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

# No direct agent imports needed - runner handles all orchestration including suggest-only mode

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
        # Step 2: Get or create project (or use dummy for suggest-only mode)
        project_id: str
        
        if suggest_only:
            # In suggest-only mode, try to use provided project_id but don't create one
            if discovery_request.content_context and isinstance(discovery_request.content_context, dict):
                project_id = discovery_request.content_context.get("project_id") or "suggest-only-mode"
            else:
                project_id = "suggest-only-mode"
            logger.info(f"[project_discovery_conversation] Suggest-only mode using project_id: {project_id}")
        else:
            # Normal mode: Get or create real Convex project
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

        # Step 3: Delegate ALL business logic to the agent runner (handles both normal and suggest-only modes)
        response = await run_project_discovery(
            request=discovery_request,
            project_id=project_id,
            suggest_only=suggest_only
        )

        # Step 4: Add project metadata to response (hardened)
        if response.metadata is None or not isinstance(response.metadata, dict):
            response.metadata = {}
        
        if not suggest_only:
            # Only add project metadata in normal mode (suggest-only mode doesn't have project_data)
            project_obj = project_data.get('project') or {}
            project_name = project_obj.get('name') if isinstance(project_obj, dict) else None
            response.metadata.update({
                "project_id": project_id,
                "project_created": bool(project_data.get('created', False)),
                "project_name": project_name or 'Unknown',
            })
        else:
            # In suggest-only mode, just add the project_id
            response.metadata.update({
                "project_id": project_id,
                "suggest_only": True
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
    
    Extracts attached items from content_context and passes them to project creation.
    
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
        
        # Step 3: Extract attached items from content_context (if provided)
        note_ids = None
        conversation_ids = None
        cognitive_field_ids = None
        shard_ids = None
        
        if request.content_context and isinstance(request.content_context, dict):
            # Support both camelCase (from frontend) and snake_case
            note_ids = request.content_context.get("noteIds") or request.content_context.get("note_ids")
            conversation_ids = request.content_context.get("conversationIds") or request.content_context.get("conversation_ids")
            # Support cognitiveFieldIds, crystalIds (legacy), or snake_case variants
            cognitive_field_ids = (request.content_context.get("cognitiveFieldIds") or 
                                  request.content_context.get("crystalIds") or 
                                  request.content_context.get("cognitive_field_ids") or 
                                  request.content_context.get("crystal_ids"))
            shard_ids = request.content_context.get("shardIds") or request.content_context.get("shard_ids")
            
            # Log what we found
            if any([note_ids, conversation_ids, cognitive_field_ids, shard_ids]):
                logger.info(f"[_get_or_create_project] Found attached items in content_context: "
                           f"notes={len(note_ids) if note_ids else 0}, "
                           f"convs={len(conversation_ids) if conversation_ids else 0}, "
                           f"fields={len(cognitive_field_ids) if cognitive_field_ids else 0}, "
                           f"shards={len(shard_ids) if shard_ids else 0}")
        
        # Step 4: Use the optimized get_or_create function with attached items
        logger.info(f"[_get_or_create_project] Getting/creating project '{project_name}' for user {request.user_id}")
        
        result = await get_or_create_project_for_discovery(
            user_id=request.user_id,
            project_name=project_name,
            project_description=request.project_description,
            note_ids=note_ids,
            conversation_ids=conversation_ids,
            cognitive_field_ids=cognitive_field_ids,
            shard_ids=shard_ids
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