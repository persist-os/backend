import logging
import asyncio
from agno.agent import Agent
from agno.models.google import Gemini
from app.config import GOOGLE_PROJECT_ID, GOOGLE_LOCATION
from app.utility.util_functions import load_prompts
from app.models.smart_note_models import NoteMetadata
from app.agents.gemini_flash_utils import get_gemini_flash_client

# Configure logging
logger = logging.getLogger(__name__)

class NoteMetadataAgent(Agent):
    """
    An agent that analyzes a smart note's content to generate a title, tags, and classify its type.
    """

    def __init__(self, model: str = "gemini-2.0-flash"):
        """
        Initializes the NoteMetadataAgent.

        Args:
            model (str): The name of the Gemini model to use.
        """
        prompts = load_prompts("smart_note_metadata")
        client = get_gemini_flash_client()
        super().__init__(
            model=Gemini(
                id=model,
                vertexai=True,
                project_id=GOOGLE_PROJECT_ID,
                location=GOOGLE_LOCATION,
                client=client
            ),
            instructions=prompts.get("instructions"),
            description=prompts.get("description"),
            add_datetime_to_instructions=True,
            response_model=NoteMetadata,
            parse_response=True,
            debug_mode=True
        )
        logger.info(f"NoteMetadataAgent initialized with model: {model}")

    async def generate_metadata(self, note_content: str) -> NoteMetadata:
        """
        Analyzes note content and generates metadata.

        Args:
            note_content (str): The content of the note to analyze.

        Returns:
            NoteMetadata: A Pydantic object containing the generated title, tags, and note type.
        
        Raises:
            ValueError: If the model's response cannot be parsed into the NoteMetadata model.
        """
        logger.debug("Generating metadata for note content.")
        
        try:
            # The agent's run method is synchronous, so we run it in an executor
            # to avoid blocking the asyncio event loop.
            loop = asyncio.get_event_loop()
            metadata = await loop.run_in_executor(
                None,
                lambda: self.run(note_content)
            )
            logger.info(f"Successfully generated and validated metadata: {metadata}")
            return metadata
        except Exception as e:
            logger.error(f"Failed to generate or parse metadata for note: {e}", exc_info=True)
            raise ValueError(f"Failed to process note metadata: {e}") 