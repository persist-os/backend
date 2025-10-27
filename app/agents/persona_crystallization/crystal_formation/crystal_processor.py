"""
Crystal Processing Module

Handles crystal creation, validation, and storage operations.
Extracted from crystal_formation.py to improve modularity.
"""

import logging
import time
from typing import List, Dict, Tuple, Any, Optional
from collections import Counter

from app.models.crystal_models import Crystal
from app.models.shard_models import CrystalShard
from app.convex_toolkit.convex_response_handler import unwrap_convex_list
from app.agents.persona_crystallization.crystal_intelligence.crystal_helpers import calculate_evidence_strength   

# ID extraction helpers - no validation, Convex handles that
def safe_id_extract(obj):
    """Extract ID from object without validation"""
    if isinstance(obj, str):
        return obj
    if hasattr(obj, 'convex_id'):
        return obj.convex_id
    if hasattr(obj, '_id'):
        return obj._id
    if hasattr(obj, 'id'):
        return obj.id
    return None

def filter_valid_ids(ids, table_name=None):
    """Filter to non-empty IDs - Convex will validate them"""
    return [id_val for id_val in ids if id_val and isinstance(id_val, str) and id_val.strip()]

def extract_dimension_from_cluster_name(cluster_name: str) -> str:
    """
    Extract the primary dimension from a cluster name for proper crystal isolation.
    
    Cluster naming patterns:
    - 'creativity_broad_pattern' -> 'creativity'
    - 'learning_pattern_0' -> 'learning'
    - 'work_style_emergency_fallback_cluster' -> 'work_style'
    - 'decision_making_pattern_2' -> 'decision_making'
    
    Args:
        cluster_name: The cluster name to extract dimension from
        
    Returns:
        The primary dimension string
    """
    if not cluster_name:
        return "unknown"
    
    # Handle common patterns
    if "_broad_pattern" in cluster_name:
        return cluster_name.replace("_broad_pattern", "")
    elif "_pattern_" in cluster_name:
        return cluster_name.split("_pattern_")[0]
    elif "_emergency_fallback_cluster" in cluster_name:
        return cluster_name.replace("_emergency_fallback_cluster", "")
    elif "_fallback_cluster" in cluster_name:
        return cluster_name.replace("_fallback_cluster", "")
    
    # For other patterns, take the first part before any underscore + number
    parts = cluster_name.split("_")
    if len(parts) >= 2:
        # Check if last part is a number (like pattern_0, pattern_1)
        if parts[-1].isdigit():
            return "_".join(parts[:-1])
        else:
            return parts[0]
    
    return cluster_name

logger = logging.getLogger(__name__)


def _ensure_user_id_in_crystal_data(crystal_data: Dict, user_id: str) -> Dict:
    """Insert user_id into crystal data for Pydantic validation."""
    crystal_data['user_id'] = user_id
    return crystal_data


def extract_crystal_data_from_agent_response(run_output: Any) -> Crystal:
    """
    Safely extract Crystal data from RunOutput object returned by agent.run().
    
    Uses robust JSON parsing with cleaning and fallback handling to prevent
    malformed JSON from causing processing failures.
    
    Args:
        run_output: RunOutput object from crystal_agent.run()
        
    Returns:
        Crystal object with the extracted data
        
    Raises:
        ValueError: If the response format is not recognized or parseable
    """
    logger.debug(f"🔍 [CRYSTAL EXTRACTOR] Processing RunOutput type: {type(run_output)}")
    
    # Use the robust extract_agent_output utility (same as other agents)
    from app.utility.util_functions import extract_agent_output
    content = extract_agent_output(run_output)
    logger.debug(f"🔍 [CRYSTAL EXTRACTOR] Extracted content type: {type(content)}")
    
    # Handle CrystalListResponse wrapper
    if hasattr(content, 'crystals'):
        crystals_list = content.crystals
        if crystals_list and len(crystals_list) > 0:
            # Return the first crystal from the list
            crystal = crystals_list[0]
            logger.info(f"✅ [CRYSTAL EXTRACTOR] Extracted crystal from CrystalListResponse: '{crystal.name}'")
            return crystal
        else:
            raise ValueError("CrystalListResponse contains no crystals")
            
    # Handle direct Crystal object
    elif isinstance(content, Crystal):
        logger.info(f"✅ [CRYSTAL EXTRACTOR] Direct Crystal object: '{content.name}'")
        return content
        
    # Handle dictionary that needs to be converted to Crystal
    elif isinstance(content, dict):
        try:
            crystal = Crystal(**content)
            logger.info(f"✅ [CRYSTAL EXTRACTOR] Converted dict to Crystal: '{crystal.name}'")
            return crystal
        except Exception as e:
            logger.error(f"❌ [CRYSTAL EXTRACTOR] Failed to convert dict to Crystal: {e}")
            raise ValueError(f"Failed to convert dict to Crystal: {e}")
            
    # Handle JSON string with robust parsing
    elif isinstance(content, str):
        return _parse_crystal_from_json_string(content)
    
    else:
        raise ValueError(f"Unexpected content type in RunOutput: {type(content)}")


def _parse_crystal_from_json_string(content: str) -> Crystal:
    """
    Parse Crystal from JSON string with robust error handling and cleaning.
    
    Args:
        content: JSON string content
        
    Returns:
        Crystal object
        
    Raises:
        ValueError: If JSON cannot be parsed or Crystal cannot be created
    """
    import json
    import re
    
    # Clean and validate content
    content = content.strip()
    if not content:
        raise ValueError("Empty content string")
    
    # Try direct JSON parsing first
    try:
        parsed = json.loads(content)
        crystal = Crystal(**parsed)
        logger.info(f"✅ [CRYSTAL EXTRACTOR] Parsed JSON string to Crystal: '{crystal.name}'")
        return crystal
    except json.JSONDecodeError as json_error:
        logger.warning(f"⚠️ [CRYSTAL EXTRACTOR] Direct JSON parsing failed: {json_error}")
    except Exception as e:
        logger.warning(f"⚠️ [CRYSTAL EXTRACTOR] Crystal creation failed: {e}")
    
    # Try to extract JSON from markdown code blocks
    try:
        json_blocks = re.findall(r'```json\s*(.*?)\s*```', content, re.DOTALL)
        if json_blocks:
            json_str = json_blocks[0].strip()
            parsed = json.loads(json_str)
            crystal = Crystal(**parsed)
            logger.info(f"✅ [CRYSTAL EXTRACTOR] Parsed JSON from code block to Crystal: '{crystal.name}'")
            return crystal
    except (json.JSONDecodeError, Exception) as e:
        logger.warning(f"⚠️ [CRYSTAL EXTRACTOR] Code block JSON parsing failed: {e}")
    
    # Try to find JSON object boundaries
    try:
        json_start = content.find('{')
        json_end = content.rfind('}') + 1
        
        if json_start >= 0 and json_end > json_start:
            json_str = content[json_start:json_end]
            parsed = json.loads(json_str)
            crystal = Crystal(**parsed)
            logger.info(f"✅ [CRYSTAL EXTRACTOR] Parsed JSON from boundaries to Crystal: '{crystal.name}'")
            return crystal
    except (json.JSONDecodeError, Exception) as e:
        logger.warning(f"⚠️ [CRYSTAL EXTRACTOR] Boundary JSON parsing failed: {e}")
    
    # Try to clean malformed JSON (fix common issues)
    try:
        cleaned_content = _clean_malformed_json(content)
        if cleaned_content != content:
            parsed = json.loads(cleaned_content)
            crystal = Crystal(**parsed)
            logger.info(f"✅ [CRYSTAL EXTRACTOR] Parsed cleaned JSON to Crystal: '{crystal.name}'")
            return crystal
    except (json.JSONDecodeError, Exception) as e:
        logger.warning(f"⚠️ [CRYSTAL EXTRACTOR] Cleaned JSON parsing failed: {e}")
    
    # AGGRESSIVE REPAIR: Try to extract just the first crystal from CrystalListResponse
    try:
        # Look for CrystalListResponse pattern and extract first crystal
        if '"crystals"' in content and '"name"' in content:
            # Find the first crystal object
            crystal_start = content.find('{', content.find('"crystals"'))
            if crystal_start >= 0:
                # Find the end of the first crystal object
                brace_count = 0
                crystal_end = crystal_start
                for i in range(crystal_start, len(content)):
                    if content[i] == '{':
                        brace_count += 1
                    elif content[i] == '}':
                        brace_count -= 1
                        if brace_count == 0:
                            crystal_end = i + 1
                            break
                
                if crystal_end > crystal_start:
                    first_crystal_json = content[crystal_start:crystal_end]
                    parsed = json.loads(first_crystal_json)
                    crystal = Crystal(**parsed)
                    logger.info(f"✅ [CRYSTAL EXTRACTOR] Extracted first crystal from malformed CrystalListResponse: '{crystal.name}'")
                    return crystal
    except (json.JSONDecodeError, Exception) as e:
        logger.warning(f"⚠️ [CRYSTAL EXTRACTOR] Aggressive repair failed: {e}")
    
    # All parsing attempts failed - log detailed error
    logger.error(f"❌ [CRYSTAL EXTRACTOR] All JSON parsing attempts failed")
    logger.error(f"❌ [CRYSTAL EXTRACTOR] Content length: {len(content)} chars")
    logger.error(f"❌ [CRYSTAL EXTRACTOR] Content preview: {content[:200]}...")
    if len(content) > 200:
        logger.error(f"❌ [CRYSTAL EXTRACTOR] Content end: ...{content[-200:]}")
    
    raise ValueError(f"Failed to parse JSON string to Crystal: All parsing attempts failed")


def _clean_malformed_json(content: str) -> str:
    """
    Clean common JSON malformation issues with enhanced robustness.
    
    Args:
        content: Potentially malformed JSON string
        
    Returns:
        Cleaned JSON string
    """
    import re
    
    # Remove any text before the first {
    json_start = content.find('{')
    if json_start > 0:
        content = content[json_start:]
    
    # Remove any text after the last }
    json_end = content.rfind('}')
    if json_end >= 0 and json_end < len(content) - 1:
        content = content[:json_end + 1]
    
    # Enhanced unterminated string fixing
    # Handle multiple unterminated strings by finding the last complete string
    lines = content.split('\n')
    cleaned_lines = []
    
    for line in lines:
        # Count unescaped quotes in this line
        quote_count = 0
        i = 0
        while i < len(line):
            if line[i] == '"':
                # Check if it's escaped
                if i == 0 or line[i-1] != '\\':
                    quote_count += 1
            i += 1
        
        # If odd number of quotes, this line has an unterminated string
        if quote_count % 2 == 1:
            # Add closing quote at end of line
            line = line.rstrip() + '"'
        
        cleaned_lines.append(line)
    
    content = '\n'.join(cleaned_lines)
    
    # Fix missing commas between object properties (more robust)
    # Look for patterns like "value"\n"key" and add comma
    content = re.sub(r'"\s*\n\s*"', r'",\n"', content)
    
    # Fix missing commas before closing braces/brackets
    content = re.sub(r',(\s*[}\]])', r'\1', content)
    
    # Fix trailing commas before closing braces/brackets (more comprehensive)
    content = re.sub(r',(\s*[}\]])', r'\1', content)
    
    # Fix missing commas after values before new keys
    content = re.sub(r'(["\d\]}])\s*\n\s*"', r'\1,\n"', content)
    
    # Handle incomplete JSON by truncating at the last complete object
    # Find the last complete closing brace
    brace_count = 0
    last_complete_pos = -1
    
    for i, char in enumerate(content):
        if char == '{':
            brace_count += 1
        elif char == '}':
            brace_count -= 1
            if brace_count == 0:
                last_complete_pos = i
    
    if last_complete_pos > 0 and last_complete_pos < len(content) - 1:
        # Truncate at the last complete object
        content = content[:last_complete_pos + 1]
    
    return content


def extract_crystals_list_from_agent_response(run_output: Any) -> List[Crystal]:
    """
    Safely extract list of Crystal data from RunOutput object.
    
    Args:
        run_output: RunOutput object from crystal_agent.run()
        
    Returns:
        List of Crystal objects
        
    Raises:
        ValueError: If the response format is not recognized or parseable
    """
    logger.debug(f"🔍 [CRYSTALS LIST EXTRACTOR] Processing RunOutput type: {type(run_output)}")
    
    # Handle RunOutput object with content attribute
    if hasattr(run_output, 'content'):
        content = run_output.content
        
        # Handle CrystalListResponse wrapper
        if hasattr(content, 'crystals'):
            crystals_list = content.crystals
            logger.info(f"✅ [CRYSTALS LIST EXTRACTOR] Extracted {len(crystals_list)} crystals from CrystalListResponse")
            return crystals_list
            
        # Handle single Crystal object - wrap in list
        elif isinstance(content, Crystal):
            logger.info(f"✅ [CRYSTALS LIST EXTRACTOR] Single Crystal object wrapped in list: '{content.name}'")
            return [content]
            
        # Handle list of crystals directly
        elif isinstance(content, list):
            logger.info(f"✅ [CRYSTALS LIST EXTRACTOR] Direct list of {len(content)} crystals")
            return content
            
        else:
            # Try to extract single crystal and wrap in list
            crystal = extract_crystal_data_from_agent_response(run_output)
            return [crystal]
    
    # Fallback to single crystal extraction
    crystal = extract_crystal_data_from_agent_response(run_output)
    return [crystal]


async def save_crystal_with_embedding(
    user_id: str, 
    crystal: Crystal
) -> Tuple[bool, bool]:
    """
    Save crystal to database and generate embedding.
    
    **DEPRECATED**: This function is no longer used in the main formation flow.
    Use save_crystal_with_embedding_only() after saving via crystal_db_ops instead.
    
    Implements the crystals-only embedding strategy:
    - Save crystal to Convex database
    - Generate single embedding for crystal content
    - Handle failures gracefully (crystal saved even if embedding fails)
    
    Args:
        user_id: User identifier
        crystal: Crystal object to save
        
    Returns:
        Tuple of (crystal_saved_success, embedding_generated_success)
    """
    from app.convex_toolkit.api.crystal_convex import create_crystal
    from app.agents.shared_services.embedding_service import EmbeddingRequest, embedding_service
    from app.convex_toolkit.convex_response_handler import check_response_success, get_response_error
    
    crystal_saved = False
    embedding_generated = False
    
    try:
        # Step 1: Save crystal to Convex database
        save_response = await create_crystal(
            crystal_data={**crystal.dict(), "userId": user_id}
        )
        
        if check_response_success(save_response, context="crystal_save"):
            crystal_saved = True
            logger.info(f"✅ [CRYSTAL PROCESSOR] Crystal '{crystal.name}' saved successfully")
        else:
            error_msg = get_response_error(save_response, context="crystal_save")
            logger.error(f"❌ [CRYSTAL PROCESSOR] Failed to save crystal: {error_msg}")
            return False, False
            
    except Exception as e:
        logger.error(f"❌ [CRYSTAL PROCESSOR] Exception saving crystal '{crystal.name}': {str(e)}")
        return False, False
    
    try:
        # Step 2: Generate embedding for crystal (non-blocking)
        crystal_content = create_crystal_embedding_content(crystal)
        
        # Generate embedding using new embedding service with timeout protection
        try:
            request = EmbeddingRequest(
                text=crystal_content,
                content_id=getattr(crystal, 'convex_id', None) or f"crystal_{crystal.name.lower().replace(' ', '_')}",
                content_type="crystal",
                user_id=user_id,
                title=crystal.name
            )
            
            # Add timeout protection for embedding generation
            import asyncio
            embedding_result = await asyncio.wait_for(
                embedding_service.generate_embedding(request),
                timeout=30.0  # 30 second timeout for embedding generation
            )
            
            if embedding_result and embedding_result.success:
                embedding_generated = True
                logger.info(f"✅ [CRYSTAL PROCESSOR] Embedding generated for crystal '{crystal.name}'")
            else:
                logger.warning(f"⚠️ [CRYSTAL PROCESSOR] Failed to generate embedding for crystal '{crystal.name}': {embedding_result.error if embedding_result else 'No result'}")
                
        except asyncio.TimeoutError:
            logger.warning(f"⚠️ [CRYSTAL PROCESSOR] Embedding generation timed out for crystal '{crystal.name}' - continuing without embedding")
        except Exception as embedding_error:
            logger.warning(f"⚠️ [CRYSTAL PROCESSOR] Embedding service error for crystal '{crystal.name}': {str(embedding_error)} - continuing without embedding")
            
    except Exception as e:
        logger.warning(f"⚠️ [CRYSTAL PROCESSOR] Exception generating embedding for crystal '{crystal.name}': {str(e)}")
        # Non-blocking failure - crystal is still saved
    
    return crystal_saved, embedding_generated


async def save_crystal_with_embedding_only(
    user_id: str, 
    crystal: Crystal,
    pre_computed_embedding: Optional[List[float]] = None
) -> bool:
    """
    Generate embedding for an already-saved crystal.
    
    Used after a crystal has been saved via crystal_db_ops to generate its vector embedding
    for similarity search. This is the preferred approach in the formation flow to avoid
    duplicate crystal creation.
    
    Args:
        user_id: User identifier
        crystal: Crystal object that's already saved (must have convex_id)
        pre_computed_embedding: Optional pre-computed embedding to avoid redundant API calls
        
    Returns:
        bool: True if embedding was generated successfully
    """
    from app.agents.shared_services.embedding_service import EmbeddingRequest, embedding_service
    
    try:
        if not hasattr(crystal, 'convex_id') or not crystal.convex_id:
            logger.warning(f"⚠️ [CRYSTAL PROCESSOR] Cannot generate embedding - crystal '{crystal.name}' has no Convex ID")
            return False
        
        # Use pre-computed embedding if available, otherwise generate new one
        if pre_computed_embedding:
            logger.debug(f"🔗 [CRYSTAL PROCESSOR] Using pre-computed embedding for crystal '{crystal.name}'")
            embedding_result = type('EmbeddingResult', (), {
                'success': True,
                'embedding': pre_computed_embedding
            })()
        else:
            logger.debug(f"🔄 [CRYSTAL PROCESSOR] Generating new embedding for crystal '{crystal.name}'")
            # Generate embedding for crystal content
            crystal_content = create_crystal_embedding_content(crystal)
            
            # Create embedding request
            request = EmbeddingRequest(
                text=crystal_content,
                content_id=getattr(crystal, 'convex_id', None),
                content_type="crystal",
                user_id=user_id,
                title=crystal.name
            )
            
            # Generate embedding with timeout protection
            import asyncio
            embedding_result = await asyncio.wait_for(
                embedding_service.generate_embedding(request),
                timeout=30.0
            )
        
        if embedding_result and embedding_result.success:
            logger.info(f"✅ [CRYSTAL PROCESSOR] Embedding generated for crystal '{crystal.name}'")
            return True
        else:
            logger.warning(f"⚠️ [CRYSTAL PROCESSOR] Failed to generate embedding for crystal '{crystal.name}': {embedding_result.error if embedding_result else 'No result'}")
            return False
            
    except asyncio.TimeoutError:
        logger.warning(f"⚠️ [CRYSTAL PROCESSOR] Embedding generation timed out for crystal '{crystal.name}'")
        return False
    except Exception as e:
        logger.warning(f"⚠️ [CRYSTAL PROCESSOR] Exception generating embedding for crystal '{crystal.name}': {str(e)}")
        return False


def create_crystal_embedding_content(crystal: Crystal) -> str:
    """Create content string for crystal embedding generation."""
    return f"""
    {crystal.name}
    
    {crystal.description}
    
    Core Insight: {crystal.core_insight}
    
    Analysis: {crystal.detailed_analysis}
    
    Behavioral Implications: {' | '.join(crystal.behavioral_implications or [])}
    """.strip()


def create_crystal_from_response(
    user_id: str,
    cluster_name: str,
    cluster_shards: List[CrystalShard],
    llm_response: Crystal
) -> Crystal:
    """
    Create a complete Crystal object from LLM response and cluster metadata.
    
    STRUCTURAL FIX: This function now handles all crystal creation logic
    instead of relying on complex EntityProcessor pipeline.
    
    Args:
        user_id: User identifier
        cluster_name: Source cluster identifier
        cluster_shards: Source shards for the crystal
        llm_response: LLM-generated crystal content
        
    Returns:
        Complete Crystal object ready for storage
        
    Raises:
        ValueError: If crystal name is invalid or shards missing IDs
    """
    current_time = time.time()
    
    # STRUCTURAL FIX: Mandatory field validation to prevent incomplete crystals
    REQUIRED_FIELDS = {
        'name': 'Crystal name',
        'crystal_type': 'Crystal type', 
        'dimension': 'Primary dimension',
        'description': 'Crystal description',
        'core_insight': 'Core insight',
        'behavioral_implications': 'Behavioral implications',
        'interaction_guidance': 'Interaction guidance'
    }
    
    # Validate all required fields are present and non-empty
    missing_fields = []
    for field, description in REQUIRED_FIELDS.items():
        value = getattr(llm_response, field, None)
        if not value or (isinstance(value, str) and not value.strip()) or (isinstance(value, list) and len(value) == 0):
            missing_fields.append(f"{description} ({field})")
    
    if missing_fields:
        error_msg = f"❌ INCOMPLETE CRYSTAL: Missing required fields for cluster '{cluster_name}': {', '.join(missing_fields)}"
        logger.error(error_msg)
        raise ValueError(f"Incomplete crystal data: {', '.join(missing_fields)}. All required fields must be present and non-empty.")
    
    # Validate crystal name first
    crystal_name = llm_response.name
    if not crystal_name or not crystal_name.strip():
        error_msg = f"❌ INVALID CRYSTAL: Crystal name is invalid ('{crystal_name}') for cluster '{cluster_name}'"
        logger.error(error_msg)
        raise ValueError(f"Invalid crystal name: '{crystal_name}'. Crystal names cannot be None, empty, or whitespace-only.")
    
    # Extract shard IDs using the centralized ID validation utility
    extracted_ids = [safe_id_extract(shard) for shard in cluster_shards]
    shard_ids = filter_valid_ids(extracted_ids, "crystal_shards")
    
    # Check for failed extractions
    failed_count = len(cluster_shards) - len(shard_ids)
    if failed_count > 0:
        error_msg = f"❌ CRITICAL: {failed_count} shard(s) missing valid Convex IDs"
        logger.error(error_msg)
        raise ValueError(f"Shards missing proper Convex IDs. Failed shards: {failed_count}/{len(cluster_shards)}")
    
    logger.info(f"✅ Successfully extracted {len(shard_ids)} shard IDs from {len(cluster_shards)} shards")
    
    # Check if all shards are from chatgpt_import and tag crystal accordingly
    crystal_tags = llm_response.tags or []
    if cluster_shards:
        shard_sources = {shard.source for shard in cluster_shards if hasattr(shard, 'source')}
        if shard_sources == {"chatgpt_import"}:
            # All shards from ChatGPT import - tag crystal for easy cleanup
            if "chatgpt_import" not in crystal_tags:
                crystal_tags.append("chatgpt_import")
            logger.info(f"🏷️ Crystal tagged with 'chatgpt_import' (all {len(cluster_shards)} shards from import)")
    
    # Extract supporting quotes from shards if LLM didn't provide any
    supporting_quotes = llm_response.supporting_quotes or []
    if not supporting_quotes and cluster_shards:
        # Extract ALL supporting quotes from shards (no limit)
        supporting_quotes = [
            shard.exact_quote for shard in cluster_shards
            if hasattr(shard, 'exact_quote') and shard.exact_quote
        ]
        if supporting_quotes:
            logger.info(f"🔖 [CRYSTAL PROCESSOR] Extracted {len(supporting_quotes)} supporting quotes from {len(cluster_shards)} shards")
    
    # Extract relationship IDs from source shards
    related_note_ids = []
    related_conversation_ids = []
    for shard in cluster_shards:
        if hasattr(shard, 'source_type'):
            if shard.source_type == 'note' and hasattr(shard, 'source_ids') and shard.source_ids:
                for source_id in shard.source_ids:
                    if source_id and source_id not in related_note_ids:
                        related_note_ids.append(source_id)
            elif shard.source_type == 'conversation' and hasattr(shard, 'conversation_id') and shard.conversation_id:
                if shard.conversation_id not in related_conversation_ids:
                    related_conversation_ids.append(shard.conversation_id)
    
    # Map LLM field names to schema field names (backward compatibility)
    # LLM might use old field names from prompts, handle gracefully
    stability_trend = getattr(llm_response, 'stability_trend', None) or \
                     getattr(llm_response, 'stability_rating', None) or "stable"
    
    review_priority = getattr(llm_response, 'review_priority', None) or \
                     getattr(llm_response, 'update_priority', None) or "medium"
    
    consistency_rating = getattr(llm_response, 'consistency_rating', None) or "mostly_consistent"
    
    # Create crystal with LLM content + metadata
    crystal = Crystal(
        user_id=user_id,
        crystal_id="",  # Will be set when saved to database
        
        # LLM-generated core content
        name=crystal_name.strip(),
        crystal_type=llm_response.crystal_type,
        dimension=llm_response.dimension,
        description=llm_response.description,
        core_insight=llm_response.core_insight,
        detailed_analysis=llm_response.detailed_analysis,
        
        # Supporting evidence
        shardIds=shard_ids,
        supporting_quotes=supporting_quotes,  # Use extracted or LLM-provided quotes
        
        # Confidence and reliability
        confidence_score=llm_response.confidence_score,
        evidence_strength=calculate_evidence_strength(len(cluster_shards)),  # STRUCTURAL FIX: Use programmatic calculation
        consistency_rating=consistency_rating,  # Use mapped value with default
        
        # Pattern metadata
        secondary_dimensions=llm_response.secondary_dimensions or [],
        tags=crystal_tags,  # Use tags with potential chatgpt_import tag added
        behavioral_implications=llm_response.behavioral_implications or [],
        interaction_guidance=llm_response.interaction_guidance or [],
        
        # Contradictions and nuance
        contradicting_shards=llm_response.contradicting_shards or [],
        contradiction_analysis=llm_response.contradiction_analysis or "",
        
        # Cross-crystal relationships
        related_crystals=llm_response.related_crystals or [],
        conflicting_crystals=llm_response.conflicting_crystals or [],
        
        # Relationship tracking (extracted from shards)
        related_note_ids=related_note_ids,
        related_conversation_ids=related_conversation_ids,
        
        # Programmatic metadata
        observation_count=len(cluster_shards),
        time_span_days=calculate_time_span_days(cluster_shards),
        created_at=current_time,
        updated_at=current_time,
        last_evolution=current_time,
        
        # Evolution tracking
        evolution_history=[],
        stability_trend=stability_trend,  # Use mapped value with default
        
        # Usage metadata
        usage_count=0,
        usage_frequency=0.0,
        last_used=None,
        review_priority=review_priority,  # Use mapped value with default
        auto_promoted=False  # Default to False for new crystals
    )
    
    return crystal


def calculate_time_span_days(shards: List[CrystalShard]) -> int:
    """
    Calculate the time span in days covered by the shards.
    
    Args:
        shards: List of crystal shards
        
    Returns:
        Number of days spanned by the shards
    """
    if not shards:
        return 0
    
    timestamps = []
    for shard in shards:
        if hasattr(shard, 'created_at') and shard.created_at:
            timestamps.append(shard.created_at)
        elif hasattr(shard, 'extraction_timestamp') and shard.extraction_timestamp:
            timestamps.append(shard.extraction_timestamp)
    
    if len(timestamps) < 2:
        return 0
    
    min_time = min(timestamps)
    max_time = max(timestamps)
    return int((max_time - min_time) / 86400)  # Convert seconds to days


def validate_crystal_completeness(crystal: Crystal) -> Tuple[bool, List[str]]:
    """
    Validate that a crystal has all required fields for storage.
    
    Returns:
        Tuple of (is_valid, list_of_missing_fields)
    """
    missing_fields = []
    
    # Check required fields
    if not crystal.name or not crystal.name.strip():
        missing_fields.append("name")
    
    if not crystal.core_insight:
        missing_fields.append("core_insight")
    
    if not crystal.dimension:
        missing_fields.append("dimension")
    
    if not crystal.shardIds:
        missing_fields.append("shardIds")
    
    if not crystal.user_id:
        missing_fields.append("user_id")
    
    return len(missing_fields) == 0, missing_fields


def extract_context_from_shards(shards: List[CrystalShard]) -> Dict[str, Optional[str]]:
    """
    Extract project/widget context from shards using majority/consensus.
    
    Args:
        shards: List of CrystalShard objects
        
    Returns:
        Dict with project_id and widget_id (or None if no consensus)
    """
    if not shards:
        return {"project_id": None, "widget_id": None}
    
    # Collect all context values
    project_ids = [s.project_id for s in shards if hasattr(s, 'project_id') and s.project_id]
    widget_ids = [s.widget_id for s in shards if hasattr(s, 'widget_id') and s.widget_id]
    
    # Use most common context (or None if no consensus)
    most_common_project = Counter(project_ids).most_common(1)[0][0] if project_ids else None
    most_common_widget = Counter(widget_ids).most_common(1)[0][0] if widget_ids else None
    
    return {
        "project_id": most_common_project,
        "widget_id": most_common_widget
    }


async def form_crystals_from_clusters(
    user_id: str, 
    shard_clusters: Dict[str, List[CrystalShard]]
) -> Tuple[List[Crystal], Dict[str, Any]]:
    """
    Transform clustered shards into crystals using LLM analysis.
    Moved from crystal_formation.py to reduce file length.
    """
    logger.info(f"🔮 [CRYSTAL PROCESSOR] Starting form_crystals_from_clusters for user {user_id}")
    logger.info(f"🔮 [CRYSTAL PROCESSOR] Attempting to import crystal_agent")
    try:
        from .crystal_agent import create_crystal_agent
        logger.info(f"🔮 [CRYSTAL PROCESSOR] Successfully imported crystal_agent")
    except ImportError as e:
        logger.error(f"🔮 [CRYSTAL PROCESSOR] Failed to import crystal_agent: {e}")
        raise
    
    # BatchOperationsManager removed - using simple crystal fetch instead
    
    crystals = []
    stats = {
        "raw_crystals_generated": 0,  # Changed from crystals_created - these are raw, unsaved
        "crystals_failed": 0,
        "errors": []
    }
    
    logger.info(f"🔮 [CRYSTAL SYNTHESIS] Processing {len(shard_clusters)} clusters")
    
    # Context enrichment removed - using simple crystal list instead
    logger.info(f"🔮 [CRYSTAL PROCESSOR] Using simplified context approach for {user_id}")
    
    # Get existing crystals for context - SIMPLIFIED APPROACH
    from app.convex_toolkit.api.crystal_convex import get_crystals
    existing_crystals_response = await get_crystals(user_id, limit=50)
    existing_crystals_data = unwrap_convex_list(existing_crystals_response, context="existing_crystals")
    existing_crystals = [_ensure_user_id_in_crystal_data(data, user_id) for data in existing_crystals_data]
    existing_crystals = [Crystal(**data) for data in existing_crystals]
    
    # Use same crystals for all clusters - no need to distribute
    cluster_contexts = {cluster_name: existing_crystals for cluster_name in shard_clusters.keys()}
    
    # PRODUCTION FIX: Track crystals created in THIS formation run PER DIMENSION
    # This prevents context pollution across different dimensions
    formation_run_crystals_by_dimension = {}
    
    # Process each cluster
    for cluster_name, cluster_shards in shard_clusters.items():
        try:
            # Get context for this specific cluster (existing crystals from DB)
            existing_crystals_from_db = cluster_contexts.get(cluster_name, [])
            
            # Extract dimension from cluster name for proper isolation
            cluster_dimension = extract_dimension_from_cluster_name(cluster_name)
            
            # Get formation run crystals ONLY for this dimension
            dimension_formation_crystals = formation_run_crystals_by_dimension.get(cluster_dimension, [])
            
            # CRITICAL: Combine DB crystals + crystals created in THIS run for SAME DIMENSION ONLY
            # This prevents LLM from creating duplicates while avoiding context pollution
            all_context_crystals = existing_crystals_from_db + dimension_formation_crystals
            
            logger.info(f"🔮 [CRYSTAL PROCESSOR] Cluster '{cluster_name}' (dimension: '{cluster_dimension}'): {len(existing_crystals_from_db)} DB crystals + {len(dimension_formation_crystals)} formation run crystals")
            
            # Extract project/widget context from source shards
            shard_context = extract_context_from_shards(cluster_shards)
            if shard_context["project_id"] or shard_context["widget_id"]:
                logger.info(f"🏷️ [CRYSTAL PROCESSOR] Cluster '{cluster_name}' context: {shard_context}")
            
            # Create crystal from cluster
            crystal_agent = create_crystal_agent(user_id)
            cluster_context = prepare_cluster_for_llm_with_context(
                cluster_shards, 
                cluster_name, 
                all_context_crystals
            )
            
            # STRUCTURAL FIX: LLM response retry logic for incomplete crystals
            max_retries = 2
            retry_count = 0
            extracted_crystal = None
            
            while retry_count <= max_retries:
                try:
                    # Get LLM response (RunOutput object)
                    agent_response = crystal_agent.run(cluster_context)
                    
                    if agent_response:
                        # Extract Crystal object from RunOutput with robust error handling
                        extracted_crystal = extract_crystal_data_from_agent_response(agent_response)
                        logger.info(f"✅ [CRYSTAL PROCESSOR] Successfully extracted crystal '{extracted_crystal.name}' from agent response (attempt {retry_count + 1})")
                        
                        # STRUCTURAL FIX: Validate crystal completeness before proceeding
                        try:
                            # Test create_crystal_from_response to validate completeness
                            test_crystal = create_crystal_from_response(user_id, cluster_name, cluster_shards, extracted_crystal)
                            logger.info(f"✅ [CRYSTAL PROCESSOR] Crystal validation passed for '{extracted_crystal.name}'")
                            break  # Success - exit retry loop
                        except ValueError as validation_error:
                            logger.warning(f"⚠️ [CRYSTAL PROCESSOR] Crystal validation failed for '{extracted_crystal.name}' (attempt {retry_count + 1}): {str(validation_error)}")
                            if retry_count < max_retries:
                                retry_count += 1
                                logger.info(f"🔄 [CRYSTAL PROCESSOR] Retrying crystal generation for cluster '{cluster_name}' (attempt {retry_count + 1}/{max_retries + 1})")
                                continue
                            else:
                                logger.error(f"❌ [CRYSTAL PROCESSOR] Max retries exceeded for cluster '{cluster_name}': {str(validation_error)}")
                                stats["errors"].append(f"Cluster '{cluster_name}': Max retries exceeded - {str(validation_error)}")
                                break
                    else:
                        logger.warning(f"❌ [CRYSTAL PROCESSOR] LLM failed to generate crystal for cluster '{cluster_name}' (attempt {retry_count + 1})")
                        if retry_count < max_retries:
                            retry_count += 1
                            logger.info(f"🔄 [CRYSTAL PROCESSOR] Retrying crystal generation for cluster '{cluster_name}' (attempt {retry_count + 1}/{max_retries + 1})")
                            continue
                        else:
                            logger.error(f"❌ [CRYSTAL PROCESSOR] Max retries exceeded for cluster '{cluster_name}' - LLM failed to generate response")
                            stats["errors"].append(f"Cluster '{cluster_name}': LLM failed to generate response after {max_retries + 1} attempts")
                            break
                            
                except Exception as e:
                    logger.error(f"[CRYSTAL PROCESSOR] Failed to extract crystal from agent response for cluster '{cluster_name}' (attempt {retry_count + 1}): {str(e)}")
                    if retry_count < max_retries:
                        retry_count += 1
                        logger.info(f"🔄 [CRYSTAL PROCESSOR] Retrying crystal generation for cluster '{cluster_name}' (attempt {retry_count + 1}/{max_retries + 1})")
                        continue
                    else:
                        logger.error(f"❌ [CRYSTAL PROCESSOR] Max retries exceeded for cluster '{cluster_name}': {str(e)}")
                        stats["errors"].append(f"Cluster '{cluster_name}': {str(e)}")
                        break
            
            # Only proceed if we have a valid crystal
            if extracted_crystal is None:
                logger.warning(f"❌ [CRYSTAL PROCESSOR] Skipping cluster '{cluster_name}' - no valid crystal generated after {max_retries + 1} attempts")
                continue
                
            # Create complete crystal object (RAW - not saved yet)
            # The management system will handle deduplication and saving
            crystal = create_crystal_from_response(user_id, cluster_name, cluster_shards, extracted_crystal)
            
            # Inherit project/widget context from source shards
            crystal.project_id = shard_context["project_id"]
            crystal.widget_id = shard_context["widget_id"]
            
            # Add to crystals list for management system processing
            crystals.append(crystal)
            
            # PRODUCTION FIX: Add to formation run crystals for THIS DIMENSION ONLY
            # This prevents context pollution across different dimensions
            if cluster_dimension not in formation_run_crystals_by_dimension:
                formation_run_crystals_by_dimension[cluster_dimension] = []
            formation_run_crystals_by_dimension[cluster_dimension].append(crystal)
            
            logger.info(f"✅ [CRYSTAL PROCESSOR] Created RAW crystal '{crystal.name}' (will be shown to subsequent LLM calls)")
                
        except Exception as e:
            logger.error(f"[CRYSTAL SYNTHESIS] Failed to process cluster '{cluster_name}': {str(e)}")
            # Remove stats tracking to prevent race conditions
            stats["errors"].append(f"Cluster '{cluster_name}': {str(e)}")

    logger.info(f"[CRYSTAL PROCESSOR] Completed processing: {len(crystals)} crystals created")
    if stats["errors"]:
        logger.warning(f"[CRYSTAL PROCESSOR] Errors encountered: {len(stats['errors'])} total")
    
    return crystals, stats


def prepare_cluster_for_llm_with_context(
    cluster_shards: List[CrystalShard], 
    cluster_name: str,
    existing_crystals: List[Crystal]
) -> str:
    """
    Prepare cluster context for LLM crystal synthesis.
    
    Args:
        cluster_shards: Shards in this cluster
        cluster_name: Name of the cluster
        existing_crystals: Existing crystals for context
        
    Returns:
        Formatted context string for LLM
    """
    # Start with cluster context
    context_parts = []
    
    # Base context about the cluster
    base_context = f"""
You are analyzing a cluster named '{cluster_name}' containing {len(cluster_shards)} related shards.

Your task is to synthesize these shards into a cohesive crystal that represents a meaningful pattern in this person's personality or behavior.

CLUSTER SHARDS:
"""
    context_parts.append(base_context)
    
    # Add each shard's content
    shards_content = []
    for i, shard in enumerate(cluster_shards, 1):
        quote = getattr(shard, 'exact_quote', 'No quote available')
        reveals = getattr(shard, 'what_it_reveals', 'No analysis available')
        context = getattr(shard, 'situation_context', 'No context available')
        
        shards_content.append(f"""
Shard {i}:
- Quote: "{quote}"
- What it reveals: {reveals}
- Context: {context}
""")
    
    context_parts.extend(shards_content)
    
    # Add existing crystals context if available
    if existing_crystals:
        # Separate crystals: DB crystals vs crystals created in THIS formation run
        db_crystals = [c for c in existing_crystals if hasattr(c, 'convex_id') and c.convex_id]
        formation_crystals = [c for c in existing_crystals if not (hasattr(c, 'convex_id') and c.convex_id)]
        
        existing_context = "\n\n⚠️ CRITICAL: AVOID CREATING DUPLICATES\n"
        
        if formation_crystals:
            existing_context += f"""
🚨 CRYSTALS JUST CREATED IN THIS SESSION ({len(formation_crystals)}):
You JUST created these crystals moments ago. DO NOT create similar ones!

"""
            for crystal in formation_crystals[:5]:
                existing_context += f"""- "{crystal.name}" ({crystal.dimension}): {crystal.core_insight[:100] if crystal.core_insight else 'N/A'}
"""
            
            existing_context += "\n⚠️ If your new cluster is similar to ANY of the above, SKIP IT or recommend UPDATE.\n"
        
        if db_crystals:
            existing_context += f"""
📊 EXISTING CRYSTALS FROM DATABASE ({len(db_crystals)}):
These already exist in the database. Consider:
1. Is this cluster truly DIFFERENT from the above crystals?
2. Or is it just more EVIDENCE for an existing pattern?

Existing: {', '.join([c.name for c in db_crystals[:5]])}
"""
        
        existing_context += """
IMPORTANT: You are creating new Crystal objects, but use 'contradiction_analysis' field to note if this should UPDATE an existing crystal or is genuinely NEW.
"""
        context_parts.append(existing_context)
    
    return "\n".join(context_parts)
