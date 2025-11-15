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

from app.agents.agent_factory import run_agent, create_agent
from app.agents.agent_config import AgentConfig, AIModelConfig
from app.agents.chat_engine.chat_utilities.memory_manager import MemoryManager
from app.agents.chat_engine.validation.input_validator import validate_chat_inputs
from app.agents.chat_engine.core.message_processor import prepare_agent_input
from app.agents.chat_engine.core.context_preparation import enrich_chat_context
from app.agents.chat_engine.persistence.conversation_manager import persist_conversation
from app.agents.shared.context_formatter import context_formatter
from app.models.agent_invocation_models import ContextProfile
from app.services.adaptive_model_selector import adaptive_model_selector
from app.utility.log_sanitizer import sanitize_user_id_for_log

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
            
            # Add user message to memory first (needed for message_index calculation)
            await self.memory.append(memory_key, "User", input_text, safe_user_id)
            
            # Get conversation history for context
            conversation_history = self.memory.get_transcript(memory_key)
            
            # Enrich context using shared service
            try:
                # Calculate message_index from conversation history
                # message_index = sequence of assistant message = total message count in conversation
                # After user message is appended, transcript has all messages including the new user message
                # Transcript format: "User: ...\nAssistant: ...\nUser: ..."
                if conversation_history:
                    # Split by newlines and count lines starting with "User:" or "Assistant:"
                    lines = conversation_history.strip().split('\n')
                    message_count = sum(1 for line in lines if line.startswith("User:") or line.startswith("Assistant:"))
                    message_index = message_count  # This is the sequence for the NEXT message (assistant response)
                else:
                    message_index = 1  # First message: user=0 (already in transcript), assistant=1 (next)
                
                context_result = await enrich_chat_context(
                    user_id=safe_user_id,
                    user_message=input_text,
                    conversation_id=safe_session_id,  # session_id is the conversation_id
                    message_index=message_index,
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
                    
                    # Context enriched successfully
                else:
                    user_info = ""
                    logger.warning(f"[ChatAgent] No context available - user: {sanitize_user_id_for_log(safe_user_id)}")
            except Exception as e:
                logger.error(
                    f"[ChatAgent] CONTEXT FAILED - user: {safe_user_id} | Error: {str(e)}",
                    exc_info=True
                )
                user_info = ""
            
            # Extract context features for adaptive model selection
            message_length = len(input_text)
            estimated_tokens = message_length / 4  # Rough estimate
            # Count assistant messages from transcript string (format: "User: ...\nAssistant: ...\n")
            conversation_depth = conversation_history.count("\nAssistant:") if conversation_history else 0
            
            # Use same message_index calculation as context enrichment
            # message_index = sequence of assistant message = total message count in conversation
            # Transcript format: "User: ...\nAssistant: ...\nUser: ..."
            if conversation_history:
                # Split by newlines and count lines starting with "User:" or "Assistant:"
                lines = conversation_history.strip().split('\n')
                message_count = sum(1 for line in lines if line.startswith("User:") or line.startswith("Assistant:"))
                message_index_for_model = message_count  # This is the sequence for the NEXT message (assistant response)
            else:
                message_index_for_model = 1  # First message: user=0 (already in transcript), assistant=1 (next)
            
            # Select model config using adaptive selector
            model_selection_context = {
                "message_length": message_length,
                "estimated_tokens": estimated_tokens,
                "conversation_depth": conversation_depth,
                "conversation_id": safe_session_id,
                "message_index": message_index_for_model,  # Required for decision tracking
            }
            
            model_config = await adaptive_model_selector.select_model_config(
                user_id=safe_user_id,
                agent_type="chat",
                context=model_selection_context,
            )
            
            # Create agent using selected model config
            agent_config = AgentConfig(
                agent_type="chat",
                provider=model_config.get("provider") or "google",
                model_id=model_config.get("model_id") or "gemini-2.5-pro",
                model_settings=AIModelConfig(**model_config.get("model_settings", {}))
            )
            
            agent = create_agent(
                user_id=safe_user_id,
                session_id=safe_session_id,
                user_info=user_info,
                agent_config=agent_config,
                notepad_context=notepad_context
            )
            
            # Store model selection decision_id for feedback loop
            model_selection_decision_id = model_config.get("decision_id")
            
            # Ensure enrichment_metadata exists and contains model_selection_decision_id
            if not context_result:
                # Create minimal context_result with enrichment_metadata
                from app.agents.chat_engine.core.context_preparation import ContextEnrichmentResult
                context_result = ContextEnrichmentResult(
                    user_info=user_info or "",
                    enrichment_result=None,
                    enrichment_metadata={},
                    strategy=None
                )
            
            # Ensure enrichment_metadata is a dict
            if not isinstance(context_result.enrichment_metadata, dict):
                context_result.enrichment_metadata = {}
            
            # Always add model selection decision_id (even if None, for debugging)
            context_result.enrichment_metadata["model_selection_decision_id"] = model_selection_decision_id
            
            if model_selection_decision_id:
                logger.debug(
                    f"[ChatAgent] Model selection decision_id stored: {model_selection_decision_id}"
                )
            else:
                logger.warning(
                    f"[ChatAgent] ⚠️ Model selection returned no decision_id - model_config keys: {list(model_config.keys())}"
                )
            
            # ====================================================================
            # EMAIL FETCHER: Early detection and execution (Phase 1)
            # ====================================================================
            # Detect Gmail mention in first message and fetch emails immediately
            # Pattern: Pattern 6 (Toolkit Usage) - use email fetcher agent
            if is_first_message:
                input_text_lower = input_text.lower()
                has_gmail_mention = "gmail" in input_text_lower or "email" in input_text_lower
                
                if has_gmail_mention and safe_session_id:
                    try:
                        logger.info(
                            f"[ChatAgent] 🔧 Detected Gmail mention in first message - "
                            f"creating email fetcher agent for user {sanitize_user_id_for_log(safe_user_id)}"
                        )
                        
                        # Import email fetcher (Pattern 6: Toolkit Usage)
                        from app.agents.email_fetcher.email_fetcher_agent import fetch_emails_for_user
                        from app.services.email_context_storage import get_email_context_storage
                        
                        # Fetch emails immediately (synchronous - Pattern 4: Atomicity)
                        fetch_result = await fetch_emails_for_user(
                            user_id=safe_user_id,
                            user_message=input_text,
                            conversation_id=safe_session_id,
                            project_id=self.project_id
                        )
                        
                        if fetch_result.get("success") and fetch_result.get("emails"):
                            emails = fetch_result.get("emails", [])
                            tool_calls_made = fetch_result.get("tool_calls_made", [])
                            
                            # Store email context for other agents (Pattern 4: Atomicity)
                            storage = get_email_context_storage()
                            stored = storage.store_email_context(
                                user_id=safe_user_id,
                                conversation_id=safe_session_id,
                                emails=emails,
                                tool_calls_made=tool_calls_made,
                                metadata={
                                    "fetched_at": fetch_result.get("fetched_at"),
                                    "source": "email_fetcher_agent"
                                }
                            )
                            
                            if stored:
                                logger.info(
                                    f"[ChatAgent] ✅ Email context stored - "
                                    f"{len(emails)} email(s) fetched, {len(tool_calls_made)} tool call(s)"
                                )
                            else:
                                logger.warning(f"[ChatAgent] ⚠️ Failed to store email context")
                        else:
                            error_msg = fetch_result.get("error") or "Unknown error"
                            logger.warning(
                                f"[ChatAgent] ⚠️ Email fetch failed: {error_msg} - "
                                f"continuing without email context"
                            )
                        
                    except Exception as e:
                        logger.error(
                            f"[ChatAgent] Failed to fetch emails: {e}",
                            exc_info=True
                        )
                        # Continue without email context - graceful failure
            
            # Prepare the full context for the agent
            agent_input = prepare_agent_input(
                input_text, conversation_history, user_info, notepad_context, file_attachments
            )
            
            # ✨ USE NEW run_agent() API - Everything in one call (non-streaming)
            logger.debug(f"[ChatAgent] Starting non-streaming with run_agent() - user: {sanitize_user_id_for_log(safe_user_id)}")
            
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
            
            # Use run_agent() with stream=False for non-streaming response
            # Extract feedback signals automatically (NO NEW LLM CALLS - uses pattern matching)
            response = await run_agent(
                user_id=safe_user_id,
                input=agent_input,
                agent_type="chat",
                session_id=safe_session_id,
                stream=False,  # Non-streaming mode
                provider=model_config.get("provider") or "azure",
                model_id=model_config.get("model_id") or "gpt-4.1",
                context_profile=context_profile,  # ✅ Context enrichment handled by agent_factory
                user_info=user_info,
                notepad_context=notepad_context,
                temperature=0.7,
                max_tokens=2048,
                project_id=self.project_id,
                widget_id=self.widget_id,
                extract_feedback=True,  # NEW: Extract feedback signals from interaction
                # ✨ CONSOLIDATED POST-ACTIONS: All actions in one place
                post_actions=[
                    "PersistConversation",       # Persist messages FIRST (required for title generation)
                    "EmbedMessages",              # Auto-embed messages for semantic search
                    "AddToCrystalDam",           # Add to crystal dam for processing
                    "TrackContextUsage",         # Track context usage for analytics
                    "GenerateConversationTitle",  # Generate title after first exchange (messageCount == 2)
                    "OrchestratorAnalysis",      # Lyra Track 1: Analyze chat + create/trigger widgets
                    "UpdateAssignmentFingerprint",   # Extract structured insights from conversation (runs on every message)
                ],
                # Pass chat-specific context to post-actions
                telemetry_context=telemetry_context
            )
            
            # Update MAB rewards automatically if feedback signals extracted and decision_id exists
            if hasattr(response, 'feedback_signals') and response.feedback_signals:
                model_selection_decision_id = enrichment_metadata.get("model_selection_decision_id") if enrichment_metadata else None
                if model_selection_decision_id:
                    from app.services.unified_feedback_service import get_unified_feedback_service
                    unified_feedback_service = get_unified_feedback_service()
                    await unified_feedback_service.update_mab_reward(
                        decision_id=model_selection_decision_id,
                        feedback_signals=response.feedback_signals,
                        user_id=safe_user_id,
                        agent_type="chat"
                    )
                    logger.info(
                        f"[ChatAgent] ✅ MAB reward updated automatically from feedback signals - "
                        f"decision={model_selection_decision_id}, sentiment={response.feedback_signals.sentiment}"
                    )
                
                # Update cognitive field preferences (non-blocking)
                if safe_session_id:  # conversation_id available
                    await unified_feedback_service.update_cognitive_field_preferences(
                        user_id=safe_user_id,
                        conversation_id=safe_session_id,
                        feedback_signals=response.feedback_signals
            )
            
            # Extract response content from run_agent result
            from app.utils.runoutput_utils import extract_content_from_runoutput
            response_content = extract_content_from_runoutput(
                response,
                fallback_content="I'm here to help! What would you like to discuss?"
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
            
            logger.info(
                f"[ChatAgent] ⚡ RESPONSE SENT (post-actions executing in background) - user: {safe_user_id} | "
                f"response_length: {len(response_content)} chars"
            )
            # ✅ Post-actions are now handled automatically by run_agent()
            # They execute in background after response is generated (see agent_invocation.py)
            logger.debug(f"[ChatAgent] Post-actions executing in background via run_agent()")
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
            
            # Add user message to memory first (needed for message_index calculation)
            await self.memory.append(memory_key, "User", input_text, safe_user_id)
            
            # Get conversation history for context
            conversation_history = self.memory.get_transcript(memory_key)
            
            # Get or enhance user info with MAB-controlled context enrichment
            context_result = None
            if not user_info:
                try:
                    # Calculate message_index from conversation history
                    # message_index = sequence of assistant message = total message count in conversation
                    # Transcript format: "User: ...\nAssistant: ...\nUser: ..."
                    if conversation_history:
                        # Split by newlines and count lines starting with "User:" or "Assistant:"
                        lines = conversation_history.strip().split('\n')
                        message_count = sum(1 for line in lines if line.startswith("User:") or line.startswith("Assistant:"))
                        message_index = message_count  # This is the sequence for the NEXT message (assistant response)
                    else:
                        message_index = 1  # First message: user=0 (already in transcript), assistant=1 (next)
                    
                    context_result = await enrich_chat_context(
                        user_id=safe_user_id,
                        user_message=input_text,
                        conversation_id=safe_session_id,  # session_id is the conversation_id
                        message_index=message_index,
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
                        
                        # Context enriched successfully
                    else:
                        user_info = ""
                        logger.warning(f"[ChatAgent:Stream] No context available - user: {sanitize_user_id_for_log(safe_user_id)}")
                except Exception as e:
                    logger.error(
                        f"[ChatAgent:Stream] CONTEXT FAILED - user: {safe_user_id} | Error: {str(e)}",
                        exc_info=True
                    )
                    user_info = ""
            
            # Extract context features for adaptive model selection
            message_length = len(input_text)
            estimated_tokens = message_length / 4  # Rough estimate
            # Count assistant messages from transcript string (format: "User: ...\nAssistant: ...\n")
            conversation_depth = conversation_history.count("\nAssistant:") if conversation_history else 0
            
            # Use same message_index calculation as context enrichment
            # message_index = sequence of assistant message = total message count in conversation
            # Transcript format: "User: ...\nAssistant: ...\nUser: ..."
            if conversation_history:
                # Split by newlines and count lines starting with "User:" or "Assistant:"
                lines = conversation_history.strip().split('\n')
                message_count = sum(1 for line in lines if line.startswith("User:") or line.startswith("Assistant:"))
                message_index_for_model = message_count  # This is the sequence for the NEXT message (assistant response)
            else:
                message_index_for_model = 1  # First message: user=0 (already in transcript), assistant=1 (next)
            
            # Select model config using adaptive selector
            model_selection_context = {
                "message_length": message_length,
                "estimated_tokens": estimated_tokens,
                "conversation_depth": conversation_depth,
                "conversation_id": safe_session_id,
                "message_index": message_index_for_model,  # Required for decision tracking
            }
            
            model_config = await adaptive_model_selector.select_model_config(
                user_id=safe_user_id,
                agent_type="chat",
                context=model_selection_context,
            )
            
            # Create agent using selected model config
            agent_config = AgentConfig(
                agent_type="chat",
                provider=model_config.get("provider") or "google",
                model_id=model_config.get("model_id") or "gemini-2.5-pro",
                model_settings=AIModelConfig(**model_config.get("model_settings", {}))
            )
            
            agent = create_agent(
                user_id=safe_user_id,
                session_id=safe_session_id,
                user_info=user_info,
                agent_config=agent_config,
                notepad_context=notepad_context
            )
            
            # Store model selection decision_id for feedback loop
            model_selection_decision_id = model_config.get("decision_id")
            
            # Ensure enrichment_metadata exists and contains model_selection_decision_id
            if not context_result:
                # Create minimal context_result with enrichment_metadata
                from app.agents.chat_engine.core.context_preparation import ContextEnrichmentResult
                context_result = ContextEnrichmentResult(
                    user_info=user_info or "",
                    enrichment_result=None,
                    enrichment_metadata={},
                    strategy=None
                )
            
            # Ensure enrichment_metadata is a dict
            if not isinstance(context_result.enrichment_metadata, dict):
                context_result.enrichment_metadata = {}
            
            # Always add model selection decision_id (even if None, for debugging)
            context_result.enrichment_metadata["model_selection_decision_id"] = model_selection_decision_id
            
            if model_selection_decision_id:
                logger.debug(
                    f"[ChatAgent:Stream] Model selection decision_id stored: {model_selection_decision_id}"
                )
            else:
                logger.warning(
                    f"[ChatAgent:Stream] ⚠️ Model selection returned no decision_id - model_config keys: {list(model_config.keys())}"
                )
            
            # Prepare agent input (basic, no manual enrichment)
            agent_input = prepare_agent_input(
                input_text, conversation_history, user_info, notepad_context, file_attachments
            )
            
            # ✨ USE NEW run_agent() API - Everything in one call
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
                # ✨ CONSOLIDATED POST-ACTIONS: All actions in one place
                post_actions=[
                    "PersistConversation",       # Persist messages FIRST (required for title generation)
                    "EmbedMessages",              # Auto-embed messages for semantic search
                    "AddToCrystalDam",           # Add to crystal dam for processing
                    "TrackContextUsage",         # Track context usage for analytics
                    "GenerateConversationTitle",  # Generate title after first exchange (messageCount == 2)
                    "OrchestratorAnalysis",      # Lyra Track 1: Analyze chat + create/trigger widgets
                    "UpdateAssignmentFingerprint",   # Extract structured insights from conversation (runs on every message)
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
            
            # ✅ FIX: Persistence is handled by PersistConversationAction post-action (line 634)
            # Removed duplicate persist_conversation() call to prevent message duplication
            # Streaming path now matches non-streaming path: both use post-actions only
            
            # Yield completion event IMMEDIATELY (user gets response)
            complete_data = json.dumps({
                "type": "complete",
                "data": {
                    "session_id": safe_session_id,  # Use session_id from context (persisted by post-action)
                    "metadata": {
                        "is_first_message": is_first_message,
                        "has_notepad_context": bool(notepad_context),
                        "background_processing": True
                    }
                }
            })
            yield f"data: {complete_data}\n\n"
            
            # Yield orchestrator start event (only for project conversations)
            if self.project_id:
                orchestrator_start_data = json.dumps({
                    "type": "orchestrator_start",
                    "data": {
                        "message": "Analyzing conversation and creating widgets...",
                        "project_id": self.project_id
                    }
                })
                yield f"data: {orchestrator_start_data}\n\n"
            
            # ✅ Post-actions are now handled automatically by run_agent()
            # They execute in background after streaming completes (see agent_invocation.py)
            logger.debug(f"[ChatAgent:Stream] Post-actions executing in background via run_agent()")
            
        except Exception as e:
            logger.error(f"[ChatAgent:Stream] Error: {str(e)}", exc_info=True)
            error_data = json.dumps({"type": "error", "data": str(e)})
            yield f"data: {error_data}\n\n"
    
    # ✅ REMOVED: _execute_post_message_actions()
    # Post-actions are now handled automatically by run_agent() via agent_invocation.py
    # Both process_message() and process_message_stream() use run_agent() with post_actions parameter
    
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
