"""
Main Chat Agent Implementation

Handles core chat processing using the unified run_agent() API.
Uses Agno's native streaming for real-time responses.

ALL post-actions are now centralized in run_agent() call - no manual execution needed.
Consolidated from 861 lines to ~270 lines through architectural consolidation.

Uses Azure GPT 4.1 from azure_registry for enhanced chat capabilities.
"""
import asyncio
import json
import logging
from typing import Dict, Any, Optional

from app.agents.agent_factory import run_agent
from app.agents.chat_engine.chat_utilities.memory_manager import MemoryManager
from app.agents.chat_engine.validation.input_validator import validate_chat_inputs
from app.agents.chat_engine.core.message_processor import prepare_agent_input
from app.agents.chat_engine.persistence.conversation_manager import persist_conversation
from app.models.agent_invocation_models import ContextProfile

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
            
            # Add user message to memory
            await self.memory.append(memory_key, "User", input_text, safe_user_id)
            
            # Get conversation history
            conversation_history = self.memory.get_transcript(memory_key)
            
            # Prepare agent input (basic, no manual enrichment)
            agent_input = prepare_agent_input(
                input_text, conversation_history, user_info, notepad_context, file_attachments
            )
            
            # ✨ USE NEW run_agent() API - Everything in one call
            logger.debug(f"[ChatAgent:Stream] Starting streaming with run_agent() - user: {safe_user_id}")
            
            # ✅ CONTEXT ENRICHMENT NOW HANDLED BY run_agent() via context_profile
            # Define what context to include (agent_invocation.py handles the enrichment)
            context_profile = ContextProfile(
                include_user_info=True,
                include_shards=True,
                include_project_items=bool(self.project_id),
                include_notepad=bool(notepad_context),
                include_files=bool(file_attachments),
                manual_overrides={
                    "project_id": self.project_id,
                    "conversation_id": safe_session_id,
                    "vector_search_limit": 5,
                    "vector_search_threshold": 0.35,
                    "content_types": ["cognitive_field", "note", "conversation", "shard", "stardust", "message"]
                }
            )
            
            # Build context for post-actions via telemetry_context
            # This passes ALL chat-specific fields needed by post-actions
            telemetry_context = {
                "is_first_message": is_first_message,
                "user_message": input_text,
                "memory_key": memory_key,
                "memory": self.memory,  # Pass memory instance for suggestion generation
                "widget_output_id": self.widget_output_id,
                "conversation_type": self.conversation_type,
                "file_attachments": file_attachments,
                "output_type": "chat"
            }
            
            # Get the stream generator (await the coroutine first)
            stream = await run_agent(
                user_id=safe_user_id,
                input=agent_input,
                agent_type="chat",
                session_id=safe_session_id,
                stream=True,  # Enable streaming
                provider="azure",  # ✅ Use Azure AI Foundry
                model_id="gpt-4.1",  # ✅ Use GPT 4.1 from azure_registry
                context_profile=context_profile,  # ✅ Context enrichment handled by agent_factory
                user_info=user_info,
                notepad_context=notepad_context,
                temperature=0.7,
                max_tokens=2048,
                project_id=self.project_id,
                widget_id=self.widget_id,
                # ✨ CONSOLIDATED POST-ACTIONS: All 7 actions in one place
                post_actions=[
                    "EmbedMessages",              # Auto-embed messages for semantic search
                    "AddToCrystalDam",           # Add to crystal dam for processing
                    "GenerateConversationTitle",  # Generate title after first exchange
                    "SuggestionTrigger",         # Generate conversation suggestions
                    "TrackContextUsage",         # Track context usage for analytics
                    "OrchestratorAnalysis",      # Lyra Track 1: Analyze chat + create/trigger widgets
                    "UpdateProjectFingerprint"   # Update project fingerprint (every other message, project only)
                ],
                # Pass chat-specific context to post-actions
                telemetry_context=telemetry_context
            )
            
            full_response = ""
            async for chunk in stream:
                # Accumulate response
                if chunk.startswith("data: "):
                    if chunk.strip() != "data: [DONE]\n\n":
                        try:
                            chunk_data = json.loads(chunk[6:])
                            if chunk_data.get("type") == "content":
                                full_response += chunk_data.get("data", "")
                        except json.JSONDecodeError:
                            pass
                
                # Yield chunk as-is (already SSE formatted)
                yield chunk
            
            logger.info(
                f"[ChatAgent:Stream] ✅ Streaming complete - user: {safe_user_id} | "
                f"response_length: {len(full_response)} chars"
            )
            
            # Add AI response to memory
            await self.memory.append(memory_key, "Assistant", full_response, safe_user_id)
            
            # Persist conversation to Convex (fast - returns immediately)
            # Note: enrichment_metadata now tracked internally by AgentInvocation
            final_session_id = await persist_conversation(
                user_id=safe_user_id,
                session_id=safe_session_id,
                is_first_message=is_first_message,
                user_message=input_text,
                ai_response=full_response,
                conversation_title="New Conversation",
                file_attachments=file_attachments,
                enrichment_metadata=None,  # AgentInvocation handles context tracking internally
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
            
            # ✅ Post-actions are now handled automatically by run_agent()
            # They execute in background after streaming completes (see agent_invocation.py)
            logger.debug(f"[ChatAgent:Stream] Post-actions executing in background via run_agent()")
            
        except Exception as e:
            logger.error(f"[ChatAgent:Stream] Error: {str(e)}", exc_info=True)
            error_data = json.dumps({"type": "error", "data": str(e)})
            yield f"data: {error_data}\n\n"
    
    # ✅ REMOVED: _execute_post_message_actions()
    # Post-actions are now handled automatically by run_agent() via agent_invocation.py
    # This eliminates 80+ lines of redundant code and centralizes all post-action execution
    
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
