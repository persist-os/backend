"""
Widget Executor Service
Executes widgets and generates note + conversation prompts
"""

import logging
import time
import uuid
from typing import Dict, Any, List, Tuple, Optional
from enum import Enum

from app.agents.agent_factory import create_agent, AgentConfig, ModelProvider
from app.agents.shared.context_enrichment_service import context_enrichment_service
from app.agents.shared.context_formatter import context_formatter
from app.services.context_usage_tracker import context_usage_tracker
from app.convex_toolkit.api.smart_note_convex import update_note
from app.convex_toolkit.api.widget_outputs_convex import create_widget_output
from app.convex_toolkit.api.agno_run_events_convex import record_agno_run_events
from app.models.smart_note_models import NoteMetadata, NoteType
from app.agents.smart_notes.metadata_agent import NoteMetadataAgent

metadata_agent = NoteMetadataAgent()

logger = logging.getLogger(__name__)

async def execute_widget(
    widget_id: str,
    widget_config: Dict[str, Any],
    user_id: str,
    project_id: str,
    execution_prompt: Optional[str] = None
) -> Dict[str, Any]:
    """
    Execute widget and generate note + conversation prompts.
    
    Args:
        widget_id: Widget ID
        widget_config: Widget configuration dict
        user_id: User ID
        project_id: Project ID
        execution_prompt: Optional user's custom prompt for widget execution
    
    Returns:
        {
            "output_id": str,
            "note_id": str,
            "prompts": [{"text": str, "priority": int}],
            "opening_message": str
        }
    """
    try:
        logger.info(f"[WIDGET_EXEC] Starting - widget: {widget_id}, user: {user_id}")
        
        # Get the actual widget _id from the widget document (Convex document includes _id field)
        actual_widget_id = widget_config.get('_id', widget_id) if isinstance(widget_config, dict) else widget_id
        logger.info(f"[WIDGET_EXEC] Using widget _id: {actual_widget_id}")
        
        # 1. Enrich context with user info, shards, and project-specific content
        widget_description = widget_config.get("description", widget_config.get("title", ""))
        enrichment_result = await context_enrichment_service.enrich_context(
            user_id=user_id,
            user_message=widget_description,
            use_vector_search=True,  # Disabled - vector search not needed for widgets
            vector_search_limit=0,
            include_user_info=True,  # Include user crystals and behavioral patterns
            content_types=["cognitive_field", "shard"],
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

        # 3. Create agent using existing factory
        agent = create_agent(
            user_id=user_id,
            agent_config=AgentConfig(
                agent_type="widget_default",
                provider=ModelProvider.AZURE,
                debug_mode=False,
                add_datetime_to_context=True,
                telemetry_context={
                    "widgetId": actual_widget_id,
                    "projectId": project_id,
                    "widgetType": widget_config.get("widget_type") or widget_config.get("type"),
                },
            )
        )
        
        # 4. Build execution prompt with enriched context and user's custom prompt
        prompt = _build_execution_prompt(widget_config, enrichment_result, execution_prompt)
        
        # 5. Execute agent
        logger.info(f"[WIDGET_EXEC] Executing agent for widget: {widget_id}")
        if hasattr(agent, "run_with_events"):
            run_output, run_events = agent.run_with_events(
                input=prompt,
                telemetry_context={
                    "widgetId": actual_widget_id,
                    "projectId": project_id,
                    "widgetType": widget_config.get("widget_type") or widget_config.get("type"),
                },
            )
        else:
            run_output = agent.run(prompt)
            run_events = []

        if run_events:
            run_id = getattr(run_output, "run_id", None)
            now_ts = int(time.time() * 1000)
            enriched_events = []
            for event_model in run_events:
                payload = event_model.to_convex_payload()
                payload.setdefault("eventType", payload.get("event"))
                if run_id and not payload.get("runId"):
                    payload["runId"] = run_id
                payload.setdefault("createdAt", now_ts)
                payload.setdefault("agentId", actual_widget_id)
                payload.setdefault("agentType", "widget")
                payload.setdefault("metadata", {})
                enriched_events.append(payload)
            run_events = enriched_events
        content = run_output.content if hasattr(run_output, 'content') else str(run_output)
        
        # 6. Parse opening message, note, and prompts
        opening_message, note_content, prompts = _parse_agent_output(content)
        logger.info(f"[WIDGET_EXEC] Parsed output - opening_message length: {len(opening_message) if opening_message else 0}, note length: {len(note_content)}, prompts: {len(prompts)}")
        
        # 7. Generate AI metadata for widget note
        logger.info(f"[WIDGET_EXEC] Generating metadata for widget note")
        try:
            metadata = await metadata_agent.generate_metadata(note_content)
        except ValueError as metadata_error:
            logger.warning(
                "[WIDGET_EXEC] Metadata agent failed, falling back to heuristic metadata: %s",
                metadata_error,
            )
            metadata = _fallback_metadata(widget_config, note_content)
        
        # Extract note_type value (handle both enum and string)
        note_type_value = metadata.note_type.value if isinstance(metadata.note_type, Enum) else metadata.note_type
        
        # Add widget-generated tag to AI-generated tags
        tags = list(metadata.tags) + ["widget-generated"]
        logger.info(f"[WIDGET_EXEC] Metadata generated - title: {metadata.title}, type: {note_type_value}, tags: {tags}")
        
        # 8. Create note in Convex with AI-generated metadata
        note_result = await update_note(
            note_id=None,  # None means create new note
            updates={
                "title": metadata.title,  # AI-generated title
                "content": note_content,
                "tags": tags,  # AI-generated tags + widget-generated
                "type": note_type_value,  # AI-generated type
                "titleGenerated": True,
                "typeGenerated": True,
                "important": False,
                "widgetId": actual_widget_id,  # Use the actual widget _id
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
        
        # 9. Add note to project (this triggers fingerprint signals!)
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
        
        # 10. Add widget note content to crystal dam with context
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
        
        # 11. Create widget output in Convex with model info
        output_id = str(uuid.uuid4())
        
        output_result = await create_widget_output(
            output_id=output_id,
            widget_id=actual_widget_id,  # Use the _id from the widget document
            project_id=project_id,
            user_id=user_id,
            note_id=note_id,
            prompts=prompts,
            opening_message=opening_message,
            execution_prompt=execution_prompt
        )
        
        if not output_result.success:
            raise Exception(f"Failed to create widget output: {output_result.error}")
        
        logger.info(f"[WIDGET_EXEC] Success - output: {output_id}, note: {note_id}, model: {ModelProvider.AZURE.value}")

        if run_events:
            try:
                processed_events = []
                for event in run_events:
                    metadata = dict(event.get("metadata") or {})
                    metadata.setdefault("projectId", project_id)
                    metadata.setdefault("widgetId", actual_widget_id)
                    if note_id:
                        metadata.setdefault("noteId", note_id)
                    metadata.setdefault("widgetOutputId", output_id)
                    processed_events.append({**event, "metadata": metadata})

                convex_response = await record_agno_run_events(processed_events)
                if convex_response.is_error():
                    logger.warning("[WIDGET_EXEC] Failed to persist Agno run events: %s", convex_response.error)
            except Exception as telemetry_error:
                logger.warning(
                    "[WIDGET_EXEC] Failed to persist Agno run events: %s",
                    telemetry_error,
                    exc_info=True,
                )
        
        # 12. Track context usage (for debugging and analytics)
        if enrichment_result and output_id:
            try:
                await context_usage_tracker.track_context_usage(
                    user_id=user_id,
                    output_type="widget",
                    output_id=output_id,
                    enrichment_result=enrichment_result,
                    engagement_score=None
                )
                logger.debug(f"[WIDGET_EXEC] Context usage tracked - output: {output_id}")
            except Exception as tracking_error:
                logger.error(
                    f"[WIDGET_EXEC] Context tracking failed (non-fatal): {str(tracking_error)}",
                    exc_info=True
                )
        
        # 13. Publish briefing event for widget completion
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
        
        # 14. Update widget execution status (triggers fingerprint signals!)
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
    enrichment_result: Dict[str, Any],
    execution_prompt: Optional[str] = None
) -> str:
    """
    Build execution prompt for widget agent with enriched user context.
    
    Args:
        widget_config: Widget configuration
        enrichment_result: Result from context enrichment service
        execution_prompt: Optional user's custom prompt to override default behavior
    
    Returns:
        Formatted prompt string with user context
    """
    title = widget_config.get("title", "Untitled Widget")
    description = widget_config.get("description", "No description provided")
    widget_type = widget_config.get("widget_type", "default")

    context_block = context_formatter.format_enriched_context(
        enrichment_result,
        include_vector_context=False,  # Disabled - vector search not used
        include_shard_context=True,    # Include shards for fresh insights
        include_project_items=True     # Include project-attached items
    )
    
    # If user provided custom execution prompt, use it as primary directive
    if execution_prompt:
        prompt = f"""Execute this widget with the following custom instructions:

{context_block}

=== WIDGET SPECIFICATIONS ===
Title: {title}
Description: {description}
Type: {widget_type}

=== USER'S CUSTOM INSTRUCTIONS ===
{execution_prompt}

=== YOUR TASK ===
Follow the user's custom instructions above, using the enriched context to personalize your response.

Generate the output in the standard format:
# Opening Message
[A friendly, conversational opening question or statement to start the dialogue with the user - make it engaging and specific to the content]

# Note Content
[Your response here - tailored to user's instructions]

# Conversation Prompts
1. [Prompt 1]
2. [Prompt 2]
3. [Prompt 3]
4. [Prompt 4 - optional]
5. [Prompt 5 - optional]
"""
    else:
        # Default behavior - standard widget execution
        prompt = f"""Generate content for this widget using the enriched context provided:

{context_block}

=== WIDGET SPECIFICATIONS ===
Title: {title}
Description: {description}
Type: {widget_type}

=== YOUR TASK ===
Create:
1. An engaging opening message to start a conversation with the user
2. A comprehensive note with useful content related to the widget's purpose
3. 3-5 conversation prompts to help the user explore this topic further

Use the context above (user behavioral patterns, crystals, shards, and project items) to make the content highly personalized and relevant.

Format your response as:
# Opening Message
[A warm, conversational question or statement that invites the user to engage - make it specific to the widget content and their context, not generic. This will be the first thing the AI says when starting the conversation.]

# Note Content
[Your detailed content here - be specific and actionable, tailored to this user]

# Conversation Prompts
1. [Prompt 1 - specific question about the content]
2. [Prompt 2 - explore deeper aspects]
3. [Prompt 3 - consider next steps or implications]
4. [Prompt 4 - optional]
5. [Prompt 5 - optional]

Guidelines:
- The opening message should initiate dialogue, not just describe - make the user want to respond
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


def _fallback_metadata(widget_config: Dict[str, Any], note_content: str) -> NoteMetadata:
    """Provide deterministic metadata when the metadata agent cannot parse output."""
    widget_title = widget_config.get("title") or widget_config.get("name") or "Widget Insight"
    note_preview = note_content.strip().split("\n", 1)[0][:120]
    derived_title = widget_title if widget_title else (note_preview or "Widget Insight")
    tags = ["widget-generated"]
    widget_type = widget_config.get("widget_type") or widget_config.get("type")
    if isinstance(widget_type, str):
        tags.append(widget_type)

    return NoteMetadata(
        title=derived_title,
        tags=list({tag.replace(" ", "-") for tag in tags if tag}),
        note_type=NoteType.CONTENT_SCRIPT,
    )
