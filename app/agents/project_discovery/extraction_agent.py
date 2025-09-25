"""
Project Extraction Agent - Fingerprint Field Analysis & Extraction

Analyzes conversation exchanges and systematically identifies, extracts, 
and structures insights about users' working styles and project characteristics.
"""

from app.agents.agent_factory import create_agent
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
            response_model=FieldExtractionResponse,
            parse_response=True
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
        
        # Create the extraction agent
        agent = create_extraction_agent(user_id)
        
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
        
        # Run the agent with context
        extraction_prompt = f"Analyze the latest conversation exchange and extract fingerprint insights."
        response = agent.run(
            message=extraction_prompt,
            additional_context=agent_context
        )
        
        # Extract the field updates from the response
        if response and hasattr(response, 'extractions'):
            field_updates = response.extractions
            logger.info(f"[extract_fingerprint_fields] Extracted {len(field_updates)} field updates")
            return field_updates
        else:
            logger.warning(f"[extract_fingerprint_fields] No extractions found in response")
            return []
        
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
    # Minimum confidence threshold
    if update.confidence is not None and update.confidence < 0.3:
        logger.debug(f"[validate_field_update] Rejecting update for {update.field}: confidence too low ({update.confidence})")
        return False
    
    # Basic field name validation
    if not update.field or not isinstance(update.field, str):
        logger.debug(f"[validate_field_update] Rejecting update: invalid field name")
        return False
    
    # Validate field name against schema
    if not validate_field_name(update.field):
        logger.debug(f"[validate_field_update] Rejecting update for {update.field}: field not in schema")
        return False
    
    # Value validation (not empty/null)
    if update.value is None or (isinstance(update.value, str) and not update.value.strip()):
        logger.debug(f"[validate_field_update] Rejecting update for {update.field}: empty value")
        return False
    
    return True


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
