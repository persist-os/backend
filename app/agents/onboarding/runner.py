"""
Onboarding Runner - Coordinates the onboarding conversation flow between user and agents.

This module handles the session-based conversation with the onboarding agent,
tracks conversation state, and coordinates with the persona agent when ready.
"""

import asyncio
import logging
from typing import Dict, List, Optional, Any, Union
from datetime import datetime, timezone
from enum import Enum

from fastapi import HTTPException, status
from pydantic import BaseModel, Field

from app.agents.onboarding.onboarding_agent import onboarding_agent
from app.agents.onboarding.suggestion_helpers import SuggestionHelper
from app.agents.onboarding.persona_helpers import PersonaHelper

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

class Message(BaseModel):
    """A message in the conversation."""
    role: MessageRole
    content: str
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class OnboardingSession(BaseModel):
    """Represents an onboarding session for a user."""
    user_id: str
    session_id: str
    status: OnboardingStatus = OnboardingStatus.IN_PROGRESS
    messages: List[Message] = []
    metadata: Dict[str, Any] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class OnboardingResponse(BaseModel):
    """Response model for onboarding messages."""
    agent_response: str
    status: str
    session_id: str
    suggestions: Optional[Dict[str, Any]] = None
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
            return self.sessions[session_id]
            
        new_session_id = session_id or f"onboarding_{user_id}_{int(datetime.now(timezone.utc).timestamp())}"
        session = OnboardingSession(
            user_id=user_id,
            session_id=new_session_id,
            metadata={
                "covered_fields": {k: False for k in self.required_fields},
                "created_at": datetime.now(timezone.utc).isoformat(),
                "user_id": user_id
            }
        )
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
    
    async def _generate_agent_response(self, session: OnboardingSession) -> str:
        """Generate response from the onboarding agent."""
        response = await asyncio.get_event_loop().run_in_executor(
            None,
            lambda: onboarding_agent.run(
                "\n".join(f"{msg.role.upper()}: {msg.content}" for msg in session.messages)
            )
        )
        
        if hasattr(response, 'get_content_as_string'):
            return response.get_content_as_string()
        elif hasattr(response, 'content'):
            return str(response.content)
        elif hasattr(response, 'output'):
            return str(response.output)
        return str(response)
    
    async def _handle_persona_generation(self, session: OnboardingSession) -> Dict[str, Any]:
        """Handle persona generation and saving."""
        conversation = "\n".join(
            f"{msg.role.upper()}: {msg.content}" 
            for msg in session.messages
            if msg.role in [MessageRole.USER, MessageRole.ASSISTANT]
        )
        
        persona_result = await PersonaHelper.generate_persona(conversation, session.user_id)
        persona_dict = persona_result["persona"]
        convex_response = persona_result.get("convex_response")
        response_data = PersonaHelper.format_persona_response(persona_dict)
        response_data["session_id"] = session.session_id
        response_data["convex_response"] = convex_response
        return response_data
    
    async def _handle_regular_response(self, session: OnboardingSession) -> Dict[str, Any]:
        """Handle regular conversation flow."""
        # Generate agent response
        agent_message = await self._generate_agent_response(session)
        session.messages.append(Message(role=MessageRole.ASSISTANT, content=agent_message))
        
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
        session_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """Process a user message through the onboarding flow."""
        try:
            logger.info(f"Processing message for user {user_id}, session {session_id}")
            
            session = await self.get_or_create_session(user_id, session_id)
            session.messages.append(Message(role=MessageRole.USER, content=message))
            self._update_session_metadata(session, message)
            
            if self._is_onboarding_complete(session):
                logger.info("Onboarding complete, generating persona...")
                return await self._handle_persona_generation(session)
                
            return await self._handle_regular_response(session)
            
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
    session_id: Optional[str] = None
) -> Dict[str, Any]:
    """
    Handle an onboarding message from the API endpoint.
    
    Args:
        user_id: The ID of the user
        message: The message content
        session_id: The existing session ID to maintain
        
    Returns:
        Dictionary with the agent's response and session info
    """
    try:
        return await onboarding_manager.process_message(user_id, message, session_id)
    except HTTPException as he:
        raise he
    except Exception as e:
        logger.error(f"Unexpected error in handle_onboarding_message: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred"
        )