"""
Crystal Dam Wrapper Module

This module provides a clean, well-documented interface to the Crystal Dam service.
The Crystal Dam accumulates user content and processes it in batches for shard generation.

The dam operates on multiple triggers (whichever is hit first):
1. Token threshold: Process when reaching TOKEN_DAM_CAP tokens (default: 2000)
2. Word threshold: Process when reaching max_words (default: 1500)
3. Item threshold: Process when reaching max_items (default: 20, safety fallback)

All operations are thread-safe and user-specific, with automatic cleanup and error handling.
"""

import asyncio
import logging
from typing import Dict, List, Optional, Union
from app.agents.persona_crystallization.crystal_dam.crystal_dam_service import crystal_dam, normalize_user_id
from app.models.crystal_dam_models import ContentSource
from app.utility.log_sanitizer import sanitize_user_id_for_log

logger = logging.getLogger(__name__)


async def add_content(
    user_id: Union[str, Dict],
    content: str,
    source: Union[ContentSource, str],
    source_id: Optional[str] = None,
    metadata: Optional[Dict] = None,
    # Context parameters
    project_id: Optional[str] = None,
    widget_id: Optional[str] = None,
    conversation_id: Optional[str] = None,
    # Bulk import mode for high-volume processing
    bulk_import_mode: bool = False
) -> bool:
    """
    Add content to the crystal dam for a specific user.
    
    The dam accumulates content until it reaches a trigger threshold (tokens, words, 
    or items), then automatically processes the batch to generate persona shards.
    
    Args:
        user_id (str): Unique identifier for the user
        content (str): The content to add to the dam. Must be at least 50 characters.
        source (Union[ContentSource, str]): Source type of the content.
            Can be 'chat', 'note', or 'conversation'
        source_id (Optional[str]): Optional identifier for the specific source
            (e.g., conversation_id, note_id). Defaults to None.
        metadata (Optional[Dict]): Additional metadata to store with the content.
            Defaults to None.
        project_id (Optional[str]): Project context. Defaults to None.
        widget_id (Optional[str]): Widget context. Defaults to None.
        conversation_id (Optional[str]): Conversation context. Defaults to None.
        bulk_import_mode (bool): If True, use higher thresholds for bulk imports (ChatGPT, etc.).
            Defaults to False.
    
    Returns:
        bool: True if content was successfully added, False if rejected
            (e.g., content too short or empty)
    
    Raises:
        ValueError: If source is not a valid ContentSource value
        Exception: If there's an error during the add operation
    
    Example:
        >>> success = await add_content(
        ...     user_id="user123",
        ...     content="I love working on machine learning projects...",
        ...     source="chat",
        ...     source_id="conv_456",
        ...     metadata={"sentiment": "positive"},
        ...     project_id="proj_789"
        ... )
        >>> print(f"Content added: {success}")
    """
    try:
        # Convert string source to ContentSource enum if needed
        if isinstance(source, str):
            try:
                source = ContentSource(source.lower())
            except ValueError:
                raise ValueError(f"Invalid source '{source}'. Must be one of: {[s.value for s in ContentSource]}")
        
        # Normalize user_id to ensure it's a string
        normalized_user_id = normalize_user_id(user_id)
        
        return await crystal_dam.add_content(
            user_id=normalized_user_id,
            content=content,
            source=source,
            source_id=source_id,
            metadata=metadata,
            project_id=project_id,
            widget_id=widget_id,
            conversation_id=conversation_id,
            bulk_import_mode=bulk_import_mode
        )
    except Exception as e:
        user_hash = sanitize_user_id_for_log(str(user_id)) if user_id else "unknown"
        logger.error(f"Error adding content for user {user_hash}: {str(e)}")
        raise


async def force_process_user(user_id: Union[str, Dict]) -> bool:
    """
    Manually trigger processing for a user's crystal dam.
    
    This bypasses the normal trigger thresholds to immediately process
    all accumulated content in the user's dam. Useful for testing or when
    immediate processing is needed.
    
    Args:
        user_id (str): Unique identifier for the user whose dam to process
    
    Returns:
        bool: True if content was processed, False if dam was empty
    
    Raises:
        Exception: If there's an error during processing
    
    Example:
        >>> processed = await force_process_user("user123")
        >>> if processed:
        ...     print("User's dam was processed successfully")
        ... else:
        ...     print("User's dam was empty")
    """
    try:
        # Normalize user_id to ensure it's a string
        normalized_user_id = normalize_user_id(user_id)
        return await crystal_dam.force_process_user(normalized_user_id)
    except Exception as e:
        user_hash = sanitize_user_id_for_log(str(user_id)) if user_id else "unknown"
        logger.error(f"Error force processing user {user_hash}: {str(e)}")
        raise


async def get_dam_status(user_id: Union[str, Dict]) -> Dict:
    """
    Get the current status of a user's crystal dam from Redis.
    
    Provides information about the dam's current state including size,
    token/word counts and processing state.
    
    Args:
        user_id (str): Unique identifier for the user
    
    Returns:
        Dict: Status information containing:
            - user_id (str): The user ID
            - dam_size (int): Number of items currently in the dam
            - total_tokens (int): Total estimated tokens in the dam
            - total_words (int): Total words in the dam
            - token_progress (str): Progress towards token threshold
            - word_progress (str): Progress towards word threshold
            - oldest_content_age (Optional[float]): Age of oldest content in seconds
            - processing (bool): Whether the dam is currently being processed
    
    Example:
        >>> status = await get_dam_status("user123")
        >>> print(f"Dam has {status['dam_size']} items")
        >>> if status['processing']:
        ...     print("Dam is being processed")
    """
    try:
        # Normalize user_id to ensure it's a string
        normalized_user_id = normalize_user_id(user_id)
        return await crystal_dam.get_dam_status(normalized_user_id)
    except Exception as e:
        user_hash = sanitize_user_id_for_log(str(user_id)) if user_id else "unknown"
        logger.error(f"Error getting dam status for user {user_hash}: {str(e)}")
        raise


async def get_system_stats() -> Dict:
    """
    Get overall system statistics for the crystal dam service.
    
    Provides aggregate information about the entire crystal dam system
    including total operations, active dams, and configuration.
    
    Returns:
        Dict: System statistics containing:
            - total_added (int): Total content items added across all users
            - total_processed (int): Total content items processed
            - total_tokens_processed (int): Total tokens processed
            - total_words_processed (int): Total words processed
            - total_batches (int): Total batches processed
            - active_dams (int): Number of users with non-empty dams
            - storage_backend (str): Storage backend being used (Redis)
            - config (Dict): Current configuration settings
    
    Example:
        >>> stats = await get_system_stats()
        >>> print(f"Total items processed: {stats['total_processed']}")
        >>> print(f"Active dams: {stats['active_dams']}")
    """
    try:
        return await crystal_dam.get_system_stats()
    except Exception as e:
        logger.error(f"Error getting system stats: {str(e)}")
        raise


async def clear_user_dam(user_id: Union[str, Dict]) -> Dict:
    """
    Clear all content from a user's crystal dam in Redis.
    
    Removes all accumulated content for the user.
    This is useful for cleanup or when a user wants to reset their dam.
    
    Args:
        user_id (str): Unique identifier for the user
    
    Returns:
        Dict: Information about what was cleared containing:
            - items_cleared (int): Number of items that were cleared
            - tokens_cleared (int): Number of tokens that were cleared
            - words_cleared (int): Number of words that were cleared
    
    Example:
        >>> result = await clear_user_dam("user123")
        >>> print(f"Cleared {result['items_cleared']} items, {result['tokens_cleared']} tokens")
    """
    try:
        # Normalize user_id to ensure it's a string
        normalized_user_id = normalize_user_id(user_id)
        return await crystal_dam.clear_user_dam(normalized_user_id)
    except Exception as e:
        user_hash = sanitize_user_id_for_log(str(user_id)) if user_id else "unknown"
        logger.error(f"Error clearing dam for user {user_hash}: {str(e)}")
        raise


def get_dam_config() -> Dict:
    """
    Get the current configuration of the crystal dam service.
    
    Returns the configuration parameters that control dam behavior
    including thresholds and limits.
    
    Returns:
        Dict: Configuration settings containing:
            - max_tokens (int): Maximum tokens before token trigger (default: 2000, from TOKEN_DAM_CAP)
            - max_words (int): Maximum words before word trigger (default: 1500)
            - max_items (int): Maximum items before safety trigger (default: 20)
            - min_content_length (int): Minimum content length to accept (default: 50)
    
    Example:
        >>> import asyncio
        >>> config = asyncio.run(get_dam_config())
        >>> print(f"Max tokens: {config['max_tokens']}")
        >>> print(f"Max words: {config['max_words']}")
        >>> print(f"Min content length: {config['min_content_length']} chars")
    """
    try:
        import asyncio
        stats = asyncio.run(crystal_dam.get_system_stats())
        return stats.get('config', {})
    except Exception as e:
        logger.error(f"Error getting dam config: {str(e)}")
        raise


# Convenience functions for common operations

async def add_chat_content(
    user_id: Union[str, Dict],
    content: str,
    conversation_id: Optional[str] = None,
    metadata: Optional[Dict] = None,
    # Context parameters
    project_id: Optional[str] = None,
    widget_id: Optional[str] = None,
    # Bulk import mode for high-volume processing
    bulk_import_mode: bool = False
) -> bool:
    """
    Convenience function to add chat content to the crystal dam.
    
    Args:
        user_id (str): Unique identifier for the user
        content (str): The chat content to add
        conversation_id (Optional[str]): ID of the conversation. Defaults to None.
        metadata (Optional[Dict]): Additional metadata. Defaults to None.
        project_id (Optional[str]): Project context. Defaults to None.
        widget_id (Optional[str]): Widget context. Defaults to None.
        bulk_import_mode (bool): If True, use higher thresholds for bulk imports. Defaults to False.
    
    Returns:
        bool: True if content was successfully added, False if rejected
    
    Example:
        >>> success = await add_chat_content(
        ...     user_id="user123",
        ...     content="I think we should focus on the user experience...",
        ...     conversation_id="conv_789",
        ...     project_id="proj_456"
        ... )
    """
    
    # Normalize user_id to ensure it's a string
    normalized_user_id = normalize_user_id(user_id)
    
    return await add_content(
        user_id=normalized_user_id,
        content=content,
        source=ContentSource.CHAT,
        source_id=conversation_id,
        metadata=metadata,
        project_id=project_id,
        widget_id=widget_id,
        conversation_id=conversation_id,
        bulk_import_mode=bulk_import_mode
    )


async def add_note_content(
    user_id: Union[str, Dict],
    content: str,
    note_id: Optional[str] = None,
    metadata: Optional[Dict] = None,
    # Context parameters
    project_id: Optional[str] = None,
    widget_id: Optional[str] = None
) -> bool:
    """
    Convenience function to add note content to the crystal dam.
    
    Args:
        user_id (str): Unique identifier for the user
        content (str): The note content to add
        note_id (Optional[str]): ID of the note. Defaults to None.
        metadata (Optional[Dict]): Additional metadata. Defaults to None.
        project_id (Optional[str]): Project context. Defaults to None.
        widget_id (Optional[str]): Widget context. Defaults to None.
    
    Returns:
        bool: True if content was successfully added, False if rejected
    
    Example:
        >>> success = await add_note_content(
        ...     user_id="user123",
        ...     content="Meeting notes: Discussed project timeline...",
        ...     note_id="note_456",
        ...     project_id="proj_123",
        ...     widget_id="widget_456"
        ... )
    """
    
    # Normalize user_id to ensure it's a string
    normalized_user_id = normalize_user_id(user_id)
    
    return await add_content(
        user_id=normalized_user_id,
        content=content,
        source=ContentSource.NOTE,
        source_id=note_id,
        metadata=metadata,
        project_id=project_id,
        widget_id=widget_id
    )


async def debug_dam_status(user_id: Union[str, Dict] = None) -> Dict:
    """
    Debug function to get detailed dam status for troubleshooting.
    
    Args:
        user_id (str, optional): Specific user to check. If None, returns system stats.
    
    Returns:
        Dict: Detailed status information for debugging
    """
    try:
        if user_id:
            # Normalize user_id to ensure it's a string
            normalized_user_id = normalize_user_id(user_id)
            status = await crystal_dam.get_dam_status(normalized_user_id)
            user_hash = sanitize_user_id_for_log(normalized_user_id)
            logger.info(f"\n=== CRYSTAL DAM DEBUG STATUS FOR USER {user_hash} ===")
            logger.info(f"Dam size: {status['dam_size']}")
            logger.info(f"Processing: {status['processing']}")
            if status['oldest_content_age']:
                logger.info(f"Oldest content age: {status['oldest_content_age']:.2f} seconds")
            
            if status.get('dam_items'):
                logger.info(f"\nDam contents:")
                for i, item in enumerate(status['dam_items']):
                    logger.info(f"  {i+1}. [{item['source']}] {item['content_preview']}")
            
            return status
        else:
            # Return system stats for all users
            stats = await crystal_dam.get_system_stats()
            logger.info(f"\n=== CRYSTAL DAM SYSTEM STATUS ===")
            logger.info(f"Total added: {stats['total_added']}")
            logger.info(f"Total processed: {stats['total_processed']}")
            logger.info(f"Total batches: {stats['total_batches']}")
            logger.info(f"Active dams: {stats['active_dams']}")
            logger.info(f"Config: {stats['config']}")
            return stats
            
    except Exception as e:
        logger.error(f"Error in debug_dam_status: {str(e)}")
        return {"error": str(e)}


def log_dam_status(user_id: Union[str, Dict], context: str = "MANUAL_CHECK") -> None:
    """
    Log detailed dam fullness status for a specific user.
    
    This function provides comprehensive logging of the dam's current state
    including percentages, ratios, remaining capacity, and status indicators.
    
    Args:
        user_id (str): Unique identifier for the user
        context (str): Context for the log message (e.g., "MANUAL_CHECK", "API_CALL")
    
    Example:
        >>> log_dam_status("user123", "API_CALL")
        # This will log detailed dam fullness information to the logger
    """
    try:
        # Normalize user_id to ensure it's a string
        normalized_user_id = normalize_user_id(user_id)
        crystal_dam.log_dam_status(normalized_user_id, context)
    except Exception as e:
        user_hash = sanitize_user_id_for_log(str(user_id)) if user_id else "unknown"
        logger.error(f"Error logging dam status for user {user_hash}: {str(e)}")
        raise


# Export the main functions for easy importing
__all__ = [
    'add_content',
    'force_process_user',
    'get_dam_status',
    'get_system_stats',
    'clear_user_dam',
    'get_dam_config',
    'add_chat_content',
    'add_note_content',
    'debug_dam_status',
    'log_dam_status',
]
