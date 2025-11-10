"""
Conversation Title Generation Agent.

This agent analyzes the first exchange in a conversation to generate
a concise, descriptive title that captures the essence of the topic.
"""
import logging
from typing import Optional

from app.agents.agent_factory import run_agent
from app.models.agent_invocation_models import ContextProfile

logger = logging.getLogger(__name__)


class ConversationTitleAgent:
    """
    An agent that generates conversation titles based on the first message exchange.
    """

    def __init__(self):
        """
        Initializes the ConversationTitleAgent using the agent factory.
        """
        # Store the user_id and user_info for agent creation
        self.user_id = None
        self.user_info = None
        logger.info("ConversationTitleAgent initialized")

    async def generate_title(
        self,
        user_message: str,
        ai_response: str,
        user_id: str,  # Required - no default fallback to "system"
        user_info: str = None,
        conversation_id: Optional[str] = None,
        project_id: Optional[str] = None
    ) -> str:
        """
        Generate a conversation title based on the first exchange.
        
        Args:
            user_message (str): The user's first message
            ai_response (str): The AI's response to the first message
            user_id (str): User identifier for agent context (REQUIRED)
            user_info (str): User context information
            conversation_id (Optional[str]): Conversation ID for context enrichment
            project_id (Optional[str]): Project ID for project context enrichment
            
        Returns:
            str: A concise, descriptive title for the conversation
            
        Raises:
            ValueError: If user_id is None or empty
        """
        # Validate user_id is provided
        if not user_id:
            raise ValueError("user_id is required - cannot use 'system' fallback")
        
        try:
            # ✅ PATTERN 12: Context Enrichment via ContextProfile
            # Create context profile to enable conversation history, project context, user info, and related content
            context_profile = ContextProfile(
                include_user_info=True,
                include_shards=True,
                include_project_items=bool(project_id),
                include_notepad=False,
                include_files=False,
                manual_overrides={
                    "conversation_id": conversation_id,
                    "project_id": project_id,
                    "vector_search_limit": 5,
                    "vector_search_threshold": 0.35,
                    "content_types": ["cognitive_field", "note", "conversation", "shard", "stardust", "message"]
                }
            )
            
            # Use unified run_agent() pattern with Universal Prompt System
            result = await run_agent(
                user_id=user_id,  # Use actual user_id (no system fallback)
                input="",  # Context provided via template and context_profile
                agent_type="conversation_title",
                provider="google",
                model_id="gemini-2.0-flash-exp",
                temperature=0.5,
                max_tokens=100,
                user_info=user_info,
                context_profile=context_profile,  # ✅ Context enrichment enabled
                template_context={
                    "user_message": user_message,
                    "ai_response": ai_response
                }
            )
            
            # Extract the title from the result
            title = result.run_output.content.strip() if result and result.run_output else ""
            
            # Clean up the title (remove quotes, extra whitespace, etc.)
            title = title.strip('"').strip("'")
            
            # Fallback if agent fails or returns empty
            if not title:
                logger.warning("ConversationTitleAgent returned empty title, using fallback")
                # Simple fallback: use first few words of user message
                words = user_message.split()[:5]
                title = " ".join(words)
                if len(title) > 50:
                    title = title[:47] + "..."
            return title
            
        except Exception as e:
            logger.error(f"Error generating conversation title: {str(e)}")
            # Fallback to simple title extraction
            words = user_message.split()[:5]
            title = " ".join(words)
            if len(title) > 50:
                title = title[:47] + "..."
            return title
