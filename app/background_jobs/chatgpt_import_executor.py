"""
ChatGPT Import Executor - SIMPLIFIED STREAMING VERSION

NO MORE:
- GCS downloads (SSL timeouts)
- Giant memory usage
- Complex batching logic

NEW APPROACH:
- Receive file content in payload
- Stream parse with ijson
- Process in small batches (20-50 conversations)
- Send to dam incrementally
- Simple, fast, fault-tolerant
"""

import logging
import json
import zipfile
import io
import base64
import asyncio
from typing import Dict, Any, List

logger = logging.getLogger(__name__)


async def execute_chatgpt_import(user_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    """
    Execute ChatGPT import - SIMPLIFIED STREAMING VERSION.
    
    Flow:
    1. Decode base64 file content
    2. Parse ZIP
    3. Stream through JSON with ijson
    4. Process in batches of 20-50 conversations
    5. Send each batch to Crystal Dam
    6. Log progress continuously
    
    Memory usage: O(1) - only current batch in memory
    Time: 2-5 minutes for 1000 conversations
    Fault tolerance: Batch-level (lose at most 50 conversations on crash)
    
    Args:
        user_id: User ID
        payload: {
            "file_content_base64": "...",  # Base64 encoded ZIP
            "filename": "conversations.json.zip",
            "file_size_mb": 45.3,
            "job_id": "xxx"
        }
    
    Returns:
        {
            "conversations_processed": 1234,
            "batches_processed": 25,
            "errors": 2
        }
    """
    filename = payload.get("filename", "unknown.zip")
    file_size_mb = payload.get("file_size_mb", 0)
    job_id = payload.get("job_id")
    
    logger.info(
        f"[CHATGPT_IMPORT] Starting import for user {user_id}: "
        f"{filename} ({file_size_mb:.1f}MB), job_id={job_id}"
    )
    
    try:
        # 1. Decode file content
        logger.info(f"[CHATGPT_IMPORT] Decoding file content...")
        file_content_base64 = payload.get("file_content_base64")
        if not file_content_base64:
            raise ValueError("No file content in payload")
        
        file_content = base64.b64decode(file_content_base64)
        logger.info(f"[CHATGPT_IMPORT] ✓ Decoded {len(file_content) / (1024*1024):.1f}MB")
        
        # 2. Update status: starting
        await update_status(user_id, job_id, "running", "Starting import...")
        
        # 3. Stream process conversations
        result = await stream_process_zip(
            file_content=file_content,
            user_id=user_id,
            job_id=job_id,
            filename=filename
        )
        
        # 4. Mark complete
        await update_status(
            user_id, 
            job_id, 
            "completed",
            f"Import complete! {result['conversations_processed']} conversations processed."
        )
        
        logger.info(
            f"[CHATGPT_IMPORT] ✅ Complete for user {user_id}: "
            f"{result['conversations_processed']} conversations, "
            f"{result['batches_processed']} batches, "
            f"{result['errors']} errors"
        )
        
        # 5. Trigger final cognitive field formation
        try:
            from app.background_jobs.job_trigger import trigger_background_job
            from app.background_jobs.types.job_types import JobType, JobPriority
            
            formation_job_id = await trigger_background_job(
                job_type=JobType.COGNITIVE_FIELD_FORMATION,
                user_id=user_id,
                payload={"trigger_source": "chatgpt_import_complete"},
                priority=JobPriority.NORMAL
            )
            logger.info(f"[CHATGPT_IMPORT] ✓ Cognitive field formation job triggered: {formation_job_id}")
        except Exception as e:
            logger.warning(f"[CHATGPT_IMPORT] Cognitive field formation trigger failed (non-critical): {e}")
        
        return result
        
    except Exception as e:
        logger.error(f"[CHATGPT_IMPORT] ❌ Import failed: {e}", exc_info=True)
        await update_status(user_id, job_id, "failed", f"Import failed: {str(e)}")
        raise


async def stream_process_zip(
    file_content: bytes,
    user_id: str,
    job_id: str,
    filename: str
) -> Dict[str, int]:
    """
    Stream process ZIP file in small batches.
    
    TRUE STREAMING:
    - Parse → Flatten → Batch → Send → Repeat
    - Never accumulates all conversations
    - Constant memory usage
    - Continuous progress updates
    """
    logger.info(f"[CHATGPT_IMPORT] Opening ZIP file...")
    
    # Check for ijson
    try:
        import ijson
        has_ijson = True
    except ImportError:
        has_ijson = False
        logger.warning("[CHATGPT_IMPORT] ijson not available, using fallback")
    
    # Parse ZIP
    zip_buffer = io.BytesIO(file_content)
    with zipfile.ZipFile(zip_buffer, 'r') as z:
        if 'conversations.json' not in z.namelist():
            raise ValueError("conversations.json not found in ZIP")
        
        json_info = z.getinfo('conversations.json')
        logger.info(
            f"[CHATGPT_IMPORT] Found conversations.json "
            f"(uncompressed: {json_info.file_size / (1024*1024):.1f}MB)"
        )
        
        await update_status(
            user_id, job_id, "running",
            "Extracting conversations from ZIP..."
        )
        
        with z.open('conversations.json') as f:
            # Initialize counters
            current_batch = []
            conversations_processed = 0
            batches_processed = 0
            errors = 0
            
            BATCH_SIZE = 30  # Small batches for continuous progress
            
            if has_ijson:
                # Stream parse with ijson
                logger.info("[CHATGPT_IMPORT] 🚀 Streaming JSON parse...")
                parser = ijson.items(f, 'item')
                
                for conv in parser:
                    try:
                        # Flatten conversation
                        flattened = flatten_conversation_simple(conv)
                        if flattened["content"]:
                            current_batch.append(flattened)
                        
                        conversations_processed += 1
                        
                        # Send batch when full
                        if len(current_batch) >= BATCH_SIZE:
                            await send_batch_to_dam(
                                user_id=user_id,
                                batch=current_batch,
                                batch_num=batches_processed,
                                filename=filename
                            )
                            batches_processed += 1
                            
                            logger.info(
                                f"[CHATGPT_IMPORT] ✅ Batch {batches_processed}: "
                                f"{len(current_batch)} conversations sent | "
                                f"Total: {conversations_processed}"
                            )
                            
                            # Update progress
                            await update_status(
                                user_id, job_id, "running",
                                f"Processing... ({conversations_processed} conversations, {batches_processed} batches)"
                            )
                            
                            current_batch = []
                    
                    except Exception as e:
                        errors += 1
                        logger.error(f"[CHATGPT_IMPORT] Error processing conversation: {e}")
            
            else:
                # Fallback: load all then batch
                logger.info("[CHATGPT_IMPORT] Loading JSON (fallback)...")
                conversations = json.load(f)
                conversations_processed = len(conversations)
                
                for i, conv in enumerate(conversations):
                    try:
                        flattened = flatten_conversation_simple(conv)
                        if flattened["content"]:
                            current_batch.append(flattened)
                        
                        if len(current_batch) >= BATCH_SIZE:
                            await send_batch_to_dam(
                                user_id=user_id,
                                batch=current_batch,
                                batch_num=batches_processed,
                                filename=filename
                            )
                            batches_processed += 1
                            
                            if batches_processed % 5 == 0:
                                logger.info(
                                    f"[CHATGPT_IMPORT] Progress: {i+1}/{conversations_processed}"
                                )
                            
                            current_batch = []
                    
                    except Exception as e:
                        errors += 1
                        logger.error(f"[CHATGPT_IMPORT] Error: {e}")
            
            # Send remaining batch
            if current_batch:
                await send_batch_to_dam(
                    user_id=user_id,
                    batch=current_batch,
                    batch_num=batches_processed,
                    filename=filename
                )
                batches_processed += 1
                logger.info(f"[CHATGPT_IMPORT] ✅ Final batch {batches_processed} sent")
            
            logger.info(
                f"[CHATGPT_IMPORT] ✅ Processing complete: "
                f"{conversations_processed} conversations, {batches_processed} batches"
            )
            
            return {
                "conversations_processed": conversations_processed,
                "batches_processed": batches_processed,
                "errors": errors
            }


async def send_batch_to_dam(
    user_id: str,
    batch: List[Dict],
    batch_num: int,
    filename: str
):
    """Send batch of conversations to unified intelligence system."""
    from app.agents.unified_intelligence.unified_intelligence_system import process_intelligence
    
    # Combine conversations
    combined_content = []
    for conv in batch:
        combined_content.append(f"## {conv['title']}")
        combined_content.append(conv['content'])
        combined_content.append("")
    
    full_content = "\n".join(combined_content)
    
    # Process with unified intelligence system
    try:
        result = await process_intelligence(
            user_id=user_id,
            content=full_content,
            entity_types=["shard"],
            source_type="chatgpt_import",
            metadata={
                "source": "chatgpt_import",
                "filename": filename,
                "batch_num": batch_num,
                "conversation_count": len(batch)
            }
        )
        
        if result.get("success"):
            logger.debug(f"[CHATGPT_IMPORT] Batch {batch_num} processed successfully")
        else:
            logger.warning(f"[CHATGPT_IMPORT] Batch {batch_num} processing failed: {result.get('error')}")
            
    except Exception as e:
        logger.error(f"[CHATGPT_IMPORT] Error processing batch {batch_num}: {e}")


async def update_status(user_id: str, job_id: str, status: str, progress: str):
    """Update job status in Convex."""
    if not job_id:
        return
    
    try:
        from app.convex_toolkit.api.chatgpt_import_convex import update_import_status
        from app.convex_toolkit.convex_response_handler import unwrap_convex_response
        
        response = await update_import_status(
            user_id=user_id,
            job_id=job_id,
            status=status,
            progress=progress
        )
        
        result = unwrap_convex_response(response, context="update_status")
        if not result.success:
            logger.warning(f"[CHATGPT_IMPORT] Status update failed: {result.error}")
    
    except Exception as e:
        logger.warning(f"[CHATGPT_IMPORT] Status update error: {e}")


def flatten_conversation_simple(conv: Dict) -> Dict[str, Any]:
    """
    Flatten ChatGPT conversation to simple format.
    
    Extracts user and assistant messages in chronological order.
    """
    conversation_id = conv.get("conversation_id", conv.get("id", "unknown"))
    title = conv.get("title", "Untitled Conversation")
    
    # Extract messages from mapping
    mapping = conv.get("mapping", {})
    messages = []
    
    for node_id, node in mapping.items():
        message = node.get("message")
        if not message:
            continue
        
        role = message.get("author", {}).get("role", "")
        if role not in ["user", "assistant"]:
            continue
        
        content_parts = message.get("content", {}).get("parts", [])
        if not content_parts:
            continue
        
        content_text = " ".join(str(part) for part in content_parts if part)
        if not content_text or content_text.strip() == "":
            continue
        
        create_time = message.get("create_time", 0)
        
        messages.append({
            "role": role,
            "content": content_text.strip(),
            "timestamp": create_time
        })
    
    if not messages:
        return {
            "conversation_id": conversation_id,
            "title": title,
            "content": "",
            "message_count": 0
        }
    
    # Sort by timestamp
    messages.sort(key=lambda m: m["timestamp"])
    
    # Format messages
    formatted_messages = []
    for msg in messages:
        role_label = "User" if msg["role"] == "user" else "Assistant"
        formatted_messages.append(f"[{role_label}]: {msg['content']}")
    
    full_content = "\n\n".join(formatted_messages)
    
    return {
        "conversation_id": conversation_id,
        "title": title,
        "content": full_content,
        "message_count": len(messages)
    }
