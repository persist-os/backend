import json
import logging
import asyncio
from typing import Any, Tuple, List

from pydantic import ValidationError

from agno.utils.string import parse_response_model_str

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
                debug_mode=True,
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
            response, events = await self._run_agent(note_content)

            if events:
                for event in events:
                    try:
                        event_type = getattr(event, "eventType", getattr(event, "event_type", "UnknownEvent"))
                        logger.debug("[MetadataAgent] Event %s -> %s", event_type, getattr(event, "event", {}))
                    except Exception:
                        logger.debug("[MetadataAgent] Event payload: %s", event)
            
            agent_output = extract_agent_output(response)
            return self._coerce_to_response_model(agent_output)
                
        except Exception as e:
            logger.error(f"Failed to generate or parse metadata for note: {e}", exc_info=True)
            raise ValueError(f"Failed to process note metadata: {e}")

    async def _run_agent(self, note_content: str) -> Tuple[Any, List[Any]]:
        """
        Execute the metadata agent in a background thread to avoid blocking the event loop.
        Returns the final RunOutput along with any captured events.
        """
        loop = asyncio.get_event_loop()

        def _invoke():
            if hasattr(self.agent, "run_with_events"):
                return self.agent.run_with_events(
                    input=note_content,
                    stream=False
                )
            return self.agent.run(
                input=note_content,
                stream=False
            )

        result = await loop.run_in_executor(None, _invoke)

        if isinstance(result, tuple) and len(result) == 2:
            return result  # (RunOutput, events)
        return result, []

    def _coerce_to_response_model(self, raw_output: Any) -> NoteMetadata:
        """
        Convert agent output into a NoteMetadata instance with strict validation.
        """
        try:
            if isinstance(raw_output, NoteMetadata):
                return raw_output

            if hasattr(raw_output, "model_dump"):
                return NoteMetadata.model_validate(raw_output.model_dump())

            if isinstance(raw_output, dict):
                return NoteMetadata.model_validate(raw_output)

            if isinstance(raw_output, str):
                parsed = parse_response_model_str(raw_output, NoteMetadata)
                if parsed is None:
                    preview = raw_output[:500] + ("..." if len(raw_output) > 500 else "")
                    logger.error("[MetadataAgent] Parser returned None for raw string preview: %s", preview)
                    raise ValueError("Structured parser returned None")

                if isinstance(parsed, NoteMetadata):
                    return parsed

                if hasattr(parsed, "model_dump"):
                    return NoteMetadata.model_validate(parsed.model_dump())

                if isinstance(parsed, dict):
                    return NoteMetadata.model_validate(parsed)

                raise ValueError(f"Parser produced unsupported type: {type(parsed)}")

            raise ValueError(f"Unexpected agent output type: {type(raw_output)}")

        except ValidationError as validation_error:
            logger.error("[MetadataAgent] Response validation failed: %s", validation_error, exc_info=True)
            raise
        except json.JSONDecodeError as json_error:
            logger.error("[MetadataAgent] JSON decoding failed: %s", json_error, exc_info=True)
            raise
        except Exception:
            logger.error("[MetadataAgent] Failed to coerce output into NoteMetadata", exc_info=True)
            raise
