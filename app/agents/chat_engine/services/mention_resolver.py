"""
Mention resolver service for parsing and resolving @ mentions in chat messages.
"""
import re
from typing import List, Dict, Any, Tuple, Optional
from app.convex_toolkit.api.smart_note_convex import get_note_by_id

async def parse_and_resolve_mentions(message: str, user_id: str) -> Tuple[List[Dict[str, Any]], str]:
    """
    Parse @ mentions from message and resolve content using existing backend functions.
    
    Args:
        message: The user message containing @ mentions like @[note:123]@
        user_id: User ID for authorization
    
    Returns:
        Tuple of (resolved_content_list, cleaned_message)
    """
    # Find all @ mention patterns
    mention_pattern = r'@\[([^\]]+)\]@'
    mentions = re.findall(mention_pattern, message)
    
    if not mentions:
        return [], message
    
    print(f"[parse_and_resolve_mentions] Found {len(mentions)} @ mentions: {mentions}")
    
    resolved_content = []
    
    for mention in mentions:
        try:
            content_data = await resolve_content_by_id(mention.strip(), user_id)
            if content_data:
                resolved_content.append(content_data)
                print(f"[parse_and_resolve_mentions] Resolved content: {content_data.get('platform')} - {content_data.get('title', 'Untitled')}")
            else:
                print(f"[parse_and_resolve_mentions] Could not resolve content for: {mention}")
        except Exception as e:
            print(f"[parse_and_resolve_mentions] Error resolving content {mention}: {str(e)}")
            continue
    
    # Create a cleaned message with titles instead of IDs for better readability
    cleaned_message = message
    for i, mention in enumerate(mentions):
        if i < len(resolved_content):
            content = resolved_content[i]
            title = content.get('title', 'Untitled')
            # Replace @[contentId]@ with @[Title]
            cleaned_message = cleaned_message.replace(f'@[{mention}]@', f'@[{title}]', 1)
    
    return resolved_content, cleaned_message

async def resolve_content_by_id(content_id: str, user_id: str) -> Optional[Dict[str, Any]]:
    """
    Resolve a single content ID to actual content data using existing backend functions.
    
    Args:
        content_id: Content ID like 'note:123'
        user_id: User ID for authorization
    
    Returns:
        Dictionary with content data or None if not found
    """
    try:
        # Parse content ID format
        if ':' not in content_id:
            # Legacy format - assume it's a smart note
            content_type = 'note'
            actual_id = content_id
        else:
            parts = content_id.split(':', 1)  # Split on first colon only
            content_type = parts[0]
            actual_id = parts[1]
        
        print(f"[resolve_content_by_id] Resolving {content_type}:{actual_id} for user {user_id}")
        
        # Resolve based on content type using existing backend functions
        if content_type == 'note':
            result = await get_note_by_id(actual_id, user_id)
            if result.get('success') and result.get('data', {}).get('note'):
                note = result['data']['note']
                return {
                    'platform': 'smart-notes',
                    'contentId': actual_id,
                    'title': note.get('title', 'Untitled Note'),
                    'content': note.get('content', ''),
                    'type': note.get('type', 'general'),
                    'tags': note.get('tags', []),
                    'important': note.get('important', False),
                    'createdAt': note.get('_creationTime', 0),
                    'userId': note.get('userId', user_id)
                }
        
        elif content_type == 'insight':
            # Insights have format: insight:analysisId:index
            # This would need insight-specific resolution logic
            print(f"[resolve_content_by_id] Insight content resolution not yet implemented for: {actual_id}")
            return None
        
        else:
            print(f"[resolve_content_by_id] Unknown content type: {content_type}")
            return None
            
    except Exception as e:
        print(f"[resolve_content_by_id] Error resolving content {content_id}: {str(e)}")
        import traceback
        traceback.print_exc()
        return None
    
    return None

def merge_content_context(existing_context: Optional[Dict[str, Any]], resolved_mentions: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Merge resolved @ mentions with existing content context.
    
    Args:
        existing_context: Existing content_context from request
        resolved_mentions: List of resolved content from @ mentions
    
    Returns:
        Merged content context dictionary
    """
    if not resolved_mentions:
        return existing_context or {}
    
    # If no existing context, create new context with @ mentions
    if not existing_context:
        if len(resolved_mentions) == 1:
            # Single mention - use it as main context
            mention = resolved_mentions[0]
            return {
                'platform': mention['platform'],
                'contentId': mention['contentId'],
                'convex_data': {'data': mention},
                'content': mention,
                'mentions': resolved_mentions  # Keep all mentions for reference
            }
        else:
            # Multiple mentions - create general context
            return {
                'platform': 'multi-content',
                'mentions': resolved_mentions
            }
    
    # If existing context exists, add mentions to it
    merged_context = existing_context.copy()
    merged_context['mentions'] = resolved_mentions
    
    return merged_context
