"""
Dual Species Processor - Unified extraction of shards and stardust

Handles the complete dual species extraction flow:
- Single LLM call extracts both shards and stardust
- Parallel embedding generation for both species
- Consolidated storage to Convex
- Formation eligibility check integration
"""

import asyncio
import logging
import time
from typing import List, Tuple, Dict, Any, Optional, Union
from app.models.crystal_dam_models import DamContent
from app.agents.persona_crystallization.shard_formation.shard_agent import (
    process_content_to_shards,
    save_stardust_candidates,
    extract_stardust_from_response
)
from app.agents.persona_crystallization.crystal_dam.batch_processor import (
    extract_context_from_batch,
    extract_source_ids_from_batch
)
from app.agents.persona_crystallization.crystal_dam.dam_storage import (
    combine_content_text,
    create_batch_metadata
)
from app.agents.shared_services.embedding_service import batch_generate_content_embeddings
from app.agents.shared_services.distributed_lock_manager import get_distributed_lock_manager

logger = logging.getLogger(__name__)

# Maximum words per shard extraction call to prevent JSON generation issues
MAX_WORDS_PER_SHARD_EXTRACTION = 30000
MAX_SHARDS_PER_EXTRACTION = 10


async def process_batch_to_dual_species_unified(
    user_id: str,
    batch_content: Union[List[Dict], List[DamContent]],
    return_format: str = "tuples",
    enable_formation_check: bool = True,
    validate_convex_ids: bool = True,
    enable_stardust_extraction: bool = True
) -> Dict[str, Any]:
    """
    UNIFIED dual species processing function.
    
    Processes content batches into both shards (psychological insights) and stardust (project mentions).
    Uses a single LLM call to extract both species simultaneously for efficiency.
    
    Args:
        user_id: User identifier
        batch_content: Either List[Dict] or List[DamContent] to process
        return_format: "dict" for success/error dict, "tuples" for List[Tuple[str, shard]]
        enable_formation_check: Whether to trigger formation eligibility check after processing
        validate_convex_ids: Whether to validate all shards were saved with valid Convex IDs
        enable_stardust_extraction: Whether to extract stardust candidates
        
    Returns:
        Dict with success/error info and both shards and stardust results
        
    Raises:
        ValueError: If validate_convex_ids=True and any shard fails to save
    """
    processing_start = time.time()
    lock_manager = get_distributed_lock_manager()
    
    try:
        logger.info(f"[DUAL_SPECIES] 🔨 START - user: {user_id}, batch_size: {len(batch_content)}, "
                   f"return_format: {return_format}, enable_formation_check: {enable_formation_check}, "
                   f"validate_convex_ids: {validate_convex_ids}, enable_stardust_extraction: {enable_stardust_extraction}")
        
        # Use distributed lock for atomic processing
        async with lock_manager.timed_lock(
            resource_key=f"dual_species_processing:{user_id}",
            timeout_seconds=600,  # 10 minutes for long operations
            operation_name="DUAL_SPECIES_PROCESSING"
        ):
            # Handle different input types and convert to text
            content_type = "dict" if batch_content and isinstance(batch_content[0], dict) else "DamContent"
            logger.debug(f"[DUAL_SPECIES] 📋 Content type detected - user: {user_id}, type: {content_type}")
            
            # Extract context for project/widget linkage and source IDs for shard linkage
            context = {"project_id": None, "widget_id": None, "conversation_id": None}
            source_ids = []
            
            if batch_content and isinstance(batch_content[0], dict):
                # Raw dict content - extract 'content' field or stringify entire dict
                logger.debug(f"[DUAL_SPECIES] 🔄 Processing dict content - user: {user_id}")
                combined_text = "\n\n".join([
                    content.get('content', str(content)) 
                    for content in batch_content
                ])
                
                # Extract source IDs from serialized dict content
                source_ids = [item.get('source_id') for item in batch_content if item.get('source_id')]
                logger.info(f"[DUAL_SPECIES] 🏷️ Source IDs extracted from dicts - user: {user_id}, source_ids: {source_ids}")
                
                # Extract context from serialized dict content
                context = {
                    "project_id": batch_content[0].get('project_id') if batch_content else None,
                    "widget_id": batch_content[0].get('widget_id') if batch_content else None,
                    "conversation_id": batch_content[0].get('conversation_id') if batch_content else None
                }
                
                # Create simple metadata for raw dict content
                batch_metadata = {
                    "batch_size": len(batch_content),
                    "processed_at": time.time(),
                    "user_id": user_id
                }
            else:
                # DamContent objects - use specialized functions for proper extraction
                logger.debug(f"[DUAL_SPECIES] 🔄 Processing DamContent objects - user: {user_id}")
                combined_text = combine_content_text(batch_content)
                batch_metadata = create_batch_metadata(batch_content)
                
                # Extract context from DamContent objects
                context = extract_context_from_batch(batch_content)
                source_ids = extract_source_ids_from_batch(batch_content)
                logger.info(f"[DUAL_SPECIES] 🏷️ Context extracted - user: {user_id}, context: {context}, source_ids: {source_ids}")
            
            text_length = len(combined_text)
            word_count = len(combined_text.split())
            logger.info(f"[DUAL_SPECIES] 📝 Content prepared - user: {user_id}, text_length: {text_length}, "
                       f"words: {word_count}, metadata: {batch_metadata}")
            
            # Check if we need to chunk this batch to prevent JSON generation issues
            if word_count > MAX_WORDS_PER_SHARD_EXTRACTION:
                logger.warning(
                    f"[DUAL_SPECIES] ⚠️ LARGE BATCH - user: {user_id}, words: {word_count}, "
                    f"limit: {MAX_WORDS_PER_SHARD_EXTRACTION}. Chunking for reliable processing..."
                )
                
                # Split batch_content into chunks (preserving item boundaries)
                chunk_size = max(1, len(batch_content) // ((word_count // MAX_WORDS_PER_SHARD_EXTRACTION) + 1))
                chunks = [batch_content[i:i + chunk_size] for i in range(0, len(batch_content), chunk_size)]
                
                logger.info(f"[DUAL_SPECIES] 🔪 Split into {len(chunks)} chunks - user: {user_id}, chunk_size: ~{chunk_size} items")
                
                all_shard_tuples = []
                all_stardust_ids = []
                shard_agent_start = time.time()
                
                for chunk_idx, chunk in enumerate(chunks, 1):
                    # Prepare chunk text
                    if chunk and isinstance(chunk[0], dict):
                        chunk_text = "\n\n".join([c.get('content', str(c)) for c in chunk])
                    else:
                        chunk_text = combine_content_text(chunk)
                    
                    chunk_words = len(chunk_text.split())
                    formatted_chunk = f"BATCH METADATA: {batch_metadata} (chunk {chunk_idx}/{len(chunks)})\n\n{chunk_text}"
                    
                    logger.info(
                        f"[DUAL_SPECIES] 🧠 Processing chunk {chunk_idx}/{len(chunks)} - "
                        f"user: {user_id}, items: {len(chunk)}, words: {chunk_words}"
                    )
                    
                    # Extract source from first item's metadata for proper tagging
                    chunk_source = None
                    if chunk and not isinstance(chunk[0], dict):
                        # DamContent objects - extract source from metadata
                        first_item = chunk[0]
                        if hasattr(first_item, 'metadata') and first_item.metadata:
                            chunk_source = first_item.metadata.get('source')
                    
                    # Process chunk with dual species extraction
                    chunk_results = await _process_chunk_dual_species(
                        user_id=user_id,
                        formatted_content=formatted_chunk,
                        source=chunk_source,
                        source_ids=source_ids,
                        project_id=context["project_id"],
                        widget_id=context["widget_id"],
                        conversation_id=context["conversation_id"],
                        enable_stardust_extraction=enable_stardust_extraction
                    )
                    
                    all_shard_tuples.extend(chunk_results["shards"])
                    all_stardust_ids.extend(chunk_results["stardust"])
                    logger.info(f"[DUAL_SPECIES] ✅ Chunk {chunk_idx}/{len(chunks)} complete - "
                               f"shards: {len(chunk_results['shards'])}, stardust: {len(chunk_results['stardust'])}")
                
                shard_tuples = all_shard_tuples
                stardust_ids = all_stardust_ids
                shard_agent_duration = time.time() - shard_agent_start
                logger.info(
                    f"[DUAL_SPECIES] ✅ ALL CHUNKS COMPLETE - user: {user_id}, "
                    f"total_shards: {len(shard_tuples)}, total_stardust: {len(stardust_ids)}, "
                    f"duration: {shard_agent_duration:.2f}s"
                )
            else:
                # Normal processing for reasonable batch sizes
                formatted_content = f"BATCH METADATA: {batch_metadata}\n\n{combined_text}"
                logger.debug(f"[DUAL_SPECIES] ✅ Content formatted - user: {user_id}, total_length: {len(formatted_content)}")
                
                # Extract source from first item's metadata for proper tagging
                batch_source = None
                if batch_content and not isinstance(batch_content[0], dict):
                    # DamContent objects - extract source from metadata
                    first_item = batch_content[0]
                    if hasattr(first_item, 'metadata') and first_item.metadata:
                        batch_source = first_item.metadata.get('source')
                
                # Process through dual species extraction
                logger.info(f"[DUAL_SPECIES] 🚀 Calling dual species processor - user: {user_id}, "
                           f"source: {batch_source}, context: {context}")
                logger.info(f"[DUAL_SPECIES] 🔍 Content preview: {formatted_content[:300]}...")
                shard_agent_start = time.time()
                
                results = await _process_chunk_dual_species(
                    user_id=user_id,
                    formatted_content=formatted_content,
                    source=batch_source,
                    source_ids=source_ids,
                    project_id=context["project_id"],
                    widget_id=context["widget_id"],
                    conversation_id=context["conversation_id"],
                    enable_stardust_extraction=enable_stardust_extraction
                )
                
                shard_tuples = results["shards"]
                stardust_ids = results["stardust"]
                shard_agent_duration = time.time() - shard_agent_start
                logger.info(f"[DUAL_SPECIES] ✅ Dual species processor complete - user: {user_id}, "
                           f"shards_generated: {len(shard_tuples)}, stardust_generated: {len(stardust_ids)}, "
                           f"duration: {shard_agent_duration:.2f}s")
            
            # Validate Convex IDs if requested - fail fast if any shard wasn't saved
            if validate_convex_ids:
                logger.debug(f"[DUAL_SPECIES] 🔍 Validating Convex IDs - user: {user_id}, validate_convex_ids: {validate_convex_ids}")
                for i, (convex_id, shard) in enumerate(shard_tuples):
                    if not convex_id:
                        error_msg = f"Shard {i} was not saved properly - no Convex ID returned"
                        logger.error(f"[DUAL_SPECIES] ❌ VALIDATION_FAILED - user: {user_id}, {error_msg}")
                        raise ValueError(error_msg)
                logger.debug(f"[DUAL_SPECIES] ✅ All Convex IDs validated - user: {user_id}")
            
            # Filter out shards without Convex IDs (when validation is disabled)
            valid_shards = []
            invalid_count = 0
            for i, (convex_id, shard) in enumerate(shard_tuples):
                if convex_id:
                    valid_shards.append((convex_id, shard))
                    logger.debug(f"[DUAL_SPECIES] ✅ Valid shard {i} - user: {user_id}, convex_id: {convex_id}")
                else:
                    invalid_count += 1
                    logger.warning(f"[DUAL_SPECIES] ⚠️ Invalid shard {i} - user: {user_id}, no Convex ID")
            
            success_count = len(valid_shards)
            logger.info(f"[DUAL_SPECIES] 📊 Shard validation complete - user: {user_id}, "
                       f"valid: {success_count}, invalid: {invalid_count}, total: {len(shard_tuples)}")
            
            # Generate embeddings for both species
            embeddings_generated = await _generate_embeddings_for_dual_species(
                user_id=user_id,
                shard_results=valid_shards,
                stardust_ids=stardust_ids
            )
            
            # Trigger formation eligibility check if enabled and we have successful shards
            # ZERO RACE CONDITIONS: Only trigger AFTER entire dual species process is complete
            if enable_formation_check and success_count > 0:
                logger.info(f"[DUAL_SPECIES] 🔄 Starting formation eligibility check - user: {user_id}, "
                           f"success_count: {success_count}")
                
                # Extract shard IDs for scoped formation
                created_shard_ids = [shard.convex_id for shard in valid_shards if shard.convex_id]
                
                logger.info(f"[DUAL_SPECIES] ✅ Dual species process COMPLETE - triggering formation hook | "
                           f"user: {user_id} | shard_ids: {len(created_shard_ids)}")
                
                # Atomically update cache with new shard count after shard creation
                try:
                    from app.agents.persona_crystallization.crystal_formation.redis_cache import (
                        atomic_increment_shard_count, get_cached_shard_count
                    )
                    
                    # Try atomic increment first
                    new_total_count = await atomic_increment_shard_count(user_id, len(created_shard_ids))
                    if new_total_count is not None:
                        logger.debug(f"[DUAL_SPECIES] Atomically incremented cache: +{len(created_shard_ids)} = {new_total_count}")
                    else:
                        # Fallback: check if we have a cached count to work with
                        cached_count = await get_cached_shard_count(user_id)
                        if cached_count is not None:
                            logger.warning(f"[DUAL_SPECIES] Atomic increment failed, but cached count exists: {cached_count}")
                        else:
                            logger.debug(f"[DUAL_SPECIES] No cached count found, formation hook will fetch fresh count")
                        
                except Exception as cache_error:
                    logger.warning(f"[DUAL_SPECIES] Cache update failed: {cache_error}")
                
                # Use formation eligibility hook (zero race conditions)
                try:
                    from app.agents.persona_crystallization.crystal_formation.formation_eligibility_hook import (
                        check_and_trigger_formation_after_shard_creation
                    )
                    
                    # Trigger formation check with specific shard IDs
                    job_id = await check_and_trigger_formation_after_shard_creation(
                        user_id=user_id,
                        created_shard_ids=created_shard_ids,
                        trigger_source="dam_overflow"
                    )
                    
                    if job_id:
                        logger.info(f"[DUAL_SPECIES] ✅ Formation triggered successfully | "
                                   f"user: {user_id} | job_id: {job_id}")
                    else:
                        logger.info(f"[DUAL_SPECIES] ℹ️ Formation not triggered (threshold not met) | "
                                   f"user: {user_id}")
                        
                except Exception as e:
                    logger.error(f"[DUAL_SPECIES] ❌ Formation hook failed | "
                                f"user: {user_id} | error: {e}")
                    
            elif enable_formation_check and success_count == 0:
                logger.warning(f"[DUAL_SPECIES] ⚠️ Formation check skipped - user: {user_id}, "
                              f"reason: no successful shards, success_count: {success_count}")
            else:
                logger.debug(f"[DUAL_SPECIES] ℹ️ Formation check disabled - user: {user_id}, "
                            f"enable_formation_check: {enable_formation_check}")
            
            processing_duration = time.time() - processing_start
            
            # Return in requested format - dict for API responses, tuples for internal use
            if return_format == "dict":
                logger.debug(f"[DUAL_SPECIES] 📤 Converting to dict format - user: {user_id}")
                # Convert shards to dict format for API responses
                from app.agents.persona_crystallization.crystal_dam.processing_utils import ShardDictConverter
                shard_dicts = ShardDictConverter.shards_to_dicts(valid_shards, user_id)
                
                result = {
                    "success": True,
                    "shards": shard_dicts,
                    "stardust": stardust_ids,
                    "shard_count": success_count,
                    "stardust_count": len(stardust_ids),
                    "processed_items": len(batch_content),
                    "embeddings_generated": embeddings_generated
                }
                logger.info(f"[DUAL_SPECIES] ✅ COMPLETE (dict) - user: {user_id}, duration: {processing_duration:.2f}s, "
                           f"shard_count: {success_count}, stardust_count: {len(stardust_ids)}")
                return result
            else:
                logger.info(f"[DUAL_SPECIES] ✅ COMPLETE (tuples) - user: {user_id}, duration: {processing_duration:.2f}s, "
                           f"shard_count: {success_count}, stardust_count: {len(stardust_ids)}")
                # Return raw tuples format for internal processing
                return {
                    "success": True,
                    "shards": valid_shards,
                    "stardust": stardust_ids,
                    "shard_count": success_count,
                    "stardust_count": len(stardust_ids),
                    "processed_items": len(batch_content),
                    "embeddings_generated": embeddings_generated
                }
        
    except Exception as e:
        processing_duration = time.time() - processing_start
        logger.error(
            f"[DUAL_SPECIES] ❌ ERROR - user: {user_id}, "
            f"error: {str(e)}, error_type: {type(e).__name__}, "
            f"duration: {processing_duration:.2f}s",
            exc_info=True
        )
        
        if return_format == "dict":
            # Return error dict for API responses
            return {
                "success": False,
                "error": str(e),
                "shards": [],
                "stardust": [],
                "shard_count": 0,
                "stardust_count": 0,
                "processed_items": len(batch_content),
                "embeddings_generated": 0
            }
        else:
            # For tuple format, re-raise the exception to propagate up
            raise


async def _process_chunk_dual_species(
    user_id: str,
    formatted_content: str,
    source: Optional[str],
    source_ids: List[str],
    project_id: Optional[str],
    widget_id: Optional[str],
    conversation_id: Optional[str],
    enable_stardust_extraction: bool = True
) -> Dict[str, Any]:
    """
    Process a single chunk with dual species extraction.
    
    Args:
        user_id: User identifier
        formatted_content: Formatted content to process
        source: Source description
        source_ids: Source IDs for linkage
        project_id: Project context
        widget_id: Widget context
        conversation_id: Conversation context
        enable_stardust_extraction: Whether to extract stardust
        
    Returns:
        Dict with "shards" and "stardust" lists
    """
    from app.models.crystal_models import SourceType, ExtractionMethod
    
    # Process shards using existing dual species functionality
    shard_tuples = await process_content_to_shards(
        user_id=user_id,
        content=formatted_content,
        source_type=SourceType.conversation,
        extraction_method=ExtractionMethod.pattern_synthesis,
        source_ids=source_ids,
        source=source,
        project_id=project_id,
        widget_id=widget_id,
        conversation_id=conversation_id
    )
    
    # Extract stardust if enabled
    stardust_ids = []
    if enable_stardust_extraction:
        try:
            # Get the agent response to extract stardust
            from app.agents.persona_crystallization.shard_formation.shard_agent_factory import create_shard_agent
            
            agent = await create_shard_agent(user_id, use_dual_species=True)
            response = agent.run(formatted_content)
            
            # Extract stardust candidates from response
            stardust_candidates = extract_stardust_from_response(response)
            
            if stardust_candidates:
                logger.info(f"[DUAL_SPECIES] 🌟 Detected {len(stardust_candidates)} stardust candidates, saving...")
                stardust_ids = await save_stardust_candidates(
                    user_id=user_id,
                    candidates=stardust_candidates,
                    source_ids=source_ids,
                    conversation_id=conversation_id
                )
        except Exception as e:
            logger.error(f"[DUAL_SPECIES] ❌ Stardust extraction failed: {e}", exc_info=True)
            # Continue without stardust - don't fail the entire process
    
    return {
        "shards": shard_tuples,
        "stardust": stardust_ids
    }


async def _generate_embeddings_for_dual_species(
    user_id: str,
    shard_results: List[Tuple[str, Any]],
    stardust_ids: List[str]
) -> int:
    """
    Generate embeddings for both shards and stardust.
    
    Args:
        user_id: User identifier
        shard_results: List of (convex_id, shard) tuples
        stardust_ids: List of stardust IDs
        
    Returns:
        Number of embeddings generated
    """
    embeddings_generated = 0
    
    try:
        # Generate shard embeddings
        if shard_results:
            shard_items = [
                {
                    "contentId": convex_id,
                    "contentType": "shard",
                    "title": shard.what_it_reveals or shard.dimension or "Crystal Shard",
                    "content": shard.exact_quote or shard.what_it_reveals or ""
                }
                for convex_id, shard in shard_results
            ]
            
            logger.info(f"[DUAL_SPECIES] 🔮 Generating embeddings for {len(shard_items)} shards")
            shard_embeddings = await batch_generate_content_embeddings(
                user_id=user_id,
                content_items=shard_items
            )
            
            if shard_embeddings.success:
                embeddings_generated += len(shard_items)
                logger.info(f"[DUAL_SPECIES] ✅ Generated {len(shard_items)} shard embeddings")
            else:
                logger.error(f"[DUAL_SPECIES] ❌ Failed to generate shard embeddings: {shard_embeddings.error}")
        
        # Stardust embeddings are handled automatically by StardustStorage.create()
        # No additional embedding generation needed for stardust
        if stardust_ids:
            logger.info(f"[DUAL_SPECIES] ✅ Stardust embeddings handled by storage layer: {len(stardust_ids)} items")
        
    except Exception as e:
        logger.error(f"[DUAL_SPECIES] ❌ Embedding generation failed: {e}", exc_info=True)
    
    return embeddings_generated
