"""
Main Chat Agent Implementation

Handles the core chat processing logic using the agent factory.
This is the main chat agent that processes user messages and generates responses.

Uses shared context enrichment service to fetch user info, crystals, and relevant
content - ensuring consistent context quality across all agent types.
"""
import asyncio
import json
import time
import uuid
from typing import Dict, Any, Optional, List
from app.agents.agent_factory import create_agent, AIModelConfig
from app.agents.chat_engine.chat_utilities.memory_manager import MemoryManager
from app.agents.chat_engine.chat_utilities.suggestion_manager import SuggestionManager
from app.convex_toolkit.api.chat_convex import (
    create_conversation, add_message_to_conversation
)
from app.agents.shared.context_enrichment_service import context_enrichment_service, ContextEnrichmentService
from app.utils.runoutput_utils import extract_content_from_runoutput
from app.services.file_service import file_service
from app.services.context_usage_tracker import context_usage_tracker
from app.agents.chat_engine.validation.input_validator import validate_chat_inputs
from app.agents.chat_engine.persistence.message_formatter import (
    format_file_attachments, create_user_message, create_assistant_message
)
from app.agents.chat_engine.core.context_preparation import enrich_chat_context, ContextEnrichmentResult
from app.agents.chat_engine.core.agent_factory_wrapper import create_chat_agent
from app.agents.chat_engine.core.message_processor import (
    prepare_agent_input, process_file_attachments_multimodal, prepare_message_processing
)
from app.agents.chat_engine.core.response_generator import (
    generate_response, generate_streaming_response
)
from app.agents.chat_engine.persistence.conversation_manager import persist_conversation
from app.background_jobs.job_trigger import trigger_background_job
from app.background_jobs.types.job_types import JobType, JobPriority
from app.agents.persona_crystallization.crystal_dam.crystal_dam import add_chat_content
import logging

logger = logging.getLogger(__name__)


class ChatAgent:
    """Main chat agent for processing user messages and generating responses."""
    
    def __init__(
        self,
        project_id: Optional[str] = None,
        widget_id: Optional[str] = None,
        widget_output_id: Optional[str] = None,
        conversation_type: Optional[str] = "general"
    ):
        self.memory = MemoryManager()
        self.suggestion_manager = SuggestionManager(self.memory)
        self.file_service = file_service
        # Store context for conversation creation
        self.project_id = project_id
        self.widget_id = widget_id
        self.widget_output_id = widget_output_id
    
    
    async def process_message(
        self,
        input_text: str,
        user_id: str,
        is_first_message: bool = True,
        session_id: Optional[str] = None,
        user_info: Optional[str] = None,
        notepad_context: Optional[Dict[str, Any]] = None,
        file_attachments: Optional[list] = None,
        # Context parameters
        project_id: Optional[str] = None,
        widget_id: Optional[str] = None,
        widget_output_id: Optional[str] = None,
        conversation_type: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Process a user message and generate a response.
        
        Args:
            input_text: The user's message
            user_id: The user ID
            is_first_message: Whether this is the first message in the conversation
            session_id: Optional session/conversation ID
            user_info: Optional user context information
            notepad_context: Optional notepad context
            file_attachments: Optional list of file attachments
            project_id: Optional project context
            widget_id: Optional widget context
            widget_output_id: Optional widget output context
            conversation_type: Optional conversation type (general, widget_prompt, discovery)
            
        Returns:
            Dictionary containing response and metadata
        """
        # Update context if provided (allows per-message override)
        if project_id is not None:
            self.project_id = project_id
        if widget_id is not None:
            self.widget_id = widget_id
        if widget_output_id is not None:
            self.widget_output_id = widget_output_id
        if conversation_type is not None:
            self.conversation_type = conversation_type
        try:
            # Validate and sanitize inputs
            safe_user_id, safe_session_id = validate_chat_inputs(user_id, session_id)
            
            # Store enrichment result and metadata for MAB learning and context tracking
            enrichment_result = None
            enrichment_metadata = None
            
            logger.debug(
                f"[ChatAgent] Processing start - user: {safe_user_id} | "
                f"session: {safe_session_id} | has_user_info: {bool(user_info)}"
            )
            
            # Get memory key for this conversation
            memory_key = self.memory.get_key(safe_user_id, safe_session_id)
            
            # Load conversation history if session_id provided and this isn't the first message
            if safe_session_id and not is_first_message:
                # BACKWARD COMPATIBILITY: Handle both legacy and Convex IDs
                is_legacy = self._is_legacy_frontend_id(safe_session_id)
                
                if is_legacy:
                    # Legacy path: Look up Convex ID from mapping
                    convex_conversation_id = self.memory.convex_conversation_ids.get(memory_key)
                    if convex_conversation_id:
                        await self.memory.load_conversation_history(safe_user_id, convex_conversation_id)
                    else:
                        logger.warning(
                            f"[ChatAgent] Legacy ID {safe_session_id} has no mapping, "
                            f"skipping history load (will create new conversation)"
                        )
                else:
                    # New path: session_id IS the Convex ID
                    await self.memory.load_conversation_history(safe_user_id, safe_session_id)
            
            # Get or enhance user info if not provided
            # MAB now controls all context enrichment decisions automatically
            if not user_info:
                try:
                    logger.debug(f"[ChatAgent] Enriching context - user: {safe_user_id}")
                    
                    # Use context preparation module
                    context_result = await enrich_chat_context(
                        user_id=safe_user_id,
                        user_message=input_text,
                        user_info=user_info
                    )
                    
                    user_info = context_result.user_info
                    enrichment_result = context_result.enrichment_result
                    enrichment_metadata = context_result.enrichment_metadata
                    strategy = context_result.strategy
                    
                    # Format enriched context using centralized formatting
                    if enrichment_result:
                        user_info = ContextEnrichmentService.format_enriched_context(
                            enrichment_result,
                            include_vector_context=True,
                            include_shard_context=True
                        )
                        
                        # Update enrichment metadata with strategy info
                        if context_result.enrichment_metadata and isinstance(context_result.enrichment_metadata, dict):
                            # Add MAB decision info for feedback loop
                            context_result.enrichment_metadata["decision_id"] = strategy.get("decision_id") if strategy else None
                            context_result.enrichment_metadata["arm_id"] = strategy.get("arm_id") if strategy else None
                        
                        metadata = enrichment_result.get("enrichment_metadata", {})
                        logger.debug(
                            f"[ChatAgent] Context: {len(user_info)} chars | "
                            f"Crystals: {metadata.get('crystal_count', 0)} | "
                            f"Vector: {metadata.get('relevant_content_count', 0)} | "
                            f"Shards: {metadata.get('relevant_shard_count', 0)}"
                        )
                    else:
                        user_info = ""
                        logger.warning(f"[ChatAgent] No context available - user: {safe_user_id}")
                except Exception as e:
                    logger.error(
                        f"[ChatAgent] CONTEXT FAILED - user: {safe_user_id} | Error: {str(e)}",
                        exc_info=True
                    )
                    user_info = ""
            elif user_info:
                logger.debug(f"[ChatAgent] Using pre-fetched context ({len(user_info)} chars)")
            else:
                logger.debug(f"[ChatAgent] No context available")
            
            # Note: Chat agent receives pre-processed user_context from ChatOrchestrator
            # which may include vector search results. The discovery agent uses the
            # shared context enrichment service directly. Both approaches provide
            # equivalent enriched context.
            
            # Create agent with context using standard chat configuration
            agent = create_chat_agent(
                user_id=safe_user_id,
                session_id=safe_session_id,
                user_info=user_info,
                notepad_context=notepad_context
            )
            
            # Add user message to memory
            await self.memory.append(memory_key, "User", input_text, safe_user_id)
            
            # Get conversation history for context
            conversation_history = self.memory.get_transcript(memory_key)
            
            # Prepare the full context for the agent
            agent_input = prepare_agent_input(
                input_text, conversation_history, user_info, notepad_context, file_attachments
            )
            
            # Process file attachments for multimodal processing
            processed_attachments = await process_file_attachments_multimodal(file_attachments)
            
            # Generate response using the agent with multimodal content if available
            response_content = await generate_response(
                agent, agent_input, processed_attachments
            )
            
            # Add AI response to memory
            await self.memory.append(memory_key, "Assistant", response_content, safe_user_id)
            
            # Generate title after first AI response (2 messages total: user + assistant)
            # Note: Conversation keeps generic title "New Conversation" until title is generated
            conversation_title = None
            if safe_session_id:
                try:
                    from app.convex_toolkit.api.chat_convex import get_conversation_by_id
                    conversation_result = await get_conversation_by_id(safe_user_id, safe_session_id)
                    
                    if conversation_result.get("success"):
                        conversation = conversation_result.get("conversation", {})
                        message_count = conversation.get("messageCount", 0)
                        
                        # Trigger title generation after first AI response (2 messages: user + assistant)
                        # This ensures we have both user message and AI response for title generation
                        if message_count == 2:
                            title_job_id = await trigger_background_job(
                                job_type=JobType.CONVERSATION_TITLE_GENERATION,
                                user_id=safe_user_id,
                                payload={
                                    "user_id": safe_user_id,
                                    "session_id": safe_session_id,
                                    "user_message": input_text,
                                    "ai_response": response_content,
                                    "user_info": user_info
                                },
                                priority=JobPriority.LOW
                            )
                            
                            if title_job_id:
                                logger.debug(f"[ChatAgent] Title generation enqueued after first AI response: {title_job_id}")
                            else:
                                logger.warning("[ChatAgent] Failed to enqueue title generation")
                        # If message_count < 2: No action, title remains "New Conversation"
                        # If message_count > 2: Title already generated, no action needed
                except Exception as e:
                    logger.warning(f"[ChatAgent] Failed to check message count for title generation: {str(e)}")
                    # On error: conversation keeps frontend-created title "New Conversation"
            
            # ⚡ OPTIMIZATION: Return response IMMEDIATELY, handle persistence/jobs in background
            # This saves 500-2000ms by not blocking on Convex writes and job enqueueing
            
            # Prepare result to return immediately
            result = {
                "response": response_content,
                "status": "success",
                "session_id": safe_session_id,  # Will be updated by background task
                "metadata": {
                    "is_first_message": is_first_message,
                    "has_notepad_context": bool(notepad_context),
                    "conversation_title": conversation_title,
                    "background_processing": True  # Indicates async operations pending
                }
            }
            
            # Fire-and-forget background operations (non-blocking)

            # Trigger post-message background tasks
            post_tasks_job_id = await trigger_background_job(
                job_type=JobType.CHAT_POST_MESSAGE_TASKS,
                user_id=safe_user_id,
                payload={
                    "user_id": safe_user_id,
                    "session_id": safe_session_id,
                    "is_first_message": is_first_message,
                    "user_message": input_text,
                    "ai_response": response_content,
                    "user_info": user_info,
                    "enrichment_result": context_result.enrichment_result,
                    "enrichment_metadata": context_result.enrichment_metadata,
                    "memory_key": memory_key,
                    "project_id": self.project_id,
                    "widget_id": self.widget_id
                },
                priority=JobPriority.LOW
            )

            if post_tasks_job_id:
                logger.debug(f"[ChatAgent] Background tasks enqueued: {post_tasks_job_id}")
            else:
                logger.warning("[ChatAgent] Failed to enqueue background tasks")
            
            logger.info(
                f"[ChatAgent] ⚡ RESPONSE SENT (background ops queued) - user: {safe_user_id} | "
                f"response_length: {len(response_content)} chars"
            )
            return result
            
        except Exception as e:
            logger.error(f"[ChatAgent] Error processing message: {str(e)}")
            import traceback
            traceback.print_exc()
            return {
                "response": "I apologize, but I encountered an error processing your message. Please try again.",
                "status": "error",
                "session_id": safe_session_id if 'safe_session_id' in locals() else session_id,
                "metadata": {"error": str(e)}
            }
    
    async def process_message_stream(
        self,
        input_text: str,
        user_id: str,
        is_first_message: bool = True,
        session_id: Optional[str] = None,
        user_info: Optional[str] = None,
        notepad_context: Optional[Dict[str, Any]] = None,
        file_attachments: Optional[list] = None,
        project_id: Optional[str] = None,
        widget_id: Optional[str] = None,
        widget_output_id: Optional[str] = None,
        conversation_type: Optional[str] = None
    ):
        """
        Process a user message with streaming response (real-time SSE).
        
        Uses Agno's native streaming (agent.arun(stream=True)) to yield response chunks
        in real-time. Persists to Convex after streaming completes (backup pattern).
        
        Args:
            Same as process_message()
            
        Yields:
            SSE-formatted chunks: data: {json}\n\n
        """
        import json
        
        # Update context if provided
        if project_id is not None:
            self.project_id = project_id
        if widget_id is not None:
            self.widget_id = widget_id
        if widget_output_id is not None:
            self.widget_output_id = widget_output_id
        if conversation_type is not None:
            self.conversation_type = conversation_type
        
        try:
            # Validate and sanitize inputs
            safe_user_id, safe_session_id = validate_chat_inputs(user_id, session_id)
            
            # Store enrichment result and metadata for MAB learning and context tracking
            enrichment_result = None
            enrichment_metadata = None
            
            logger.debug(
                f"[ChatAgent:Stream] Processing start - user: {safe_user_id} | "
                f"session: {safe_session_id} | has_user_info: {bool(user_info)}"
            )
            
            # Get memory key for this conversation
            memory_key = self.memory.get_key(safe_user_id, safe_session_id)
            
            # Load conversation history if session_id provided and not first message
            if safe_session_id and not is_first_message:
                is_legacy = self._is_legacy_frontend_id(safe_session_id)
                
                if is_legacy:
                    convex_conversation_id = self.memory.convex_conversation_ids.get(memory_key)
                    if convex_conversation_id:
                        await self.memory.load_conversation_history(safe_user_id, convex_conversation_id)
                    else:
                        logger.warning(
                            f"[ChatAgent:Stream] Legacy ID {safe_session_id} has no mapping, "
                            f"skipping history load"
                        )
                else:
                    await self.memory.load_conversation_history(safe_user_id, safe_session_id)
            
            # Get or enhance user info with MAB-controlled context enrichment
            if not user_info:
                try:
                    logger.debug(f"[ChatAgent:Stream] Enriching context - user: {safe_user_id}")
                    
                    # Use context preparation module
                    context_result = await enrich_chat_context(
                        user_id=safe_user_id,
                        user_message=input_text,
                        user_info=user_info
                    )
                    
                    user_info = context_result.user_info
                    enrichment_result = context_result.enrichment_result
                    enrichment_metadata = context_result.enrichment_metadata
                    strategy = context_result.strategy
                    
                    # Format enriched context using centralized formatting
                    if enrichment_result:
                        from app.agents.shared.context_enrichment_service import ContextEnrichmentService
                        user_info = ContextEnrichmentService.format_enriched_context(
                            enrichment_result,
                            include_vector_context=True,
                            include_shard_context=True
                        )
                        
                        # Update enrichment_metadata with strategy info
                        if context_result.enrichment_metadata and isinstance(context_result.enrichment_metadata, dict):
                            context_result.enrichment_metadata["decision_id"] = strategy.get("decision_id") if strategy else None
                            context_result.enrichment_metadata["arm_id"] = strategy.get("arm_id") if strategy else None
                        
                        metadata = enrichment_result.get("enrichment_metadata", {})
                        logger.debug(
                            f"[ChatAgent:Stream] Context: {len(user_info)} chars | "
                            f"Crystals: {metadata.get('crystal_count', 0)} | "
                            f"Vector: {metadata.get('relevant_content_count', 0)} | "
                            f"Shards: {metadata.get('relevant_shard_count', 0)}"
                        )
                    else:
                        user_info = ""
                        logger.warning(f"[ChatAgent:Stream] No context available - user: {safe_user_id}")
                except Exception as e:
                    logger.error(
                        f"[ChatAgent:Stream] CONTEXT FAILED - user: {safe_user_id} | Error: {str(e)}",
                        exc_info=True
                    )
                    user_info = ""
            
            # Create agent with context using standard chat configuration
            agent = create_chat_agent(
                user_id=safe_user_id,
                session_id=safe_session_id,
                user_info=user_info,
                notepad_context=notepad_context
            )
            
            # Add user message to memory
            await self.memory.append(memory_key, "User", input_text, safe_user_id)
            
            # Get conversation history
            conversation_history = self.memory.get_transcript(memory_key)
            
            # Prepare agent input
            agent_input = prepare_agent_input(
                input_text, conversation_history, user_info, notepad_context, file_attachments
            )
            
            # Process file attachments for multimodal
            processed_attachments = await process_file_attachments_multimodal(file_attachments)
            
            # 🔑 KEY: Use agent.arun(stream=True) for native Agno streaming
            logger.debug(f"[ChatAgent:Stream] Starting Agno streaming - user: {safe_user_id}")
            
            # Generate streaming response
            full_response = ""
            async for chunk in generate_streaming_response(agent, agent_input, processed_attachments):
                if chunk.startswith("data: "):
                    # Extract content from SSE format
                    if chunk.strip() != "data: [DONE]\n\n":
                        try:
                            chunk_data = json.loads(chunk[6:])  # Remove "data: " prefix
                            if chunk_data.get("type") == "content":
                                content = chunk_data.get("data", "")
                                full_response += content
                        except json.JSONDecodeError:
                            # Handle non-JSON chunks
                            content = chunk[6:].strip()
                            if content and content != "[DONE]":
                                full_response += content
                yield chunk
            
            logger.info(
                f"[ChatAgent:Stream] ✅ Streaming complete - user: {safe_user_id} | "
                f"response_length: {len(full_response)} chars"
            )
            
            # ⚡ OPTIMIZATION: Persist to Convex IMMEDIATELY, then fire background operations
            # This ensures fastest possible response by deferring all non-critical operations
            
            # CRITICAL: Persist conversation to Convex with placeholder title (fast)
            # Title generation happens in background (slow LLM call)
            final_session_id = await persist_conversation(
                user_id=safe_user_id,
                session_id=safe_session_id,
                is_first_message=is_first_message,
                user_message=input_text,
                ai_response=full_response,
                conversation_title="New Conversation",
                file_attachments=file_attachments,
                enrichment_metadata=context_result.enrichment_metadata,
                user_info=user_info,
                project_id=self.project_id,
                widget_id=self.widget_id,
                widget_output_id=self.widget_output_id,
                conversation_type=self.conversation_type
            )
            
            # Yield completion event IMMEDIATELY (user gets response)
            complete_data = json.dumps({
                "type": "complete",
                "data": {
                    "session_id": final_session_id,
                    "metadata": {
                        "is_first_message": is_first_message,
                        "has_notepad_context": bool(notepad_context),
                        "background_processing": True
                    }
                }
            })
            yield f"data: {complete_data}\n\n"
            
            # Fire-and-forget background operations (non-blocking)
            asyncio.create_task(self._async_post_stream_operations(
                user_id=safe_user_id,
                session_id=final_session_id,
                is_first_message=is_first_message,
                user_message=input_text,
                full_response=full_response,
                user_info=user_info,
                context_result=context_result,
                memory_key=memory_key
            ))
            
        except Exception as e:
            logger.error(f"[ChatAgent:Stream] Error: {str(e)}", exc_info=True)
            error_data = json.dumps({"type": "error", "data": str(e)})
            yield f"data: {error_data}\n\n"
    
    async def _async_post_stream_operations(
        self,
        user_id: str,
        session_id: str,
        is_first_message: bool,
        user_message: str,
        full_response: str,
        user_info: Optional[str],
        context_result: ContextEnrichmentResult,
        memory_key: str
    ):
        """
        Handle post-stream operations asynchronously (non-blocking).
        
        Operations:
        1. Generate and update conversation title (if first message)
        2. Add chat content to crystal dam
        3. Memory append of AI response
        4. Context usage tracking and suggestion generation
        
        This runs in background after stream completes and user has their response.
        Failures here are non-fatal (though monitored).
        """
        operation_start = time.time()
        
        try:
            logger.debug(f"[ChatAgent:Stream:Background] Starting post-stream ops - user: {user_id}")
            
            # 1. Generate title after first AI response (2 messages total: user + assistant)
            if session_id:
                try:
                    from app.convex_toolkit.api.chat_convex import get_conversation_by_id
                    conversation_result = await get_conversation_by_id(user_id, session_id)
                    
                    if conversation_result.get("success"):
                        conversation = conversation_result.get("conversation", {})
                        message_count = conversation.get("messageCount", 0)
                        
                        # Trigger title generation after first AI response (2 messages: user + assistant)
                        # This ensures we have both user message and AI response for title generation
                        if message_count == 2:
                            title_job_id = await trigger_background_job(
                                job_type=JobType.CONVERSATION_TITLE_GENERATION,
                                user_id=user_id,
                                payload={
                                    "user_id": user_id,
                                    "session_id": session_id,
                                    "user_message": user_message,
                                    "ai_response": full_response,
                                    "user_info": user_info
                                },
                                priority=JobPriority.LOW
                            )
                            
                            if title_job_id:
                                logger.debug(f"[ChatAgent:Stream:Background] Title generation enqueued after first AI response: {title_job_id}")
                            else:
                                logger.warning("[ChatAgent:Stream:Background] Failed to enqueue title generation")
                        # If message_count < 2: No action, title remains "New Conversation"
                        # If message_count > 2: Title already generated, no action needed
                except Exception as e:
                    logger.warning(f"[ChatAgent:Stream:Background] Failed to check message count for title generation: {str(e)}")
                    # On error: conversation keeps frontend-created title "New Conversation"
            
            # 2. Add chat content to crystal dam (after title generation)
            try:
                # Format the complete conversation for crystal dam
                conversation_text = f"""User: {user_message}

Assistant: {full_response}"""
                
                # Add to crystal dam with context
                dam_success = await add_chat_content(
                    user_id=user_id,
                    content=conversation_text,
                    conversation_id=session_id,
                    metadata={
                        "message_count": message_count if 'message_count' in locals() else 1,
                        "is_first_message": is_first_message,
                        "has_user_info": bool(user_info)
                    },
                    project_id=self.project_id,
                    widget_id=self.widget_id
                )
                
                if dam_success:
                    logger.debug(f"[ChatAgent:Stream:Background] ✅ Chat content added to crystal dam - user: {user_id}")
                else:
                    logger.warning(f"[ChatAgent:Stream:Background] ⚠️ Crystal dam rejected content - user: {user_id}")
                    
            except Exception as dam_error:
                logger.error(
                    f"[ChatAgent:Stream:Background] ❌ Crystal dam failed (non-fatal): {str(dam_error)}",
                    exc_info=True
                )
            
            # 3. Add AI response to memory
            try:
                await self.memory.append(memory_key, "Assistant", full_response, user_id)
                logger.debug(f"[ChatAgent:Stream:Background] Memory appended")
            except Exception as memory_error:
                logger.error(
                    f"[ChatAgent:Stream:Background] Memory append failed (non-fatal): {str(memory_error)}",
                    exc_info=True
                )

            # 4. Trigger post-message background tasks (context tracking, MAB feedback, suggestions)
            if context_result.enrichment_result or context_result.enrichment_metadata:
                post_tasks_job_id = await trigger_background_job(
                    job_type=JobType.CHAT_POST_MESSAGE_TASKS,
                    user_id=user_id,
                    payload={
                        "user_id": user_id,
                        "session_id": session_id,
                        "is_first_message": is_first_message,
                        "user_message": user_message,
                        "ai_response": full_response,
                        "user_info": user_info,
                        "enrichment_result": context_result.enrichment_result,
                        "enrichment_metadata": context_result.enrichment_metadata,
                        "memory_key": memory_key,
                        "project_id": self.project_id,
                        "widget_id": self.widget_id
                    },
                    priority=JobPriority.LOW
                )

                if post_tasks_job_id:
                    logger.debug(f"[ChatAgent:Stream:Background] Background tasks enqueued: {post_tasks_job_id}")
                else:
                    logger.warning("[ChatAgent:Stream:Background] Failed to enqueue background tasks")
            
            total_time = time.time() - operation_start
            logger.info(
                f"[ChatAgent:Stream:Background] ✅ Post-stream ops complete | "
                f"user: {user_id} | session: {session_id} | elapsed: {total_time:.2f}s"
            )
            
        except Exception as e:
            logger.error(
                f"[ChatAgent:Stream:Background] ❌ Post-stream ops failed - user: {user_id} | "
                f"Error: {str(e)}",
                exc_info=True
            )
    
    async def _async_post_response_operations(
        self,
        user_id: str,
        session_id: Optional[str],
        is_first_message: bool,
        user_message: str,
        ai_response: str,
        conversation_title: Optional[str],
        file_attachments: Optional[list],
        enrichment_result: Optional[Dict[str, Any]],
        enrichment_metadata: Optional[Dict[str, Any]],
        user_info: Optional[str],
        memory_key: str
    ):
        """
        Handle post-response operations asynchronously (non-blocking).
        
        Operations:
        1. Conversation persistence to Convex
        2. Context usage tracking
        3. MAB feedback job enqueueing
        4. Conversation suggestions generation
        
        This method runs in background and logs any failures. User already has their response,
        so failures here are non-fatal (though we monitor them closely).
        """
        operation_start = time.time()
        
        try:
            logger.debug(f"[ChatAgent:Background] Starting post-response ops - user: {user_id}")
            
            # 1. Handle conversation persistence
            final_session_id = await persist_conversation(
                user_id=user_id,
                session_id=session_id,
                is_first_message=is_first_message,
                user_message=user_message,
                ai_response=ai_response,
                conversation_title=conversation_title,
                file_attachments=file_attachments,
                enrichment_metadata=enrichment_metadata,
                user_info=user_info,
                project_id=self.project_id,
                widget_id=self.widget_id,
                widget_output_id=self.widget_output_id,
                conversation_type=self.conversation_type
            )
            
            logger.debug(
                f"[ChatAgent:Background] Conversation persisted | "
                f"session: {final_session_id} | elapsed: {time.time() - operation_start:.2f}s"
            )
            
            # 2. Track context usage (for debugging and analytics)
            if enrichment_result and final_session_id:
                try:
                    await context_usage_tracker.track_context_usage(
                        user_id=user_id,
                        output_type="chat",
                        output_id=final_session_id,
                        enrichment_result=enrichment_result,
                        engagement_score=None
                    )
                    logger.debug(f"[ChatAgent:Background] Context usage tracked - session: {final_session_id}")
                except Exception as tracking_error:
                    logger.error(
                        f"[ChatAgent:Background] Context tracking failed (non-fatal): {str(tracking_error)}",
                        exc_info=True
                    )
            
            # 3. ENQUEUE FEEDBACK JOB for MAB learning (runs 5 min after response sent)
            if enrichment_metadata and enrichment_metadata.get("decision_id"):
                try:
                    from app.background_jobs.job_triggers import trigger_context_enrichment_feedback
                    from app.convex_toolkit.api.chat_convex import get_conversation_by_id
                    from app.convex_toolkit.api.context_enrichment_convex import update_decision_context
                    
                    # Get conversation to determine message index
                    conversation_result = await get_conversation_by_id(user_id, final_session_id)
                    if conversation_result.get("success"):
                        conversation = conversation_result.get("conversation", {})
                        messages = conversation.get("messages", [])
                        assistant_message_index = len(messages) - 1
                        
                        # Update decision record with conversation context
                        try:
                            await update_decision_context(
                                decision_id=enrichment_metadata["decision_id"],
                                conversation_id=final_session_id,
                                message_index=assistant_message_index
                            )
                            logger.debug(
                                f"[ChatAgent:MAB] Updated decision context | "
                                f"decision: {enrichment_metadata['decision_id']} | "
                                f"conversation: {final_session_id}"
                            )
                        except Exception as update_error:
                            logger.error(
                                f"[ChatAgent:MAB] Failed to update decision context: {str(update_error)}",
                                exc_info=True
                            )
                        
                        # Enqueue feedback job (5 minute delay)
                        feedback_job_id = await trigger_context_enrichment_feedback(
                            user_id=user_id,
                            decision_id=enrichment_metadata["decision_id"],
                            conversation_id=final_session_id,
                            message_index=assistant_message_index,
                            agent_type="chat",
                            delay_seconds=300
                        )
                        
                        if feedback_job_id:
                            logger.debug(
                                f"[ChatAgent:MAB] Enqueued feedback job {feedback_job_id} | "
                                f"decision: {enrichment_metadata['decision_id']}"
                            )
                        else:
                            logger.warning(
                                f"[ChatAgent:MAB] Failed to enqueue feedback job | "
                                f"decision: {enrichment_metadata['decision_id']}"
                            )
                except Exception as e:
                    logger.error(
                        f"[ChatAgent:MAB] Exception enqueueing feedback job: {str(e)}",
                        exc_info=True
                    )
            
            # 4. Generate conversation suggestions and save to assistant message
            try:
                from app.agents.chat_engine.chat_utilities.suggestion_manager import SuggestionManager
                from app.convex_toolkit.api.chat_convex import get_conversation_by_id
                
                # Get the assistant message ID from the conversation
                conversation_result = await get_conversation_by_id(user_id, final_session_id)
                if conversation_result.get("success"):
                    conversation = conversation_result.get("conversation", {})
                    messages = conversation.get("messages", [])
                    
                    # Find the last assistant message
                    assistant_message_id = None
                    for message in reversed(messages):
                        if message.get("role") == "assistant":
                            assistant_message_id = message.get("_id")
                            break
                    
                    if assistant_message_id:
                        # Create suggestion manager and generate/save suggestions
                        suggestion_manager = SuggestionManager(self.memory)
                        suggestions = await suggestion_manager.generate_and_save_suggestions(
                            key=memory_key,
                            user_id=user_id,
                            message_id=assistant_message_id,
                            session_id=final_session_id,
                            n=3,
                            suggestion_type="mixed"
                        )
                        
                        if suggestions:
                            logger.debug(
                                f"[ChatAgent:Background] Generated and saved {len(suggestions)} suggestions to message {assistant_message_id} | "
                                f"elapsed: {time.time() - operation_start:.2f}s"
                            )
                    else:
                        logger.warning(f"[ChatAgent:Background] No assistant message found to attach suggestions to")
                else:
                    logger.warning(f"[ChatAgent:Background] Could not fetch conversation to attach suggestions: {conversation_result.get('error')}")
                    
            except Exception as e:
                logger.error(f"[ChatAgent:Background] Failed to generate and save suggestions: {str(e)}", exc_info=True)
            
            total_time = time.time() - operation_start
            logger.info(
                f"[ChatAgent:Background] ✅ Post-response ops complete | "
                f"user: {user_id} | session: {final_session_id} | elapsed: {total_time:.2f}s"
            )
            
        except Exception as e:
            logger.error(
                f"[ChatAgent:Background] ❌ Post-response ops failed - user: {user_id} | "
                f"Error: {str(e)}",
                exc_info=True
            )
    
    
    
    
    def _is_legacy_frontend_id(self, session_id: Optional[str]) -> bool:
        """
        Check if a session_id is a legacy frontend-generated ID.
        
        Legacy formats:
        - frontend_* (old pattern)
        - session-* (timestamp-based pattern)
        - "session-1" or other hardcoded fallbacks
        
        Valid Convex IDs are alphanumeric strings like: j5795mwt3mvvmgcvgm1mwdwamh7fej0w
        """
        if not session_id:
            return False
        # Detect legacy patterns
        return (
            session_id.startswith("frontend_") or 
            session_id.startswith("session-") or
            session_id == "session-1"  # Hardcoded fallback
        )
    
    async def _generate_suggestions(self, memory_key: str, user_id: str, session_id: str) -> List[str]:
        """
        Generate conversation suggestions using the SuggestionManager.
        
        Args:
            memory_key: Memory key for conversation
            user_id: User identifier
            session_id: Session identifier
            
        Returns:
            List of generated suggestions
        """
        try:
            from app.agents.chat_engine.chat_utilities.suggestion_manager import SuggestionManager
            
            # Create suggestion manager
            suggestion_manager = SuggestionManager(self.memory)
            
            # Generate mixed suggestions
            suggestions = await suggestion_manager.get_conversation_suggestions_mixed(
                key=memory_key,
                user_id=user_id,
                session_id=session_id,
                n=3
            )
            
            logger.info(f"[ChatAgent] Generated {len(suggestions)} suggestions for user {user_id}")
            return suggestions
            
        except Exception as e:
            logger.error(f"[ChatAgent] Error generating suggestions: {str(e)}", exc_info=True)
            return []
    


# Create singleton instance
chat_agent = ChatAgent()
