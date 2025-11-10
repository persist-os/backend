"""
Fingerprint Continuous Updater

Updates project fingerprints as conversations progress.
Keeps fingerprint as single source of truth for widgets.

CRITICAL: Fingerprint is the SSOT for widget context.
Updates run asynchronously (non-blocking for chat).
"""
import logging
from typing import Dict, Any, Optional
from datetime import datetime
import asyncio

from app.convex_toolkit.api.project_fingerprint import (
    get_fingerprint_by_project
)
from app.convex_toolkit.api.base import call_convex_api
from app.agents.agent_factory import run_agent
from app.models.agent_invocation_models import ContextProfile

logger = logging.getLogger(__name__)


async def update_fingerprint_from_message(
    project_id: str,
    message_text: str,
    user_id: str
) -> Dict[str, Any]:
    """
    Update project fingerprint based on new conversation message.
    
    Called after each user message in project conversation.
    Uses LLM to extract new insights and merge with existing fingerprint.
    
    NON-BLOCKING: Runs in background, doesn't delay chat response.
    
    Args:
        project_id: Project ID
        message_text: New message from user
        user_id: User ID
    
    Returns:
        Dict with success status and updated fingerprint
    """
    try:
        logger.info(f"[FINGERPRINT_UPDATE] Processing message for project {project_id}")
        
        # 1. Get current fingerprint
        current_fingerprint = await get_fingerprint_by_project(project_id)
        
        if not current_fingerprint:
            logger.warning(f"[FINGERPRINT_UPDATE] No fingerprint found for {project_id}")
            return {"success": False, "error": "No fingerprint found"}
        
        # 2. Use LLM to extract new insights from message
        extraction_prompt = f"""
You are updating a project fingerprint based on new information from the user.

CURRENT FINGERPRINT (key fields):
- Domain: {current_fingerprint.get('domain', 'unknown')}
- Complexity: {current_fingerprint.get('complexity_level', 'unknown')}
- Core Intention: {current_fingerprint.get('core_intention', 'unknown')}
- Time Horizon: {current_fingerprint.get('time_horizon', 'unknown')}

NEW USER MESSAGE:
"{message_text}"

Extract any NEW or UPDATED insights about:
- domain (academic, creative, business, skill_development)
- complexity_level (0-10 number)
- core_intention (the deep why behind this project)
- success_vision (what success looks like)
- tangible_deliverables (concrete outputs they want)
- time_horizon (sprint, project, journey, lifestyle)

RULES:
1. ONLY include fields where the message provides NEW or UPDATED information
2. If the message doesn't add anything new, return empty object {{}}
3. Be conservative - only update if you're confident
4. Return as JSON object with ONLY the fields that changed

Example:
If user says "Actually I want to launch this in 2 weeks", return:
{{"time_horizon": "sprint", "complexity_level": 8}}

Return JSON:
"""
        
        context = ContextProfile(
            user_id=user_id,
            project_id=project_id
        )
        
        # Run agent to extract insights
        agent_result = await run_agent(
            agent_type="fingerprint_updater",
            user_id=user_id,
            context=context,
            input_text=extraction_prompt,
            response_format="json_object"
        )
        
        if not agent_result.get("success"):
            logger.error(f"[FINGERPRINT_UPDATE] Agent failed: {agent_result.get('error')}")
            return {"success": False, "error": "Failed to extract insights"}
        
        # Parse extracted insights
        import json
        extracted = json.loads(agent_result.get("response", "{}"))
        
        if not extracted or extracted == {}:
            logger.info(f"[FINGERPRINT_UPDATE] No new insights to add")
            return {"success": True, "updated": False}
        
        logger.info(f"[FINGERPRINT_UPDATE] Extracted insights: {list(extracted.keys())}")
        
        # 3. Merge with existing fingerprint
        updates = {
            **extracted,
            "last_evolution": datetime.utcnow().isoformat()
        }
        
        # 4. Save updated fingerprint via Convex mutation
        fingerprint_id = current_fingerprint.get("_id")
        
        result = await call_convex_api(
            path="api/project-fingerprint/update",
            method="POST",
            args={
                "fingerprintId": fingerprint_id,
                "userId": user_id,
                "updates": updates
            }
        )
        
        if not result or not result.get("success"):
            logger.error(f"[FINGERPRINT_UPDATE] Update failed: {result.get('error') if result else 'No response'}")
            return {"success": False, "error": "Failed to save updates"}
        
        logger.info(f"[FINGERPRINT_UPDATE] Successfully updated fingerprint with changes: {list(extracted.keys())}")
        return {
            "success": True,
            "updated": True,
            "changes": list(extracted.keys())
        }
        
    except Exception as e:
        logger.error(f"[FINGERPRINT_UPDATE] Exception: {e}", exc_info=True)
        return {"success": False, "error": str(e)}

