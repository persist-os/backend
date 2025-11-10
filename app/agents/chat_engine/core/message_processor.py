"""
Message processing for chat agents.

Handles conversation history loading, agent input preparation, and file attachment processing.
"""

import uuid
import logging
from typing import Dict, Any, Optional, List
from dataclasses import dataclass

from app.agents.chat_engine.chat_utilities.memory_manager import MemoryManager
from app.services.file_service import file_service

logger = logging.getLogger(__name__)


@dataclass
class ProcessingContext:
    """Context for message processing."""
    memory_key: str
    conversation_history: str
    agent_input: str
    processed_attachments: Optional[Dict[str, List[Any]]]
    enrichment_result: Optional[Dict[str, Any]]
    enrichment_metadata: Optional[Dict[str, Any]]


def prepare_agent_input(
    input_text: str, 
    conversation_history: str, 
    user_info: Optional[str], 
    notepad_context: Optional[Dict[str, Any]],
    file_attachments: Optional[list] = None
) -> str:
    """
    Prepare the input for the agent with full context.
    
    Args:
        input_text: User's message
        conversation_history: Previous conversation history
        user_info: User context information
        notepad_context: Optional notepad context
        file_attachments: Optional file attachments
        
    Returns:
        Formatted agent input string
    """
    context_parts = []
    
    if conversation_history:
        context_parts.append(f"Conversation History:\n{conversation_history}")
    
    if user_info:
        context_parts.append(f"User Context:\n{user_info}")
    
    if notepad_context:
        context_parts.append(f"Current Notepad - {notepad_context.get('title', 'Untitled')}:\n{notepad_context.get('content', '')}")
    
    if file_attachments:
        file_info = []
        for attachment in file_attachments:
            file_metadata = attachment.get('file_metadata', {})
            file_info.append(f"- {file_metadata.get('original_filename', 'Unknown file')} ({file_metadata.get('content_type', 'Unknown type')}, {file_metadata.get('file_size', 0)} bytes)")
        context_parts.append(f"Attached Files:\n" + "\n".join(file_info))
    
    if context_parts:
        return "\n\n".join(context_parts) + f"\n\nUser: {input_text}"
    else:
        return f"User: {input_text}"


async def process_file_attachments_multimodal(file_attachments: Optional[list]) -> Optional[Dict[str, List[Any]]]:
    """
    Process file attachments for multimodal AI processing (images, videos, files).
    
    Args:
        file_attachments: List of file attachment dictionaries
        
    Returns:
        Dictionary with 'images', 'videos', and 'files' lists for Agno Agent
    """
    if not file_attachments:
        return None
    
    # Import Agno media types
    from agno.media import Image, Video, File
    
    processed_attachments = {
        'images': [],
        'videos': [],
        'files': []
    }
    
    for attachment in file_attachments:
        try:
            file_metadata = attachment.get('file_metadata', {})
            content_type = file_metadata.get('content_type', '')
            gcs_url = file_metadata.get('gcs_url', '')
            filename = file_metadata.get('original_filename', 'unknown')
            
            if not gcs_url:
                logger.warning(f"[MessageProcessor] No GCS URL for file: {filename}")
                continue
            
            # Download file content from GCS
            file_content = file_service.download_file(gcs_url)
            
            # Generate unique ID for the media object
            media_id = str(uuid.uuid4())
            
            # Categorize by content type and create appropriate Agno objects
            if content_type.startswith('image/'):
                logger.debug(f"[MessageProcessor] Processing image: {filename}")
                # Create Image object with content
                image_obj = Image(
                    id=media_id,
                    content=file_content,
                    format=content_type.split('/')[-1] if '/' in content_type else None
                )
                processed_attachments['images'].append(image_obj)
                
            elif content_type.startswith('video/'):
                logger.debug(f"[MessageProcessor] Processing video: {filename}")
                # Create Video object with content
                video_obj = Video(
                    content=file_content,
                    format=content_type.split('/')[-1] if '/' in content_type else None
                )
                processed_attachments['videos'].append(video_obj)
                
            else:
                # Handle other file types (documents, text files, etc.)
                logger.debug(f"[MessageProcessor] Processing file: {filename} ({content_type})")
                # Create File object with content
                file_obj = File(
                    content=file_content,
                    mime_type=content_type
                )
                processed_attachments['files'].append(file_obj)
            
            logger.debug(f"[MessageProcessor] Successfully processed: {filename}")
                
        except Exception as e:
            logger.error(f"[MessageProcessor] Failed to process attachment {filename}: {str(e)}")
            # Continue processing other attachments
            continue
    
    # Return None if no files were processed successfully
    if not any(processed_attachments.values()):
        return None
        
    return processed_attachments


async def prepare_message_processing(
    user_id: str,
    session_id: Optional[str],
    input_text: str,
    user_info: str,
    is_first_message: bool,
    notepad_context: Optional[Dict[str, Any]],
    file_attachments: Optional[List[Dict[str, Any]]],
    memory_manager: MemoryManager
) -> ProcessingContext:
    """
    Prepare all context needed for message processing.
    
    Args:
        user_id: User identifier
        session_id: Optional session identifier
        input_text: User's message
        user_info: User context information
        is_first_message: Whether this is the first message
        notepad_context: Optional notepad context
        file_attachments: Optional file attachments
        memory_manager: Memory manager instance
        
    Returns:
        ProcessingContext with all prepared data
    """
    # Create memory key
    memory_key = f"{user_id}_{session_id}" if session_id else user_id
    
    # Load conversation history
    if not is_first_message:
        if session_id:
            await memory_manager.load_conversation_history(user_id, session_id)
    
    # Get conversation history
    conversation_history = memory_manager.get_transcript(memory_key)
    
    # Prepare agent input
    agent_input = prepare_agent_input(
        input_text, conversation_history, user_info, notepad_context, file_attachments
    )
    
    # Process file attachments for multimodal
    processed_attachments = await process_file_attachments_multimodal(file_attachments)
    
    return ProcessingContext(
        memory_key=memory_key,
        conversation_history=conversation_history,
        agent_input=agent_input,
        processed_attachments=processed_attachments,
        enrichment_result=None,  # Will be set by caller
        enrichment_metadata=None  # Will be set by caller
    )
