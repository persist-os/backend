"""
Post-processing actions for the unified agent execution pipeline.

Each action is a reusable component that can be composed in the pipeline.
Actions run after agent execution to handle common tasks like saving notes,
updating projects, triggering follow-ups, etc.
"""

import logging
from typing import Any, Dict, List, Optional
from abc import ABC, abstractmethod

from agno.run.agent import RunOutput
from app.background_jobs.types.job_types import JobPriority
from app.models.agno_run_event_model import AgnoRunEvent
from app.utility.log_sanitizer import sanitize_user_id_for_log

logger = logging.getLogger(__name__)


class PostAction(ABC):
    """Base class for all post-processing actions."""
    
    @abstractmethod
    async def execute(
        self,
        run_output: RunOutput,
        events: List[AgnoRunEvent],
        context: Dict[str, Any]
    ) -> None:
        """
        Execute the post action.
        
        Args:
            run_output: The agent's run output
            events: List of events from the run
            context: Shared context including user_id, session_id, enriched_context, etc.
        """
        pass


class SaveNoteAction(PostAction):
    """Save agent output as a note with AI-generated metadata."""
    
    async def execute(
        self,
        run_output: RunOutput,
        events: List[AgnoRunEvent],
        context: Dict[str, Any]
    ) -> None:
        """Save the agent output as a note."""
        try:
            from app.convex_toolkit.api.smart_note_convex import update_note
            from app.agents.smart_notes.metadata_agent import NoteMetadataAgent
            
            content = run_output.content if hasattr(run_output, 'content') else str(run_output)
            user_id = context.get("user_id")
            
            if not content or not user_id:
                logger.warning("[SaveNoteAction] Missing content or user_id")
                return
            
            # Generate metadata
            metadata_agent = NoteMetadataAgent()
            metadata = await metadata_agent.generate_metadata(content)
            
            # Create note
            note_result = await update_note(
                note_id=None,  # Create new
                updates={
                    "title": metadata.title,
                    "content": content,
                    "tags": list(metadata.tags),
                    "type": metadata.note_type.value if hasattr(metadata.note_type, 'value') else metadata.note_type,
                    "titleGenerated": True,
                    "typeGenerated": True,
                },
                user_id=user_id
            )
            
            if note_result.get("success"):
                context["note_id"] = note_result.get("noteId")
                logger.info(f"[SaveNoteAction] Note created: {context['note_id']}")
            else:
                logger.error(f"[SaveNoteAction] Failed to create note: {note_result.get('error')}")
                
        except Exception as e:
            logger.error(f"[SaveNoteAction] Error: {str(e)}", exc_info=True)


class AddToProjectAction(PostAction):
    """Add generated note to a project."""
    
    async def execute(
        self,
        run_output: RunOutput,
        events: List[AgnoRunEvent],
        context: Dict[str, Any]
    ) -> None:
        """Add note to project if both exist."""
        try:
            note_id = context.get("note_id")
            project_id = context.get("project_id")
            user_id = context.get("user_id")
            
            if not all([note_id, project_id, user_id]):
                logger.debug("[AddToProjectAction] Missing required IDs")
                return
            
            from app.convex_toolkit.api.projects import add_content_to_project
            
            result = await add_content_to_project(
                project_id=project_id,
                user_id=user_id,
                content_type="note",
                content_id=note_id
            )
            
            if result.get("success"):
                logger.info(f"[AddToProjectAction] Note {note_id} added to project {project_id}")
            else:
                logger.warning(f"[AddToProjectAction] Failed: {result.get('error')}")
                
        except Exception as e:
            logger.error(f"[AddToProjectAction] Error: {str(e)}", exc_info=True)


class PublishBriefingAction(PostAction):
    """Publish completion briefing to the briefing room."""
    
    async def execute(
        self,
        run_output: RunOutput,
        events: List[AgnoRunEvent],
        context: Dict[str, Any]
    ) -> None:
        """Publish briefing about the completion."""
        try:
            from app.convex_toolkit.api import briefing_room_convex
            
            user_id = context.get("user_id")
            widget_id = context.get("widget_id")
            widget_title = context.get("widget_title", "Widget")
            widget_type = context.get("widget_type", "unknown")
            project_id = context.get("project_id")
            
            if not user_id:
                return
            
            summary = f"Widget '{widget_title}' completed successfully."
            if context.get("note_id"):
                summary += " Note created for review."
            
            await briefing_room_convex.publish_widget_completion_briefing(
                user_id=user_id,
                widget_id=widget_id or "",
                widget_title=widget_title,
                widget_type=widget_type,
                completed_at=int(context.get('timestamp', 0) * 1000) if context.get('timestamp') else 0,
                summary=summary,
                project_id=project_id
            )
            
            logger.info(f"[PublishBriefingAction] Briefing published for {widget_id}")
            
        except Exception as e:
            logger.error(f"[PublishBriefingAction] Error: {str(e)}", exc_info=True)


class ScheduleFollowUpAction(PostAction):
    """Schedule a follow-up job in Redis queue."""
    
    async def execute(
        self,
        run_output: RunOutput,
        events: List[AgnoRunEvent],
        context: Dict[str, Any]
    ) -> None:
        """Schedule follow-up if configured."""
        try:
            follow_up_config = context.get("follow_up_config")
            if not follow_up_config:
                return
            
            from app.background_jobs.delayed_job_scheduler import schedule_delayed_job
            
            user_id = context.get("user_id")
            payload = follow_up_config.get("payload", {})
            delay_seconds = follow_up_config.get("delay_seconds", 3600)
            priority = JobPriority.NORMAL
            job_id = context.get("job_id")
            
            job_id = await schedule_delayed_job(
                job_type=follow_up_config.get("job_type", "follow_up"),
                user_id=user_id,
                payload=payload,
                delay_seconds=delay_seconds,
                priority=priority,
                job_id=job_id
            )
            
            logger.info(f"[ScheduleFollowUpAction] Scheduled job: {job_id}")
            
        except Exception as e:
            logger.error(f"[ScheduleFollowUpAction] Error: {str(e)}", exc_info=True)


class ConvergenceFeedbackAction(PostAction):
    """Send execution feedback to Convergence for optimization."""
    
    async def execute(
        self,
        run_output: RunOutput,
        events: List[AgnoRunEvent],
        context: Dict[str, Any]
    ) -> None:
        """Send feedback to Convergence."""
        try:
            from app.services.convergence_feedback_service import send_execution_feedback
            
            # Calculate basic metrics
            latency_ms = None
            for event in events:
                if event.eventType == "RunCompleted":
                    start_event = next((e for e in events if e.eventType == "RunStarted"), None)
                    if start_event:
                        latency_ms = event.createdAt - start_event.createdAt
                    break
            
            await send_execution_feedback(
                user_id=context.get("user_id"),
                agent_type=context.get("agent_type"),
                success=True,  # Assume success if we got here
                latency_ms=latency_ms,
                metadata={
                    "session_id": context.get("session_id"),
                    "project_id": context.get("project_id"),
                    "widget_id": context.get("widget_id"),
                }
            )
            
            logger.debug("[ConvergenceFeedbackAction] Feedback sent")
            
        except Exception as e:
            # Don't fail the pipeline for feedback errors
            logger.debug(f"[ConvergenceFeedbackAction] Error (non-fatal): {str(e)}")


class SuggestionTriggerAction(PostAction):
    """Generate and save conversation suggestions to the last assistant message."""
    
    async def execute(
        self,
        run_output: RunOutput,
        events: List[AgnoRunEvent],
        context: Dict[str, Any]
    ) -> None:
        """Generate and save suggestions."""
        try:
            from app.agents.chat_engine.chat_utilities.suggestion_manager import SuggestionManager
            from app.convex_toolkit.api.chat_convex import get_conversation_by_id
            
            user_id = context.get("user_id")
            session_id = context.get("session_id")
            memory_key = context.get("memory_key")
            
            logger.info(f"[SuggestionTriggerAction] Starting - user_id={bool(user_id)}, session_id={bool(session_id)}, memory_key={bool(memory_key)}")
            
            if not all([user_id, session_id, memory_key]):
                logger.warning(f"[SuggestionTriggerAction] ❌ Missing required context - user_id={bool(user_id)}, session_id={bool(session_id)}, memory_key={bool(memory_key)}")
                return
            
            # Get the assistant message ID from the conversation
            logger.debug(f"[SuggestionTriggerAction] Fetching conversation {session_id}")
            conversation_result = await get_conversation_by_id(user_id, session_id)
            
            if not conversation_result.success:
                logger.warning(f"[SuggestionTriggerAction] ❌ Could not fetch conversation: {conversation_result.error}")
                return
            
            conversation = conversation_result.data if conversation_result.success else {}
            messages = conversation.get("messages", [])
            logger.debug(f"[SuggestionTriggerAction] Found {len(messages)} messages in conversation")
            
            # Find the last assistant message
            assistant_message_id = None
            for message in reversed(messages):
                if message.get("role") == "assistant":
                    assistant_message_id = message.get("_id")
                    break
            
            if not assistant_message_id:
                logger.warning(f"[SuggestionTriggerAction] ❌ No assistant message found in {len(messages)} messages")
                return
            
            logger.debug(f"[SuggestionTriggerAction] Target message: {assistant_message_id}")
            
            # Get memory from context (passed from chat_agent)
            memory = context.get("memory")
            if not memory:
                # Fallback: create new memory manager
                from app.agents.chat_engine.chat_utilities.memory_manager import MemoryManager
                memory = MemoryManager()
            
            # Create suggestion manager and generate/save suggestions
            logger.info(f"[SuggestionTriggerAction] 🎯 Generating suggestions with Llama-4-Scout...")
            suggestion_manager = SuggestionManager(memory)
            suggestions = await suggestion_manager.generate_and_save_suggestions(
                key=memory_key,
                user_id=user_id,
                message_id=assistant_message_id,
                session_id=session_id,
                n=3
            )
            
            if suggestions:
                context["suggestions"] = suggestions
                logger.info(f"[SuggestionTriggerAction] ✅ Generated and saved {len(suggestions)} suggestions to message {assistant_message_id}")
            else:
                logger.warning("[SuggestionTriggerAction] ⚠️  No suggestions generated (empty result)")
                
        except Exception as e:
            logger.error(f"[SuggestionTriggerAction] ❌ Error: {str(e)}", exc_info=True)


class PersistConversationAction(PostAction):
    """Persist conversation messages to Convex."""
    
    async def execute(
        self,
        run_output: RunOutput,
        events: List[AgnoRunEvent],
        context: Dict[str, Any]
    ) -> None:
        """Persist the conversation."""
        try:
            from app.agents.chat_engine.persistence.conversation_manager import persist_conversation
            
            user_id = context.get("user_id")
            session_id = context.get("session_id")
            user_message = context.get("user_message", "")
            # Persist what the user typed, not the expanded context block the agent was
            # prompted with (@ mentions inline the referenced content into user_message)
            display_message = context.get("display_message") or user_message
            
            # ✅ STRUCTURED OUTPUT: Extract content from ChatResponse if available
            # Prevents displaying raw JSON to users
            from app.models.chat_models import ChatResponse
            from app.utils.structured_output import get_structured_output
            
            # Extract structured output using centralized function
            chat_response_obj = get_structured_output(run_output, ChatResponse)
            
            # Extract ai_response and structured output fields
            ai_response = None
            structured_output = None
            if chat_response_obj:
                ai_response = chat_response_obj.content
                structured_output = {
                    "hasQuestions": chat_response_obj.hasQuestions,
                    "questions": chat_response_obj.questions,
                    "awaitingUserResponse": chat_response_obj.awaitingUserResponse,
                    "responseOptions": chat_response_obj.responseOptions.model_dump() if chat_response_obj.responseOptions else None
                }
            
            # Fallback: Extract content as string if no structured output
            if not ai_response:
                raw_content = run_output.content if hasattr(run_output, 'content') else str(run_output)
                
                # Safety check: If content looks like JSON with "content" field, try to extract it
                # This handles cases where LLM outputs JSON string instead of structured data
                if isinstance(raw_content, str) and raw_content.strip().startswith('{'):
                    try:
                        import json
                        parsed = json.loads(raw_content)
                        if isinstance(parsed, dict) and 'content' in parsed:
                            ai_response = parsed['content']
                            logger.debug("[PersistConversationAction] ✅ Extracted content from JSON string")
                        else:
                            ai_response = raw_content
                    except (json.JSONDecodeError, ValueError, TypeError):
                        # Not valid JSON, use as-is
                        ai_response = raw_content
                else:
                    ai_response = raw_content
            
            if not all([user_id, session_id]):
                logger.debug("[PersistConversationAction] Missing required IDs")
                return
            
            final_session_id = await persist_conversation(
                user_id=user_id,
                session_id=session_id,
                is_first_message=context.get("is_first_message", False),
                user_message=display_message,
                ai_response=ai_response,
                conversation_title=context.get("conversation_title", "New Conversation"),
                file_attachments=context.get("file_attachments"),
                enrichment_metadata=context.get("enrichment_metadata"),
                user_info=context.get("user_info"),
                project_id=context.get("project_id"),
                widget_id=context.get("widget_id"),
                widget_output_id=context.get("widget_output_id"),
                conversation_type=context.get("conversation_type", "general"),
                structured_output=structured_output
            )
            
            context["final_session_id"] = final_session_id
            logger.info(f"[PersistConversationAction] Conversation persisted: {final_session_id}")
            
            # Extract IDs from project if available (they're stored there from initializeConversation)
            project_id = context.get("project_id")
            if project_id:
                from app.convex_toolkit.api.projects import get_project_by_id
                project = await get_project_by_id(project_id, user_id)
                if project:
                    # fingerprintId is stored on project from initializeConversation
                    fingerprint_id = project.get("fingerprintId")
                    if fingerprint_id:
                        context["fingerprint_id"] = fingerprint_id
                        logger.debug(f"[PersistConversationAction] Extracted fingerprint_id from project: {fingerprint_id}")
                    
                    # cognitive_field_id - get from conversation if we have conversation_id
                    if final_session_id:
                        from app.convex_toolkit.api.cognitive_convex import get_cognitive_field_by_conversation
                        cognitive_response = await get_cognitive_field_by_conversation(final_session_id, user_id)
                        if cognitive_response.success and cognitive_response.data:
                            cognitive_data = cognitive_response.data
                            cognitive_field_id = cognitive_data.get("fieldId") if isinstance(cognitive_data, dict) else None
                            if cognitive_field_id:
                                context["cognitive_field_id"] = cognitive_field_id
                                logger.debug(f"[PersistConversationAction] Extracted cognitive_field_id from conversation: {cognitive_field_id}")
            
        except Exception as e:
            logger.error(f"[PersistConversationAction] Error: {str(e)}", exc_info=True)


class AddToCrystalDamAction(PostAction):
    """Add content to the crystal dam for processing."""
    
    async def execute(
        self,
        run_output: RunOutput,
        events: List[AgnoRunEvent],
        context: Dict[str, Any]
    ) -> None:
        """Add content to crystal dam."""
        try:
            from app.agents.persona_crystallization.crystal_dam.crystal_dam import add_chat_content
            
            user_id = context.get("user_id")
            user_message = context.get("user_message", "")
            ai_response = run_output.content if hasattr(run_output, 'content') else str(run_output)
            
            if not user_id:
                return
            
            conversation_text = f"User: {user_message}\n\nAssistant: {ai_response}"
            
            success = await add_chat_content(
                user_id=user_id,
                content=conversation_text,
                conversation_id=context.get("session_id"),
                metadata={
                    "is_first_message": context.get("is_first_message", False),
                    "has_user_info": bool(context.get("user_info"))
                },
                project_id=context.get("project_id"),
                widget_id=context.get("widget_id")
            )
            
            if success:
                logger.debug(f"[AddToCrystalDamAction] Content added for user {sanitize_user_id_for_log(user_id)}")
            
        except Exception as e:
            logger.error(f"[AddToCrystalDamAction] Error: {str(e)}", exc_info=True)


class GenerateConversationTitleAction(PostAction):
    """Generate and update conversation title after first exchange."""
    
    async def execute(
        self,
        run_output: RunOutput,
        events: List[AgnoRunEvent],
        context: Dict[str, Any]
    ) -> None:
        """Generate title if needed."""
        # 🔍 DIAGNOSTIC LOG: Entry point
        logger.info("[GenerateConversationTitleAction] 🎬 STARTED - PostAction invoked")
        
        try:
            from app.background_jobs.job_trigger import trigger_background_job
            from app.background_jobs.types.job_types import JobType, JobPriority
            
            session_id = context.get("session_id")
            user_id = context.get("user_id")
            
            # 🔍 DIAGNOSTIC LOG: Context check
            logger.info(
                f"[GenerateConversationTitleAction] 📋 Context check - "
                f"session_id: {bool(session_id)}, user_id: {bool(user_id)}, "
                f"context_keys: {list(context.keys())}"
            )
            
            if not session_id:
                logger.warning("[GenerateConversationTitleAction] ⏭️ SKIPPING - No session_id in context")
                return
            
            # Check if this is the right time for title generation
            from app.convex_toolkit.api.chat_convex import get_conversation_by_id
            logger.info(f"[GenerateConversationTitleAction] 🔍 Fetching conversation {session_id}...")
            
            conversation_result = await get_conversation_by_id(user_id, session_id)
            
            if not conversation_result.success:
                logger.warning(
                    f"[GenerateConversationTitleAction] ⏭️ SKIPPING - Failed to fetch conversation: "
                    f"{conversation_result.error}"
                )
                return
            
            conversation = conversation_result.data if conversation_result.success else {}
            message_count = conversation.get("messageCount", 0)
            existing_title = conversation.get("title", "").strip()
            
            # Treat "New Conversation" and "Conversation Title Generation..." as placeholders - not real titles
            title_lower = existing_title.lower()
            is_placeholder_title = (
                title_lower == "new conversation" or 
                "conversation title generation" in title_lower
            )
            has_real_title = existing_title and not is_placeholder_title
            
            # 🔍 DIAGNOSTIC LOG: Title check
            title_preview = existing_title[:50] + "..." if existing_title else "None"
            logger.info(
                f"[GenerateConversationTitleAction] 📊 Title check - "
                f"message_count: {message_count}, has_title: {has_real_title}, "
                f"is_placeholder: {is_placeholder_title}, title: '{title_preview}'"
            )
            
            # Generate title if:
            # 1. Conversation doesn't have a real title yet (empty, "New Conversation", or "Conversation Title Generation..." placeholder)
            # 2. We have at least 2 messages (first exchange completed)
            if not has_real_title and message_count >= 2:
                logger.info("[GenerateConversationTitleAction] ✅ Condition met - Triggering title generation...")
                
                # Extract ai_response using centralized function
                from app.models.chat_models import ChatResponse
                from app.utils.structured_output import get_structured_output
                
                chat_response_obj = get_structured_output(run_output, ChatResponse)
                if chat_response_obj:
                    ai_response = chat_response_obj.content
                else:
                    ai_response = run_output.content if hasattr(run_output, 'content') else ""
                    if not isinstance(ai_response, str):
                        ai_response = str(ai_response)
                
                job_id = await trigger_background_job(
                    job_type=JobType.CONVERSATION_TITLE_GENERATION,
                    user_id=user_id,
                    payload={
                        "user_id": user_id,
                        "session_id": session_id,
                        "user_message": context.get("user_message", ""),
                        "ai_response": ai_response,
                        "user_info": context.get("user_info")
                    },
                    priority=JobPriority.LOW
                )
                
                if job_id:
                    logger.info(f"[GenerateConversationTitleAction] ✅ Title generation enqueued: {job_id}")
                else:
                    logger.warning("[GenerateConversationTitleAction] ⚠️ Failed to enqueue title generation job")
            elif has_real_title:
                logger.info(
                    f"[GenerateConversationTitleAction] ⏭️ SKIPPING - Conversation already has title: '{existing_title[:50]}...'"
                )
            else:
                logger.info(
                    f"[GenerateConversationTitleAction] ⏭️ SKIPPING - Not enough messages yet "
                    f"(message_count: {message_count}, need: >= 2)"
                )
                        
        except Exception as e:
            logger.error(f"[GenerateConversationTitleAction] ❌ Error: {str(e)}", exc_info=True)


class TrackContextUsageAction(PostAction):
    """Track context usage for analytics and debugging."""
    
    async def execute(
        self,
        run_output: RunOutput,
        events: List[AgnoRunEvent],
        context: Dict[str, Any]
    ) -> None:
        """Track context usage."""
        try:
            from app.services.context_usage_tracker import context_usage_tracker
            
            enrichment_result = context.get("enriched_context")
            if not enrichment_result:
                return
            
            await context_usage_tracker.track_context_usage(
                user_id=context.get("user_id"),
                output_type=context.get("output_type", "agent"),
                output_id=context.get("session_id") or context.get("note_id") or "",
                enrichment_result=enrichment_result,
                engagement_score=context.get("engagement_score")
            )
            
            logger.debug("[TrackContextUsageAction] Context usage tracked")
            
        except Exception as e:
            logger.debug(f"[TrackContextUsageAction] Error (non-fatal): {str(e)}")


class EnqueueBackgroundTasksAction(PostAction):
    """Enqueue background tasks for post-processing."""
    
    async def execute(
        self,
        run_output: RunOutput,
        events: List[AgnoRunEvent],
        context: Dict[str, Any]
    ) -> None:
        """Enqueue configured background tasks."""
        try:
            from app.background_jobs.job_trigger import trigger_background_job
            from app.background_jobs.types.job_types import JobType, JobPriority
            
            # Get task configuration
            tasks = context.get("background_tasks", [])
            
            for task in tasks:
                if isinstance(task, dict):
                    job_type = task.get("job_type")
                    payload = task.get("payload", {})
                    priority = task.get("priority", JobPriority.LOW)
                    
                    if job_type:
                        job_id = await trigger_background_job(
                            job_type=job_type,
                            user_id=context.get("user_id"),
                            payload=payload,
                            priority=priority
                        )
                        
                        if job_id:
                            logger.debug(f"[EnqueueBackgroundTasksAction] Enqueued {job_type}: {job_id}")
                            
        except Exception as e:
            logger.error(f"[EnqueueBackgroundTasksAction] Error: {str(e)}", exc_info=True)


class UpdateAssignmentFingerprintAction(PostAction):
    """
    Update assignment fingerprint on every user message.
    
    Runs for project conversations (project_id present).
    Extracts structured insights from user messages and updates the fingerprint.
    """
    
    async def execute(
        self,
        run_output: RunOutput,
        events: List[AgnoRunEvent],
        context: Dict[str, Any]
    ) -> None:
        """Update assignment fingerprint on every user message."""
        try:
            project_id = context.get("project_id")
            
            # Only run for project conversations
            if not project_id:
                logger.debug("[UpdateAssignmentFingerprintAction] ⏭️ No project_id in context")
                return
            
            user_id = context.get("user_id")
            user_message = context.get("user_message", "")
            session_id = context.get("session_id")
            
            if not user_id:
                logger.debug(f"[UpdateAssignmentFingerprintAction] ⏭️ No user_id (project: {project_id})")
                return
            
            if not user_message:
                logger.debug(f"[UpdateAssignmentFingerprintAction] ⏭️ No user_message (project: {project_id})")
                return
            
            if not session_id:
                logger.debug(f"[UpdateAssignmentFingerprintAction] ⏭️ No session_id (project: {project_id})")
                return
            
            # Update fingerprint on every message
            from app.agents.project_fingerprint.fingerprint_updater_agent import fingerprint_updater_agent
            
            success = await fingerprint_updater_agent.update_or_create_fingerprint(
                project_id=project_id,
                user_id=user_id,
                user_message=user_message,
                session_id=session_id
            )
            
            if not success:
                logger.warning(f"[UpdateAssignmentFingerprintAction] ⚠️ Fingerprint update failed (project: {project_id})")
            else:
                logger.debug(f"[UpdateAssignmentFingerprintAction] ✅ Fingerprint updated (project: {project_id})")
                
        except Exception as e:
            logger.error(f"[UpdateAssignmentFingerprintAction] Error: {str(e)}", exc_info=True)


class EmbedMessagesAction(PostAction):
    """
    Generates embeddings for user + assistant messages.
    Runs after EVERY assistant response (non-blocking).
    
    PATTERN: Follows note embedding pattern (store in contentEmbeddings table).
    Uses generate_content_embedding() like all other content types.
    """
    
    async def execute(
        self,
        run_output: RunOutput,
        events: List[AgnoRunEvent],
        context: Dict[str, Any]
    ) -> None:
        """
        Embed the latest message exchange.
        
        Args:
            run_output: Agent run output
            events: List of run events
            context: Shared context with conversation_id (session_id)
        """
        try:
            from app.agents.shared_services.embedding_service import generate_content_embedding
            from app.convex_toolkit.api.chat_convex import get_recent_messages
            
            conversation_id = context.get("session_id")
            user_id = context.get("user_id")
            
            if not conversation_id:
                logger.warning("[EmbedMessagesAction] No conversation_id in context")
                return
            
            if not user_id:
                logger.warning("[EmbedMessagesAction] No user_id in context")
                return
            
            # Get latest exchange (user + assistant messages)
            messages_result = await get_recent_messages(conversation_id, limit=2)
            
            if not messages_result.success:
                logger.error(f"[EmbedMessagesAction] Failed to get messages: {messages_result.error}")
                return
            
            messages = messages_result.data if isinstance(messages_result.data, list) else []
            
            if not messages or len(messages) < 2:
                logger.warning(f"[EmbedMessagesAction] No exchange found for conversation {conversation_id}")
                return
            
            user_msg = messages[-2]  # Second to last
            assistant_msg = messages[-1]  # Last
            
            # Embed each message using standard pattern (like notes)
            # Fire-and-forget via safe_create_task (non-blocking with error handling)
            from app.utility.async_task_manager import safe_create_task
            
            for msg in [user_msg, assistant_msg]:
                msg_id = msg.get("_id")
                msg_role = msg.get("role", "unknown")
                msg_content = msg.get("content", "")
                msg_user_id = msg.get("userId", user_id)
                
                if not msg_content or not msg_content.strip():
                    logger.warning(f"[EmbedMessagesAction] Skipping empty message {msg_id}")
                    continue
                
                # Generate title for embedding
                title = f"Message - {msg_role.capitalize()}"
                if len(msg_content) > 50:
                    title = f"{title}: {msg_content[:50]}..."
                
                # Store in contentEmbeddings table (standard pattern)
                safe_create_task(
                    generate_content_embedding(
                        user_id=msg_user_id,
                        content_id=msg_id,
                        content_type="message",
                        title=title,
                        content=msg_content,
                        store_in_db=True,
                        metadata={
                            "conversationId": conversation_id,
                            "role": msg_role
                        }
                    ),
                    task_name="embedding_generation_message",
                    logger_instance=logger
                )
                
                logger.info(f"[EmbedMessagesAction] 🚀 Triggered embedding for {msg_role} message {msg_id}")
            
            logger.info(f"[EmbedMessagesAction] ✅ Embedding tasks created for conversation {conversation_id}")
            
        except Exception as e:
            logger.error(f"[EmbedMessagesAction] Failed: {str(e)}", exc_info=True)
            # Do NOT raise - post-actions should never block the main response


class OrchestratorAnalysisAction(PostAction):
    """
    Thin wrapper for orchestrator service with intelligent rate limiting.
    
    Lyra Track 1: Dual-agent chat architecture.
    - Chat streams response
    - Orchestrator analyzes in background + creates/triggers widgets
    
    SAFETY GUARANTEES:
    - 60 second timeout prevents hanging
    - Silent failures never block chat
    - A2A notes stored in memory (not Convex)
    - Rate limiting prevents spam
    
    Rate Limiting:
    - Uses IntelligentTrigger service to prevent spam
    - Min 10 messages between orchestrations
    - Min 5 minutes between orchestrations
    - Only triggers on meaningful project changes
    
    All logic is in orchestrator_service.py (clean separation).
    """
    
    async def execute(
        self,
        run_output: RunOutput,
        events: List[AgnoRunEvent],
        context: Dict[str, Any]
    ) -> None:
        """Run orchestrator service with intelligent rate limiting."""
        # 🔍 ENTRY LOG - Confirm action is being called
        logger.info("[OrchestratorAction] 🎬 STARTED - PostAction invoked")
        
        try:
            # Extract context
            user_id = context.get("user_id")
            project_id = context.get("project_id")
            # Get conversation ID - prefer final_session_id from PersistConversationAction
            # (which runs before this action and sets the actual conversation ID)
            conversation_id = context.get("final_session_id") or context.get("conversation_id") or context.get("session_id")
            
            logger.info(
                f"[OrchestratorAction] 📋 Context extracted - "
                f"user_id: {bool(user_id)}, "
                f"project_id: {project_id if project_id else 'None'}, "
                f"conversation_id: {bool(conversation_id)}"
            )
            
            # Only run for project conversations
            if not project_id or not user_id:
                logger.info(
                    f"[OrchestratorAction] ⏭️ SKIPPING - Missing required IDs | "
                    f"user_id: {bool(user_id)}, project_id: {bool(project_id)}"
                )
                return
            
            # ✅ STRUCTURED OUTPUT DETECTION - Read hasQuestions from ChatResponse model
            # Replaces pattern matching with reliable structured data
            has_questions = False
            awaiting_user_response = False
            chat_response_data = None
            
            try:
                from app.models.chat_models import ChatResponse
                from app.utils.structured_output import get_structured_output
                
                # Extract structured output from run_output using centralized function
                chat_response_data = get_structured_output(run_output, ChatResponse)
                
                if chat_response_data:
                    has_questions = chat_response_data.hasQuestions
                    awaiting_user_response = chat_response_data.awaitingUserResponse
                    logger.info(
                        f"[OrchestratorAction] ✅ Using structured output: "
                        f"hasQuestions={has_questions}, awaitingUserResponse={awaiting_user_response}"
                    )
                # Fallback: Check context for structured output (passed from chat_agent)
                elif context.get("chat_response"):
                    chat_response_data = context.get("chat_response")
                    has_questions = chat_response_data.get("hasQuestions", False) if isinstance(chat_response_data, dict) else getattr(chat_response_data, "hasQuestions", False)
                    awaiting_user_response = chat_response_data.get("awaitingUserResponse", False) if isinstance(chat_response_data, dict) else getattr(chat_response_data, "awaitingUserResponse", False)
                    logger.info(
                        f"[OrchestratorAction] ✅ Using structured output from context: "
                        f"hasQuestions={has_questions}, awaitingUserResponse={awaiting_user_response}"
                    )
                else:
                    # Backward compatibility: No structured output available, proceed normally
                    logger.info(
                        f"[OrchestratorAction] ⚠️ No structured output available, proceeding normally "
                        f"(backward compatibility with plain text responses)"
                    )
            except Exception as e:
                logger.error(
                    f"[OrchestratorAction] ❌ Error reading structured output: {e}",
                    exc_info=True
                )
                # Continue to orchestrator on error (fail gracefully)
            
            # If chat has questions and is awaiting user response, skip orchestrator
            if has_questions and awaiting_user_response:
                logger.info(
                    f"[OrchestratorAction] ⏸️ PAUSED - Chat has questions, waiting for user response. "
                    f"hasQuestions={has_questions}, awaitingUserResponse={awaiting_user_response}"
                )
                return
            
            # INTELLIGENT TRIGGER CHECK - prevent orchestrator spam
            logger.info(f"[OrchestratorAction] 🔍 Checking intelligent trigger...")
            
            from app.services.intelligent_triggers import get_intelligent_trigger
            trigger = await get_intelligent_trigger()
            
            logger.info(f"[OrchestratorAction] ✅ Trigger service obtained, evaluating...")
            
            
            
            # should_run = await trigger.should_orchestrate(
            #     project_id=project_id,
            #     user_id=user_id,
            #     conversation_id=conversation_id
            # )
            
            # logger.info(
            #     f"[OrchestratorAction] 📊 Trigger decision: should_run={should_run} | "
            #     f"project: {project_id}"
            # )
            
            # if not should_run:
            #     logger.info(
            #         f"[OrchestratorAction] ⏭️ SKIPPING orchestration - "
            #         f"rate limit active or insufficient messages (project: {project_id})"
            #     )
            #     return
            
            # Record that orchestration is running
            logger.info(f"[OrchestratorAction] 📝 Recording orchestration...")
            await trigger.record_orchestration(project_id)
            
            logger.info(
                f"[OrchestratorAction] 🚀 RUNNING ORCHESTRATION (project: {project_id})"
            )
            
            # Get chat output using centralized function
            from app.models.chat_models import ChatResponse
            from app.utils.structured_output import get_structured_output
            
            chat_response_obj = get_structured_output(run_output, ChatResponse)
            if chat_response_obj:
                chat_output = chat_response_obj.content
            # Check if chat_response_data is available (from context)
            elif chat_response_data and isinstance(chat_response_data, ChatResponse):
                chat_output = chat_response_data.content
            # Fallback: use content as string
            else:
                chat_output = run_output.content if hasattr(run_output, 'content') else str(run_output)
                if not isinstance(chat_output, str):
                    chat_output = str(chat_output)
            
            if not chat_output:
                chat_output = ""
            
            # Now safe to use string operations
            chat_output_preview = chat_output[:100] + "..." if len(chat_output) > 100 else chat_output
            logger.info(
                f"[OrchestratorAction] 💬 Chat output extracted - "
                f"length: {len(chat_output)} chars | preview: {chat_output_preview}"
            )
            
            # Get user input for feedback extraction
            user_input = context.get("user_message", "")
            
            # Log user_input value when passed to orchestrator
            if user_input:
                user_input_preview = user_input[:200] + "..." if len(user_input) > 200 else user_input
                logger.info(
                    f"[OrchestratorAction] 📤 Passing user_input to orchestrator - "
                    f"length: {len(user_input)} chars, preview: '{user_input_preview}'"
                )
            else:
                logger.debug(f"[OrchestratorAction] ⚠️ No user_input available (user_message is None/empty)")
            
            # Get IDs from context - these MUST be set by PersistConversationAction
            # PersistConversationAction should extract them from project when available
            fingerprint_id = context.get("fingerprint_id")
            cognitive_field_id = context.get("cognitive_field_id")
            
            # IDs are required - fail if missing
            if not conversation_id:
                logger.error(f"[OrchestratorAction] ❌ Missing conversation_id - cannot orchestrate")
                return
            if not fingerprint_id:
                logger.error(f"[OrchestratorAction] ❌ Missing fingerprint_id - cannot orchestrate (should be set by PersistConversationAction)")
                return
            if not cognitive_field_id:
                logger.error(f"[OrchestratorAction] ❌ Missing cognitive_field_id - cannot orchestrate (should be set by PersistConversationAction)")
                return
            
            logger.info(
                f"[OrchestratorAction] 📋 All IDs available - "
                f"conversation={conversation_id}, fingerprint={fingerprint_id}, cognitive_field={cognitive_field_id}"
            )
            
            # Delegate to orchestrator service (with comprehensive exception handling)
            logger.info(f"[OrchestratorAction] 🎯 Delegating to orchestrator service...")
            try:
                from app.agents.chat_engine.orchestrator_service import get_orchestrator_service
                orchestrator = get_orchestrator_service()
                
                # PT:56 (Early Tool Selection): Extract tool selection from chat metadata
                # PT:57 (Parallel Tool Execution): Support multiple tools
                tool_selection = context.get("tool_selection")
                selected_tool = None
                selected_tools = []
                if tool_selection and isinstance(tool_selection, dict):
                    selected_tool = tool_selection.get("selected_tool")  # Primary tool (backward compatibility)
                    selected_tools = tool_selection.get("selected_tools", [])  # All tools (Phase 4: parallel execution)
                    if selected_tools:
                        logger.info(
                            f"[OrchestratorAction] 🔧 Using chat-selected tools: {selected_tools} "
                            f"(confidence: {tool_selection.get('confidence', 0):.2f}, count: {len(selected_tools)})"
                        )
                    elif selected_tool:
                        logger.info(
                            f"[OrchestratorAction] 🔧 Using chat-selected tool: {selected_tool} "
                            f"(confidence: {tool_selection.get('confidence', 0):.2f})"
                        )
                
                logger.info(f"[OrchestratorAction] 🤖 Calling analyze_and_orchestrate...")
                
                # SAFETY: Add timeout to prevent hanging (orchestrator should never block chat)
                import asyncio
                try:
                    a2a_note = await asyncio.wait_for(
                        orchestrator.analyze_and_orchestrate(
                            user_id=user_id,
                            project_id=project_id,
                            chat_output=chat_output,
                            conversation_id=conversation_id,
                            fingerprint_id=fingerprint_id,
                            cognitive_field_id=cognitive_field_id,
                            user_input=user_input,  # Pass user input for feedback extraction
                            selected_tool=selected_tool,  # PT:56: Pass chat-selected tool to orchestrator (backward compatibility)
                            selected_tools=selected_tools  # PT:57: Pass all chat-selected tools (Phase 4: parallel execution)
                        ),
                        timeout=60.0  # 60 second timeout - orchestrator is background
                    )
                except asyncio.TimeoutError:
                    logger.error(f"[OrchestratorAction] ⏱️ TIMEOUT after 60s - skipping orchestration")
                    return  # Silent failure - don't block chat
                except Exception as e:
                    logger.error(f"[OrchestratorAction] ❌ Exception calling orchestrator: {e}", exc_info=True)
                    return  # Silent failure - don't block chat
            except Exception as e:
                logger.error(f"[OrchestratorAction] ❌ Failed to get orchestrator service: {e}", exc_info=True)
                return  # Silent failure - don't block chat
            
            # Log context flow summary
            logger.info(
                f"[OrchestratorAction] 🔄 Context flow: chat → orchestrator → widget execution - "
                f"user_input_length: {len(user_input) if user_input else 0}, "
                f"chat_output_length: {len(chat_output) if chat_output else 0}"
            )
            
            logger.info(
                f"[OrchestratorAction] 📬 Orchestrator returned A2A note - "
                f"type: {type(a2a_note).__name__}"
            )
            
            # Store A2A note in Convex (persistent storage)
            try:
                from app.convex_toolkit.api.a2a_notes_convex import store_a2a_note
                
                a2a_dict = a2a_note.model_dump() if hasattr(a2a_note, 'model_dump') else {}
                
                # Store in Convex with project/conversation context
                store_result = await store_a2a_note(
                    agent_id="orchestrator",
                    report=a2a_dict,
                    project_id=project_id,
                    conversation_id=conversation_id
                )
                
                if store_result.success:
                    logger.info(f"[OrchestratorAction] 💾 A2A note stored in Convex")
                    
                    # Extract feedback signals from A2A note metadata and store for prompt learning
                    if "feedback_signals" in a2a_dict.get("metadata", {}):
                        try:
                            from app.services.unified_feedback_service import get_unified_feedback_service
                            from app.models.feedback_models import FeedbackSignals
                            
                            unified_feedback_service = get_unified_feedback_service()
                            feedback_signals_dict = a2a_dict["metadata"]["feedback_signals"]
                            
                            # Convert dict back to FeedbackSignals model
                            feedback_signals = FeedbackSignals(**feedback_signals_dict)
                            
                            # Store feedback signals for any widgets created/updated
                            widget_action_result = a2a_dict.get("metadata", {}).get("widget_action_result")
                            if widget_action_result:
                                # Extract widget_id from result
                                widget_id_for_feedback = widget_action_result
                                if isinstance(widget_action_result, dict):
                                    widget_id_for_feedback = widget_action_result.get("widget_id") or widget_action_result.get("_id")
                                
                                if widget_id_for_feedback:
                                    await unified_feedback_service.store_prompt_feedback(
                                        widget_id=str(widget_id_for_feedback),
                                        operation="widget_execution",
                                        feedback_signals=feedback_signals,
                                        user_id=user_id
                                    )
                                    logger.info(
                                        f"[OrchestratorAction] ✅ Stored feedback signals from A2A note - "
                                        f"widget={widget_id_for_feedback}, sentiment={feedback_signals.sentiment}"
                                    )
                        except Exception as e:
                            logger.error(f"[OrchestratorAction] Failed to process feedback signals from A2A note: {e}", exc_info=True)
                    
                    # Post announcement as conversation message
                    try:
                        from app.agents.widget_agents.conversational_entity_factory import get_conversational_factory
                        factory = get_conversational_factory()
                        
                        # Extract announcement text
                        announcement_text = a2a_note.announcement if hasattr(a2a_note, 'announcement') else a2a_dict.get('announcement', 'Orchestration complete')
                        
                        # Post A2A announcement as message
                        announcement_result = await factory.post_a2a_announcement(
                            project_id=project_id,
                            user_id=user_id,
                            agent_id="orchestrator",
                            announcement=announcement_text,
                            a2a_metadata=a2a_dict,
                            conversation_id=conversation_id
                        )
                        
                        if announcement_result.success:
                            logger.info(f"[OrchestratorAction] ✅ Posted A2A announcement to conversation")
                        else:
                            logger.warning(f"[OrchestratorAction] ⚠️ Failed to post A2A announcement: {announcement_result.error}")
                    except Exception as announcement_error:
                        logger.error(f"[OrchestratorAction] ❌ Failed to post A2A announcement: {announcement_error}", exc_info=True)
                        # Continue anyway - announcement failure shouldn't block orchestration
                else:
                    logger.warning(f"[OrchestratorAction] ⚠️ A2A storage failed: {store_result.error}")
                    
            except Exception as store_error:
                logger.error(f"[OrchestratorAction] ❌ A2A storage exception: {store_error}")
                # Continue anyway - storage failure shouldn't block orchestration
            
            # Also store in context for immediate access by other agents
            context["orchestrator_a2a"] = a2a_dict
            
            # Post orchestrator completion message to conversation (for frontend input enable)
            try:
                from app.agents.widget_agents.conversational_entity_factory import get_conversational_factory
                import time
                
                # Check if widgets were created (for content message only)
                widget_action_result = a2a_note.metadata.get("widget_action_result") if hasattr(a2a_note, 'metadata') else {}
                has_widgets = bool(widget_action_result)
                
                # ✅ FIX: Removed 'metadata' field - Convex validator doesn't allow it
                # Widget action result is already stored in A2A note, no need to duplicate
                message = {
                    "content": "Orchestration complete" + (" - widgets created" if has_widgets else ""),
                    "role": "assistant",
                    "timestamp": int(time.time() * 1000),
                    "contentType": "orchestrator_complete"
                    # metadata field removed - was causing 500 error
                }
                
                factory = get_conversational_factory()
                result = await factory._post_to_conversation(
                    project_id=project_id,
                    user_id=user_id,
                    message=message,
                    conversation_id=conversation_id
                )
                
                if result.success:
                    logger.info(f"[OrchestratorAction] ✅ Posted completion message to conversation")
                else:
                    logger.warning(f"[OrchestratorAction] ⚠️ Failed to post completion message: {result.error}")
            except Exception as completion_error:
                logger.error(f"[OrchestratorAction] ❌ Failed to post completion message: {completion_error}", exc_info=True)
                # Continue anyway - completion message failure shouldn't block orchestration
            
            logger.info(
                f"[OrchestratorAction] ✅ COMPLETE for project {project_id} | "
                f"Total execution successful"
            )
            
        except Exception as e:
            logger.error(
                f"[OrchestratorAction] ❌ FAILED with exception | "
                f"Error type: {type(e).__name__} | "
                f"Message: {str(e)}",
                exc_info=True
            )
            # Silent failure - orchestrator errors don't impact chat


class EnqueueContextEnrichmentFeedbackAction(PostAction):
    """
    Enqueue context enrichment feedback job (delayed for engagement computation).
    
    This MAB system learns which enrichment strategies work best per user.
    Uses implicit feedback (engagement score) computed from conversation patterns.
    Explicit ratings will also update this system via the feedback endpoint.
    """
    
    async def execute(
        self,
        run_output: RunOutput,
        events: List[AgnoRunEvent],
        context: Dict[str, Any]
    ) -> None:
        """Enqueue context enrichment feedback job with delay for engagement calculation."""
        try:
            from app.background_jobs.job_triggers import trigger_context_enrichment_feedback
            from app.convex_toolkit.api.chat_convex import get_conversation_by_id
            
            enrichment_metadata = context.get("enrichment_metadata")
            if not enrichment_metadata:
                logger.debug("[EnqueueContextEnrichmentFeedback] No enrichment_metadata found")
                return
            
            user_id = context.get("user_id")
            session_id = context.get("session_id")
            
            if not user_id:
                logger.warning("[EnqueueContextEnrichmentFeedback] Missing user_id")
                return
            
            # Context Enrichment MAB feedback (delayed - 60s for engagement calculation)
            context_decision_id = enrichment_metadata.get("decision_id")
            if context_decision_id and session_id:
                try:
                    # Get actual message index from conversation
                    message_index = 0  # Default fallback
                    try:
                        conversation_result = await get_conversation_by_id(user_id, session_id)
                        if conversation_result.success:
                            conversation = conversation_result.data or {}
                            messages = conversation.get("messages", []) if conversation else []
                            message_index = len(messages) - 1  # Last message index
                    except Exception as conv_error:
                        logger.warning(f"[EnqueueContextEnrichmentFeedback] Error calculating message index: {str(conv_error)}")
                    
                    context_feedback_job_id = await trigger_context_enrichment_feedback(
                        user_id=user_id,
                        decision_id=context_decision_id,
                        conversation_id=session_id,
                        message_index=message_index,
                        agent_type="chat",
                        delay_seconds=60  # Short delay for engagement calculation
                    )
                    
                    if context_feedback_job_id:
                        logger.info(
                            f"[EnqueueContextEnrichmentFeedback] ✅ Scheduled context enrichment feedback job {context_feedback_job_id} | "
                            f"decision: {context_decision_id} | delay: 60s"
                        )
                    else:
                        logger.warning(
                            f"[EnqueueContextEnrichmentFeedback] Failed to schedule context enrichment feedback job | "
                            f"decision: {context_decision_id}"
                        )
                except Exception as e:
                    logger.error(
                        f"[EnqueueContextEnrichmentFeedback] Exception scheduling context enrichment feedback: {str(e)}",
                        exc_info=True
                    )
            else:
                logger.debug("[EnqueueContextEnrichmentFeedback] No context decision_id found in metadata")
                
        except Exception as e:
            logger.error(f"[EnqueueContextEnrichmentFeedback] Error: {str(e)}", exc_info=True)


class StoreToolResultsA2ANoteAction(PostAction):
    """
    Store tool execution results (including complete raw output) in A2A notes.
    
    Pattern: PT:50 (Tool Executor Agent Type)
    Works for any agent type that uses tools (tool_artifact_executor, widget_artifact_executor, etc.)
    Stores ENTIRE raw output so artifact generator can use it.
    """
    
    async def execute(
        self,
        run_output: RunOutput,
        events: List[AgnoRunEvent],
        context: Dict[str, Any]
    ) -> None:
        """Store tool execution results in A2A notes (tool_artifact_executor always posts, others only if tools used)."""
        try:
            from app.convex_toolkit.api.a2a_notes_convex import store_a2a_note
            
            # Log entry for debugging
            agent_id = context.get("agent_id") or context.get("agent_type") or "unknown"
            agent_type = context.get("agent_type") or agent_id
            logger.info(
                f"[StoreToolResultsA2ANote] 🔍 Executing for agent: {agent_id} | "
                f"agent_type={agent_type} | "
                f"Events: {len(events)} | Messages: {len(run_output.messages) if hasattr(run_output, 'messages') else 0} | "
                f"Context keys: {list(context.keys())}"
            )
            
            # Extract complete raw output
            content = run_output.content if hasattr(run_output, 'content') else str(run_output)
            
            # Extract tool call information from events
            tool_calls = []
            logger.info(f"[StoreToolResultsA2ANote] Checking {len(events)} events for tool calls")
            for event in events:
                # Handle both event_type (Python) and eventType (alias) access
                event_type = getattr(event, 'event_type', None) or getattr(event, 'eventType', None)
                if event_type and event_type in ["ToolCallStarted", "ToolCallCompleted"]:
                    event_data = getattr(event, 'event', {}) or {}
                    if isinstance(event_data, dict):
                        tool_calls.append({
                            "event_type": event_type,
                            "tool_name": event_data.get("name", "unknown"),
                            "args": event_data.get("args", {}),
                            "result": event_data.get("result")
                        })
            
            # Extract tool calls from messages (fallback) - CRITICAL: This is the primary source for Gemini
            # Pattern: Tool calls are in messages[].tool_calls, not run_output.tool_calls (which doesn't exist)
            # Wall of Shame: 2025-01-27 - Coordinator checked run_output.tool_calls (doesn't exist) → False warning
            if hasattr(run_output, 'messages'):
                logger.info(f"[StoreToolResultsA2ANote] Checking {len(run_output.messages)} messages for tool calls")
                for idx, msg in enumerate(run_output.messages):
                    # Check if message has tool_calls attribute
                    if hasattr(msg, 'tool_calls'):
                        msg_tool_calls = msg.tool_calls
                        logger.info(f"[StoreToolResultsA2ANote] Message {idx}: has tool_calls={msg_tool_calls is not None}, type={type(msg_tool_calls)}")
                        if msg_tool_calls:
                            logger.info(f"[StoreToolResultsA2ANote] Message {idx}: Found {len(msg_tool_calls)} tool calls")
                            for tc in msg_tool_calls:
                                if isinstance(tc, dict):
                                    func = tc.get('function', {})
                                    tool_name = func.get('name', 'unknown') if isinstance(func, dict) else 'unknown'
                                    args_str = func.get('arguments', '{}') if isinstance(func, dict) else '{}'
                                    
                                    # Parse JSON arguments if string
                                    try:
                                        import json
                                        args = json.loads(args_str) if isinstance(args_str, str) else args_str
                                    except:
                                        args = args_str
                                    
                                    tool_calls.append({
                                        "event_type": "ToolCallFromMessage",
                                        "tool_name": tool_name,
                                        "args": args,
                                        "result": None  # Result in later message
                                    })
                                    logger.info(f"[StoreToolResultsA2ANote] Added tool call: {tool_name} with args: {args}")
            
            # Get agent_id from context (fallback to agent_type or default)
            agent_id = context.get("agent_id") or context.get("agent_type") or "tool_artifact_executor"
            agent_type = context.get("agent_type") or agent_id
            
            # CRITICAL: tool_artifact_executor agents ALWAYS post A2A notes (even if no tool calls detected)
            # This ensures raw output flows to other agents regardless of tool call status
            # Pattern: PT:54 (Dual Executor Architecture) - tool_artifact_executor handles tools + artifacts
            # DEPRECATED: tool_executor removed (Phase 7) - replaced by tool_artifact_executor
            is_tool_executor = agent_type == "tool_artifact_executor" or agent_id == "tool_artifact_executor"
            
            if len(tool_calls) == 0:
                if is_tool_executor:
                    logger.info(
                        f"[StoreToolResultsA2ANote] 🔧 tool_executor agent - storing A2A note even without tool calls | "
                        f"Output length: {len(content)} | agent_type={agent_type}, agent_id={agent_id}"
                    )
                    # Continue to store A2A note with raw output (no early return)
                else:
                    logger.warning(
                        f"[StoreToolResultsA2ANote] ⚠️ No tool calls detected for {agent_type} - skipping A2A note storage"
                    )
                    return
            else:
                logger.info(
                    f"[StoreToolResultsA2ANote] ✅ Detected {len(tool_calls)} tool calls | "
                    f"agent_type={agent_type}, agent_id={agent_id}, is_tool_executor={is_tool_executor}"
                )
            
            # PT:51 (Dynamic Tool-to-Artifact Pipeline): Protected two-layer format for raw tool data integrity
            # Layer 1: Immutable Raw Data (protected, never modified by artifact generator)
            import time
            raw_tool_data = {
                "content": content,  # ENTIRE raw output (never modified)
                "tool_calls": tool_calls,  # All tool calls with results (never modified)
                "data_type": "raw_tool_data",  # Signals immutability
                "timestamp": int(time.time() * 1000),  # For verification
                "tool_count": len(tool_calls)
            }
            
            # Layer 2: Metadata (mutable, for context)
            report = {
                # Layer 1: IMMUTABLE RAW DATA (protected)
                "raw_tool_data": raw_tool_data,
                # Layer 2: METADATA (mutable, for context)
                "announcement": f"Tool execution completed ({agent_id})",
                "status": "completed",
                "agent_id": agent_id
            }
            
            # Store in A2A notes
            project_id = context.get("project_id")
            conversation_id = context.get("conversation_id") or context.get("session_id")
            
            logger.info(
                f"[StoreToolResultsA2ANote] 📤 Storing A2A note | "
                f"agent_id={agent_id}, agent_type={agent_type}, is_tool_executor={is_tool_executor} | "
                f"project_id={project_id}, conversation_id={conversation_id} | "
                f"tool_calls={len(tool_calls)}, content_length={len(content)}"
            )
            
            store_result = await store_a2a_note(
                agent_id=agent_id,
                report=report,
                project_id=project_id,
                conversation_id=conversation_id
            )
            
            if store_result.success:
                logger.info(
                    f"[StoreToolResultsA2ANote] ✅ Stored tool results to A2A notes | "
                    f"Agent: {agent_id} | Tool calls: {len(tool_calls)} | Output length: {len(content)} | "
                    f"Note stored successfully"
                )
            else:
                logger.error(
                    f"[StoreToolResultsA2ANote] ❌ Failed to store A2A note: {store_result.error} | "
                    f"agent_id={agent_id}, project_id={project_id}, conversation_id={conversation_id}"
                )
                
        except Exception as e:
            logger.error(f"[StoreToolResultsA2ANote] Error: {str(e)}", exc_info=True)


# Registry of available actions
ACTION_REGISTRY = {
    "SaveNote": SaveNoteAction,
    "AddToProject": AddToProjectAction,
    "PublishBriefing": PublishBriefingAction,
    "ScheduleFollowUp": ScheduleFollowUpAction,
    "ConvergenceFeedback": ConvergenceFeedbackAction,
    "SuggestionTrigger": SuggestionTriggerAction,
    "PersistConversation": PersistConversationAction,
    "AddToCrystalDam": AddToCrystalDamAction,
    "GenerateConversationTitle": GenerateConversationTitleAction,
    "TrackContextUsage": TrackContextUsageAction,
    "EnqueueBackgroundTasks": EnqueueBackgroundTasksAction,
    "UpdateAssignmentFingerprint": UpdateAssignmentFingerprintAction,
    "EmbedMessages": EmbedMessagesAction,
    "OrchestratorAnalysis": OrchestratorAnalysisAction,  # Lyra Track 1: Dual-agent chat orchestration
    "EnqueueContextEnrichmentFeedback": EnqueueContextEnrichmentFeedbackAction,
    "StoreToolResultsA2ANote": StoreToolResultsA2ANoteAction,  # PT:50: Store tool results in A2A notes (any agent type)
    # DEPRECATED: StoreToolExecutorA2ANote removed (Phase 7) - use StoreToolResultsA2ANote instead
    # "StoreToolExecutorA2ANote": StoreToolResultsA2ANoteAction,  # Removed - tool_executor deprecated
}


async def execute_post_actions(
    action_names: List[str],
    run_output: RunOutput,
    events: List[AgnoRunEvent],
    context: Dict[str, Any]
) -> None:
    """
    Execute a list of post actions in order.
    
    Args:
        action_names: List of action names to execute
        run_output: Agent run output
        events: List of run events
        context: Shared context for all actions
    """
    logger.info(
        f"[PostActions] 🚀 execute_post_actions called | "
        f"action_names={action_names} | "
        f"action_count={len(action_names)} | "
        f"events={len(events)} | "
        f"context keys={list(context.keys())}"
    )
    
    if not action_names:
        logger.warning(f"[PostActions] ⚠️ No post-actions to execute (empty list)")
        return
    
    for action_name in action_names:
        logger.info(f"[PostActions] 🔍 Processing action: {action_name}")
        action_class = ACTION_REGISTRY.get(action_name)
        if not action_class:
            logger.error(
                f"[PostActions] ❌ Unknown action: {action_name} | "
                f"Available actions: {list(ACTION_REGISTRY.keys())}"
            )
            continue
        
        logger.info(f"[PostActions] ✅ Found action class: {action_class.__name__}")
        try:
            action = action_class()
            logger.info(f"[PostActions] 📤 Executing action: {action_name}")
            await action.execute(run_output, events, context)
            logger.info(f"[PostActions] ✅ Action {action_name} completed successfully")
        except Exception as e:
            # Log but don't fail the pipeline
            logger.error(
                f"[PostActions] ❌ Action {action_name} failed: {str(e)}",
                exc_info=True
            )
    
    logger.info(f"[PostActions] ✅ All post-actions execution completed")


# Import other action modules to register them
try:
    from app.agents.shared import intelligence_post_actions
    from app.agents.shared import generic_post_actions
except ImportError as e:
    logger.debug(f"[PostActions] Some action modules not available: {e}")
