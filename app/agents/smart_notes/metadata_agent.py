import logging

from app.agents.agent_factory import run_agent
from app.models.smart_note_models import NoteMetadata

# Configure logging
logger = logging.getLogger(__name__)

class NoteMetadataAgent:
    """
    An agent that analyzes a smart note's content to generate a title, tags, and classify its type.
    Uses the unified run_agent() API for execution.
    """

    def __init__(self, model: str = "gemini-2.0-flash"):
        """
        Initializes the NoteMetadataAgent.

        Args:
            model (str): The name of the Gemini model to use.
        """
        self.model = model
        logger.info(f"NoteMetadataAgent initialized with model: {model}")

    async def generate_metadata(self, note_content: str, user_id: str = "system") -> NoteMetadata:
        """
        Analyzes note content and generates metadata using the unified run_agent() API.

        Args:
            note_content (str): The content of the note to analyze.
            user_id (str): User ID for the agent execution (defaults to "system").

        Returns:
            NoteMetadata: A Pydantic object containing the generated title, tags, and note type.
        
        Raises:
            ValueError: If the model's response cannot be parsed into the NoteMetadata model.
        """
        logger.debug("Generating metadata for note content using run_agent().")
        
        try:
            # Use unified run_agent() API with structured output
            result = await run_agent(
                user_id=user_id,
                input=note_content,
                agent_type="smart_note_metadata",
                provider="google",
                model_id=self.model,
                output_schema=NoteMetadata
            )
            
            # Extract structured output from run_output.content
            if result.run_output and hasattr(result.run_output, 'content') and result.run_output.content:
                return result.run_output.content
            
            logger.error("[MetadataAgent] No structured output in result.run_output.content")
            raise ValueError("Agent did not produce structured output")
                
        except Exception as e:
            logger.error(f"Failed to generate metadata for note: {e}", exc_info=True)
            raise ValueError(f"Failed to process note metadata: {e}")
