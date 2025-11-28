"""
Widget API Service
Handles authentication and delegates to widget executor
"""

import logging
from typing import Dict, Any, Optional
from fastapi import HTTPException, Request

from app.auth.auth_service import auth_service
from app.agents.widget_agents.widget_executor import execute_widget
from app.convex_toolkit.api.project_widgets_convex import get_widget_by_id
from app.convex_toolkit.api.widget_outputs_convex import get_latest_widget_output
from app.convex_toolkit.api.widget_artifacts_convex import create_widget_artifacts
from app.convex_toolkit.models.base import ConvexResponse

logger = logging.getLogger(__name__)


class WidgetAPIService:
    """Service layer for widget execution API."""
    
    async def authenticate_and_authorize(
        self, 
        http_request: Request, 
        user_id: str
    ) -> str:
        """
        Authenticate request and verify user.
        
        Args:
            http_request: FastAPI request object
            user_id: User ID to verify
        
        Returns:
            Authenticated user ID
        
        Raises:
            HTTPException: If authentication fails
        """
        # Check if already authenticated by middleware
        if hasattr(http_request.state, "user_id") and http_request.state.user_id:
            authenticated_user_id = http_request.state.user_id
        else:
            authenticated_user_id = await auth_service.authenticate_request(http_request)
        
        # Verify user matches
        if authenticated_user_id != user_id:
            logger.warning(f"[WidgetAPI] Authorization failed: {authenticated_user_id} != {user_id}")
            raise HTTPException(status_code=403, detail="User not authorized")
        
        return authenticated_user_id
    
    async def run_widget(
        self,
        request: Dict[str, Any],
        http_request: Request
    ) -> Dict[str, Any]:
        """
        Execute widget and generate artifacts.
        
        Args:
            request: Widget execution request with user_id, widget_id, project_id, execution_prompt (optional)
            http_request: FastAPI request for authentication
        
        Returns:
            {
                "success": bool,
                "output_id": str,
                "artifacts": List[Dict],
                "artifact_ids": List[str],
                "artifact_count": int,
                "user_id": str
            }
        
        Raises:
            HTTPException: If validation or execution fails
        """
        # Validate required fields
        user_id = request.get("user_id")
        widget_id = request.get("widget_id")
        project_id = request.get("project_id")
        execution_prompt = request.get("execution_prompt")  # Optional custom user prompt
        
        if not user_id:
            raise HTTPException(status_code=400, detail="Missing user_id")
        if not widget_id:
            raise HTTPException(status_code=400, detail="Missing widget_id")
        if not project_id:
            raise HTTPException(status_code=400, detail="Missing project_id")
        
        # Authenticate
        authenticated_user_id = await self.authenticate_and_authorize(http_request, user_id)
        
        try:
            # Get widget configuration from Convex using toolkit function
            logger.info(f"[WidgetAPI] Fetching widget config: {widget_id} from project: {project_id}")
            widget_data = await get_widget_by_id(
                project_id=project_id,
                widget_id=widget_id,
                user_id=authenticated_user_id
            )
            
            if not widget_data:
                logger.error(f"[WidgetAPI] Widget {widget_id} not found in project {project_id}")
                raise HTTPException(status_code=404, detail="Widget not found")
            
            # Get conversation_id from project (stored when conversation is created)
            from app.convex_toolkit.api.projects import get_project_by_id
            project = await get_project_by_id(project_id, authenticated_user_id)
            if not project:
                logger.error(f"[WidgetAPI] Project {project_id} not found")
                raise HTTPException(status_code=404, detail="Project not found")
            
            # Check conversationId (singular) first, then conversationIds array (Gold Standard pattern from widget_scheduler.py)
            conversation_id = project.get("conversationId")
            if not conversation_id:
                # Try conversationIds array as fallback
                conversation_ids = project.get("conversationIds", [])
                if conversation_ids and len(conversation_ids) > 0:
                    conversation_id = conversation_ids[0]
                    logger.info(f"[WidgetAPI] Using conversationId from conversationIds array: {conversation_id}")
            
            # If still no conversationId, create one automatically (legacy project fallback)
            if not conversation_id:
                logger.warning(f"[WidgetAPI] Project {project_id} has no conversationId - creating one automatically")
                from app.convex_toolkit.api.chat_convex import get_or_create_project_conversation
                conv_response = await get_or_create_project_conversation(project_id, authenticated_user_id)
                if conv_response.success and conv_response.data:
                    conversation_id = conv_response.data
                    logger.info(f"[WidgetAPI] Created conversation {conversation_id} for project {project_id}")
                else:
                    logger.error(f"[WidgetAPI] Failed to create conversation: {conv_response.error}")
                    raise HTTPException(
                        status_code=500,
                        detail=f"Failed to create conversation for project: {conv_response.error}"
                    )
            
            # Execute widget using executor
            logger.info(f"[WidgetAPI] Executing widget: {widget_id} for user: {authenticated_user_id}")
            if execution_prompt:
                logger.info(f"[WidgetAPI] Using custom execution prompt (length: {len(execution_prompt)} chars)")
            
            result = await execute_widget(
                widget_id=widget_id,
                widget_config=widget_data,
                user_id=authenticated_user_id,
                project_id=project_id,
                conversation_id=conversation_id,  # From project (stored when conversation created)
                execution_prompt=execution_prompt
            )
            
            logger.info(f"[WidgetAPI] Widget execution successful: {result.get('output_id')}")
            
            # Persist artifacts to Convex
            artifact_ids = []
            if result.get("artifacts"):
                artifact_response = await create_widget_artifacts(
                    widget_id=widget_id,
                    project_id=project_id,
                    user_id=authenticated_user_id,
                    artifacts=result["artifacts"],
                    execution_id=result["output_id"]
                )
                # Unwrap ConvexResponse
                if artifact_response.success:
                    artifact_ids = artifact_response.data or []
                    logger.info(f"[WidgetAPI] Persisted {len(artifact_ids)} artifacts")
                else:
                    logger.error(f"[WidgetAPI] Failed to persist artifacts: {artifact_response.error}")
            
            return {
                "success": True,
                "output_id": result["output_id"],
                "artifacts": result.get("artifacts", []),
                "artifact_ids": artifact_ids,
                "artifact_count": len(result.get("artifacts", [])),
                "user_id": authenticated_user_id
            }
            
        except HTTPException:
            raise
        except Exception as e:
            logger.error(f"[WidgetAPI] Widget execution failed: {str(e)}", exc_info=True)
            raise HTTPException(
                status_code=500,
                detail=f"Widget execution failed: {str(e)}"
            )
    
    async def get_widget_status(
        self,
        user_id: str,
        widget_id: str,
        http_request: Request
    ) -> Dict[str, Any]:
        """
        Get widget execution status and recent outputs.
        
        Args:
            user_id: User ID
            widget_id: Widget ID
            http_request: FastAPI request for authentication
        
        Returns:
            Widget status information with latest output if available
        """
        # Authenticate
        authenticated_user_id = await self.authenticate_and_authorize(http_request, user_id)
        
        try:
            # Get latest output using toolkit function (returns ConvexResponse)
            logger.info(f"[WidgetAPI] Fetching latest output for widget: {widget_id}")
            latest_output_response: ConvexResponse = await get_latest_widget_output(
                user_id=authenticated_user_id,
                widget_id=widget_id
            )
            
            # Handle ConvexResponse properly
            latest_output_data: Optional[Dict[str, Any]] = None
            if latest_output_response.success and latest_output_response.data:
                latest_output_data = latest_output_response.data
                logger.info(f"[WidgetAPI] Found latest output for widget {widget_id}")
            else:
                logger.warning(
                    f"[WidgetAPI] No latest output found for widget {widget_id}: "
                    f"{latest_output_response.error or 'No data'}"
                )
            
            return {
                "success": True,
                "widget_id": widget_id,
                "latest_output": latest_output_data,
                "user_id": authenticated_user_id
            }
            
        except Exception as e:
            logger.error(f"[WidgetAPI] Failed to get widget status: {str(e)}", exc_info=True)
            raise HTTPException(
                status_code=500,
                detail=f"Failed to get widget status: {str(e)}"
            )


# Global instance
widget_api_service = WidgetAPIService()

