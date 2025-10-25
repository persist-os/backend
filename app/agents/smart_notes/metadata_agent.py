import logging
import asyncio
import json
from agno.agent import Agent
from app.agents.agent_factory import create_agent, AgentConfig
from app.models.smart_note_models import NoteMetadata
from app.utility.util_functions import extract_agent_output

# Configure logging
logger = logging.getLogger(__name__)

class NoteMetadataAgent:
    """
    An agent that analyzes a smart note's content to generate a title, tags, and classify its type.
    Uses the agent factory for consistent configuration and Google provider.
    """

    def __init__(self, model: str = "gemini-2.0-flash"):
        """
        Initializes the NoteMetadataAgent using the agent factory.

        Args:
            model (str): The name of the Gemini model to use.
        """
        # Create agent using factory with Google provider
        self.agent = create_agent(
            user_id="system",  # System-level agent for metadata generation
            agent_config=AgentConfig(
                agent_type="smart_note_metadata",
                provider="google",
                model_id=model,
                debug_mode=False,
                add_datetime_to_context=True,
                response_model=NoteMetadata
            )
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
            response = await loop.run_in_executor(
                None,
                lambda: self.agent.run(note_content)
            )
            
            # Use the existing utility to extract content from agent response
            agent_output = extract_agent_output(response)
            
            # Handle different types of agent output
            if isinstance(agent_output, NoteMetadata):
                # Agent output is already a NoteMetadata object - perfect!
                return agent_output
            elif isinstance(agent_output, dict):
                # Agent output is a dictionary - create NoteMetadata from it
                return NoteMetadata(**agent_output)
            elif isinstance(agent_output, str):
                # Agent output is a string - parse JSON
                output_str = agent_output.strip()
                
                # Look for JSON block
                json_start = output_str.find('{')
                json_end = output_str.rfind('}') + 1
                
                if json_start >= 0 and json_end > json_start:
                    json_str = output_str[json_start:json_end]
                    parsed_json = json.loads(json_str)
                    return NoteMetadata(**parsed_json)
                elif output_str.startswith('{'):
                    parsed_json = json.loads(output_str)
                    return NoteMetadata(**parsed_json)
                else:
                    raise ValueError("No valid JSON found in agent output")
            else:
                raise ValueError(f"Unexpected agent output type: {type(agent_output)}")
                
        except Exception as e:
            logger.error(f"Failed to generate or parse metadata for note: {e}", exc_info=True)
            raise ValueError(f"Failed to process note metadata: {e}") 