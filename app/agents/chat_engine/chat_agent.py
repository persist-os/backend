"""
Main Chat Agent Implementation

Handles core chat processing using the agent factory and reusable post-actions.
Uses Agno's native streaming for real-time responses.

Consolidated from 861 lines to ~300 lines through post-action reuse.
"""
import asyncio
import json
import logging
from typing import Dict, Any, Optional

from app.agents.agent_factory import create_agent, AgentConfig, AIModelConfig
from app.agents.chat_engine.chat_utilities.memory_manager import MemoryManager
from app.agents.chat_engine.validation.input_validator import validate_chat_inputs
from app.agents.chat_engine.core.context_preparation import enrich_chat_context
from app.agents.chat_engine.core.message_processor import (
    prepare_agent_input, process_file_attachments_multimodal
)
from app.agents.chat_engine.core.response_generator import (
    generate_response, generate_streaming_response
)
from app.agents.chat_engine.persistence.conversation_manager import persist_conversation
from app.agents.shared.context_formatter import context_formatter
from app.agents.shared.post_actions import execute_post_actions

logger = logging.getLogger(__name__)


class ChatAgent:
    """Main chat agent for processing user messages with streaming support."""
    
    def __init__(
        self,
        project_id: Optional[str] = None,
        widget_id: Optional[str] = None,
        widget_output_id: Optional[str] = None,
        conversation_type: Optional[str] = "general"
    ):
        self.memory = MemoryManager()
        self.project_id = project_id
        self.widget_id = widget_id
        self.widget_output_id = widget_output_id
        self.conversation_type = conversation_type
    
    
    async def process_message(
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
    ) -> Dict[str, Any]:
        """
        Process a user message and generate a response (non-streaming).
        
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
            
            logger.debug(
                f"[ChatAgent] Processing start - user: {safe_user_id} | "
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
                            f"[ChatAgent] Legacy ID {safe_session_id} has no mapping, "
                            f"skipping history load (will create new conversation)"
                        )
                else:
                    await self.memory.load_conversation_history(safe_user_id, safe_session_id)
            
            # Enrich context using shared service
            try:
                logger.debug(f"[ChatAgent] Enriching context - user: {safe_user_id}")
                
                context_result = await enrich_chat_context(
                    user_id=safe_user_id,
                    user_message=input_text,
                    user_info=user_info
                )
                
                user_info = context_result.user_info
                enrichment_result = context_result.enrichment_result
                enrichment_metadata = context_result.enrichment_metadata
                strategy = context_result.strategy
                
                # Format enriched context
                if enrichment_result:
                    user_info = context_formatter.format_enriched_context(
                        enrichment_result,
                        include_vector_context=True,
                        include_shard_context=True
                    )
                    
                    # Add MAB decision info for feedback loop
                    if context_result.enrichment_metadata and isinstance(context_result.enrichment_metadata, dict):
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
            
            # Create agent directly using agent factory
            agent_config = AgentConfig(
                agent_type="chat",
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
            
            # Get conversation history for context
            conversation_history = self.memory.get_transcript(memory_key)
            
            # Prepare the full context for the agent
            agent_input = prepare_agent_input(
                input_text, conversation_history, user_info, notepad_context, file_attachments
            )
            
            # Process file attachments for multimodal processing
            processed_attachments = await process_file_attachments_multimodal(file_attachments)
            
            # Generate response using the agent
            response_content = await generate_response(
                agent, agent_input, processed_attachments
            )
            
            # Add AI response to memory
            await self.memory.append(memory_key, "Assistant", response_content, safe_user_id)
            
            # Prepare result to return immediately
            result = {
                "response": response_content,
                "status": "success",
                "session_id": safe_session_id,
                "metadata": {
                    "is_first_message": is_first_message,
                    "has_notepad_context": bool(notepad_context),
                    "background_processing": True
                }
            }
            
            # Fire-and-forget background operations using post-actions
            asyncio.create_task(self._execute_post_message_actions(
                user_id=safe_user_id,
                session_id=safe_session_id,
                is_first_message=is_first_message,
                user_message=input_text,
                ai_response=response_content,
                user_info=user_info,
                context_result=context_result,
                memory_key=memory_key,
                file_attachments=file_attachments
            ))
            
            logger.info(
                f"[ChatAgent] ⚡ RESPONSE SENT (background ops queued) - user: {safe_user_id} | "
                f"response_length: {len(response_content)} chars"
            )
            return result
            
        except Exception as e:
            logger.error(f"[ChatAgent] Error processing message: {str(e)}", exc_info=True)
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
        in real-time. Persists to Convex after streaming completes.
        
        Args:
            Same as process_message()
            
        Yields:
            SSE-formatted chunks: data: {json}\n\n
        """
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
            context_result = None
            if not user_info:
                try:
                    logger.debug(f"[ChatAgent:Stream] Enriching context - user: {safe_user_id}")
                    
                    context_result = await enrich_chat_context(
                        user_id=safe_user_id,
                        user_message=input_text,
                        user_info=user_info
                    )
                    
                    user_info = context_result.user_info
                    enrichment_result = context_result.enrichment_result
                    enrichment_metadata = context_result.enrichment_metadata
                    strategy = context_result.strategy
                    
                    # Format enriched context
                    if enrichment_result:
                        user_info = context_formatter.format_enriched_context(
                            enrichment_result,
                            include_vector_context=True,
                            include_shard_context=True
                        )
                        
                        # Add MAB decision info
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
            
            # Create agent directly using agent factory
            agent_config = AgentConfig(
                agent_type="chat",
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
            
            # Add AI response to memory
            await self.memory.append(memory_key, "Assistant", full_response, safe_user_id)
            
            # Persist conversation to Convex (fast - returns immediately)
            final_session_id = await persist_conversation(
                user_id=safe_user_id,
                session_id=safe_session_id,
                is_first_message=is_first_message,
                user_message=input_text,
                ai_response=full_response,
                conversation_title="New Conversation",
                file_attachments=file_attachments,
                enrichment_metadata=context_result.enrichment_metadata if context_result else None,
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
            
            # Fire-and-forget background operations using post-actions
            asyncio.create_task(self._execute_post_message_actions(
                user_id=safe_user_id,
                session_id=final_session_id,
                is_first_message=is_first_message,
                user_message=input_text,
                ai_response=full_response,
                user_info=user_info,
                context_result=context_result,
                memory_key=memory_key,
                file_attachments=file_attachments
            ))
            
        except Exception as e:
            logger.error(f"[ChatAgent:Stream] Error: {str(e)}", exc_info=True)
            error_data = json.dumps({"type": "error", "data": str(e)})
            yield f"data: {error_data}\n\n"
    
    async def _execute_post_message_actions(
        self,
        user_id: str,
        session_id: str,
        is_first_message: bool,
        user_message: str,
        ai_response: str,
        user_info: Optional[str],
        context_result: Any,
        memory_key: str,
        file_attachments: Optional[list] = None
    ):
        """
        Execute all post-message actions using consolidated post-action system.
        
        Replaces 400+ lines of manual operations with declarative action execution.
        
        Actions executed:
        - AddToCrystalDam: Adds conversation to crystal dam
        - GenerateConversationTitle: Triggers title generation after first exchange
        - SuggestionTrigger: Generates conversation suggestions
        - TrackContextUsage: Tracks context usage for analytics
        - EnqueueBackgroundTasks: Triggers unified intelligence processing
        """
        try:
            from agno.run.agent import RunOutput
            from app.models.agno_run_event_model import AgnoRunEvent
            
            logger.debug(f"[ChatAgent:PostActions] Starting - user: {user_id}")
            
            # Build a mock RunOutput for post-actions (they expect this format)
            class MockRunOutput:
                def __init__(self, content):
                    self.content = content
            
            run_output = MockRunOutput(ai_response)
            events = []  # No events for chat (could add later)
            
            # Build context for post-actions
            context = {
                "user_id": user_id,
                "session_id": session_id,
                "is_first_message": is_first_message,
                "user_message": user_message,
                "user_info": user_info,
                "enriched_context": context_result.enrichment_result if context_result else None,
                "enrichment_metadata": context_result.enrichment_metadata if context_result else None,
                "memory_key": memory_key,
                "memory": self.memory,  # Pass memory instance for suggestion generation
                "project_id": self.project_id,
                "widget_id": self.widget_id,
                "widget_output_id": self.widget_output_id,
                "conversation_type": self.conversation_type,
                "file_attachments": file_attachments,
                "output_type": "chat"
            }
            
            # Execute post-actions in order
            action_names = [
                "AddToCrystalDam",           # Add to crystal dam for processing
                "GenerateConversationTitle",  # Generate title after first exchange
                "SuggestionTrigger",         # Generate conversation suggestions
                "TrackContextUsage"          # Track context usage for analytics
            ]
            
            await execute_post_actions(
                action_names=action_names,
                run_output=run_output,
                events=events,
                context=context
            )
            
            logger.info(
                f"[ChatAgent:PostActions] ✅ Complete | "
                f"user: {user_id} | session: {session_id}"
            )
            
        except Exception as e:
            logger.error(
                f"[ChatAgent:PostActions] ❌ Failed - user: {user_id} | "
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
        return (
            session_id.startswith("frontend_") or 
            session_id.startswith("session-") or
            session_id == "session-1"
        )


# Create singleton instance
chat_agent = ChatAgent()
