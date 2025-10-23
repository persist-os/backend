"""
Project Extraction Agent - Fingerprint Field Analysis & Extraction

Analyzes conversation exchanges and systematically identifies, extracts, 
and structures insights about users' working styles and project characteristics.
"""

from app.agents.agent_factory import create_agent, AgentConfig, ModelProvider
from app.models.project_discovery_models import ExtractionAgentContext, FingerprintFieldUpdate, ProjectFingerprint, validate_field_name
from typing import Dict, Any, List, Optional
from agno.utils.log import logger
from pydantic import BaseModel
import json


class FieldExtractionResponse(BaseModel):
    """Response model for field extraction with validation."""
    extractions: List[FingerprintFieldUpdate]


def create_extraction_agent(user_id: str) -> Any:
    """
    Create an extraction agent configured for fingerprint field analysis.
    
    Args:
        user_id: The user's ID
        
    Returns:
        Configured extraction agent instance
    """
    try:
        logger.info(f"[create_extraction_agent] Creating extraction agent for user {user_id}")
        
        extraction_agent = create_agent(
            user_id=user_id,
            agent_type="project_extraction",
            provider=ModelProvider.AZURE,
            response_model=None,  # Use natural text response to avoid schema issues
            parse_response=False
        )
        
        logger.info(f"[create_extraction_agent] Extraction agent created successfully")
        return extraction_agent
        
    except Exception as e:
        logger.error(f"[create_extraction_agent] Failed to create extraction agent: {str(e)}")
        raise


async def extract_fingerprint_fields(
    user_id: str,
    context: ExtractionAgentContext
) -> List[FingerprintFieldUpdate]:
    """
    Extract fingerprint field updates from conversation context.
    
    Args:
        user_id: The user's ID
        context: Full extraction context including conversation and fingerprint
        
    Returns:
        List of field updates with confidence scores
    """
    try:
        logger.info(f"[extract_fingerprint_fields] Starting field extraction for user {user_id}")
        
        # Format conversation history for analysis
        conversation_history_str = "\n".join([
            f"**{msg['role'].title()}:** {msg['content']}" 
            for msg in context.conversation_history
        ]) if context.conversation_history else "No previous conversation"
        
        # Format current fingerprint state
        fingerprint_str = _format_fingerprint_for_extraction(context.current_fingerprint)
        
        # Prepare the context for the agent
        agent_context = {
            "user_id": user_id,
            "project_id": context.project_id,
            "project_name": context.project_name or "Unnamed Project",
            "current_fingerprint": fingerprint_str,
            "conversation_history": conversation_history_str,
            "user_message": context.latest_exchange.get("user", ""),
            "assistant_response": context.latest_exchange.get("assistant", "")
        }
        
        # Create the extraction agent
        agent = create_extraction_agent(user_id)
        
        # Build detailed prompt with all context information
        extraction_prompt = f"""Analyze the latest conversation exchange and extract fingerprint insights.

## CURRENT CONTEXT
**User ID:** {agent_context['user_id']}
**Project ID:** {agent_context['project_id']}
**Project Name:** {agent_context['project_name']}

## CURRENT FINGERPRINT STATE
{agent_context['current_fingerprint']}

## FULL CONVERSATION HISTORY
{agent_context['conversation_history']}

## LATEST EXCHANGE TO ANALYZE
**User:** {agent_context['user_message']}
**Assistant:** {agent_context['assistant_response']}

---

Extract specific insights about the user's working style, preferences, and project characteristics from this conversation exchange. Return your analysis in JSON format with field updates."""

        response = agent.run(
            input=extraction_prompt,
            stream=False,
            add_to_memory=False
        )
        
        # Extract response content properly and parse manually
        if hasattr(response, 'get_content_as_string'):
            response_content = response.get_content_as_string()
        elif hasattr(response, 'content'):
            response_content = str(response.content)
        else:
            response_content = str(response)
        
        # Parse the natural text response to extract field updates
        field_updates = _parse_extraction_response(response_content)
        logger.info(f"[extract_fingerprint_fields] Extracted {len(field_updates)} field updates")
        return field_updates
        
    except Exception as e:
        logger.error(f"[extract_fingerprint_fields] Failed to extract fields: {str(e)}")
        return []


def _format_fingerprint_for_extraction(fingerprint: Optional[ProjectFingerprint]) -> str:
    """
    Format current fingerprint state for extraction context.
    
    Args:
        fingerprint: Current fingerprint data
        
    Returns:
        Formatted string representation optimized for extraction
    """
    if not fingerprint:
        return "No existing fingerprint data."
    
    # Create a clean JSON representation using Pydantic model
    try:
        # Convert Pydantic model to dict, excluding None values
        fingerprint_dict = fingerprint.dict(exclude_none=True)
        return json.dumps(fingerprint_dict, indent=2)
    except Exception as e:
        logger.warning(f"[_format_fingerprint_for_extraction] Failed to format fingerprint: {str(e)}")
        return str(fingerprint)


def validate_field_update(update: FingerprintFieldUpdate) -> bool:
    """
    Validate a field update for quality and confidence.
    
    Args:
        update: The field update to validate
        
    Returns:
        True if the update meets quality standards
    """
    # More generous minimum confidence threshold - we want to capture insights
    if update.confidence is not None and update.confidence < 0.2:
        logger.debug(f"[validate_field_update] Rejecting update for {update.field}: confidence too low ({update.confidence})")
        return False
    
    # Basic field name validation
    if not update.field or not isinstance(update.field, str):
        logger.debug(f"[validate_field_update] Rejecting update: invalid field name")
        return False
    
    # More lenient field name validation - allow reasonable inferences
    if not validate_field_name(update.field):
        # Log but don't reject - let's be more generous about field names
        logger.debug(f"[validate_field_update] Field {update.field} not in strict schema, but allowing for conversation flow")
        # Only reject if it's clearly invalid
        if not update.field.replace('_', '').replace('-', '').isalnum():
            logger.debug(f"[validate_field_update] Rejecting update for {update.field}: invalid field format")
            return False
    
    # More lenient value validation - allow short but meaningful values
    if update.value is None:
        logger.debug(f"[validate_field_update] Rejecting update for {update.field}: null value")
        return False
    
    if isinstance(update.value, str):
        # Allow shorter strings but reject truly empty ones
        if len(update.value.strip()) < 2:
            logger.debug(f"[validate_field_update] Rejecting update for {update.field}: value too short")
            return False
    
    return True


def _parse_extraction_response(response_content: str) -> List[FingerprintFieldUpdate]:
    """
    Parse natural text response to extract field updates.
    
    Attempts to find and parse JSON field updates from the response.
    
    Args:
        response_content: Natural text response from the agent
        
    Returns:
        List of parsed field updates
    """
    try:
        logger.debug(f"[_parse_extraction_response] Parsing response: length {len(response_content)} chars")
        
        # Try to find JSON in the response
        import json
        import re
        
        field_updates = []
        
        # Look for JSON blocks in the response
        json_blocks = re.findall(r'```json\s*(.*?)\s*```', response_content, re.DOTALL)
        if not json_blocks:
            # Look for JSON objects without code blocks
            json_blocks = re.findall(r'\{[^}]*"field"[^}]*\}', response_content)
        
        for json_block in json_blocks:
            try:
                # Try to parse as a single object
                parsed = json.loads(json_block)
                if isinstance(parsed, dict) and 'field' in parsed:
                    field_update = FingerprintFieldUpdate(
                        field=parsed.get('field'),
                        value=parsed.get('value'),
                        confidence=parsed.get('confidence', 0.5),
                        reasoning=parsed.get('reasoning', '')
                    )
                    field_updates.append(field_update)
                elif isinstance(parsed, list):
                    # Handle array of field updates
                    for item in parsed:
                        if isinstance(item, dict) and 'field' in item:
                            field_update = FingerprintFieldUpdate(
                                field=item.get('field'),
                                value=item.get('value'),
                                confidence=item.get('confidence', 0.5),
                                reasoning=item.get('reasoning', '')
                            )
                            field_updates.append(field_update)
            except json.JSONDecodeError:
                logger.warning(f"[_parse_extraction_response] Failed to parse JSON block: length {len(json_block)} chars")
                continue
        
        logger.info(f"[_parse_extraction_response] Successfully parsed {len(field_updates)} field updates")
        return field_updates
        
    except Exception as e:
        logger.error(f"[_parse_extraction_response] Failed to parse response: {str(e)}")
        return []


def filter_high_quality_updates(updates: List[FingerprintFieldUpdate]) -> List[FingerprintFieldUpdate]:
    """
    Filter field updates to only include high-quality extractions.
    
    Args:
        updates: Raw field updates from extraction
        
    Returns:
        Filtered list of high-quality updates
    """
    high_quality_updates = []
    
    for update in updates:
        if validate_field_update(update):
            high_quality_updates.append(update)
        else:
            logger.debug(f"[filter_high_quality_updates] Filtered out low-quality update for field: {update.field}")
    
    logger.info(f"[filter_high_quality_updates] Kept {len(high_quality_updates)} out of {len(updates)} updates")
    return high_quality_updates
