"""
Onboarding Runner - Coordinates the onboarding conversation flow between user and agents.

This module handles the session-based conversation with the onboarding agent,
tracks conversation state, and coordinates with the persona agent when ready.
"""

import logging
import json
import time
from typing import Dict, List, Optional, Any
from datetime import datetime, timezone
from enum import Enum
import asyncio
from fastapi import HTTPException, status
from pydantic import BaseModel, Field

# Import agents
from app.agents.onboarding.onboarding_agent import onboarding_agent
from app.agents.onboarding.persona_agent import persona_agent
from app.agents.chat_engine.memory_manager import MemoryManager
from app.agents.chat_engine.suggestion_manager import SuggestionManager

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
        # These are the default required fields that need to be covered during onboarding
        self.required_fields = {
            'experience': False,
            'formats': False,
            'topics': False,
            'tone': False,
            'goals': False,
            'audience': False
        }
        # Initialize suggestion manager
        self.suggestion_manager = SuggestionManager(MemoryManager())
    
    async def get_or_create_session(self, user_id: str, session_id: Optional[str] = None) -> OnboardingSession:
        """Get existing session or create a new one."""
        # If we have a session_id, try to find the existing session
        if session_id:
            # Check both the exact session_id and any session for this user
            for session in self.sessions.values():
                if session.session_id == session_id or (session.user_id == user_id and session.status == OnboardingStatus.IN_PROGRESS):
                    print(f"[get_or_create_session] Found existing session: {session.session_id}")
                    return session
        
        # If we get here, we need to create a new session
        new_session_id = session_id or f"onboarding_{user_id}_{int(datetime.now(timezone.utc).timestamp())}"
        print(f"[get_or_create_session] Creating new session: {new_session_id}")
        
        # Create new session with initial metadata
        session = OnboardingSession(
            user_id=user_id,
            session_id=new_session_id,
            metadata={
                "covered_fields": {k: False for k in self.required_fields},
                "created_at": datetime.now(timezone.utc).isoformat(),
                "user_id": user_id
            }
        )
        
        # Store the session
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
            "hey content write my persona"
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
            print(f"[process_message] Processing message for user {user_id}, session {session_id}")
            
            # Get or create session
            session = await self.get_or_create_session(user_id, session_id)
            print(f"[process_message] Using session: {session.session_id}")
            
            # Log current session state
            print(f"[process_message] Current session state: {session}")
            print(f"[process_message] Current messages in session: {len(session.messages)}")
            
            # Log the incoming message
            print(f"[process_message] Incoming message: {message}")
            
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
                
                # Format the persona details for display
                persona_response = [
                    "🎭 *Your Persona Has Been Created!* 🎭\n",
                    f"✨ *Name*: {persona.get('current_name', 'N/A')}",
                    f"📝 *Description*: {persona.get('current_description', 'N/A')}",
                    "",
                    "🌟 *Content Style*:",
                    f"- *Tone*: {persona.get('content_tone', 'N/A')}",
                    f"- *Voice*: {persona.get('content_voice', 'N/A')}",
                    f"- *Formats*: {', '.join(persona.get('content_formats', []))}",
                    "",
                    "🎯 *Content Focus*:",
                    "*Primary Topics*:",
                    "\n".join(f"  • {topic}" for topic in persona.get('primary_topics', [])),
                    "",
                    "*Secondary Topics*:",
                    "\n".join(f"  • {topic}" for topic in persona.get('secondary_topics', [])),
                    "",
                    "🚀 *Future Goals*:",
                    "\n".join(f"  • {goal}" for goal in persona.get('goals', [])),
                    "",
                    "💡 *Unique Value*:",
                    persona.get('unique_value', 'N/A'),
                    "",
                    "🎯 *Target Audience*:",
                    persona.get('audience_type', 'N/A'),
                    "",
                    "You can now use this persona to guide your content creation. "
                    "Let me know if you'd like to adjust anything!"
                ]
                
                # Get conversation key for suggestions - use session ID if available, otherwise user ID
                conversation_key = session.session_id or user_id
                
                # Ensure conversation history is stored in memory for suggestion generation
                memory = self.suggestion_manager.memory
                memory_key = memory.get_key(session.user_id, session.session_id)
                
                # Add all messages to memory
                for msg in session.messages:
                    role = "USER" if msg.role == MessageRole.USER else "AI"
                    await memory.append(memory_key, role, msg.content)
                
                # Generate conversation suggestions using SuggestionManager
                suggestions = await self.suggestion_manager.get_conversation_suggestions(
                    key=memory_key,
                    user_id=session.user_id,
                    session_id=session.session_id,
                    n=4
                )
                
                print(f"[process_message] Generated {len(suggestions)} suggestions for key {memory_key}")
                
                # Format suggestions for the frontend
                formatted_suggestions = [
                    {
                        "type": ["explore", "action", "strategic", "clarify"][i % 4],
                        "description": suggestion
                    }
                    for i, suggestion in enumerate(suggestions)
                ]
                
                print(f"[process_message] Formatted {len(formatted_suggestions)} suggestions for completed persona")
                
                # For completed persona, include suggestions at the top level only
                response_data = {
                    "agent_response": "\n".join(persona_response),
                    "status": "complete",
                    "session_id": session.session_id,
                    "suggestions": formatted_suggestions,  # Top level suggestions only
                    "metadata": {
                        "persona": persona,
                        "is_persona_complete": True
                    }
                }
                return response_data
            
            # If not complete, continue conversation with onboarding agent
            # Run the agent asynchronously
            response = await asyncio.get_event_loop().run_in_executor(
                None,
                lambda: onboarding_agent.run(
                    "\n".join(f"{msg.role.upper()}: {msg.content}" for msg in session.messages)
                )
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
                
            # Add the agent's response to the session
            session.messages.append(
                Message(role=MessageRole.ASSISTANT, content=agent_message)
            )
            
            # Generate dynamic suggestions based on conversation
            # Use the same memory instance as suggestion_manager for consistency
            memory = self.suggestion_manager.memory
            memory_key = memory.get_key(session.user_id, session.session_id)
            
            try:
                # Clear any existing messages for this key to avoid duplicates
                memory.memory[memory_key] = ""
                
                # Add all messages to memory
                for msg in session.messages:
                    role = "USER" if msg.role == MessageRole.USER else "AI"
                    await memory.append(memory_key, role, msg.content)
                
                # Get suggestions - ensure we wait for this to complete
                suggestions = await self.suggestion_manager.get_conversation_suggestions(
                    key=memory_key,
                    user_id=session.user_id,
                    session_id=session.session_id,
                    n=4  # Get 4 suggestions
                )
                
                # Format suggestions for the frontend
                formatted_suggestions = [
                    {
                        "type": "explore" if i % 2 == 0 else "action",
                        "description": suggestion
                    }
                    for i, suggestion in enumerate(suggestions)
                ]
                
                print(f"[process_message] Generated {len(formatted_suggestions)} suggestions for ongoing conversation")
                
            except Exception as e:
                print(f"[process_message] Error generating suggestions: {str(e)}")
                formatted_suggestions = []
            
            # Update session timestamp
            session.updated_at = datetime.now(timezone.utc)
            
            # Create response with suggestions at the top level only
            response_data = {
                "agent_response": agent_message,
                "status": "ongoing",
                "session_id": session.session_id,
                "suggestions": formatted_suggestions,  # Top level suggestions only
                "metadata": {
                    "covered_fields": session.metadata.get('covered_fields', {}),
                    "is_persona_flow": True
                }
            }          
            
            print(f"[process_message] Returning response with {len(formatted_suggestions)} suggestions")
            return response_data
            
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
) -> Dict[str, Any]:
    """Handle an onboarding message from the API endpoint.
    
    Args:
        user_id: The ID of the user
        message: The message content
        session_id: The existing session ID to maintain
        
    Returns:
        Dictionary with the agent's response, session_id, and suggestions
    """
    try:
        print(f"[handle_onboarding_message] Received message from user {user_id}, session: {session_id}")
        
        # Process the message through the onboarding manager
        response = await onboarding_manager.process_message(
            user_id=user_id,
            message=message,
            session_id=session_id
        )
        
        # Ensure the response includes the session ID
        if not response.get('session_id') and session_id:
            response['session_id'] = session_id
            
        print(f"[handle_onboarding_message] Final response - session_id: {response.get('session_id')}, status: {response.get('status')}")
        
        # Ensure response is a dictionary
        if hasattr(response, 'dict'):
            response = response.dict()
            
        # Ensure metadata is a dict and clean it
        if 'metadata' not in response or response['metadata'] is None:
            response['metadata'] = {}
        
        # Clean metadata - remove any suggestions
        if 'suggestions' in response['metadata']:
            del response['metadata']['suggestions']
            
        # Ensure suggestions is a list at the root level
        if 'suggestions' not in response:
            response['suggestions'] = []
        
        # Log the final response structure
        print(f"[handle_onboarding_message] Final response structure: {json.dumps(response, indent=2, default=str)}")
        print(f"[handle_onboarding_message] Suggestions in response: {response.get('suggestions', [])}")
        
        return response
        
    except Exception as e:
        import traceback
        traceback.print_exc()
        print(f"[handle_onboarding_message] Error: {str(e)}")
        error_response = {
            "agent_response": "Sorry, I encountered an error. Please try again.",
            "status": "error",
            "session_id": session_id or f"error_{int(time.time())}",
            "metadata": {
                "is_persona_flow": True,
                "error": str(e)
            }
        }
        print(f"[handle_onboarding_message] Error response: {error_response}")
        return error_response