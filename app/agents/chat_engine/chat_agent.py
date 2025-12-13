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
from app.agents.agent_registry import get_agent_type_config, AIModelConfig
from app.agents.chat_engine.chat_utilities.memory_manager import MemoryManager
from app.agents.chat_engine.validation.input_validator import validate_chat_inputs
from app.agents.chat_engine.core.message_processor import prepare_agent_input
from app.agents.chat_engine.core.context_preparation import enrich_chat_context
from app.agents.chat_engine.persistence.conversation_manager import persist_conversation
from app.agents.shared.context_formatter import context_formatter
from app.models.chat_models import ChatResponse
from app.agents.shared.precision_context_system import PrecisionContextSystem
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
    
    def _extract_conversation_summary(self, conversation_history: Optional[str]) -> Optional[str]:
        """
        Extract conversation summary from conversation history for context-aware tool selection.
        
        Pattern: PT:12 (Context Enrichment), PT:42 (Intelligent Tool Selection)
        
        Args:
            conversation_history: Full conversation transcript (format: "User: ...\nAssistant: ...")
            
        Returns:
            Conversation summary string (last 3-5 messages) or None if no history
        """
        if not conversation_history:
            return None
        
        # Extract last 3-5 messages from transcript
        # Transcript format: "User: ...\nAssistant: ...\nUser: ..."
        lines = conversation_history.strip().split('\n')
        messages = [line for line in lines if line.startswith("User:") or line.startswith("Assistant:")]
        
        # Take last 5 messages (or all if fewer than 5)
        recent_messages = messages[-5:] if len(messages) > 5 else messages
        
        if not recent_messages:
            return None
        
        # Format as summary string
        summary = "\n".join(recent_messages)
        return summary
    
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
            
            # Store model selection decision_id for feedback loop
            # Note: run_agent() handles agent creation internally using registry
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
            
            # PT:56 (Early Tool Selection): Select tools at chat level before orchestrator
            # Chat selects tools early so it can ask clarifying questions and guide conversation
            selected_tool = None
            tool_selection_metadata = None
            try:
                from app.services.tool_registry import select_tools_for_request
                
                # Extract conversation summary for context-aware tool selection
                conversation_summary = self._extract_conversation_summary(conversation_history)
                
                logger.info(f"[ChatAgent] 🔍 Selecting tools for user request: {input_text[:100]}...")
                tool_selection = await select_tools_for_request(
                    input_text, 
                    safe_user_id, 
                    conversation_summary=conversation_summary
                )
                
                if tool_selection.selected_tools and tool_selection.confidence > 0.6:
                    # PT:57 (Parallel Tool Execution): Support multiple tools
                    selected_tool = tool_selection.selected_tools[0]  # Primary tool (for backward compatibility)
                    tool_selection_metadata = {
                        "selected_tool": selected_tool,  # Primary tool (backward compatibility)
                        "selected_tools": tool_selection.selected_tools,  # All selected tools (Phase 4: parallel execution)
                        "confidence": tool_selection.confidence,
                        "rationale": tool_selection.rationale
                    }
                    logger.info(
                        f"[ChatAgent] ✅ Selected tool: {selected_tool} "
                        f"(confidence: {tool_selection.confidence:.2f}, rationale: {tool_selection.rationale})"
                    )
                else:
                    logger.info(
                        f"[ChatAgent] No tools selected "
                        f"(confidence: {tool_selection.confidence:.2f}, rationale: {tool_selection.rationale})"
                    )
            except Exception as e:
                logger.warning(f"[ChatAgent] Tool selection failed: {e}", exc_info=True)
                # Continue without tool selection (graceful degradation)
            
            # Prepare the full context for the agent
            agent_input = prepare_agent_input(
                input_text, conversation_history, user_info, notepad_context, file_attachments
            )
            
            # ✨ USE NEW run_agent() API - Everything in one call (non-streaming)
            logger.debug(f"[ChatAgent] Starting non-streaming with run_agent() - user: {sanitize_user_id_for_log(safe_user_id)}")
            
            # ✅ CONTEXT ENRICHMENT NOW HANDLED BY run_agent() via context_profile
            # ✅ PT:60: Use PrecisionContextSystem for centralized defaults (CEO vision compliant)
            context_profile = PrecisionContextSystem.get_default_context_profile(
                agent_type="chat",
                project_id=self.project_id,
                conversation_id=safe_session_id,
                include_notepad=bool(notepad_context),
                include_files=bool(file_attachments),
                vector_search_limit=5,
                vector_search_threshold=0.35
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
                "output_type": "chat",
                "tool_selection": tool_selection_metadata  # PT:56: Pass tool selection to orchestrator
            }
            
            # Use run_agent() with stream=False for non-streaming response
            # Extract feedback signals automatically (NO NEW LLM CALLS - uses pattern matching)
            # ✅ STRUCTURED OUTPUT: Use ChatResponse model for reliable question detection and A2A notes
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
                output_schema=ChatResponse,  # ✅ Structured output for reliable question detection and A2A notes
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
            
            # Extract structured response from run_agent result
            # ✅ STRUCTURED OUTPUT: Extract ChatResponse Pydantic model, fallback to plain text
            # CRITICAL: Agno puts parsed Pydantic model in run_output.content when output_schema is used
            chat_response = None
            response_content = "I'm here to help! What would you like to discuss?"
            
            try:
                # Extract structured output using centralized function
                from app.utils.structured_output import get_structured_output
                chat_response = get_structured_output(response, ChatResponse)
                
                if chat_response:
                    response_content = chat_response.content
                    logger.info(f"[ChatAgent] ✅ Using ChatResponse from structured output")
                elif hasattr(response, 'run_output') and response.run_output:
                    content = response.run_output.content if hasattr(response.run_output, 'content') else None
                    
                    if isinstance(content, str):
                        # Step 2: Try to parse JSON string to ChatResponse
                        try:
                            # Check if it's a JSON string
                            if content.strip().startswith('{'):
                                content_dict = json.loads(content)
                                chat_response = ChatResponse(**content_dict)
                                response_content = chat_response.content
                                logger.info(f"[ChatAgent] ✅ Parsed ChatResponse from JSON string")
                            else:
                                # Not JSON - check if it's VN format from Crystal OS
                                # Extract user-facing content from VN format (supports multiple formats)
                                extracted_content = None
                                
                                # Format 1: →output|type:response|content:CONTENT
                                if "→output|" in content and "|content:" in content:
                                    import re
                                    # Extract content from →output|type:response|content:CONTENT pattern
                                    match = re.search(r'→output\|[^|]*\|content:(.+?)(?=\n●|\n→|\n○|\n⊕|$)', content, re.DOTALL)
                                    if match:
                                        extracted_content = match.group(1).strip()
                                        logger.info(f"[ChatAgent] ✅ Extracted user-facing content from VN format (→output|content: marker)")
                                
                                # Format 2: Ω: CONTENT (fallback)
                                elif "Ω:" in content:
                                    omega_marker = "Ω:"
                                    omega_index = content.find(omega_marker)
                                    if omega_index >= 0:
                                        # Extract text after Ω: until next VN marker or end
                                        extracted = content[omega_index + len(omega_marker):].strip()
                                        # Remove any trailing VN markers (lines starting with ●, →, ○, ⊕)
                                        lines = extracted.split('\n')
                                        user_facing_lines = []
                                        for line in lines:
                                            line_stripped = line.strip()
                                            # Stop at next VN marker (signal, flow, context, merge)
                                            if line_stripped.startswith(('●', '→', '○', '⊕')):
                                                break
                                            if line_stripped:  # Skip empty lines
                                                user_facing_lines.append(line_stripped)
                                        extracted_content = '\n'.join(user_facing_lines).strip()
                                        if extracted_content:
                                            logger.info(f"[ChatAgent] ✅ Extracted user-facing content from VN format (Ω: marker)")
                                
                                # Use extracted content or try to extract any natural language from VN format
                                if extracted_content:
                                    response_content = extracted_content
                                else:
                                    # No user-facing content found in expected formats
                                    # Try to extract any natural language text from VN format
                                    # Look for lines that don't start with VN markers (●, →, ○, ⊕)
                                    lines = content.split('\n')
                                    natural_language_lines = []
                                    for line in lines:
                                        line_stripped = line.strip()
                                        # Skip VN markers and empty lines
                                        if line_stripped and not line_stripped.startswith(('●', '→', '○', '⊕', '≠')):
                                            # This might be natural language content
                                            natural_language_lines.append(line_stripped)
                                    
                                    if natural_language_lines:
                                        # Found some natural language text
                                        response_content = '\n'.join(natural_language_lines).strip()
                                        logger.info(f"[ChatAgent] ⚠️ Extracted natural language from VN format (no standard markers)")
                                    else:
                                        # Pure VN metadata with no user-facing content
                                        # This is an error case - Crystal OS didn't generate a response
                                        response_content = "I apologize, but I couldn't generate a proper response. Please try rephrasing your question."
                                        logger.warning(f"[ChatAgent] ⚠️ No user-facing content found in VN format - Crystal OS returned only metadata. Content length: {len(content)} chars")
                        except (json.JSONDecodeError, ValueError, TypeError) as e:
                            # Not valid JSON, use as plain text
                            response_content = content
                            logger.info(f"[ChatAgent] ⚠️ Failed to parse JSON, using as plain text: {e}")
                    elif isinstance(content, dict):
                        # Already a dict, create ChatResponse model
                        chat_response = ChatResponse(**content)
                        response_content = chat_response.content
                        logger.info(f"[ChatAgent] ✅ Created ChatResponse from dict")
                    elif content is not None:
                        # Use content as-is (fallback)
                        response_content = str(content)
                        logger.warning(f"[ChatAgent] ⚠️ Unexpected content type: {type(content)}, using as string")
                
                # Step 3: Fallback to plain text extraction if nothing worked
                if not response_content or response_content == "I'm here to help! What would you like to discuss?":
                    from app.utils.runoutput_utils import extract_content_from_runoutput
                    extracted = extract_content_from_runoutput(
                        response,
                        fallback_content="I'm here to help! What would you like to discuss?"
                    )
                    if extracted and extracted != "I'm here to help! What would you like to discuss?":
                        response_content = extracted
                        logger.info(f"[ChatAgent] ⚠️ Using fallback extraction")
                        
            except Exception as e:
                logger.error(f"[ChatAgent] Error extracting ChatResponse: {e}", exc_info=True)
                # Fallback to plain text extraction
                from app.utils.runoutput_utils import extract_content_from_runoutput
                response_content = extract_content_from_runoutput(
                    response,
                    fallback_content="I'm here to help! What would you like to discuss?"
                )
            
            # Store chat_response in result for post-actions to access
            if chat_response:
                logger.debug(f"[ChatAgent] Structured response: hasQuestions={chat_response.hasQuestions}, awaitingUserResponse={chat_response.awaitingUserResponse}")
            
            # Add AI response to memory
            await self.memory.append(memory_key, "Assistant", response_content, safe_user_id)
            
            # Prepare result to return immediately
            # Include structured response data if available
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
            
            # Add structured response fields if ChatResponse was extracted
            if chat_response:
                result["hasQuestions"] = chat_response.hasQuestions
                result["questions"] = chat_response.questions
                result["awaitingUserResponse"] = chat_response.awaitingUserResponse
                result["responseOptions"] = chat_response.responseOptions.model_dump() if chat_response.responseOptions else None
                # Store chat_response in response object for post-actions to access
                # response.output_data should already be set by run_agent() when output_schema is used
                if not hasattr(response, 'output_data') or not response.output_data:
                    # Fallback: ensure output_data is available for post-actions
                    response.output_data = chat_response
            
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
            
            # Store model selection decision_id for feedback loop
            # Note: run_agent() handles agent creation internally using registry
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
            # ✅ PT:60: Use PrecisionContextSystem for centralized defaults (CEO vision compliant)
            context_profile = PrecisionContextSystem.get_default_context_profile(
                agent_type="chat",
                project_id=self.project_id,
                conversation_id=safe_session_id,
                include_notepad=bool(notepad_context),
                include_files=bool(file_attachments),
                vector_search_limit=5,
                vector_search_threshold=0.35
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
            
            # ✅ STRUCTURED OUTPUT: Wait for full response, parse, then stream only content
            # CRITICAL: Must use stream=False to get structured output, then stream parsed content
            response = await run_agent(
                user_id=safe_user_id,
                input=agent_input,
                agent_type="chat",
                session_id=safe_session_id,
                stream=False,  # ✅ Non-streaming to get structured output
                provider=model_config.get("provider") or "azure",
                model_id=model_config.get("model_id") or "gpt-4.1",
                context_profile=context_profile,  # ✅ Context enrichment handled by agent_factory
                user_info=user_info,
                notepad_context=notepad_context,
                temperature=0.7,
                max_tokens=2048,
                project_id=self.project_id,
                widget_id=self.widget_id,
                output_schema=ChatResponse,  # ✅ Structured output for reliable question detection and A2A notes
                extract_feedback=True,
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
            
            # Extract structured response - same logic as non-streaming path
            chat_response = None
            response_content = "I'm here to help! What would you like to discuss?"
            
            try:
                # Extract structured output using centralized function
                from app.utils.structured_output import get_structured_output
                chat_response = get_structured_output(response, ChatResponse)
                
                if chat_response:
                    response_content = chat_response.content
                    logger.info(f"[ChatAgent:Stream] ✅ Using ChatResponse from structured output")
                elif hasattr(response, 'run_output') and response.run_output:
                    content = response.run_output.content if hasattr(response.run_output, 'content') else None
                    
                    if isinstance(content, str):
                        try:
                            if content.strip().startswith('{'):
                                content_dict = json.loads(content)
                                chat_response = ChatResponse(**content_dict)
                                response_content = chat_response.content
                                logger.info(f"[ChatAgent:Stream] ✅ Parsed ChatResponse from JSON string")
                            else:
                                # Not JSON - check if it's VN format from Crystal OS
                                # Extract user-facing content from VN format (supports multiple formats)
                                extracted_content = None
                                
                                # Format 1: →output|type:response|content:CONTENT
                                if "→output|" in content and "|content:" in content:
                                    import re
                                    # Extract content from →output|type:response|content:CONTENT pattern
                                    match = re.search(r'→output\|[^|]*\|content:(.+?)(?=\n●|\n→|\n○|\n⊕|$)', content, re.DOTALL)
                                    if match:
                                        extracted_content = match.group(1).strip()
                                        logger.info(f"[ChatAgent:Stream] ✅ Extracted user-facing content from VN format (→output|content: marker)")
                                
                                # Format 2: Ω: CONTENT (fallback)
                                elif "Ω:" in content:
                                    omega_marker = "Ω:"
                                    omega_index = content.find(omega_marker)
                                    if omega_index >= 0:
                                        # Extract text after Ω: until next VN marker or end
                                        extracted = content[omega_index + len(omega_marker):].strip()
                                        # Remove any trailing VN markers (lines starting with ●, →, ○, ⊕)
                                        lines = extracted.split('\n')
                                        user_facing_lines = []
                                        for line in lines:
                                            line_stripped = line.strip()
                                            # Stop at next VN marker (signal, flow, context, merge)
                                            if line_stripped.startswith(('●', '→', '○', '⊕')):
                                                break
                                            if line_stripped:  # Skip empty lines
                                                user_facing_lines.append(line_stripped)
                                        extracted_content = '\n'.join(user_facing_lines).strip()
                                        if extracted_content:
                                            logger.info(f"[ChatAgent:Stream] ✅ Extracted user-facing content from VN format (Ω: marker)")
                                
                                # Use extracted content or try to extract any natural language from VN format
                                if extracted_content:
                                    response_content = extracted_content
                                else:
                                    # No user-facing content found in expected formats
                                    # Try to extract any natural language text from VN format
                                    # Look for lines that don't start with VN markers (●, →, ○, ⊕)
                                    lines = content.split('\n')
                                    natural_language_lines = []
                                    for line in lines:
                                        line_stripped = line.strip()
                                        # Skip VN markers and empty lines
                                        if line_stripped and not line_stripped.startswith(('●', '→', '○', '⊕', '≠')):
                                            # This might be natural language content
                                            natural_language_lines.append(line_stripped)
                                    
                                    if natural_language_lines:
                                        # Found some natural language text
                                        response_content = '\n'.join(natural_language_lines).strip()
                                        logger.info(f"[ChatAgent:Stream] ⚠️ Extracted natural language from VN format (no standard markers)")
                                    else:
                                        # Pure VN metadata with no user-facing content
                                        # This is an error case - Crystal OS didn't generate a response
                                        response_content = "I apologize, but I couldn't generate a proper response. Please try rephrasing your question."
                                        logger.warning(f"[ChatAgent:Stream] ⚠️ No user-facing content found in VN format - Crystal OS returned only metadata. Content length: {len(content)} chars")
                        except (json.JSONDecodeError, ValueError, TypeError) as e:
                            # Not valid JSON, use as plain text
                            response_content = content
                            logger.info(f"[ChatAgent:Stream] ⚠️ Failed to parse JSON, using as plain text: {e}")
                    elif isinstance(content, dict):
                        chat_response = ChatResponse(**content)
                        response_content = chat_response.content
                        logger.info(f"[ChatAgent:Stream] ✅ Created ChatResponse from dict")
                    elif content is not None:
                        response_content = str(content)
            except Exception as e:
                logger.error(f"[ChatAgent:Stream] Error extracting ChatResponse: {e}", exc_info=True)
                from app.utils.runoutput_utils import extract_content_from_runoutput
                response_content = extract_content_from_runoutput(
                    response,
                    fallback_content="I'm here to help! What would you like to discuss?"
                )
            
            # CRITICAL FIX: Ensure response_content is always plain text, never JSON
            # Filter out JSON objects that might have been returned from fallback extraction
            if isinstance(response_content, str) and response_content.strip().startswith('{'):
                try:
                    # Try to parse as JSON - if it matches ChatResponse structure, extract content field
                    content_dict = json.loads(response_content)
                    if isinstance(content_dict, dict) and 'content' in content_dict:
                        # This is a structured output JSON - extract just the content
                        response_content = content_dict['content']
                        logger.info(f"[ChatAgent:Stream] ✅ Extracted content from JSON string fallback")
                except (json.JSONDecodeError, ValueError, TypeError):
                    # Not valid JSON or doesn't match structure - use as-is
                    pass
            
            # CRITICAL: Verify content is not empty before streaming
            if not response_content or response_content == "I'm here to help! What would you like to discuss?":
                logger.warning(
                    f"[ChatAgent:Stream] ⚠️ Empty or fallback content detected - "
                    f"content_length: {len(response_content) if response_content else 0} chars"
                )
                # Log the raw response for debugging
                if hasattr(response, 'run_output') and response.run_output:
                    raw_content = response.run_output.content if hasattr(response.run_output, 'content') else None
                    logger.debug(f"[ChatAgent:Stream] Raw response content preview: {str(raw_content)[:500] if raw_content else 'None'}")
            
            # Stream only content (not JSON) - simulate streaming by chunking content
            # This provides the streaming UX while using structured output
            chunk_size = 50  # Characters per chunk
            chunk_count = 0
            for i in range(0, len(response_content), chunk_size):
                chunk_text = response_content[i:i + chunk_size]
                chunk_data = json.dumps({
                    "type": "content",
                    "data": chunk_text
                })
                yield f"data: {chunk_data}\n\n"
                chunk_count += 1
                # Small delay to simulate real streaming
                await asyncio.sleep(0.01)
            
            logger.info(
                f"[ChatAgent:Stream] ✅ Streaming complete - user: {safe_user_id} | "
                f"response_length: {len(response_content)} chars | chunks_yielded: {chunk_count}"
            )
            
            # Add AI response to memory
            await self.memory.append(memory_key, "Assistant", response_content, safe_user_id)
            
            # ✅ FIX: Persistence is handled by PersistConversationAction post-action (line 634)
            # Removed duplicate persist_conversation() call to prevent message duplication
            # Streaming path now matches non-streaming path: both use post-actions only
            
            # Yield completion event with structured response fields
            complete_metadata = {
                "is_first_message": is_first_message,
                "has_notepad_context": bool(notepad_context),
                "background_processing": True
            }
            
            # Add structured response fields if ChatResponse was extracted
            if chat_response:
                complete_metadata["hasQuestions"] = chat_response.hasQuestions
                complete_metadata["questions"] = chat_response.questions
                complete_metadata["awaitingUserResponse"] = chat_response.awaitingUserResponse
                if chat_response.responseOptions:
                    complete_metadata["responseOptions"] = chat_response.responseOptions.model_dump()
            
            complete_data = json.dumps({
                "type": "complete",
                "data": {
                    "session_id": safe_session_id,  # Use session_id from context (persisted by post-action)
                    "metadata": complete_metadata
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
