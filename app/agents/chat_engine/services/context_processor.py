"""
Context processor service for handling different types of content context in chat.
"""
from typing import Dict, Any, Optional, List
from app.agents.chat_engine import chat_agent

async def process_mentions_context(
    mentions: List[Dict[str, Any]], 
    cleaned_query: str, 
    user_id: str,
    is_first_message: bool,
    session_id: Optional[str],
    user_context: Optional[Dict[str, Any]],
    use_vector_search: bool,
    notepad_context: Optional[Dict[str, Any]]
) -> Dict[str, Any]:
    """Process @ mentions context and generate response."""
    print(f"[process_mentions_context] Processing {len(mentions)} @ mentions")
    
    try:
        # Create context message with all mentioned content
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
        
        # Create the context message
        context_message = f"""I'm discussing multiple content items that the user has referenced:

{''.join(context_parts)}

**User's Question:** {cleaned_query}

Please help them understand and work with this content, considering the relationships between these items and providing insights based on all the referenced content.
"""
        
        print(f"[process_mentions_context] 🔍 Mentions context: {len(context_message)} chars")
        
        # Use the general chat agent with mentions context
        result = await chat_agent.process_message(
            input_text=context_message,
            user_id=user_id,
            is_first_message=is_first_message,
            session_id=session_id,
            user_info=user_context,
            use_vector_search=use_vector_search,
            notepad_context=notepad_context
        )
        
        # Add mentions-specific metadata
        if 'metadata' not in result:
            result['metadata'] = {}
        result['metadata']['platform_context'] = 'mentions'
        result['metadata']['mentions_count'] = len(mentions)
        result['metadata']['mention_platforms'] = [m.get('platform') for m in mentions]
        
        return result
        
    except Exception as e:
        print(f"[process_mentions_context] Error processing @ mentions context: {str(e)}")
        import traceback
        traceback.print_exc()
        return {
            "response": "I encountered an error processing the referenced content. Please try again.",
            "status": "error",
            "session_id": session_id,
            "metadata": {"error": str(e)}
        }

async def process_ai_insights_context(
    content_context: Dict[str, Any],
    query: str,
    user_id: str,
    is_first_message: bool,
    session_id: Optional[str],
    user_context: Optional[Dict[str, Any]],
    use_vector_search: bool,
    notepad_context: Optional[Dict[str, Any]]
) -> Dict[str, Any]:
    """Process AI insights context and generate response."""
    print(f"[process_ai_insights_context] Processing AI Insights context")
    
    full_insight = content_context['fullInsight']
    action_step = content_context.get('actionStep')
    
    print(f"[process_ai_insights_context] 🔍 AI Insight: {full_insight.get('title', 'N/A')}")
    
    # Build the context message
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
    
    print(f"[process_ai_insights_context] 🔍 AI context: {len(context_message)} chars")
    
    result = await chat_agent.process_message(
        input_text=context_message,
        user_id=user_id,
        is_first_message=is_first_message,
        session_id=session_id,
        user_info=user_context,
        use_vector_search=use_vector_search if use_vector_search is not None else True,
        notepad_context=notepad_context
    )
    
    print(f"[process_ai_insights_context] 🔍 AI response: {len(result.get('response', ''))} chars")
    
    if 'metadata' not in result:
        result['metadata'] = {}
    result['metadata']['platform_context'] = 'ai-insights'
    result['metadata']['insight_title'] = full_insight.get('title', '')
    if action_step:
        result['metadata']['action_step'] = action_step
    
    return result

def detect_context_type(content_context: Optional[Dict[str, Any]]) -> str:
    """Detect the type of content context."""
    if not content_context:
        return 'none'
    
    # Check for AI insights context
    if (content_context.get('platform') == 'ai-insights' and 
        content_context.get('fullInsight')):
        return 'ai_insights'
    
    # Check for @ mentions context
    if (content_context.get('mentions') and 
        len(content_context.get('mentions', [])) > 0):
        return 'mentions'
    
    return 'general'
