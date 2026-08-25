"""
Context processors for different types of chat contexts.
Extracted from chat.py to improve code organization and reduce duplication.
"""
import logging
from typing import Dict, Any, List, Optional, Tuple
import re
from app.convex_toolkit.api.smart_note_convex import get_note_by_id
from app.utility.log_sanitizer import sanitize_user_id_for_log

logger = logging.getLogger(__name__)


class MentionsContextProcessor:
    """Handles processing of @ mentions in chat messages."""
    
    async def process_mentions_context(self, request, user_context: Dict[str, Any]) -> Dict[str, Any]:
        """Process a chat request with @ mentions context."""
        if not request.is_mentions_context:
            return None
            
        try:
            context_message = await self._create_context_message_for_mentions(request)
            if not context_message:
                raise Exception("Failed to create context message for mentions")
                
            from app.agents.chat_engine.chat_agent import chat_agent
            
            result = await chat_agent.process_message(
                input_text=context_message,
                user_id=request.user_id,
                is_first_message=request.is_first_message,
                session_id=request.session_id,
                user_info=user_context,
                notepad_context=request.notepad_context,
                # Keep the raw context block out of chat history - request.query is the
                # cleaned message with @[Title] in place of @[contentId]@
                display_message=request.query
            )
            
            # Add mentions-specific metadata
            mentions = request.content_context.get('mentions', [])
            if 'metadata' not in result:
                result['metadata'] = {}
            result['metadata']['platform_context'] = 'mentions'
            result['metadata']['mentions_count'] = len(mentions)
            result['metadata']['mention_platforms'] = [m.get('platform') for m in mentions]
            
            return result
            
        except Exception as e:
            logger.error(f"[MentionsContextProcessor] Error processing @ mentions context: {str(e)}", exc_info=True)
            return {
                "response": "I encountered an error processing the referenced content. Please try again.",
                "status": "error",
                "session_id": request.session_id,
                "metadata": {"error": str(e)}
            }
    
    async def _create_context_message_for_mentions(self, request) -> Optional[str]:
        """Create a context message with all mentioned content."""
        mentions = request.content_context.get('mentions', [])
        
        try:
            context_parts = []
            
            for mention in mentions:
                platform = mention.get('platform', 'unknown')
                title = mention.get('title', 'Untitled')
                content_id = mention.get('contentId', '')
                
                context_part = f"\n**{platform.title()} Content: {title}**\n"
                
                if platform == 'smart-notes':
                    content = mention.get('content', '')
                    note_type = mention.get('type', 'general')
                    tags = mention.get('tags', [])
                    context_part += f"Type: {note_type}\n"
                    context_part += f"Tags: {', '.join(tags)}\n" if tags else ""
                    context_part += f"Content: {content}\n"
                
                context_parts.append(context_part)
            
            context_message = f"""I'm discussing multiple content items that the user has referenced:

{''.join(context_parts)}

**User's Question:** {request.query}

Please help them understand and work with this content, considering the relationships between these items and providing insights based on all the referenced content.
"""
            return context_message
            
        except Exception as e:
            logger.error(f"[MentionsContextProcessor] Error creating context message: {str(e)}", exc_info=True)
            return None


class AIInsightsContextProcessor:
    """Handles processing of AI insights context in chat messages."""
    
    async def process_ai_insights_context(self, request, user_context: Dict[str, Any]) -> Dict[str, Any]:
        """Process a chat request with AI insights context."""
        if not request.is_ai_insights_context:
            return None
            
        try:
            logger.info(f"[AIInsightsContextProcessor] Processing AI Insights context")
            
            full_insight = request.content_context['fullInsight']
            action_step = request.content_context.get('actionStep')
            
            # Removed excessive debug logging - only log essential info
            
            context_message = self._build_ai_insights_context_message(full_insight, action_step, request.query)
            
            from app.agents.chat_engine.chat_agent import chat_agent
            
            result = await chat_agent.process_message(
                input_text=context_message,
                user_id=request.user_id,
                is_first_message=request.is_first_message,
                session_id=request.session_id,
                user_info=user_context,
                notepad_context=request.notepad_context
            )
            
            # Add AI insights metadata
            if 'metadata' not in result:
                result['metadata'] = {}
            result['metadata']['platform_context'] = 'ai-insights'
            result['metadata']['insight_title'] = full_insight.get('title', '')
            if action_step:
                result['metadata']['action_step'] = action_step
                
            return result
            
        except Exception as e:
            logger.error(f"[AIInsightsContextProcessor] Error processing AI insights context: {str(e)}", exc_info=True)
            return {
                "response": "I encountered an error processing the AI insights content. Please try again.",
                "status": "error",
                "session_id": request.session_id,
                "metadata": {"error": str(e)}
            }
    
    def _build_ai_insights_context_message(self, full_insight: Dict, action_step: Any, query: str) -> str:
        """Build the context message for AI insights."""
        context_message = f"""AI Insights Context:
Title: {full_insight.get('title', '')}
Impact: {full_insight.get('impact', '')}
Why Now: {', '.join(full_insight.get('whyNow', []))}
Action Steps: {', '.join(full_insight.get('actionSteps', []))}
Expected Outcome: {full_insight.get('expectedOutcome', '')}
Source Details: {', '.join(full_insight.get('sourceDetails', []))}
"""
        if action_step:
            context_message += f"\nThe user is asking specifically about this action item: {action_step}\n"
        context_message += f"\nUser's Question: {query}\n"
        
        return context_message


class MentionResolver:
    """Handles resolving @ mentions to actual content."""
    
    async def parse_and_resolve_mentions(self, message: str, user_id: str) -> Tuple[List[Dict[str, Any]], str]:
        """
        Parse @ mentions from message and resolve content.
        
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
        
        # Removed verbose debug logging - not needed for production
        
        resolved_content = []
        
        for mention in mentions:
            try:
                content_data = await self._resolve_content_by_id(mention.strip(), user_id)
                if content_data:
                    resolved_content.append(content_data)
                else:
                    logger.warning(f"[MentionResolver] Could not resolve content for: {mention}")
            except Exception as e:
                logger.error(f"[MentionResolver] Error resolving content {mention}: {str(e)}", exc_info=True)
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
    
    async def _resolve_content_by_id(self, content_id: str, user_id: str) -> Optional[Dict[str, Any]]:
        """
        Resolve a single content ID to actual content data.
        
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
            
            # Removed verbose debug logging - only log errors
            
            # Resolve based on content type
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
                logger.warning(f"[MentionResolver] Insight content resolution not yet implemented for: {actual_id}")
                return None
            
            else:
                logger.warning(f"[MentionResolver] Unknown content type: {content_type}")
                return None
                
        except Exception as e:
            logger.error(f"[MentionResolver] Error resolving content {content_id}: {str(e)}", exc_info=True)
            return None
        
        return None


class ContentContextMerger:
    """Handles merging different types of content context."""
    
    def merge_content_context(self, existing_context: Optional[Dict[str, Any]], resolved_mentions: List[Dict[str, Any]]) -> Dict[str, Any]:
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
