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
import base64
import uuid
from typing import Dict, Any, Optional, List
from app.agents.agent_factory import create_agent, ModelProvider, AIModelConfig
from app.agents.chat_engine.chat_utilities.memory_manager import MemoryManager
from app.agents.chat_engine.chat_utilities.suggestion_manager import SuggestionManager
from app.agents.chat_engine.chat_utilities.conversation_title_agent import ConversationTitleAgent
from app.convex_toolkit.api.chat_convex import (
    create_conversation, add_message_to_conversation
)
from app.user_persona_toolkit.user_info_fetcher import get_user_info_and_crystals, format_user_info
from app.agents.shared.context_enrichment_service import context_enrichment_service, ContextEnrichmentService
from app.utils.runoutput_utils import extract_content_from_runoutput, process_agent_result_with_fallback
from app.services.file_service import file_service
from app.services.context_usage_tracker import context_usage_tracker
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
        self.title_agent = ConversationTitleAgent()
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
            # Guard identity and session types early
            if not isinstance(user_id, str) or not user_id.strip():
                raise ValueError("user_id must be a non-empty string")
            safe_user_id = user_id.strip()
            safe_session_id = None
            if session_id is not None:
                if not isinstance(session_id, str) or not session_id.strip():
                    raise ValueError("session_id must be a non-empty string when provided")
                safe_session_id = session_id.strip()
            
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
                    
                    # SELECT MAB STRATEGY (Thompson Sampling)
                    from app.background_jobs.context_enrichment_mab import select_enrichment_strategy
                    
                    strategy = await select_enrichment_strategy(
                        user_id=safe_user_id,
                        agent_type="chat"
                    )
                    
                    # Safety check: ensure strategy is valid
                    if not strategy or not isinstance(strategy, dict):
                        logger.warning(f"[ChatAgent:MAB] Invalid strategy returned, using fallback")
                        strategy = {
                            "arm_id": "balanced_mixed",
                            "decision_id": None,
                            "threshold": 0.35,
                            "limit": 10,
                            "content_types": ["crystal", "note", "conversation"],
                            "shard_params": {"limit": 12, "dimensions": None, "min_confidence": "medium"}
                        }
                    
                    # Safe access to shard_params
                    shard_params = strategy.get("shard_params") or {}
                    
                    logger.debug(
                        f"[ChatAgent:MAB] Strategy: {strategy.get('arm_id')} | "
                        f"vec_limit: {strategy.get('limit')} | shard_limit: {shard_params.get('limit', 0)}"
                    )
                    
                    # Use context enrichment service with MAB-selected params
                    enrichment_result_temp = await context_enrichment_service.enrich_context(
                        user_id=safe_user_id,
                        user_message=input_text,
                        use_vector_search=True,
                        vector_search_limit=strategy.get("limit", 5),
                        vector_search_threshold=strategy.get("threshold", 0.35),
                        content_types=strategy.get("content_types", ["crystal", "note", "conversation"]),
                        include_user_info=True,
                        shard_params=shard_params if shard_params else None
                    )
                    
                    # Build complete context using centralized formatting
                    if isinstance(enrichment_result_temp, dict):
                        # Store full enrichment result for context tracking
                        enrichment_result = enrichment_result_temp
                        
                        user_info = ContextEnrichmentService.format_enriched_context(
                            enrichment_result,
                            include_vector_context=True,
                            include_shard_context=True
                        )
                        
                        # Capture enrichment metadata for MAB learning
                        enrichment_metadata = enrichment_result.get("enrichment_metadata", {})
                        if enrichment_metadata and isinstance(enrichment_metadata, dict):
                            # Add MAB decision info for feedback loop
                            enrichment_metadata["decision_id"] = strategy.get("decision_id")
                            enrichment_metadata["arm_id"] = strategy.get("arm_id")
                        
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
            
            # Create agent with context using GPT-4.1-Nano
            from app.agents.agent_factory import AgentConfig
            
            agent_config = AgentConfig(
                agent_type="chat",
                debug_mode=False,
                
                add_datetime_to_context=True,
                model_settings=AIModelConfig(
                    temperature=0.7,  # Default temperature for balanced responses
                    max_tokens=2048,  # Reasonable default for chat
                    top_p=0.95,  # Default top_p value
                    frequency_penalty=0.0,  # Default frequency penalty
                    presence_penalty=0.0  # Default presence penalty
                )
            )
            
            agent = create_agent(
                user_id=safe_user_id,
                session_id=safe_session_id,
                user_info=user_info,
                agent_config=agent_config,
                notepad_context=notepad_context
            )
            
            # Add user message to memory
            await self.memory.append(memory_key, "User", input_text, safe_user_id)
            
            # Get conversation history for context
            conversation_history = self.memory.get_transcript(memory_key)
            
            # Prepare the full context for the agent
            agent_input = self._prepare_agent_input(
                input_text, conversation_history, user_info, notepad_context, file_attachments
            )
            
            # Process file attachments for multimodal processing
            processed_attachments = await self._process_file_attachments_multimodal(file_attachments)
            
            # Generate response using the agent with multimodal content if available
            if processed_attachments:
                response = agent.run(
                    input=agent_input,
                    images=processed_attachments.get('images'),
                    videos=processed_attachments.get('videos'),
                    files=processed_attachments.get('files'),
                    stream=False,
                    add_to_memory=False
                )
            else:
                response = agent.run(
                    input=agent_input,
                    stream=False,
                    add_to_memory=False
                )
            
            # Extract response content
            response_content = extract_content_from_runoutput(
                response, 
                fallback_content="I'm here to help! What would you like to discuss?"
            )
            
            # Add AI response to memory
            await self.memory.append(memory_key, "Assistant", response_content, safe_user_id)
            
            # Generate conversation title if this is the first message (quick, synchronous)
            conversation_title = None
            if is_first_message:
                conversation_title = self.title_agent.generate_title(
                    input_text, response_content, user_id, user_info
                )
            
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
            asyncio.create_task(self._async_post_response_operations(
                user_id=safe_user_id,
                session_id=safe_session_id,
                is_first_message=is_first_message,
                user_message=input_text,
                ai_response=response_content,
                conversation_title=conversation_title,
                file_attachments=file_attachments,
                enrichment_result=enrichment_result,
                enrichment_metadata=enrichment_metadata,
                user_info=user_info,
                memory_key=memory_key
            ))
            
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
            # Guard identity and session types early
            if not isinstance(user_id, str) or not user_id.strip():
                raise ValueError("user_id must be a non-empty string")
            safe_user_id = user_id.strip()
            safe_session_id = None
            if session_id is not None:
                if not isinstance(session_id, str) or not session_id.strip():
                    raise ValueError("session_id must be a non-empty string when provided")
                safe_session_id = session_id.strip()
            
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
                    
                    # SELECT MAB STRATEGY (Thompson Sampling)
                    from app.background_jobs.context_enrichment_mab import select_enrichment_strategy
                    
                    strategy = await select_enrichment_strategy(
                        user_id=safe_user_id,
                        agent_type="chat"
                    )
                    
                    # Safety check
                    if not strategy or not isinstance(strategy, dict):
                        logger.warning(f"[ChatAgent:Stream:MAB] Invalid strategy, using fallback")
                        strategy = {
                            "arm_id": "balanced_mixed",
                            "decision_id": None,
                            "threshold": 0.35,
                            "limit": 10,
                            "content_types": ["crystal", "note", "conversation"],
                            "shard_params": {"limit": 12, "dimensions": None, "min_confidence": "medium"}
                        }
                    
                    shard_params = strategy.get("shard_params") or {}
                    
                    logger.debug(
                        f"[ChatAgent:Stream:MAB] Strategy: {strategy.get('arm_id')} | "
                        f"vec_limit: {strategy.get('limit')} | shard_limit: {shard_params.get('limit', 0)}"
                    )
                    
                    # Use context enrichment service
                    enrichment_result_temp = await context_enrichment_service.enrich_context(
                        user_id=safe_user_id,
                        user_message=input_text,
                        use_vector_search=True,
                        vector_search_limit=strategy.get("limit", 5),
                        vector_search_threshold=strategy.get("threshold", 0.35),
                        content_types=strategy.get("content_types", ["crystal", "note", "conversation"]),
                        include_user_info=True,
                        shard_params=shard_params if shard_params else None
                    )
                    
                    # Build complete context
                    if isinstance(enrichment_result_temp, dict):
                        # Store full enrichment result for context tracking
                        enrichment_result = enrichment_result_temp
                        
                        from app.agents.shared.context_enrichment_service import ContextEnrichmentService
                        user_info = ContextEnrichmentService.format_enriched_context(
                            enrichment_result,
                            include_vector_context=True,
                            include_shard_context=True
                        )
                        
                        enrichment_metadata = enrichment_result.get("enrichment_metadata", {})
                        if enrichment_metadata and isinstance(enrichment_metadata, dict):
                            enrichment_metadata["decision_id"] = strategy.get("decision_id")
                            enrichment_metadata["arm_id"] = strategy.get("arm_id")
                        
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
            
            # Create agent with context
            from app.agents.agent_factory import AgentConfig
            
            agent_config = AgentConfig(
                agent_type="chat",
                debug_mode=False,
                add_datetime_to_context=True,
                model_settings=AIModelConfig(
                    temperature=0.7,
                    max_tokens=2048,
                    top_p=0.95,
                    frequency_penalty=0.0,
                    presence_penalty=0.0
                )
            )
            
            agent = create_agent(
                user_id=safe_user_id,
                session_id=safe_session_id,
                user_info=user_info,
                agent_config=agent_config,
                notepad_context=notepad_context
            )
            
            # Add user message to memory
            await self.memory.append(memory_key, "User", input_text, safe_user_id)
            
            # Get conversation history
            conversation_history = self.memory.get_transcript(memory_key)
            
            # Prepare agent input
            agent_input = self._prepare_agent_input(
                input_text, conversation_history, user_info, notepad_context, file_attachments
            )
            
            # Process file attachments for multimodal
            processed_attachments = await self._process_file_attachments_multimodal(file_attachments)
            
            # 🔑 KEY: Use agent.arun(stream=True) for native Agno streaming
            logger.debug(f"[ChatAgent:Stream] Starting Agno streaming - user: {safe_user_id}")
            
            if processed_attachments:
                stream = agent.arun(
                    input=agent_input,
                    images=processed_attachments.get('images'),
                    videos=processed_attachments.get('videos'),
                    files=processed_attachments.get('files'),
                    stream=True,  # ✅ Enable streaming
                    add_to_memory=False
                )
            else:
                stream = agent.arun(
                    input=agent_input,
                    stream=True,  # ✅ Enable streaming
                    add_to_memory=False
                )
            
            # Accumulate full response while streaming
            full_response = ""
            
            # Stream chunks to client in real-time
            async for chunk in stream:
                if hasattr(chunk, 'content') and chunk.content:
                    content = chunk.content
                    full_response += content
                    
                    # Yield SSE-formatted chunk
                    chunk_data = json.dumps({"type": "content", "data": content})
                    yield f"data: {chunk_data}\n\n"
            
            logger.info(
                f"[ChatAgent:Stream] ✅ Streaming complete - user: {safe_user_id} | "
                f"response_length: {len(full_response)} chars"
            )
            
            # ⚡ OPTIMIZATION: Persist to Convex IMMEDIATELY, then fire background operations
            # This ensures fastest possible response by deferring all non-critical operations
            
            # CRITICAL: Persist conversation to Convex with placeholder title (fast)
            # Title generation happens in background (slow LLM call)
            final_session_id = await self._handle_conversation_persistence(
                safe_user_id, safe_session_id, is_first_message, input_text,
                full_response, "New Conversation", file_attachments, enrichment_metadata, user_info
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
                enrichment_result=enrichment_result,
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
        enrichment_result: Optional[Dict[str, Any]],
        memory_key: str
    ):
        """
        Handle post-stream operations asynchronously (non-blocking).
        
        Operations:
        1. Generate and update conversation title (if first message)
        2. Memory append of AI response
        3. Context usage tracking
        4. Suggestion generation
        
        This runs in background after stream completes and user has their response.
        Failures here are non-fatal (though monitored).
        """
        operation_start = time.time()
        
        try:
            logger.debug(f"[ChatAgent:Stream:Background] Starting post-stream ops - user: {user_id}")
            
            # 1. Generate and update conversation title (if first message)
            if is_first_message:
                try:
                    conversation_title = self.title_agent.generate_title(
                        user_message, full_response, user_id, user_info
                    )
                    
                    if conversation_title:
                        from app.convex_toolkit.api.chat_convex import update_conversation_title
                        await update_conversation_title(user_id, session_id, conversation_title)
                        logger.debug(f"[ChatAgent:Stream:Background] Title updated: {conversation_title}")
                except Exception as title_error:
                    logger.error(
                        f"[ChatAgent:Stream:Background] Title generation failed (non-fatal): {str(title_error)}",
                        exc_info=True
                    )
            
            # 2. Add AI response to memory
            try:
                await self.memory.append(memory_key, "Assistant", full_response, user_id)
                logger.debug(f"[ChatAgent:Stream:Background] Memory appended")
            except Exception as memory_error:
                logger.error(
                    f"[ChatAgent:Stream:Background] Memory append failed (non-fatal): {str(memory_error)}",
                    exc_info=True
                )
            
            # 3. Track context usage (for debugging and analytics)
            if enrichment_result and session_id:
                try:
                    await context_usage_tracker.track_context_usage(
                        user_id=user_id,
                        output_type="chat",
                        output_id=session_id,
                        enrichment_result=enrichment_result,
                        engagement_score=None
                    )
                    logger.debug(f"[ChatAgent:Stream:Background] Context usage tracked")
                except Exception as tracking_error:
                    logger.error(
                        f"[ChatAgent:Stream:Background] Context tracking failed (non-fatal): {str(tracking_error)}",
                        exc_info=True
                    )
            
            # 4. Generate conversation suggestions
            try:
                suggestions = await self._generate_suggestions(memory_key, user_id, session_id)
                if suggestions:
                    logger.debug(
                        f"[ChatAgent:Stream:Background] Generated {len(suggestions)} suggestions"
                    )
            except Exception as suggestions_error:
                logger.error(
                    f"[ChatAgent:Stream:Background] Suggestions failed (non-fatal): {str(suggestions_error)}",
                    exc_info=True
                )
            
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
            final_session_id = await self._handle_conversation_persistence(
                user_id, session_id, is_first_message, user_message,
                ai_response, conversation_title, file_attachments, enrichment_metadata, user_info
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
            
            # 4. Generate conversation suggestions
            try:
                suggestions = await self._generate_suggestions(memory_key, user_id, final_session_id)
                if suggestions:
                    logger.debug(
                        f"[ChatAgent:Background] Generated {len(suggestions)} suggestions | "
                        f"elapsed: {time.time() - operation_start:.2f}s"
                    )
            except Exception as e:
                logger.error(f"[ChatAgent:Background] Failed to generate suggestions: {str(e)}", exc_info=True)
            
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
    
    def _prepare_agent_input(
        self, 
        input_text: str, 
        conversation_history: str, 
        user_info: Optional[str], 
        notepad_context: Optional[Dict[str, Any]],
        file_attachments: Optional[list] = None
    ) -> str:
        """Prepare the input for the agent with full context."""
        context_parts = []
        
        if conversation_history:
            context_parts.append(f"Conversation History:\n{conversation_history}")
        
        if user_info:
            context_parts.append(f"User Context:\n{user_info}")
        
        if notepad_context:
            context_parts.append(f"Current Notepad - {notepad_context.get('title', 'Untitled')}:\n{notepad_context.get('content', '')}")
        
        if file_attachments:
            file_info = []
            for attachment in file_attachments:
                file_metadata = attachment.get('file_metadata', {})
                file_info.append(f"- {file_metadata.get('original_filename', 'Unknown file')} ({file_metadata.get('content_type', 'Unknown type')}, {file_metadata.get('file_size', 0)} bytes)")
            context_parts.append(f"Attached Files:\n" + "\n".join(file_info))
        
        if context_parts:
            return "\n\n".join(context_parts) + f"\n\nUser: {input_text}"
        else:
            return f"User: {input_text}"
    
    async def _process_file_attachments_multimodal(self, file_attachments: Optional[list]) -> Optional[Dict[str, List[Any]]]:
        """
        Process file attachments for multimodal AI processing (images, videos, files).
        
        Args:
            file_attachments: List of file attachment dictionaries
            
        Returns:
            Dictionary with 'images', 'videos', and 'files' lists for Agno Agent
        """
        if not file_attachments:
            return None
        
        # Import Agno media types
        from agno.media import Image, Video, File
        
        processed_attachments = {
            'images': [],
            'videos': [],
            'files': []
        }
        
        for attachment in file_attachments:
            try:
                file_metadata = attachment.get('file_metadata', {})
                content_type = file_metadata.get('content_type', '')
                gcs_url = file_metadata.get('gcs_url', '')
                filename = file_metadata.get('original_filename', 'unknown')
                
                if not gcs_url:
                    logger.warning(f"[ChatAgent] No GCS URL for file: {filename}")
                    continue
                
                # Download file content from GCS
                file_content = self.file_service.download_file(gcs_url)
                
                # Generate unique ID for the media object
                media_id = str(uuid.uuid4())
                
                # Categorize by content type and create appropriate Agno objects
                if content_type.startswith('image/'):
                    logger.debug(f"[ChatAgent] Processing image: {filename}")
                    # Create Image object with content
                    image_obj = Image(
                        id=media_id,
                        content=file_content,
                        format=content_type.split('/')[-1] if '/' in content_type else None
                    )
                    processed_attachments['images'].append(image_obj)
                    
                elif content_type.startswith('video/'):
                    logger.debug(f"[ChatAgent] Processing video: {filename}")
                    # Create Video object with content
                    video_obj = Video(
                        content=file_content,
                        format=content_type.split('/')[-1] if '/' in content_type else None
                    )
                    processed_attachments['videos'].append(video_obj)
                    
                else:
                    # Handle other file types (documents, text files, etc.)
                    logger.debug(f"[ChatAgent] Processing file: {filename} ({content_type})")
                    # Create File object with content
                    file_obj = File(
                        content=file_content,
                        mime_type=content_type
                    )
                    processed_attachments['files'].append(file_obj)
                
                logger.debug(f"[ChatAgent] Successfully processed: {filename}")
                    
            except Exception as e:
                logger.error(f"[ChatAgent] Failed to process attachment {filename}: {str(e)}")
                # Continue processing other attachments
                continue
        
        # Return None if no files were processed successfully
        if not any(processed_attachments.values()):
            return None
            
        return processed_attachments
    
    def _format_file_attachments(self, file_attachments: list) -> list:
        """Format file attachments for Convex storage (metadata only)."""
        if not file_attachments:
            return []
        
        formatted = []
        for attachment in file_attachments:
            metadata = attachment.get('file_metadata', {})
            formatted.append({
                'file_url': attachment.get('file_url', ''),
                'original_filename': metadata.get('original_filename', ''),
                'content_type': metadata.get('content_type', ''),
                'file_size': metadata.get('file_size', 0),
                'gcs_url': metadata.get('gcs_url', ''),
                'uploaded_at': metadata.get('uploaded_at', ''),
            })
        return formatted
    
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
    
    async def _handle_conversation_persistence(
        self,
        user_id: str,
        session_id: Optional[str],
        is_first_message: bool,
        user_message: str,
        ai_response: str,
        conversation_title: Optional[str],
        file_attachments: Optional[list] = None,
        enrichment_metadata: Optional[Dict[str, Any]] = None,
        user_info: Optional[str] = None
    ) -> str:
        """
        Handle saving the conversation to Convex.
        
        ATOMIC PATTERN (matches job_triggers.py):
        1. Create Convex record first (get Convex-generated conversation ID)
        2. Return that conversation_id directly (no translation layer)
        
        BACKWARD COMPATIBILITY:
        - Supports legacy frontend_ IDs (looks up in mapping)
        - New conversations return Convex IDs directly
        """
        try:
            if is_first_message and not session_id:
                # STEP 1: Create Convex conversation FIRST to get ID
                user_msg = {
                    "role": "user", 
                    "content": user_message, 
                    "timestamp": int(time.time() * 1000)
                }
                if file_attachments:
                    user_msg["fileAttachments"] = self._format_file_attachments(file_attachments)
                
                # Create assistant message with enrichment metadata for MAB learning
                assistant_msg = {
                    "role": "assistant", 
                    "content": ai_response, 
                    "timestamp": int(time.time() * 1000)
                }
                
                # Store high-level context metadata (NOT the full 39k+ char enriched context)
                # This provides visibility into what context was available without document size issues
                if user_info and enrichment_metadata:
                    context_summary = {
                        "context_length_chars": len(user_info),
                        "sources_used": {
                            "user_info": enrichment_metadata.get("user_info_fetched", False),
                            "crystals": enrichment_metadata.get("crystal_count", 0),
                            "shards": enrichment_metadata.get("shard_count", 0),
                            "vector_search": enrichment_metadata.get("relevant_content_count", 0),
                            "shard_search": enrichment_metadata.get("relevant_shard_count", 0)
                        },
                        "search_performed": {
                            "vector": enrichment_metadata.get("vector_search_performed", False),
                            "shard": enrichment_metadata.get("shard_search_performed", False)
                        },
                        "timestamp": int(time.time() * 1000)
                    }
                    assistant_msg["context"] = str(context_summary)  # Convert to string for storage
                
                # Store full enrichment_metadata for MAB learning (includes strategy params, decision_id, arm_id)
                if enrichment_metadata:
                    assistant_msg["enrichment_metadata"] = enrichment_metadata
                
                conversation_result = await create_conversation(
                    user_id=user_id,
                    title=conversation_title or "New Conversation",
                    messages=[
                        user_msg,
                        assistant_msg
                    ],
                    # Pass project/widget context
                    project_id=self.project_id,
                    widget_id=self.widget_id,
                    widget_output_id=self.widget_output_id,
                    conversation_type=self.conversation_type
                )
                
                if conversation_result.get("success"):
                    convex_conversation_id = conversation_result.get("conversation_id") or conversation_result.get("data")
                    if convex_conversation_id:
                        # ✅ NEW PATTERN: Return the REAL Convex ID directly
                        logger.info(
                            f"[ChatAgent] Created conversation {convex_conversation_id} for user {user_id}"
                        )
                        return convex_conversation_id  # ✅ Return Convex ID, not frontend wrapper
                else:
                    logger.error(f"[ChatAgent] Failed to create conversation: {conversation_result.get('error')}")
                    return session_id
            
            elif session_id:
                # ✅ ATOMIC PATTERN: session_id MUST be a valid Convex conversation ID
                # For non-first messages, the conversation must already exist
                convex_conversation_id = session_id
                logger.debug(f"[ChatAgent] Using existing Convex conversation ID: {convex_conversation_id}")
                
                # Add user message to existing conversation
                user_msg = {
                    "role": "user", 
                    "content": user_message, 
                    "timestamp": int(time.time() * 1000)
                }
                if file_attachments:
                    user_msg["fileAttachments"] = self._format_file_attachments(file_attachments)
                
                await add_message_to_conversation(
                    user_id=user_id,
                    conversation_id=convex_conversation_id,
                    message=user_msg
                )
                
                # Add AI response to existing conversation with enrichment metadata for MAB learning
                assistant_msg = {
                    "role": "assistant", 
                    "content": ai_response, 
                    "timestamp": int(time.time() * 1000)
                }
                
                # Store high-level context metadata (NOT the full 39k+ char enriched context)
                # This provides visibility into what context was available without document size issues
                if user_info and enrichment_metadata:
                    context_summary = {
                        "context_length_chars": len(user_info),
                        "sources_used": {
                            "user_info": enrichment_metadata.get("user_info_fetched", False),
                            "crystals": enrichment_metadata.get("crystal_count", 0),
                            "shards": enrichment_metadata.get("shard_count", 0),
                            "vector_search": enrichment_metadata.get("relevant_content_count", 0),
                            "shard_search": enrichment_metadata.get("relevant_shard_count", 0)
                        },
                        "search_performed": {
                            "vector": enrichment_metadata.get("vector_search_performed", False),
                            "shard": enrichment_metadata.get("shard_search_performed", False)
                        },
                        "timestamp": int(time.time() * 1000)
                    }
                    assistant_msg["context"] = str(context_summary)  # Convert to string for storage
                
                # Store full enrichment_metadata for MAB learning (includes strategy params, decision_id, arm_id)
                if enrichment_metadata:
                    assistant_msg["enrichment_metadata"] = enrichment_metadata
                
                await add_message_to_conversation(
                    user_id=user_id,
                    conversation_id=convex_conversation_id,
                    message=assistant_msg
                )
                
                # ✅ Return the Convex ID (either from legacy lookup or directly)
                # This ensures frontend always gets the real Convex ID
                return convex_conversation_id
            
            return session_id
            
        except Exception as e:
            logger.error(f"[ChatAgent] Error handling conversation persistence: {str(e)}")
            return session_id
    
    async def _generate_suggestions(
        self, 
        memory_key: str, 
        user_id: str, 
        session_id: Optional[str]
    ) -> Optional[list]:
        """Generate conversation suggestions as answer-style suggestions."""
        try:
            suggestions = await self.suggestion_manager.get_conversation_suggestions_answers(
                memory_key, user_id, session_id, n=3
            )
            return suggestions if suggestions else None
        except Exception as e:
            logger.error(f"[ChatAgent] Error generating suggestions: {str(e)}")
            return None


# Create singleton instance
chat_agent = ChatAgent()
