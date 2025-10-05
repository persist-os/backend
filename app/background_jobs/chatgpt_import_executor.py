"""
ChatGPT Import Executor - Process ChatGPT conversation exports.

Simple approach:
1. Unzip conversations.json
2. Parse JSON
3. Flatten conversations (simple timestamp sort, not complex tree traversal)
4. Add to Crystal Dam in batches to avoid overload
5. Include BOTH user and assistant messages (full context like in-platform chats)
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
            file_path: str,  # Path to uploaded .zip file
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
    file_path = payload["file_path"]
    filename = payload.get("filename", "unknown.zip")
    
    logger.info(f"[CHATGPT_IMPORT] Starting import for user {user_id}, file: {filename}")
    
    try:
        # 1. Unzip and parse conversations.json
        conversations = parse_conversations_json(file_path)
        total_conversations = len(conversations)
        logger.info(f"[CHATGPT_IMPORT] Found {total_conversations} conversations for user {user_id}")
        
        if total_conversations == 0:
            logger.warning(f"[CHATGPT_IMPORT] No conversations found in file for user {user_id}")
            return {
                "conversations_imported": 0,
                "total_conversations": 0,
                "total_messages": 0,
                "error_count": 0
            }
        
        # 2. Process in batches (CRITICAL: Don't overwhelm dam!)
        BATCH_SIZE = 10  # Process 10 conversations at a time
        total_added = 0
        total_messages = 0
        error_count = 0
        
        for i in range(0, len(conversations), BATCH_SIZE):
            batch = conversations[i:i + BATCH_SIZE]
            batch_num = (i // BATCH_SIZE) + 1
            total_batches = (len(conversations) + BATCH_SIZE - 1) // BATCH_SIZE
            
            logger.info(
                f"[CHATGPT_IMPORT] Processing batch {batch_num}/{total_batches} "
                f"for user {user_id}"
            )
            
            for conv in batch:
                try:
                    # 3. Flatten conversation (simple approach)
                    flattened = flatten_conversation_simple(conv)
                    
                    if not flattened["content"]:
                        logger.debug(
                            f"[CHATGPT_IMPORT] Skipping empty conversation "
                            f"{conv.get('conversation_id', 'unknown')}"
                        )
                        continue
                    
                    # 4. Add to dam (like migration.py does)
                    from app.agents.persona_crystallization.crystal_dam.crystal_dam import add_chat_content
                    
                    success = await add_chat_content(
                        user_id=user_id,
                        content=flattened["content"],
                        conversation_id=flattened["conversation_id"],
                        metadata={
                            "source": "chatgpt_import",
                            "title": flattened["title"],
                            "model": flattened.get("model"),
                            "message_count": flattened.get("message_count", 0),
                            "import_timestamp": time.time(),
                            "original_filename": filename
                        }
                    )
                    
                    if success:
                        total_added += 1
                        total_messages += flattened.get("message_count", 0)
                        logger.debug(
                            f"[CHATGPT_IMPORT] Added conversation {flattened['conversation_id']} "
                            f"({flattened['message_count']} messages)"
                        )
                    else:
                        error_count += 1
                        logger.warning(
                            f"[CHATGPT_IMPORT] Failed to add conversation "
                            f"{flattened['conversation_id']}"
                        )
                        
                except Exception as e:
                    error_count += 1
                    logger.error(
                        f"[CHATGPT_IMPORT] Error processing conversation: {e}",
                        exc_info=True
                    )
            
            # 5. CRITICAL: Pause between batches to let dam process
            if i + BATCH_SIZE < len(conversations):
                logger.debug(
                    f"[CHATGPT_IMPORT] Pausing 0.5s between batches for user {user_id}"
                )
                await asyncio.sleep(0.5)
        
        logger.info(
            f"[CHATGPT_IMPORT] Completed for user {user_id}: "
            f"{total_added}/{total_conversations} conversations imported, "
            f"{total_messages} messages, {error_count} errors"
        )
        
        # 6. Cleanup temp file
        try:
            os.remove(file_path)
            logger.debug(f"[CHATGPT_IMPORT] Cleaned up temp file: {file_path}")
        except Exception as e:
            logger.warning(f"[CHATGPT_IMPORT] Failed to cleanup temp file: {e}")
        
        return {
            "conversations_imported": total_added,
            "total_conversations": total_conversations,
            "total_messages": total_messages,
            "error_count": error_count
        }
        
    except Exception as e:
        logger.error(
            f"[CHATGPT_IMPORT] Fatal error for user {user_id}: {e}",
            exc_info=True
        )
        
        # Try to cleanup temp file even on error
        try:
            if os.path.exists(file_path):
                os.remove(file_path)
        except:
            pass
        
        raise


def parse_conversations_json(file_path: str) -> List[Dict]:
    """
    Unzip and parse conversations.json from ChatGPT export.
    
    Args:
        file_path: Path to .zip file
    
    Returns:
        List of conversation dicts
    """
    logger.debug(f"[CHATGPT_IMPORT] Parsing zip file: {file_path}")
    
    with zipfile.ZipFile(file_path, 'r') as z:
        # Find conversations.json (should be at root)
        if 'conversations.json' not in z.namelist():
            raise ValueError("conversations.json not found in zip file")
        
        with z.open('conversations.json') as f:
            conversations = json.load(f)
            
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
    
    if not messages:
        logger.debug(f"[CHATGPT_IMPORT] No messages found in conversation {conversation_id}")
        return {
            "conversation_id": conversation_id,
            "title": title,
            "content": "",
            "model": model,
            "message_count": 0
        }
    
    # Format like in-platform chats: [role]: message
    formatted = []
    for msg in messages:
        formatted.append(f"[{msg['role']}]: {msg['text']}")
    
    # Combine with title for context
    full_content = f"Conversation: {title}\n\n" + "\n\n".join(formatted)
    
    logger.debug(
        f"[CHATGPT_IMPORT] Flattened conversation {conversation_id}: "
        f"{len(messages)} messages"
    )
    
    return {
        "conversation_id": conversation_id,
        "title": title,
        "content": full_content,
        "model": model,
        "message_count": len(messages)
    }

