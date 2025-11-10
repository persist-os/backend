"""
Intent Analyzer Module

Determines whether a user query needs context from their content history
before proceeding with vector search. This is Stage 0 of the chat pipeline.
"""

import logging
from typing import Dict, Any
from pydantic import BaseModel
from app.agents.agent_factory import run_agent

logger = logging.getLogger(__name__)


class IntentAnalysisResponse(BaseModel):
    """Structured response for intent analysis."""
    needs_context: bool
    confidence_score: float
    reasoning: str

class IntentAnalyzer:
    """Analyzes user queries to determine if they need context from user's content history"""
    
    def __init__(self):
        self.confidence_threshold = 0.6
        
    async def analyze_query_intent(self, query: str, user_id: str = "intent_analyzer") -> Dict[str, Any]:
        """
        Analyze whether a user query needs context from their content history.
        
        Args:
            query: The user's query to analyze
            user_id: User ID for agent context (defaults to generic)
            
        Returns:
            Dict containing needs_context, confidence_score, and reasoning
        """
        try:
            # Use unified run_agent() pattern with structured output
            result = await run_agent(
                user_id=user_id,
                input=query,
                agent_type="intent_analyzer",
                provider="google",  # For reliable structured output
                model_id="gemini-2.0-flash-exp",
                temperature=0.3,  # Lower for consistent analysis
                max_tokens=500,
                output_schema=IntentAnalysisResponse
            )
            
            # Extract structured output
            if result and result.run_output:
                parsed = result.run_output.content
                if isinstance(parsed, IntentAnalysisResponse):
                    return {
                        "needs_context": parsed.needs_context,
                        "confidence_score": parsed.confidence_score,
                        "reasoning": parsed.reasoning
                    }
            
            # Fallback to safe default
            return {
                "needs_context": True,
                "confidence_score": 0.5,
                "reasoning": "Could not parse response clearly, defaulting to context search for safety"
            }
                    
        except Exception as e:
            logger.error(f"[IntentAnalyzer] Error analyzing intent: {str(e)}", exc_info=True)
            # Fallback: default to needs_context=True to be safe
            return {
                "needs_context": True,
                "confidence_score": 0.5,
                "reasoning": f"Intent analysis failed: {str(e)}. Defaulting to context search for safety."
            }
    
    def quick_heuristic_check(self, query: str) -> Dict[str, Any]:
        """
        Quick heuristic-based check for obvious cases to avoid LLM calls.
        
        Args:
            query: The user's query
            
        Returns:
            Dict with analysis result, or None if heuristic is inconclusive
        """
        query_lower = query.lower().strip()
        
        # Strong indicators that context is needed
        personal_indicators = [
            "my ", "our ", "my content", "my post", "my audience", "my work",
            "my project", "my strategy", "my brand", "my followers", "my engagement",
            "based on my", "analyze my", "improve my", "help me with my"
        ]
        
        # Strong indicators that context is NOT needed
        general_indicators = [
            "what is", "how to", "explain", "define", "tell me about",
            "how does", "why does", "when was", "where is", "who is"
        ]
        
        # Check for personal indicators
        if any(indicator in query_lower for indicator in personal_indicators):
            return {
                "needs_context": True,
                "confidence_score": 0.9,
                "reasoning": "Query contains personal references indicating need for user context"
            }
        
        # Check for general indicators
        if any(indicator in query_lower for indicator in general_indicators):
            # Additional check - make sure it's not about user's specific work
            if not any(personal in query_lower for personal in ["my", "our", "mine"]):
                return {
                    "needs_context": False,
                    "confidence_score": 0.8,
                    "reasoning": "Query appears to be general knowledge question"
                }
        
        # Inconclusive - need LLM analysis
        return None

# Create singleton instance
intent_analyzer = IntentAnalyzer() 