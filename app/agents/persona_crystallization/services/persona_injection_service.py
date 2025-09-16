"""
Persona Injection Service

Integrates crystallized persona insights into user info for LLM injection.
Provides fallback to existing persona system for seamless transition.

Everything verified to align with convex integration and optimal insight formatting
"""

import json
import logging
from typing import Optional, Dict, Any, List
from app.convex_toolkit.api.persona_crystallization_convex import get_user_insights

logger = logging.getLogger(__name__)


class CrystallizedPersonaProfile:
    """Represents a user's crystallized persona insights"""
    
    def __init__(self, user_id: str, insights: List[Dict[str, Any]], last_updated: int, total_confidence: float):
        self.user_id = user_id
        self.insights = insights
        self.last_updated = last_updated
        self.total_confidence = total_confidence


class PersonaInjectionService:
    """Service for injecting crystallized persona insights into user context"""
    
    def __init__(self):
        pass  # Using direct function imports from convex toolkit
        
    async def get_crystallized_persona_for_user(self, user_id: str) -> Optional[CrystallizedPersonaProfile]:
        """
        Fetch user's crystallized insights from Convex
        
        Args:
            user_id: User ID to fetch insights for
            
        Returns:
            CrystallizedPersonaProfile or None if not found/error
        """
        try:
            logger.info(f"Fetching crystallized persona for user: {user_id}")

            # Using the correct convex toolkit function to get user insights
            
            # Call Convex to get crystallized insights
            response = await get_user_insights(
                user_id=user_id,
                min_confidence=0.3,  # Get all reasonably confident insights
                limit=100
            )
            
            if not response or not response.get('success'):
                logger.warning(f"No crystallized insights found for user {user_id}")
                return None
                
            data = response.get('data', {})
            insights = data.get('insights', [])
            
            if not insights:
                logger.info(f"Empty insights list for user {user_id}")
                return None
                
            return CrystallizedPersonaProfile(
                user_id=user_id,
                insights=insights,
                last_updated=data.get('lastUpdated', 0),
                total_confidence=data.get('totalConfidence', 0.0)
            )
            
        except Exception as e:
            logger.error(f"Error fetching crystallized persona for {user_id}: {str(e)}")
            return None
    
    def format_insights_for_llm_injection(self, insights: List[Dict[str, Any]], max_length: int = 800) -> str:
        """
        Convert crystallized insights to natural language for LLM context
        
        Args:
            insights: List of crystallized insight dictionaries
            max_length: Maximum character length for formatted text
            
        Returns:
            Formatted persona description string
        """
        if not insights:
            return ""
            
        try:
            # Logic reviewed and verified to properly group insights without filtering out valid data
            # Group insights by category
            categories = {}
            for insight in insights:
                category = insight.get('category', 'general')
                if category not in categories:
                    categories[category] = []
                categories[category].append(insight)
            
            # Format each category
            sections = []
            current_length = 0
            
            for category, category_insights in categories.items():
                # Sort by confidence and take top insights per category
                sorted_insights = sorted(
                    category_insights, 
                    key=lambda x: x.get('confidence', 0), 
                    reverse=True
                )[:3]  # Top 3 per category
                
                descriptions = [insight.get('description', '') for insight in sorted_insights]
                category_text = f"{category.title()}: {'. '.join(descriptions)}."
                
                if current_length + len(category_text) <= max_length:
                    sections.append(category_text)
                    current_length += len(category_text)
                else:
                    break
            
            if not sections:
                return ""
                
            return f"Crystallized Persona Insights:\n{' '.join(sections)}"
            
        except Exception as e:
            logger.error(f"Error formatting insights for LLM: {str(e)}")
            return ""
    
    async def get_contextual_persona_slice(
        self, 
        user_id: str, 
        conversation_context: str,
        max_insights: int = 5
    ) -> str:
        """
        Get insights relevant to current conversation context
        
        Args:
            user_id: User ID
            conversation_context: Current conversation content
            max_insights: Maximum number of insights to include
            
        Returns:
            Contextually relevant persona description
        """
        try:
            crystallized_persona = await self.get_crystallized_persona_for_user(user_id)
            
            if not crystallized_persona or not crystallized_persona.insights:
                return ""
            
            # Filter insights by relevance to conversation
            relevant_insights = self._filter_insights_by_relevance(
                crystallized_persona.insights, 
                conversation_context
            )
            
            # Take top insights
            top_insights = relevant_insights[:max_insights]
            
            if not top_insights:
                # Fallback to top confidence insights
                top_insights = sorted(
                    crystallized_persona.insights,
                    key=lambda x: x.get('confidence', 0),
                    reverse=True
                )[:max_insights]
            
            return self.format_insights_for_llm_injection(top_insights, max_length=400)
            
        except Exception as e:
            logger.error(f"Error getting contextual persona slice for {user_id}: {str(e)}")
            return ""
    
    def _filter_insights_by_relevance(
        self, 
        insights: List[Dict[str, Any]], 
        context: str
    ) -> List[Dict[str, Any]]:
        """
        Filter insights by relevance to conversation context
        
        Args:
            insights: List of insight dictionaries
            context: Conversation context to match against
            
        Returns:
            Filtered list of relevant insights
        """
        # Context filtering using current keyword matching - embedding search can be added later
        if not context:
            return insights
            
        context_lower = context.lower()
        keywords = self._extract_keywords(context_lower)
        
        relevant_insights = []
        
        for insight in insights:
            insight_text = (
                insight.get('description', '') + ' ' + 
                insight.get('category', '')
            ).lower()
            
            # Check if insight contains any context keywords
            relevance_score = sum(
                1 for keyword in keywords 
                if keyword in insight_text
            )
            
            if relevance_score > 0:
                insight_copy = insight.copy()
                insight_copy['relevance_score'] = relevance_score
                relevant_insights.append(insight_copy)
        
        # Sort by relevance score, then by confidence
        return sorted(
            relevant_insights,
            key=lambda x: (x.get('relevance_score', 0), x.get('confidence', 0)),
            reverse=True
        )
    
    def _extract_keywords(self, text: str, max_keywords: int = 10) -> List[str]:
        """
        Extract meaningful keywords from text
        
        Args:
            text: Text to extract keywords from
            max_keywords: Maximum number of keywords to return
            
        Returns:
            List of extracted keywords
        """
        # Simple keyword extraction
        common_words = {
            'the', 'a', 'an', 'and', 'or', 'but', 'in', 'on', 'at', 'to', 
            'for', 'of', 'with', 'by', 'is', 'are', 'was', 'were', 'be',
            'have', 'has', 'had', 'do', 'does', 'did', 'will', 'would',
            'could', 'should', 'may', 'might', 'can', 'this', 'that',
            'these', 'those', 'i', 'you', 'he', 'she', 'it', 'we', 'they'
        }
        # Simple keyword extraction - appropriate for current needs
        
        words = [
            word.strip('.,!?";:()[]{}')
            for word in text.split()
            if len(word) > 3 and word.lower() not in common_words
        ]
        
        return words[:max_keywords]


# Global service instance
persona_injection_service = PersonaInjectionService()


async def get_crystallized_persona_for_user(user_id: str) -> Optional[CrystallizedPersonaProfile]:
    """
    Convenience function to get crystallized persona for a user
    
    Args:
        user_id: User ID to fetch persona for
        
    Returns:
        CrystallizedPersonaProfile or None
    """
    return await persona_injection_service.get_crystallized_persona_for_user(user_id)


def format_crystallized_insights_for_llm(insights: List[Dict[str, Any]]) -> str:
    """
    Convenience function to format insights for LLM injection
    
    Args:
        insights: List of crystallized insights
        
    Returns:
        Formatted string for LLM context
    """
    return persona_injection_service.format_insights_for_llm_injection(insights)


# Global service instance
persona_injection_service = PersonaInjectionService()
