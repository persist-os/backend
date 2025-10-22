"""
Widget Executor Service
Executes widgets and generates note + conversation prompts
"""

import logging
import uuid
from typing import Dict, Any, List, Tuple

from app.agents.agent_factory import create_agent, AgentConfig, ModelProvider
from app.agents.shared.context_enrichment_service import context_enrichment_service
from app.convex_toolkit.api.smart_note_convex import update_note
from app.convex_toolkit.api.widget_outputs_convex import create_widget_output

logger = logging.getLogger(__name__)


async def execute_widget(
    widget_id: str,
    widget_config: Dict[str, Any],
    user_id: str,
    project_id: str
) -> Dict[str, Any]:
    """
    Execute widget and generate note + conversation prompts.
    
    Args:
        widget_id: Widget ID
        widget_config: Widget configuration dict
        user_id: User ID
        project_id: Project ID
    
    Returns:
        {
            "output_id": str,
            "note_id": str,
            "prompts": [{"text": str, "priority": int}]
        }
    """
    try:
        logger.info(f"[WIDGET_EXEC] Starting - widget: {widget_id}, user: {user_id}")
        
        # 1. Enrich context with user info, shards, and project-specific content
        widget_description = widget_config.get("description", widget_config.get("title", ""))
        enrichment_result = await context_enrichment_service.enrich_context(
            user_id=user_id,
            user_message=widget_description,
            use_vector_search=False,  # Disabled - vector search not needed for widgets
            vector_search_limit=0,
            include_user_info=True,  # Include user crystals and behavioral patterns
            shard_params={"limit": 10, "dimensions": None, "min_confidence": "medium"},  # Include relevant shards
            project_id=project_id  # Include project-attached items
        )
        
        # Safely access metadata
        metadata = enrichment_result.get('enrichment_metadata', {}) if isinstance(enrichment_result, dict) else {}
        logger.info(
            f"[WIDGET_EXEC] Context enriched - "
            f"user_info: {metadata.get('user_info_fetched', False)}, "
            f"crystals: {metadata.get('crystal_count', 0)}, "
            f"shards: {metadata.get('relevant_shard_count', 0)}, "
            f"project_items: {metadata.get('project_items_count', 0)}"
        )
        
        # 2. Create agent using existing factory
        # Stage 1: Use default widget agent for all widget types
        agent = create_agent(
            user_id=user_id,
            agent_config=AgentConfig(
                agent_type="widget_default",
                provider=ModelProvider.AZURE,
                debug_mode=False,
                add_datetime_to_context=True
            )
        )
        
        # 3. Build execution prompt with enriched context
        prompt = _build_execution_prompt(widget_config, enrichment_result)
        
        # 4. Execute agent
        logger.info(f"[WIDGET_EXEC] Executing agent for widget: {widget_id}")
        result = agent.run(prompt)
        content = result.content if hasattr(result, 'content') else str(result)
        
        # 4. Parse opening message, note, and prompts
        opening_message, note_content, prompts = _parse_agent_output(content)
        logger.info(f"[WIDGET_EXEC] Parsed output - opening_message length: {len(opening_message) if opening_message else 0}, note length: {len(note_content)}, prompts: {len(prompts)}")
        
        # 5. Create note in Convex
        note_result = await update_note(
            note_id=None,  # None means create new note
            updates={
                "title": f"{widget_config.get('title', 'Widget')} - Generated Output",
                "content": note_content,
                "tags": [],
                "important": False,
                "widgetId": widget_id,
                "projectId": project_id,
                "isWidgetOutput": True
            },
            user_id=user_id
        )
        
        if not note_result.get("success"):
            raise Exception(f"Failed to create note: {note_result.get('error', 'Unknown error')}")
        
        note_id = note_result.get("noteId")
        if not note_id:
            raise Exception("Note created but no noteId returned")
        
        logger.info(f"[WIDGET_EXEC] Note created: {note_id}")
        
        # 5.5. Add note to project (this triggers fingerprint signals!)
        try:
            from app.convex_toolkit.api.projects import add_content_to_project
            add_result = await add_content_to_project(
                project_id=project_id,
                user_id=user_id,
                content_type="note",
                content_id=note_id
            )
            if add_result.get("success"):
                logger.info(f"[WIDGET_EXEC] Note added to project (signals incremented)")
            else:
                logger.warning(f"[WIDGET_EXEC] Failed to add note to project: {add_result.get('error')}")
        except Exception as e:
            logger.warning(f"[WIDGET_EXEC] Exception adding note to project: {e}")
        
        # 5.6. Add widget note content to crystal dam with context
        try:
            from app.agents.persona_crystallization.crystal_dam.crystal_dam import add_note_content
            await add_note_content(
                user_id=user_id,
                content=note_content,
                note_id=note_id,
                project_id=project_id,
                widget_id=widget_id
            )
            logger.info(f"[WIDGET_EXEC] Widget note added to crystal dam with context")
        except Exception as e:
            logger.warning(f"[WIDGET_EXEC] Failed to add widget note to crystal dam: {e}")
        
        # 6. Create widget output in Convex
        output_id = str(uuid.uuid4())
        output_result = await create_widget_output(
            output_id=output_id,
            widget_id=widget_id,
            project_id=project_id,
            user_id=user_id,
            note_id=note_id,
            prompts=prompts,
            opening_message=opening_message
        )
        
        if not output_result.success:
            raise Exception(f"Failed to create widget output: {output_result.error}")
        
        logger.info(f"[WIDGET_EXEC] Success - output: {output_id}, note: {note_id}")
        
        # 6.5. Publish briefing event for widget completion
        try:
            from app.convex_toolkit.api import briefing_room_convex
            
            widget_title = widget_config.get("title", "Widget")
            widget_type = widget_config.get("widget_type", widget_config.get("type", "unknown"))
            
            # Create completion summary from generated note
            summary = f"Widget '{widget_title}' completed successfully. Generated insights and conversation prompts."
            if note_id:
                summary += f" Note created for review."
            
            await briefing_room_convex.publish_widget_completion_briefing(
                user_id=user_id,
                widget_id=widget_id,
                widget_title=widget_title,
                widget_type=widget_type,
                completed_at=int(enrichment_result.get('timestamp', 0) * 1000) if isinstance(enrichment_result.get('timestamp'), (int, float)) else 0,
                summary=summary,
                project_id=project_id
            )
            logger.info(f"📢 [BRIEFING] Published widget completion briefing for widget {widget_id}")
        except Exception as briefing_error:
            logger.warning(f"⚠️ [BRIEFING] Failed to publish widget briefing (non-critical): {briefing_error}")
        
        # 7. Update widget execution status (triggers fingerprint signals!)
        try:
            from app.convex_toolkit.api.base import call_convex_api
            execution_result = await call_convex_api(
                path=f"api/widgets/{widget_id}/execution",
                method="PATCH",
                args={
                    "userId": user_id,
                    "status": "success"
                }
            )
            if execution_result.get("success"):
                logger.info(f"[WIDGET_EXEC] Widget execution status updated (signals incremented)")
            else:
                logger.warning(f"[WIDGET_EXEC] Failed to update execution status: {execution_result.get('error')}")
        except Exception as e:
            logger.warning(f"[WIDGET_EXEC] Exception updating execution status: {e}")
        
        return {
            "output_id": output_id,
            "note_id": note_id,
            "prompts": prompts,
            "opening_message": opening_message
        }
        
    except Exception as e:
        logger.error(f"[WIDGET_EXEC] Failed: {str(e)}", exc_info=True)
        raise


def _build_execution_prompt(
    widget_config: Dict[str, Any],
    enrichment_result: Dict[str, Any]
) -> str:
    """
    Build execution prompt for widget agent with enriched user context.
    
    Args:
        widget_config: Widget configuration
        enrichment_result: Result from context enrichment service
    
    Returns:
        Formatted prompt string with user context
    """
    title = widget_config.get("title", "Untitled Widget")
    description = widget_config.get("description", "No description provided")
    widget_type = widget_config.get("widget_type", "default")
    
    # Build context with user info, shards, and project items
    from app.agents.shared.context_enrichment_service import ContextEnrichmentService
    context_block = ContextEnrichmentService.format_enriched_context(
        enrichment_result,
        include_vector_context=False,  # Disabled - vector search not used
        include_shard_context=True,    # Include shards for fresh insights
        include_project_items=True     # Include project-attached items
    )
    
    prompt = f"""Generate content for this widget using the enriched context provided:

{context_block}

=== WIDGET SPECIFICATIONS ===
Title: {title}
Description: {description}
Type: {widget_type}

=== YOUR TASK ===
Create:
1. A comprehensive note with useful content related to the widget's purpose
2. 3-5 conversation prompts to help the user explore this topic further

Use the context above (user behavioral patterns, crystals, shards, and project items) to make the content highly personalized and relevant.

Format your response as:
# Note Content
[Your detailed content here - be specific and actionable, tailored to this user]

# Conversation Prompts
1. [Prompt 1 - specific question about the content]
2. [Prompt 2 - explore deeper aspects]
3. [Prompt 3 - consider next steps or implications]
4. [Prompt 4 - optional]
5. [Prompt 5 - optional]

Guidelines:
- Make the note content practical and immediately useful
- Ensure conversation prompts are engaging and thought-provoking
- Tailor content to the widget type, description, and enriched user context
- Be specific rather than generic
- Draw from user behavioral patterns, shards, and project items when relevant
- Personalize based on the user's crystals and interaction patterns
"""
    
    return prompt


def _parse_agent_output(content: str) -> Tuple[str, str, List[Dict[str, Any]]]:
    """
    Parse agent output into opening message, note content, and prompts.
    
    Args:
        content: Raw agent output
    
    Returns:
        Tuple of (opening_message, note_content, prompts_list)
    """
    logger.info(f"[PARSE] Raw content length: {len(content)}")
    
    # First, split by main sections
    opening_message = ""
    note_content = ""
    
    # Extract Opening Message if present
    if "# Opening Message" in content:
        opening_parts = content.split("# Opening Message", 1)
        remaining = opening_parts[1] if len(opening_parts) > 1 else content
        
        # Split to get opening message and the rest
        if "# Note Content" in remaining:
            msg_parts = remaining.split("# Note Content", 1)
            opening_message = msg_parts[0].strip()
            remaining = msg_parts[1] if len(msg_parts) > 1 else ""
        else:
            # If no Note Content section after Opening Message, something went wrong
            remaining = content
            
        logger.info(f"[PARSE] Opening message extracted: {len(opening_message)} chars")
    else:
        # Old format without opening message - look for Note Content directly
        remaining = content
        logger.info("[PARSE] No opening message found - using legacy format")
    
    # Simple parsing - split on "# Conversation Prompts"
    parts = remaining.split("# Conversation Prompts")
    logger.info(f"[PARSE] Split into {len(parts)} parts")
    
    # Extract note content
    note_content = parts[0].replace("# Note Content", "").strip()
    logger.info(f"[PARSE] Note content before fence removal: {len(note_content)} chars")
    
    # Remove code fences if AI wrapped output in backticks
    if note_content.startswith("```"):
        logger.info("[PARSE] Removing opening code fence")
        # Remove opening fence (may have language like ```markdown)
        lines = note_content.split('\n', 1)
        note_content = lines[1] if len(lines) > 1 else ""
    
    if note_content.rstrip().endswith("```"):
        logger.info("[PARSE] Removing closing code fence")
        # Remove closing fence
        note_content = note_content.rstrip()[:-3].rstrip()
    
    logger.info(f"[PARSE] Note content after fence removal: {len(note_content)} chars")
    
    # Extract prompts
    prompts = []
    if len(parts) > 1:
        prompt_text = parts[1].strip()
        
        # Remove code fences from prompts section too
        if prompt_text.startswith("```"):
            lines = prompt_text.split('\n', 1)
            prompt_text = lines[1] if len(lines) > 1 else ""
        if prompt_text.rstrip().endswith("```"):
            prompt_text = prompt_text.rstrip()[:-3].rstrip()
        
        lines = [l.strip() for l in prompt_text.split('\n') if l.strip()]
        
        for i, line in enumerate(lines[:5]):  # Max 5 prompts
            # Remove numbering (1., 2., etc.)
            clean_line = line.lstrip('0123456789.)-• ').strip()
            if clean_line and len(clean_line) > 5:  # Ignore very short lines
                prompts.append({
                    "text": clean_line,
                    "priority": i + 1
                })
    
    # Fallback prompts if none generated or parsing failed
    if not prompts:
        logger.warning("[WIDGET_EXEC] No prompts parsed, using fallback prompts")
        prompts = [
            {"text": "Tell me more about this topic", "priority": 1},
            {"text": "What are the next steps I should consider?", "priority": 2},
            {"text": "Are there any challenges or risks to be aware of?", "priority": 3},
            {"text": "How does this connect to my other work?", "priority": 4}
        ]
    
    # Remove code fences from opening message if present
    if opening_message:
        if opening_message.startswith("```"):
            lines = opening_message.split('\n', 1)
            opening_message = lines[1] if len(lines) > 1 else ""
        if opening_message.rstrip().endswith("```"):
            opening_message = opening_message.rstrip()[:-3].rstrip()
    
    logger.info(f"[PARSE] Final: opening_message={len(opening_message) if opening_message else 0} chars, note={len(note_content)} chars, prompts={len(prompts)}")
    
    return opening_message, note_content, prompts

