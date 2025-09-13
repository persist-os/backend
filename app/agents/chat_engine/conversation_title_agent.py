"""
Conversation Title Generation Agent.

This agent analyzes the first exchange in a conversation to generate
a concise, descriptive title that captures the essence of the topic.
"""
import logging
from app.agents.chat_engine.agent_factory import create_agent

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

    def generate_title(self, user_message: str, ai_response: str, user_id: str = None, user_info: str = None) -> str:
        """
        Generate a conversation title based on the first exchange.
        
        Args:
            user_message (str): The user's first message
            ai_response (str): The AI's response to the first message
            user_id (str): User identifier for agent context
            user_info (str): User context information
            
        Returns:
            str: A concise, descriptive title for the conversation
        """
        try:
            # Create agent using the factory with user context and conversation_title type
            agent = create_agent(user_id or "system", None, user_info, "conversation_title", None)
            
            # Prepare the conversation context for the agent
            conversation_context = f"User: {user_message}\n\nAI: {ai_response}"
            
            # Run the agent to generate the title
            result = agent.run(
                input=conversation_context,
                stream=False,
                add_to_memory=False
            )
            
            # Extract the title from the result
            title = result.get_content_as_string() if result else ""
            
            # Clean up the title (remove quotes, extra whitespace, etc.)
            title = title.strip().strip('"').strip("'")
            
            # Fallback if agent fails or returns empty
            if not title:
                logger.warning("ConversationTitleAgent returned empty title, using fallback")
                # Simple fallback: use first few words of user message
                words = user_message.split()[:5]
                title = " ".join(words)
                if len(title) > 50:
                    title = title[:47] + "..."
            
            logger.info(f"Generated conversation title: '{title}'")
            return title
            
        except Exception as e:
            logger.error(f"Error generating conversation title: {str(e)}")
            # Fallback to simple title extraction
            words = user_message.split()[:5]
            title = " ".join(words)
            if len(title) > 50:
                title = title[:47] + "..."
            return title
