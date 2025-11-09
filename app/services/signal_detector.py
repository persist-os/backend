"""
Signal Detector Service

Detects meaningful conversation signals that warrant intelligence extraction.
Replaces arbitrary message-count triggers with semantic signal detection.

Uses:
1. Embedding novelty (FREE - embeddings already computed)
2. High-value keywords (goals, help, struggling, etc.)
3. Message count fallback (safety net)
"""
import logging
from typing import Dict, Any, List, Optional
import numpy as np

logger = logging.getLogger(__name__)


# Expanded keyword list for high-value signals
HIGH_VALUE_KEYWORDS = [
    "goal", "goals", "objective", "objectives", "aim", "target", "milestone",
    "help", "stuck", "confused", "struggling", "challenge", "problem", "issue",
    "need", "require", "requirement", "requirements",
    "deliverable", "deliverables", "deadline", "timeline",
    "constraint", "constraints", "limitation", "limitations"
]


async def should_trigger_extraction(
    conversation_id: str,
    project_id: str,
    user_id: str
) -> Dict[str, Any]:
    """
    Detect if we should trigger batch intelligence extraction.
    
    Checks:
    1. Embedding novelty - Are new messages semantically different from processed ones?
    2. High-value keywords - User mentioned goals, help, requirements, etc.?
    3. Fallback - 15+ messages since last extraction (safety net)
    
    Args:
        conversation_id: Conversation ID to check
        project_id: Project ID for fingerprint lookup
        user_id: User ID for ownership validation
    
    Returns:
        {
            "should_trigger": bool,
            "signal_strength": float (0.0-1.0),
            "reasons": List[str],
            "messages_since_last": int
        }
    """
    try:
        # 1. Get messages since last extraction
        messages = await _get_messages_since_last_extraction(conversation_id, project_id, user_id)
        
        if not messages:
            logger.debug(f"[SignalDetector] No new messages for conversation {conversation_id}")
            return {
                "should_trigger": False,
                "signal_strength": 0.0,
                "reasons": [],
                "messages_since_last": 0
            }
        
        signal_strength = 0.0
        reasons = []
        
        # 2. Check embedding novelty (FREE - embeddings already exist)
        is_novel = await _check_embedding_novelty(messages)
        if is_novel:
            signal_strength += 0.5
            reasons.append("Semantically novel content detected")
        
        # 3. Check high-value keywords
        keyword_signals = _check_high_value_keywords(messages)
        if keyword_signals["has_keywords"]:
            signal_strength += 0.3
            reasons.append(f"High-value keywords: {', '.join(keyword_signals['found_keywords'][:3])}")
        
        # 4. Fallback: message count threshold
        message_count = len(messages)
        if message_count >= 15:
            signal_strength += 0.2
            reasons.append(f"Fallback threshold met: {message_count} messages")
        
        should_trigger = signal_strength >= 0.5
        
        logger.info(
            f"[SignalDetector] Signal strength: {signal_strength:.2f} | "
            f"Trigger: {should_trigger} | Reasons: {reasons}"
        )
        
        return {
            "should_trigger": should_trigger,
            "signal_strength": signal_strength,
            "reasons": reasons,
            "messages_since_last": message_count
        }
        
    except Exception as e:
        logger.error(f"[SignalDetector] Failed: {str(e)}", exc_info=True)
        # On error, don't trigger (fail safe)
        return {
            "should_trigger": False,
            "signal_strength": 0.0,
            "reasons": [f"Error: {str(e)}"],
            "messages_since_last": 0
        }


async def _get_messages_since_last_extraction(
    conversation_id: str,
    project_id: str,
    user_id: str
) -> List[Dict[str, Any]]:
    """
    Get messages since last intelligence extraction.
    
    Strategy:
    - Get assignment fingerprint
    - Find most recent insight (latest messageCount)
    - Get conversation messages after that messageCount
    """
    try:
        from app.convex_toolkit.api.assignment_fingerprint import get_assignment_fingerprint
        from app.convex_toolkit.api.chat_convex import get_conversation_by_id
        
        # Get current fingerprint to check last extraction
        fp_response = await get_assignment_fingerprint(project_id, user_id)
        
        last_processed_count = 0
        if fp_response.success and fp_response.data:
            insights = fp_response.data.get("insights", [])
            if insights:
                # Find most recent insight
                latest_insight = max(insights, key=lambda x: x.get("messageCount", 0))
                last_processed_count = latest_insight.get("messageCount", 0)
        
        # Get full conversation
        conv_result = await get_conversation_by_id(user_id, conversation_id)
        
        if not conv_result.success:
            logger.warning(f"[SignalDetector] Failed to get conversation: {conv_result.error}")
            return []
        
        conversation = conv_result.data if isinstance(conv_result.data, dict) else {}
        all_messages = conversation.get("messages", [])
        
        # Return messages after last processed count
        new_messages = all_messages[last_processed_count:]
        
        logger.debug(
            f"[SignalDetector] Last processed: {last_processed_count}, "
            f"Total: {len(all_messages)}, New: {len(new_messages)}"
        )
        
        return new_messages
        
    except Exception as e:
        logger.error(f"[SignalDetector] Error getting messages: {str(e)}", exc_info=True)
        return []


async def _check_embedding_novelty(messages: List[Dict[str, Any]]) -> bool:
    """
    Check if messages contain semantically novel content.
    
    Strategy:
    - Get embeddings from messages (already computed by EmbedMessagesAction)
    - Compare recent messages to older messages
    - If cosine similarity < 0.7, it's novel
    
    Returns:
        True if content is semantically novel, False otherwise
    """
    try:
        # Extract embeddings from messages
        embeddings = []
        for msg in messages:
            embedding = msg.get("embedding")
            if embedding and len(embedding) > 0:
                embeddings.append(embedding)
        
        if len(embeddings) < 4:
            # Not enough data to determine novelty
            logger.debug(f"[SignalDetector] Not enough embeddings ({len(embeddings)}) for novelty check")
            return True  # Default to novel if we can't determine
        
        # Split into "recent" (last 2) and "older" (rest)
        recent_embeddings = embeddings[-2:]
        older_embeddings = embeddings[:-2]
        
        # Calculate average similarity between recent and older
        similarities = []
        for recent_emb in recent_embeddings:
            for older_emb in older_embeddings:
                sim = _cosine_similarity(recent_emb, older_emb)
                similarities.append(sim)
        
        if not similarities:
            return True  # Default to novel
        
        avg_similarity = sum(similarities) / len(similarities)
        
        # If average similarity < 0.7, it's novel
        is_novel = avg_similarity < 0.7
        
        logger.debug(
            f"[SignalDetector] Embedding novelty check: "
            f"avg_similarity={avg_similarity:.3f}, is_novel={is_novel}"
        )
        
        return is_novel
        
    except Exception as e:
        logger.error(f"[SignalDetector] Embedding novelty check failed: {str(e)}", exc_info=True)
        return True  # Default to novel on error


def _cosine_similarity(vec1: List[float], vec2: List[float]) -> float:
    """Calculate cosine similarity between two vectors."""
    try:
        v1 = np.array(vec1)
        v2 = np.array(vec2)
        
        dot_product = np.dot(v1, v2)
        norm_v1 = np.linalg.norm(v1)
        norm_v2 = np.linalg.norm(v2)
        
        if norm_v1 == 0 or norm_v2 == 0:
            return 0.0
        
        return float(dot_product / (norm_v1 * norm_v2))
        
    except Exception as e:
        logger.error(f"[SignalDetector] Cosine similarity calculation failed: {str(e)}")
        return 0.0


def _check_high_value_keywords(messages: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Check if messages contain high-value keywords.
    
    High-value keywords indicate:
    - User stating goals/objectives
    - User asking for help
    - User mentioning requirements/constraints
    - User discussing timelines/deadlines
    
    Returns:
        {
            "has_keywords": bool,
            "found_keywords": List[str],
            "count": int
        }
    """
    found_keywords = set()
    
    for msg in messages:
        content = msg.get("content", "").lower()
        
        for keyword in HIGH_VALUE_KEYWORDS:
            if keyword in content:
                found_keywords.add(keyword)
    
    has_keywords = len(found_keywords) > 0
    
    return {
        "has_keywords": has_keywords,
        "found_keywords": list(found_keywords),
        "count": len(found_keywords)
    }

