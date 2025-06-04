"""
Onboarding Runner - Coordinates the onboarding conversation flow between user and agents.

This module handles the session-based conversation with the onboarding agent,
tracks conversation state, and coordinates with the persona agent when ready.
"""

import logging
import json
from typing import Dict, List, Optional, Tuple, Any
from datetime import datetime, timezone
from enum import Enum

from fastapi import HTTPException, status
from pydantic import BaseModel, Field

from app.agents.onboarding.onboarding_agent import onboarding_agent
from app.agents.onboarding.persona_agent import persona_agent
from app.convex_toolkit import ConvexToolkit

# Initialize Convex client
convex = ConvexToolkit()

logger = logging.getLogger(__name__)

class OnboardingStatus(str, Enum):
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    FAILED = "failed"

class MessageRole(str, Enum):
    USER = "user"
    ASSISTANT = "assistant"
    SYSTEM = "system"

class Message(BaseModel):
    role: MessageRole
    content: str
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class OnboardingSession(BaseModel):
    user_id: str
    session_id: str
    status: OnboardingStatus = OnboardingStatus.IN_PROGRESS
    messages: List[Message] = []
    metadata: Dict[str, Any] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class OnboardingResponse(BaseModel):
    agent_response: str
    status: str
    session_id: str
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
    
    async def get_or_create_session(self, user_id: str, session_id: Optional[str] = None) -> OnboardingSession:
        """Get existing session or create a new one."""
        if session_id and session_id in self.sessions:
            return self.sessions[session_id]
            
        new_session_id = session_id or f"onboarding_{user_id}_{int(datetime.now(timezone.utc).timestamp())}"
        session = OnboardingSession(
            user_id=user_id,
            session_id=new_session_id,
            status=OnboardingStatus.IN_PROGRESS
        )
        self.sessions[new_session_id] = session
        return session
    
    def _update_session_metadata(self, session: OnboardingSession, message: str) -> None:
        """Update session metadata based on conversation context."""
        # Simple keyword-based detection of covered topics
        message_lower = message.lower()
        
        if any(term in message_lower for term in ['experience', 'been creating', 'started', 'years', 'months']):
            self.required_fields['experience'] = True
            
        if any(term in message_lower for term in ['video', 'blog', 'podcast', 'tiktok', 'instagram', 'youtube', 'platform']):
            self.required_fields['formats'] = True
            
        if any(term in message_lower for term in ['topic', 'niche', 'content about', 'create about']):
            self.required_fields['topics'] = True
            
        if any(term in message_lower for term in ['tone', 'voice', 'style', 'sounds like']):
            self.required_fields['tone'] = True
            
        if any(term in message_lower for term in ['goal', 'objective', 'want to achieve', 'trying to']):
            self.required_fields['goals'] = True
            
        if any(term in message_lower for term in ['audience', 'viewers', 'readers', 'followers', 'who watches']):
            self.required_fields['audience'] = True
        
        session.metadata['covered_fields'] = {k: v for k, v in self.required_fields.items()}
    
    def _is_onboarding_complete(self, session: OnboardingSession) -> bool:
        """Check if all required fields have been covered."""
        # Check if user explicitly wants to complete
        last_user_message = next(
            (msg for msg in reversed(session.messages) if msg.role == MessageRole.USER),
            None
        )
        
        completion_keywords = [
            "hey content persona"
        ]
        
        if last_user_message and any(keyword in last_user_message.content.lower() for keyword in completion_keywords):
            return True
            
        # Check if all required fields are covered
        return all(self.required_fields.values())
    
    async def _generate_persona(self, session: OnboardingSession) -> Dict[str, Any]:
        """Generate a persona based on the conversation."""
        try:
            # Format conversation for the persona agent
            conversation = "\n".join(
                f"{msg.role.upper()}: {msg.content}" 
                for msg in session.messages
                if msg.role in [MessageRole.USER, MessageRole.ASSISTANT]
            )
            
            # Call persona agent (synchronously)
            response = persona_agent.run(conversation)
            
            # Handle different response types from the agent
            if hasattr(response, 'get_content_as_string'):
                persona_data = response.get_content_as_string()
            elif hasattr(response, 'content'):
                persona_data = str(response.content)
            elif hasattr(response, 'output'):
                persona_data = str(response.output)
            else:
                persona_data = str(response)
            
            # Try to parse as JSON if it's a string that looks like JSON
            import json
            try:
                if isinstance(persona_data, str):
                    # Clean up common JSON formatting issues
                    persona_data = persona_data.strip()
                    if persona_data.startswith('```json'):
                        persona_data = persona_data[7:]  # Remove ```json
                    if persona_data.endswith('```'):
                        persona_data = persona_data[:-3]  # Remove trailing ```
                    persona_data = json.loads(persona_data)
                
                # Validate against our PersonaModel
                from app.models.persona_models import PersonaModel
                persona = PersonaModel(**persona_data)
                
                # Convert to dict for storage
                persona_dict = persona.dict()
                
                logger.info(f"Successfully generated and validated persona for user {session.user_id}")
                return persona_dict
                
            except json.JSONDecodeError as je:
                logger.error(f"Failed to parse persona as JSON: {str(je)}\nRaw response: {persona_data}")
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail="Failed to parse persona data"
                )
            except Exception as ve:
                logger.error(f"Persona validation error: {str(ve)}\nData: {persona_data}")
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail=f"Invalid persona data: {str(ve)}"
                )
            
        except HTTPException:
            raise
        except Exception as e:
            logger.error(f"Error generating persona: {str(e)}", exc_info=True)
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Failed to generate persona: {str(e)}"
            )
    
    async def process_message(
        self, 
        user_id: str, 
        message: str, 
        session_id: Optional[str] = None
    ) -> OnboardingResponse:
        """Process a user message through the onboarding flow."""
        try:
            # Get or create session
            session = await self.get_or_create_session(user_id, session_id)
            
            # Add user message to session
            session.messages.append(
                Message(role=MessageRole.USER, content=message)
            )
            
            # Update metadata based on conversation
            self._update_session_metadata(session, message)
            
            # Check if onboarding is complete
            if self._is_onboarding_complete(session):
                # Generate persona
                persona = await self._generate_persona(session)
                
                # Update session status
                session.status = OnboardingStatus.COMPLETED
                session.metadata['persona'] = persona
                
                return OnboardingResponse(
                    agent_response=(
                        "Thanks for sharing all that information! I've created a persona for you. "
                        "You can now start using all the features of our platform."
                    ),
                    status="complete",
                    session_id=session.session_id,
                    metadata={"persona": persona}
                )
            
            # If not complete, continue conversation with onboarding agent
            response = onboarding_agent.run(
                "\n".join(f"{msg.role.upper()}: {msg.content}" for msg in session.messages)
            )
            
            # Handle different response types from the agent
            if hasattr(response, 'get_content_as_string'):
                agent_message = response.get_content_as_string()
            elif hasattr(response, 'content'):
                agent_message = str(response.content)
            elif hasattr(response, 'output'):
                agent_message = str(response.output)
            else:
                agent_message = str(response)
                
            session.messages.append(
                Message(role=MessageRole.ASSISTANT, content=agent_message)
            )
            
            # Update session timestamp
            session.updated_at = datetime.now(timezone.utc)
            
            return OnboardingResponse(
                agent_response=agent_message,
                status="ongoing",
                session_id=session.session_id,
                metadata={"covered_fields": session.metadata.get('covered_fields', {})}
            )
            
        except Exception as e:
            logger.error(f"Error processing onboarding message: {str(e)}", exc_info=True)
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=str(e)
            )

# Singleton instance
onboarding_manager = OnboardingManager()

# FastAPI endpoint handler
async def handle_onboarding_message(
    user_id: str,
    message: str,
    session_id: Optional[str] = None
) -> OnboardingResponse:
    """Handle an onboarding message from the API endpoint."""
    return await onboarding_manager.process_message(user_id, message, session_id)