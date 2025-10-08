"""
ChatGPT Import Executor - Process ChatGPT conversation exports.

ULTRA-MEGA-OPTIMIZED for Gemini 2.0 Flash (1M token context):
1. Unzip conversations.json
2. Parse JSON
3. Flatten conversations (simple timestamp sort, not complex tree traversal)
4. Preserve temporal information (conversation & message timestamps)
5. ULTRA-MEGA-BATCH: Combine conversations into GIGANTIC batches (~100,000 words each!)
6. Add to Crystal Dam with 100x multiplier (prevents premature triggers)
7. Disable formation auto-trigger during import (prevents job explosion)
8. Let dam trigger shard extraction naturally
9. PROGRESSIVE FORMATION: Trigger crystal formation every 5 batches for incremental UX
10. Include BOTH user and assistant messages (full context like in-platform chats)

Performance Optimization (ULTRA-MEGA-MODE):
- Batches conversations to ~100,000 words per dam addition (67x increase!)
- Bulk Import Mode: Dam capacity multiplied by 100x (150,000w / 200,000t / 2000i)
- Formation auto-trigger disabled during import (no job explosion)
- Progressive formation every 5 batches (crystals appear incrementally)
- Reduces LLM runs by ~500-1000x depending on conversation length
- Example: 1000 conversations → ~3-5 formation runs (instead of 1000s)
- Uses only ~13% of Gemini's 1M token capacity per batch

Progressive Formation Benefits:
- User sees crystals forming every ~3-5 minutes (better UX)
- Smaller formation jobs (~30-50 shards vs 200+ shards)
- Graceful degradation (early batches succeed even if later ones fail)
- No race conditions: each formation gets unique unprocessed shards (atomic)
- Works seamlessly with Redis async worker pool

Temporal Preservation:
- conversation_created_at: When the conversation started (Unix seconds)
- conversation_updated_at: Last update to conversation (Unix seconds)
- earliest_message_time: Timestamp of first message (Unix seconds)
- latest_message_time: Timestamp of last message (Unix seconds)

This temporal metadata allows the AI to maintain temporal relevance and
understand when conversations happened for better context understanding.
"""

import json
import zipfile
import time
import os
import logging
import asyncio
from typing import Dict, Any, List
from pathlib import Path

logger = logging.getLogger(__name__)

async def execute_chatgpt_import(user_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    """
    Execute ChatGPT import job.
    
    This is an ASYNC function (like other executors).
    Processes conversations in batches to avoid overwhelming the dam.
    
    Args:
        user_id: User ID
        payload: {
            gcs_url: str,  # Google Cloud Storage URL (gs://bucket/path)
            filename: str    # Original filename
        }
    
    Returns:
        {
            conversations_imported: int,
            total_conversations: int,
            total_messages: int,
            error_count: int
        }
    """
    from app.convex_toolkit.api.chatgpt_import_convex import update_import_status
    from app.convex_toolkit.convex_response_handler import unwrap_convex_response
    
    gcs_url = payload["gcs_url"]
    filename = payload.get("filename", "unknown.zip")
    job_id = payload.get("job_id")  # Get job ID for status tracking
    
    logger.info(f"[CHATGPT_IMPORT] Starting import for user {user_id}, file: {filename}, job_id: {job_id}")
    
    # Update status: running - initializing
    try:
        await update_import_status(
            user_id=user_id,
            job_id=job_id,
            status="running",
            progress="Initializing import...",
            progress_details={
                "percentComplete": 0,
            }
        )
    except Exception as e:
        logger.warning(f"[CHATGPT_IMPORT] Failed to update status: {e}")
    
    try:
        # 1. Download file from GCS
        from app.services.file_service import file_service
        
        # Update status: downloading
        try:
            await update_import_status(
                user_id=user_id,
                job_id=job_id,
                status="running",
                progress="Downloading file from GCS...",
                progress_details={"percentComplete": 5}
            )
        except Exception as e:
            logger.warning(f"[CHATGPT_IMPORT] Failed to update status: {e}")
        
        # Download file (run blocking I/O in thread pool)
        # Critical for large files (e.g., 45 MB) which can take 10-20 seconds
        try:
            logger.info(f"[CHATGPT_IMPORT] Downloading file from GCS: {gcs_url}")
            file_content = await asyncio.to_thread(file_service.download_file, gcs_url)
            logger.info(f"[CHATGPT_IMPORT] Downloaded {len(file_content)} bytes from GCS")
        except FileNotFoundError as e:
            error_msg = f"File not found in GCS: {gcs_url}"
            logger.error(f"[CHATGPT_IMPORT] {error_msg}", exc_info=True)
            try:
                await update_import_status(
                    user_id=user_id,
                    job_id=job_id,
                    status="failed",
                    progress="File not found in GCS",
                    error=error_msg
                )
            except Exception as status_error:
                logger.warning(f"[CHATGPT_IMPORT] Failed to update error status: {status_error}")
            raise
        except Exception as e:
            error_msg = f"Failed to download file from GCS: {str(e)}"
            logger.error(f"[CHATGPT_IMPORT] {error_msg}", exc_info=True)
            try:
                await update_import_status(
                    user_id=user_id,
                    job_id=job_id,
                    status="failed",
                    progress="Failed to download file from GCS",
                    error=error_msg
                )
            except Exception as status_error:
                logger.warning(f"[CHATGPT_IMPORT] Failed to update error status: {status_error}")
            raise
        
        # Update status: extracting zip
        try:
            await update_import_status(
                user_id=user_id,
                job_id=job_id,
                status="running",
                progress="Extracting conversations from zip file...",
                progress_details={"percentComplete": 10}
            )
        except Exception as e:
            logger.warning(f"[CHATGPT_IMPORT] Failed to update status: {e}")
        
        # 2. Extract and parse conversations.json from zip
        # Run blocking I/O in thread pool (zip extraction can take 5-10 seconds for large files)
        try:
            import time
            extraction_start = time.time()
            logger.info(f"[CHATGPT_IMPORT] ⏱️ Starting zip extraction ({len(file_content)} bytes)...")
            conversations = await asyncio.to_thread(parse_conversations_from_bytes, file_content)
            extraction_duration = time.time() - extraction_start
            total_conversations = len(conversations)
            logger.info(
                f"[CHATGPT_IMPORT] ✅ Zip extraction complete in {extraction_duration:.1f}s: "
                f"Found {total_conversations} conversations for user {user_id}"
            )
        except Exception as e:
            error_msg = f"Failed to extract conversations from zip: {str(e)}"
            logger.error(f"[CHATGPT_IMPORT] {error_msg}", exc_info=True)
            try:
                await update_import_status(
                    user_id=user_id,
                    job_id=job_id,
                    status="failed",
                    progress="Failed to extract conversations from zip",
                    error=error_msg
                )
            except Exception as status_error:
                logger.warning(f"[CHATGPT_IMPORT] Failed to update error status: {status_error}")
            raise
        
        if total_conversations == 0:
            logger.warning(f"[CHATGPT_IMPORT] No conversations found in file for user {user_id}")
            return {
                "conversations_imported": 0,
                "total_conversations": 0,
                "total_messages": 0,
                "error_count": 0
            }
        
        # 2. Process in batches - ULTRA-MEGA-BATCH for Gemini 2.0 Flash (1M token context)
        # Normal dam limits: 1500 words / 2000 tokens / 20 items
        # Bulk import mode (100x multiplier): 150,000 words / 200,000 tokens / 2000 items
        # Strategy: Combine MASSIVE amounts of conversations (~100k words per batch!)
        # Gemini 2.0 Flash can handle 100k+ words (only ~133k tokens, 13% of 1M limit)
        # This allows processing hundreds of conversations in a single LLM call!
        TARGET_WORDS_PER_BATCH = 100000  # Target ~67% of 100x multiplied dam capacity
        
        from app.agents.persona_crystallization.crystal_dam.crystal_dam import add_chat_content
        
        total_added = 0
        total_messages = 0
        error_count = 0
        
        # Pre-flatten all conversations
        flatten_start = time.time()
        logger.info(f"[CHATGPT_IMPORT] ⏱️ Starting flattening of {total_conversations} conversations...")
        
        # Update status: flattening
        try:
            await update_import_status(
                user_id=user_id,
                job_id=job_id,
                status="running",
                progress=f"Flattening {total_conversations} conversations...",
                progress_details={
                    "totalConversations": total_conversations,
                    "processedConversations": 0,
                    "percentComplete": 15,
                }
            )
        except Exception as e:
            logger.warning(f"[CHATGPT_IMPORT] Failed to update status: {e}")
        
        flattened_convs = []
        log_interval = max(100, total_conversations // 10)  # Log every 10% or every 100 convs
        for idx, conv in enumerate(conversations, 1):
            try:
                flattened = flatten_conversation_simple(conv)
                if flattened["content"]:
                    flattened_convs.append(flattened)
                else:
                    logger.debug(f"[CHATGPT_IMPORT] Skipping empty conversation {conv.get('conversation_id', 'unknown')}")
            except Exception as e:
                error_count += 1
                logger.error(f"[CHATGPT_IMPORT] Error flattening conversation: {e}", exc_info=True)
            
            # Log progress periodically
            if idx % log_interval == 0:
                logger.info(f"[CHATGPT_IMPORT] 📊 Flattening progress: {idx}/{total_conversations} ({idx*100//total_conversations}%)")
        
        flatten_duration = time.time() - flatten_start
        logger.info(
            f"[CHATGPT_IMPORT] ✅ Flattening complete in {flatten_duration:.1f}s: "
            f"{len(flattened_convs)} valid conversations, {error_count} errors"
        )
        
        # Calculate total messages for progress tracking
        total_messages_discovered = sum(c.get("message_count", 0) for c in flattened_convs)
        
        # Calculate number of batches
        total_words = sum(len(c["content"].split()) for c in flattened_convs)
        estimated_batches = max(1, (total_words + TARGET_WORDS_PER_BATCH - 1) // TARGET_WORDS_PER_BATCH)
        
        logger.info(
            f"[CHATGPT_IMPORT] Planning {estimated_batches} batches for "
            f"{len(flattened_convs)} conversations ({total_words} words, "
            f"{total_messages_discovered} messages)"
        )
        
        # Update status with planning complete
        try:
            await update_import_status(
                user_id=user_id,
                job_id=job_id,
                status="running",
                progress=f"Processing {len(flattened_convs)} conversations in {estimated_batches} batches...",
                progress_details={
                    "totalConversations": len(flattened_convs),
                    "processedConversations": 0,
                    "totalBatches": estimated_batches,
                    "processedBatches": 0,
                    "totalMessages": total_messages_discovered,
                    "processedMessages": 0,
                    "percentComplete": 10,
                }
            )
        except Exception as e:
            logger.warning(f"[CHATGPT_IMPORT] Failed to update status: {e}")
        
        # Batch conversations to maximize dam capacity
        current_batch = []
        current_batch_words = 0
        batch_num = 0
        
        for flattened in flattened_convs:
            # Estimate words in this conversation
            conv_words = len(flattened["content"].split())
            
            # If adding this would exceed target, flush current batch first
            if current_batch and (current_batch_words + conv_words > TARGET_WORDS_PER_BATCH):
                batch_num += 1
                await _add_combined_batch_to_dam(
                    user_id=user_id,
                    batch=current_batch,
                    batch_num=batch_num,
                    filename=filename
                )
                total_added += len(current_batch)
                total_messages += sum(c["message_count"] for c in current_batch)
                
                # Update progress after each batch
                percent_complete = 10 + int(80 * batch_num / estimated_batches)  # 10-90% range
                try:
                    await update_import_status(
                        user_id=user_id,
                        job_id=job_id,
                        status="running",
                        progress=f"Processing batch {batch_num}/{estimated_batches} ({total_added}/{len(flattened_convs)} conversations)",
                        progress_details={
                            "totalConversations": len(flattened_convs),
                            "processedConversations": total_added,
                            "totalBatches": estimated_batches,
                            "processedBatches": batch_num,
                            "totalMessages": total_messages_discovered,
                            "processedMessages": total_messages,
                            "percentComplete": percent_complete,
                            "currentBatch": batch_num,
                        }
                    )
                except Exception as e:
                    logger.warning(f"[CHATGPT_IMPORT] Failed to update progress: {e}")
                
                # Progressive crystal formation: Trigger every 5 batches
                # This provides incremental user feedback and spreads formation load
                if batch_num % 5 == 0:
                    try:
                        from app.background_jobs.job_triggers import trigger_crystal_formation
                        formation_job_id = await trigger_crystal_formation(
                            user_id=user_id,
                            trigger_source=f"chatgpt_import_batch_{batch_num}"
                        )
                        logger.info(
                            f"[CHATGPT_IMPORT] 🔮 Progressive formation triggered at batch {batch_num}, "
                            f"job_id: {formation_job_id}"
                        )
                    except Exception as e:
                        logger.warning(f"[CHATGPT_IMPORT] Progressive formation failed (non-critical): {e}")
                
                # Reset for next batch
                current_batch = []
                current_batch_words = 0
                
                # Small pause between batches
                await asyncio.sleep(0.2)
            
            # Add to current batch
            current_batch.append(flattened)
            current_batch_words += conv_words
        
        # Flush final batch
        if current_batch:
            batch_num += 1
            await _add_combined_batch_to_dam(
                user_id=user_id,
                batch=current_batch,
                batch_num=batch_num,
                filename=filename
            )
            total_added += len(current_batch)
            total_messages += sum(c["message_count"] for c in current_batch)
            
            # Update progress after final batch
            try:
                await update_import_status(
                    user_id=user_id,
                    job_id=job_id,
                    status="running",
                    progress=f"Finalizing import ({total_added} conversations processed)...",
                    progress_details={
                        "totalConversations": len(flattened_convs),
                        "processedConversations": total_added,
                        "totalBatches": batch_num,
                        "processedBatches": batch_num,
                        "totalMessages": total_messages_discovered,
                        "processedMessages": total_messages,
                        "percentComplete": 90,
                    }
                )
            except Exception as e:
                logger.warning(f"[CHATGPT_IMPORT] Failed to update progress: {e}")
        
        logger.info(
            f"[CHATGPT_IMPORT] 🎉 Completed for user {user_id}: "
            f"{total_added}/{total_conversations} conversations imported in {batch_num} optimized batches, "
            f"{total_messages} messages, {error_count} errors. "
            f"Reduction: {total_conversations} conversations → {batch_num} LLM runs (~{total_conversations/max(batch_num,1):.1f}x speedup)"
        )
        
        # 6. Final crystal formation for any remaining shards
        # Progressive formation runs every 5 batches, this catches the remainder
        # System automatically skips if no unprocessed shards remain
        try:
            from app.background_jobs.job_triggers import trigger_crystal_formation
            
            logger.info(
                f"[CHATGPT_IMPORT] 🔮 Final formation trigger for user {user_id} "
                f"(processed {batch_num} batches with formation every 5)"
            )
            formation_job_id = await trigger_crystal_formation(
                user_id=user_id,
                trigger_source="chatgpt_import_complete"
            )
            
            if formation_job_id:
                logger.info(
                    f"[CHATGPT_IMPORT] ✅ Final formation job {formation_job_id} enqueued for user {user_id}"
                )
            else:
                logger.warning(
                    f"[CHATGPT_IMPORT] ⚠️ Failed to enqueue final formation job for user {user_id}"
                )
        except Exception as e:
            logger.error(
                f"[CHATGPT_IMPORT] ❌ Error triggering final formation: {e}",
                exc_info=True
            )
            # Don't fail the import if formation trigger fails
        
        # 7. Mark import as complete (one-time import tracking)
        if total_added > 0:
            try:
                from app.convex_toolkit.api.chatgpt_import_convex import mark_import_complete
                from app.convex_toolkit.convex_response_handler import unwrap_convex_response
                
                content_stats = {
                    "conversations": total_added,
                    "totalItems": total_added,
                    "messages": total_messages
                }
                
                # Update status: processing (background jobs still running)
                # Import is complete, but shard extraction and formation jobs are processing
                # Note: Frontend now queries background_jobs table directly to see job progress
                await update_import_status(
                    user_id=user_id,
                    job_id=job_id,
                    status="processing",
                    progress=f"Import complete! Processing {total_added} conversations into insights... (Background jobs running)",
                    progress_details={
                        "totalConversations": len(flattened_convs),
                        "processedConversations": total_added,
                        "totalBatches": batch_num,
                        "processedBatches": batch_num,
                        "totalMessages": total_messages_discovered,
                        "processedMessages": total_messages,
                        "percentComplete": 95,  # Not 100% until all processing complete
                        "processingPhase": "shard_extraction",  # Clarify current phase
                    },
                    content_processed=content_stats
                )
                
                # Also mark in migration_tracking table (backward compatibility)
                mark_response = await mark_import_complete(
                    user_id=user_id,
                    content_processed=content_stats
                )
                
                mark_result = unwrap_convex_response(mark_response, context="mark_import_complete")
                if mark_result.success:
                    logger.info(f"[CHATGPT_IMPORT] ✅ Marked as complete (one-time import) for user {user_id}")
                else:
                    logger.warning(f"[CHATGPT_IMPORT] Failed to mark complete: {mark_result.error}")
            except Exception as e:
                logger.error(f"[CHATGPT_IMPORT] Error marking complete: {e}", exc_info=True)
        
        # 8. Cleanup temp file
        try:
            # Delete file from GCS after successful processing
            # Run in thread pool (non-critical, but good practice)
            await asyncio.to_thread(file_service.delete_file, gcs_url)
            logger.info(f"[CHATGPT_IMPORT] Cleaned up GCS file: {gcs_url}")
        except Exception as e:
            logger.warning(f"[CHATGPT_IMPORT] Failed to cleanup temp file: {e}")
        
        return {
            "conversations_imported": total_added,
            "total_conversations": total_conversations,
            "total_messages": total_messages,
            "error_count": error_count
        }
        
    except Exception as e:
        error_msg = str(e)
        logger.error(
            f"[CHATGPT_IMPORT] Fatal error for user {user_id}: {error_msg}",
            exc_info=True
        )
        
        # Update status: failed (for reactive UI)
        try:
            await update_import_status(
                user_id=user_id,
                job_id=job_id,
                status="failed",
                progress="Import failed",
                error=error_msg
            )
        except Exception as status_error:
            logger.warning(f"[CHATGPT_IMPORT] Failed to update error status: {status_error}")
        
        # Try to cleanup temp file even on error
        try:
            # Clean up GCS file on failure
            try:
                await asyncio.to_thread(file_service.delete_file, gcs_url)
                logger.info(f"[CHATGPT_IMPORT] Cleaned up GCS file after failure: {gcs_url}")
            except Exception as cleanup_error:
                logger.warning(f"[CHATGPT_IMPORT] Failed to cleanup GCS file: {cleanup_error}")
        except Exception:
            # Suppress all cleanup errors (shouldn't happen, but defensive)
            pass
        
        raise


async def _add_combined_batch_to_dam(
    user_id: str,
    batch: List[Dict[str, Any]],
    batch_num: int,
    filename: str
) -> bool:
    """
    Combine multiple conversations and add to dam as single chunk.
    
    This maximizes dam capacity usage and reduces LLM processing runs.
    
    Args:
        user_id: User ID
        batch: List of flattened conversations
        batch_num: Batch number for logging
        filename: Original filename for metadata
        
    Returns:
        True if successful
    """
    from app.agents.persona_crystallization.crystal_dam.crystal_dam import add_chat_content
    
    try:
        # Combine all conversations with clear separators
        combined_parts = []
        all_conv_ids = []
        total_words = 0
        
        for conv in batch:
            combined_parts.append(f"=== {conv['title']} ===")
            combined_parts.append(conv['content'])
            combined_parts.append("")  # Blank line separator
            all_conv_ids.append(conv['conversation_id'])
            total_words += len(conv['content'].split())
        
        combined_content = "\n".join(combined_parts)
        
        # Build comprehensive metadata
        metadata = {
            "source": "chatgpt_import",
            "batch_size": len(batch),
            "conversation_ids": all_conv_ids,
            "total_messages": sum(c["message_count"] for c in batch),
            "import_timestamp": time.time(),
            "original_filename": filename,
            "combined_batch": True,
            # Temporal range across all conversations in batch
            "earliest_created": min((c.get("conversation_created_at") or float('inf')) for c in batch),
            "latest_updated": max((c.get("conversation_updated_at") or 0) for c in batch),
        }
        
        logger.info(
            f"[CHATGPT_IMPORT] 📦 Batch {batch_num}: Adding {len(batch)} conversations "
            f"(~{total_words} words) to dam for user {user_id} [BULK_IMPORT_MODE:100x, Formation Auto-Trigger Disabled]"
        )
        
        # Add combined batch to dam with BULK IMPORT MODE
        # This enables 100x higher thresholds (150,000w/200,000t/2000i) to reduce LLM calls
        # Formation auto-trigger is disabled to prevent job explosion during import
        # Uses only ~13% of Gemini 2.0 Flash's 1M token capacity per batch
        success = await add_chat_content(
            user_id=user_id,
            content=combined_content,
            conversation_id=f"chatgpt_batch_{batch_num}",
            metadata=metadata,
            bulk_import_mode=True  # 🚀 Special bypass for high-volume imports
        )
        
        if success:
            logger.info(
                f"[CHATGPT_IMPORT] ✅ Batch {batch_num}: Successfully added to dam "
                f"({len(batch)} conversations)"
            )
        else:
            logger.warning(
                f"[CHATGPT_IMPORT] ⚠️ Batch {batch_num}: Failed to add to dam"
            )
        
        return success
        
    except Exception as e:
        logger.error(
            f"[CHATGPT_IMPORT] ❌ Batch {batch_num}: Error adding to dam: {e}",
            exc_info=True
        )
        return False


def parse_conversations_from_bytes(file_content: bytes) -> List[Dict]:
    """
    Parse conversations.json from zip file bytes using streaming JSON parser.
    
    Uses ijson for streaming JSON parsing to handle large files efficiently:
    - Memory-efficient (doesn't load entire JSON at once)
    - Progress logging during parse
    - Faster for large files (100MB+ JSON)
    
    Args:
        file_content: Zip file content as bytes
    
    Returns:
        List of conversation dictionaries
    """
    logger.info(f"[CHATGPT_IMPORT] Parsing zip file from bytes ({len(file_content)} bytes)")
    
    import io
    try:
        import ijson
        use_streaming = True
        logger.info(f"[CHATGPT_IMPORT] Using streaming JSON parser (ijson)")
    except ImportError:
        use_streaming = False
        logger.warning(f"[CHATGPT_IMPORT] ijson not available, using standard json.load (slower for large files)")
    
    with zipfile.ZipFile(io.BytesIO(file_content), 'r') as z:
        # Find conversations.json (should be at root)
        if 'conversations.json' not in z.namelist():
            raise ValueError("conversations.json not found in zip file")
        
        # Get uncompressed size for progress estimation
        json_info = z.getinfo('conversations.json')
        uncompressed_size_mb = json_info.file_size / (1024 * 1024)
        logger.info(
            f"[CHATGPT_IMPORT] Found conversations.json in zip "
            f"(compressed: {json_info.compress_size / (1024*1024):.1f}MB, "
            f"uncompressed: {uncompressed_size_mb:.1f}MB)"
        )
        
        with z.open('conversations.json') as f:
            if use_streaming:
                # Stream parse JSON array - memory efficient for large files
                import psutil
                import os
                process = psutil.Process(os.getpid())
                mem_before_mb = process.memory_info().rss / (1024 * 1024)
                logger.info(
                    f"[CHATGPT_IMPORT] Streaming JSON parse started... "
                    f"(current memory: {mem_before_mb:.1f}MB)"
                )
                
                conversations = []
                parse_start = time.time()
                
                try:
                    # Parse array items one by one with error handling
                    parser = ijson.items(f, 'item')
                    for idx, conv in enumerate(parser, 1):
                        conversations.append(conv)
                        
                        # Log progress every 50 conversations for better feedback
                        if idx % 50 == 0:
                            elapsed = time.time() - parse_start
                            rate = idx / elapsed if elapsed > 0 else 0
                            logger.info(
                                f"[CHATGPT_IMPORT] 📊 Parsed {idx} conversations "
                                f"({rate:.1f} convs/sec, {elapsed:.1f}s elapsed)"
                            )
                    
                    mem_after_mb = process.memory_info().rss / (1024 * 1024)
                    mem_used_mb = mem_after_mb - mem_before_mb
                    parse_duration = time.time() - parse_start
                    logger.info(
                        f"[CHATGPT_IMPORT] ✅ Streaming JSON parse complete: "
                        f"{len(conversations)} conversations in {parse_duration:.1f}s "
                        f"(memory used: {mem_used_mb:.1f}MB, total: {mem_after_mb:.1f}MB)"
                    )
                    
                except ijson.JSONError as e:
                    raise ValueError(f"Malformed JSON in conversations.json: {str(e)}")
                except Exception as e:
                    raise ValueError(f"Failed to parse JSON: {str(e)}")
            else:
                # Fallback to standard json.load (slower for large files)
                logger.info(f"[CHATGPT_IMPORT] Loading JSON (this may take 5-10 minutes for large files)...")
                conversations = json.load(f)
                logger.info(f"[CHATGPT_IMPORT] ✅ JSON loaded: {len(conversations)} conversations")
            
            if not isinstance(conversations, list):
                raise ValueError("conversations.json is not a list")
            
            return conversations


def flatten_conversation_simple(conv: Dict) -> Dict[str, Any]:
    """
    Flatten conversation to simple chronological format.
    
    Simple approach (no complex tree traversal):
    1. Iterate through all nodes in mapping
    2. Extract messages with role "user" or "assistant"
    3. Sort by timestamp
    4. Format as "[role]: content"
    5. Combine into single string
    
    Includes BOTH user AND assistant messages for full context
    (like in-platform chats).
    
    Args:
        conv: Raw conversation dict from ChatGPT export
    
    Returns:
        {
            "conversation_id": str,
            "title": str,
            "content": str,  # Formatted conversation
            "model": str,
            "message_count": int
        }
    """
    conversation_id = conv.get("conversation_id", "unknown")
    title = conv.get("title", "Untitled Conversation")
    model = conv.get("default_model_slug", "unknown")
    mapping = conv.get("mapping", {})
    
    messages = []
    
    # Extract all messages (simple iteration, no tree traversal)
    for node_id, node in mapping.items():
        message = node.get("message")
        if not message or not message.get("content"):
            continue
        
        author = message.get("author", {})
        role = author.get("role", "unknown")
        
        # Only include user and assistant messages
        if role not in ["user", "assistant"]:
            continue
        
        # Extract message text from parts
        content = message.get("content", {})
        parts = content.get("parts", [])
        
        if not parts:
            continue
        
        # Combine all parts into single text
        text = " ".join(str(p) for p in parts if p).strip()
        
        # Basic length filter
        if not text or len(text) < 20:
            continue
        
        timestamp = message.get("create_time", 0)
        
        messages.append({
            "role": role,
            "text": text,
            "timestamp": timestamp
        })
    
    # Sort by timestamp (chronological order)
    messages.sort(key=lambda m: m["timestamp"])
    
    # Extract temporal information from conversation and messages
    conv_created_at = conv.get("create_time")  # Unix timestamp (seconds)
    conv_updated_at = conv.get("update_time")  # Unix timestamp (seconds)
    
    if not messages:
        logger.debug(f"[CHATGPT_IMPORT] No messages found in conversation {conversation_id}")
        return {
            "conversation_id": conversation_id,
            "title": title,
            "content": "",
            "model": model,
            "message_count": 0,
            "conversation_created_at": conv_created_at,
            "conversation_updated_at": conv_updated_at,
            "earliest_message_time": None,
            "latest_message_time": None
        }
    
    # Get temporal bounds from messages
    earliest_message_time = messages[0]["timestamp"] if messages else None
    latest_message_time = messages[-1]["timestamp"] if messages else None
    
    # Format like in-platform chats: [role]: message
    formatted = []
    for msg in messages:
        formatted.append(f"[{msg['role']}]: {msg['text']}")
    
    # Combine with title for context
    full_content = f"Conversation: {title}\n\n" + "\n\n".join(formatted)
    
    logger.debug(
        f"[CHATGPT_IMPORT] Flattened conversation {conversation_id}: "
        f"{len(messages)} messages, created: {conv_created_at}"
    )
    
    return {
        "conversation_id": conversation_id,
        "title": title,
        "content": full_content,
        "model": model,
        "message_count": len(messages),
        "conversation_created_at": conv_created_at,
        "conversation_updated_at": conv_updated_at,
        "earliest_message_time": earliest_message_time,
        "latest_message_time": latest_message_time
    }

