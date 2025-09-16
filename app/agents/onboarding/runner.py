"""
Onboarding Runner - Coordinates the onboarding conversation flow between user and agents.

This module handles the session-based conversation with the onboarding agent,
tracks conversation state, and coordinates with the persona agent when ready.
"""

import asyncio
import logging
from datetime import datetime, timezone
from enum import Enum
from typing import Dict, List, Any, Optional
from pydantic import BaseModel
from fastapi import HTTPException, status

from app.agents.onboarding.persona_helpers import PersonaHelper
from app.user_persona_toolkit.user_info_fetcher import get_user_info_and_persona, format_user_info
# Agent import removed - now using structured approach directly
from app.agents.onboarding.suggestion_helpers import SuggestionHelper
from app.convex_toolkit.api.chat_convex import create_conversation, add_message_to_conversation, get_user_conversations

logger = logging.getLogger(__name__)

class OnboardingStatus(str, Enum):
    """Status of the onboarding session."""
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    FAILED = "failed"

class MessageRole(str, Enum):
    """Role of the message sender."""
    USER = "user"
    ASSISTANT = "assistant"
    SYSTEM = "system"

class Message:
    """A message in the conversation."""
    def __init__(self, role: 'MessageRole', content: str):
        self.role = role
        self.content = content
        self.timestamp = datetime.now(timezone.utc)

class OnboardingSession:
    """Represents an onboarding session for a user."""
    def __init__(self, user_id: str, session_id: str):
        self.user_id = user_id
        self.session_id = session_id
        self.status = OnboardingStatus.IN_PROGRESS
        self.messages = []
        self.metadata = {}
        self.created_at = datetime.now(timezone.utc)
        self.updated_at = datetime.now(timezone.utc)
        self.convex_conversation_id: Optional[str] = None

class OnboardingResponse(BaseModel):
    """Response model for onboarding messages."""
    agent_response: str
    status: str
    session_id: str
    suggestions: Optional[List[str]] = None
    metadata: Optional[Dict[str, Any]] = None

class OnboardingManager:
    """Manages onboarding sessions and coordinates between agents."""
    
    def __init__(self):
        self.sessions: Dict[str, OnboardingSession] = {}
        self.required_fields = {
            'experience': False,
            'formats': False,
            'topics': False,
            'tone': False,
            'goals': False,
            'audience': False
        }
        self.suggestion_helper = SuggestionHelper()
    
    async def get_or_create_session(self, user_id: str, session_id: Optional[str] = None) -> OnboardingSession:
        """Get existing session or create a new one."""
        if session_id and session_id in self.sessions:
            # Return existing session
            logger.info(f"Using existing session {session_id}")
            return self.sessions[session_id]
            
        # Create new session
        new_session_id = session_id or f"onboarding_{user_id}_{int(datetime.now(timezone.utc).timestamp())}"
        logger.info(f"Creating new session {new_session_id} for user {user_id}")
        
        # Check if this is a continuation of an update session
        is_update_session = session_id and session_id.startswith("update_")
        
        session = OnboardingSession(user_id, new_session_id)
        session.metadata = {
            "covered_fields": {k: False for k in self.required_fields},
            "created_at": datetime.now(timezone.utc).isoformat(),
            "user_id": user_id,
            "is_update_mode": is_update_session
        }
        self.sessions[new_session_id] = session
        return session
    
    def _update_session_metadata(self, session: OnboardingSession, message: str) -> None:
        """Update session metadata based on conversation context."""
        message_lower = message.lower()
        
        if any(term in message_lower for term in ['experience', 'been creating', 'started', 'years', 'months']):
            self.required_fields['experience'] = True
        if any(term in message_lower for term in ['video', 'blog', 'podcast', 'tiktok', 'instagram', 'youtube']):
            self.required_fields['formats'] = True
        if any(term in message_lower for term in ['topic', 'niche', 'content about', 'create about']):
            self.required_fields['topics'] = True
        if any(term in message_lower for term in ['tone', 'voice', 'style']):
            self.required_fields['tone'] = True
        if any(term in message_lower for term in ['goal', 'objective', 'want to achieve']):
            self.required_fields['goals'] = True
        if any(term in message_lower for term in ['audience', 'viewers', 'readers', 'followers']):
            self.required_fields['audience'] = True
            
        session.metadata['covered_fields'] = {k: v for k, v in self.required_fields.items()}
    
    def _is_onboarding_complete(self, session: OnboardingSession) -> bool:
        """Check if all required fields have been covered."""
        last_user_msg = next(
            (msg for msg in reversed(session.messages) if msg.role == MessageRole.USER),
            None
        )
        
        completion_keywords = ["hey content write my persona"]
        if last_user_msg and any(keyword in last_user_msg.content.lower() for keyword in completion_keywords):
            return True
            
        return all(self.required_fields.values())
    
    async def _generate_agent_response(self, session: OnboardingSession, existing_context: Optional[str] = None) -> str:
        """Generate response from the onboarding agent using structured approach."""
        from app.agents.onboarding.onboarding_agent import generate_onboarding_response
        
        # Convert session messages to structured format
        messages = []
        for msg in session.messages:
            messages.append({
                "role": msg.role.value,
                "content": msg.content
            })
        
        # Add existing context as a system-level user message if present
        if existing_context:
            messages.insert(0, {"role": "user", "content": existing_context})
        
        logger.info(f"Generating structured response with {len(messages)} messages")
        if session.metadata.get("is_update_mode"):
            logger.info("This is an update session with existing persona context")
        
        # Use the new structured approach
        response = await asyncio.get_event_loop().run_in_executor(
            None,
            lambda: generate_onboarding_response(messages)
        )
        
        return response
    
    async def _handle_persona_generation(self, session: OnboardingSession, is_update: bool = False, existing_context: Optional[str] = None) -> Dict[str, Any]:
        """Handle persona generation and saving."""
        conversation = "\n".join(
            f"{msg.role.upper()}: {msg.content}" 
            for msg in session.messages
            if msg.role in [MessageRole.USER, MessageRole.ASSISTANT]
        )
        
        # Process any accumulated conversation data through token dam system before completion
        try:
            from app.agents.persona_crystallization.services.token_dam_service import get_token_dam_service
            dam_service = get_token_dam_service()
            
            # Handle conversation end for persona crystallization
            if session.convex_conversation_id:
                logger.info(f"Processing conversation end for persona session {session.session_id}")
                dam_result = await dam_service.handle_conversation_end(
                    conversation_id=session.convex_conversation_id,
                    user_id=session.user_id,
                    summaries=None
                )
                logger.info(f"Token dam processing result: {dam_result.get('success', False)}, "
                          f"tokens: {dam_result.get('tokens_processed', 0)}, "
                          f"messages: {dam_result.get('messages_processed', 0)}")
            else:
                logger.debug(f"No Convex conversation ID for session {session.session_id}, skipping dam processing")
                
        except Exception as e:
            logger.warning(f"Failed to process conversation end through token dam for session {session.session_id}: {str(e)}")
            # Don't fail persona generation if dam processing fails
        
        persona_result = await PersonaHelper.generate_persona(
            conversation, session.user_id, is_update=is_update, existing_context=existing_context
        )
        persona_dict = persona_result["persona"]
        convex_response = persona_result.get("convex_response")
        response_data = PersonaHelper.format_persona_response(persona_dict)
        response_data["session_id"] = session.session_id
        response_data["convex_response"] = convex_response
        
        # Mark session as completed
        session.status = OnboardingStatus.COMPLETED
        logger.info(f"Onboarding session {session.session_id} marked as completed")
        
        return response_data
    
    async def _handle_regular_response(self, session: OnboardingSession, existing_context: Optional[str] = None) -> Dict[str, Any]:
        """Handle regular conversation flow."""
        # Generate agent response
        agent_message = await self._generate_agent_response(session, existing_context)
        session.messages.append(Message(role=MessageRole.ASSISTANT, content=agent_message))
        
        # Accumulate assistant message in token dam
        if session.convex_conversation_id:
            try:
                from app.agents.persona_crystallization.services.token_dam_service import get_token_dam_service
                dam_service = get_token_dam_service()
                
                assistant_message_data = {
                    "content": agent_message,
                    "role": "assistant",
                    "timestamp": session.messages[-1].timestamp.timestamp()
                }
                
                await dam_service.accumulate_message(
                    conversation_id=session.convex_conversation_id,
                    message=assistant_message_data,
                    user_id=session.user_id
                )
                
            except Exception as e:
                logger.warning(f"Failed to accumulate assistant message in token dam: {str(e)}")

        # Save to Convex
        if not session.convex_conversation_id:
            # Create a new conversation in Convex for the first message exchange
            first_user_message = session.messages[0].content
            user_msg_time = int(session.messages[0].timestamp.timestamp() * 1000)
            assistant_msg_time = int(datetime.now(timezone.utc).timestamp() * 1000)
            title = f"Persona Onboarding: {first_user_message[:30]}..."
            messages_to_save = [
                {"role": "user", "content": first_user_message, "timestamp": user_msg_time},
                {"role": "assistant", "content": agent_message, "timestamp": assistant_msg_time}
            ]
            convex_result = await create_conversation(session.user_id, title, messages_to_save)
            conversation_id = None
            if convex_result and isinstance(convex_result, dict):
                if convex_result.get("success") and convex_result.get("data"):
                    conversation_id = convex_result["data"]
                elif "conversationId" in convex_result:
                    conversation_id = convex_result["conversationId"]
                elif "_id" in convex_result:
                    conversation_id = convex_result["_id"]
            if not conversation_id:
                logger.error(f"Failed to get conversation ID from Convex response: {convex_result}")
            session.convex_conversation_id = conversation_id
        else:
            # Add user and assistant messages to the existing conversation
            if len(session.messages) >= 2:
                user_message_obj = {
                    "role": "user",
                    "content": session.messages[-2].content,
                    "timestamp": int(session.messages[-2].timestamp.timestamp() * 1000)
                }
                ai_message_obj = {
                    "role": "assistant",
                    "content": session.messages[-1].content,
                    "timestamp": int(session.messages[-1].timestamp.timestamp() * 1000)
                }
                await add_message_to_conversation(session.user_id, session.convex_conversation_id, user_message_obj)
                await add_message_to_conversation(session.user_id, session.convex_conversation_id, ai_message_obj)

        # Get memory key and manager
        memory = self.suggestion_helper.suggestion_manager.memory
        memory_key = memory.get_key(session.user_id, session.session_id)
        
        # Prepare conversation history for suggestions
        conversation_history = [
            {
                "role": "user" if msg.role == MessageRole.USER else "assistant",
                "content": msg.content
            }
            for msg in session.messages
        ]
        
        # Generate suggestions with conversation history
        try:
            formatted_suggestions = await self.suggestion_helper.generate_suggestions(
                memory_key=memory_key,
                user_id=session.user_id,
                session_id=session.session_id,
                suggestion_type="answers",
                conversation_history=conversation_history
            )
        except Exception as e:
            logger.error(f"Error in suggestion generation: {str(e)}")
            formatted_suggestions = []
        
        # Update session timestamp
        session.updated_at = datetime.now(timezone.utc)
        
        # Prepare and return response
        return self.suggestion_helper.prepare_ongoing_response(
            session, agent_message, formatted_suggestions
        )
    
    async def process_message(
        self, 
        user_id: str, 
        message: str, 
        session_id: Optional[str] = None,
        is_update: bool = False
    ) -> Dict[str, Any]:
        """Process a user message through the onboarding flow."""
        try:
            logger.info(f"Processing message for user {user_id}, session {session_id}, is_update: {is_update}")
            existing_context = None
            
            # Store is_update flag in session metadata for debugging
            session = await self.get_or_create_session(user_id, session_id)
            session.metadata["is_update_mode"] = is_update

            # --- Hydrate session.messages with full chat history if empty and conversation exists ---
            if not session.messages and session.convex_conversation_id:
                conversations_result = await get_user_conversations(user_id)
                if conversations_result.get("success"):
                    conversations = conversations_result.get("conversations", [])
                    # Find the conversation by id
                    for conv in conversations:
                        if conv.get("_id") == session.convex_conversation_id and "messages" in conv:
                            for msg in conv["messages"]:
                                role = MessageRole.USER if msg.get("role") == "user" else MessageRole.ASSISTANT
                                content = msg.get("content", "")
                                timestamp = msg.get("timestamp", None)
                                
                                # Robust timestamp parsing
                                if timestamp is not None and isinstance(timestamp, (int, float)):
                                    try:
                                        dt = datetime.fromtimestamp(timestamp / 1000, tz=timezone.utc)
                                    except (ValueError, OSError) as e:
                                        logger.warning(f"Invalid timestamp {timestamp} in conversation message: {e}")
                                        dt = datetime.now(timezone.utc)
                                else:
                                    dt = datetime.now(timezone.utc)
                                
                                session.messages.append(Message(role=role, content=content))
                                session.messages[-1].timestamp = dt
                            break
            # --- End hydrate ---

            session.messages.append(Message(role=MessageRole.USER, content=message))
            self._update_session_metadata(session, message)
            
            # Accumulate message in token dam if we have a conversation ID
            if session.convex_conversation_id:
                try:
                    from app.agents.persona_crystallization.services.token_dam_service import get_token_dam_service
                    dam_service = get_token_dam_service()
                    
                    message_data = {
                        "content": message,
                        "role": "user",
                        "timestamp": session.messages[-1].timestamp.timestamp()
                    }
                    
                    dam_state = await dam_service.accumulate_message(
                        conversation_id=session.convex_conversation_id,
                        message=message_data,
                        user_id=session.user_id
                    )
                    
                    # Log dam status but don't auto-trigger (let dam manage its own triggering)
                    logger.debug(f"Dam state for {session.convex_conversation_id}: "
                               f"{dam_state.accumulated_tokens}/{dam_state.token_limit} tokens, "
                               f"status: {dam_state.status.value}")
                    
                except Exception as e:
                    logger.warning(f"Failed to accumulate message in token dam: {str(e)}")
                    # Don't fail the onboarding flow if dam processing fails
            
            # Check for direct update trigger in the message
            is_direct_update_trigger = message.strip().lower() == "hey content update persona"
            if is_direct_update_trigger:
                logger.info(f"Direct update trigger detected in message: '{message}'")
                is_update = True
                session.metadata["is_update_mode"] = True

                # Fetch user and persona info using the shared fetcher
                user_info = await get_user_info_and_persona(user_id)
                if user_info and (user_info.get("user") or user_info.get("persona")):
                    # Format the context using the shared formatter
                    existing_context = format_user_info(
                        "The user is updating their content persona. Use their existing persona information as context for the conversation:",
                        user_info
                    )
                    logger.info(f"Loaded existing persona context for user {user_id}")
                else:
                    logger.warning(f"No existing personas found for user {user_id} despite update request")

                # Return regular response to start the conversation flow
                return await self._handle_regular_response(session, existing_context=existing_context)
            
            if self._is_onboarding_complete(session):
                logger.info(f"Onboarding complete, generating persona... (update mode: {is_update})")
                if is_update and not existing_context:
                     user_info = await get_user_info_and_persona(user_id)
                     if user_info:
                        existing_context = format_user_info("Context:", user_info)

                return await self._handle_persona_generation(session, is_update=is_update, existing_context=existing_context)
                
            return await self._handle_regular_response(session, existing_context=existing_context)
            
        except HTTPException:
            raise
        except Exception as e:
            logger.error(f"Error processing message: {str(e)}", exc_info=True)
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Error processing message: {str(e)}"
            )

# Singleton instance
onboarding_manager = OnboardingManager()

# FastAPI endpoint handler
async def handle_onboarding_message(
    user_id: str,
    message: str,
    session_id: Optional[str] = None,
    is_update: bool = False
) -> Dict[str, Any]:
    """
    Handle an onboarding message from the API endpoint.
    
    Args:
        user_id: The ID of the user
        message: The message content
        session_id: The existing session ID to maintain
        is_update: Whether this is an update flow (inject existing persona context)
        
    Returns:
        Dictionary with the agent's response and session info
    """
    try:
        return await onboarding_manager.process_message(user_id, message, session_id, is_update=is_update)
    except HTTPException as he:
        raise he
    except Exception as e:
        logger.error(f"Unexpected error in handle_onboarding_message: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred"
        )