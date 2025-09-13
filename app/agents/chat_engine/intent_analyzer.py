"""
Intent Analyzer Module

Determines whether a user query needs context from their content history
before proceeding with vector search. This is Stage 0 of the chat pipeline.
"""

import json
from typing import Dict, Any
from app.agents.chat_engine.agent_factory import create_agent

# Intent analysis prompt template
INTENT_ANALYSIS_PROMPT = """
You are an expert at analyzing user queries to determine if they would benefit from context about the user's content history (notes, conversations, social media posts, emails, etc.).

Query: "{query}"

Consider these factors:
1. Does the query reference "my", "our", or personal content?
2. Does it ask about past conversations, projects, or activities?
3. Does it request analysis or insights about user's content?
4. Would knowing the user's interests, work, or history improve the response?

Queries that DON'T need context (respond False):
- General knowledge questions ("What is machine learning?")
- How-to questions not related to user's work ("How to cook pasta?")
- Current events or news ("What happened today?")
- Mathematical calculations
- General advice not requiring personal context
- Abstract concepts or definitions
- Technical explanations not related to user's work

Queries that DO need context (respond True):
- "Analyze my recent posts"
- "What did I discuss in my last meeting?"
- "Help me with my project"
- "Based on my content strategy..."
- "How can I improve my audience engagement?"
- "What should I post next?"
- "Help me write a follow-up email"
- References to "my content", "my work", "my audience"

Instructions:
1. Make a clear binary decision: true or false
2. Provide a confidence score from 0.0 to 1.0 (where 1.0 is very confident)
3. Give a brief reasoning for your decision
4. Be strict - only return true if user context would genuinely improve the response

Response format (JSON only):
{{
  "needs_context": <boolean>,
  "confidence_score": <float>,
  "reasoning": "<brief explanation>"
}}
"""

class IntentAnalyzer:
    """Analyzes user queries to determine if they need context from user's content history"""
    
    def __init__(self):
        self.confidence_threshold = 0.6
        
    def analyze_query_intent(self, query: str, user_id: str = "intent_analyzer") -> Dict[str, Any]:
        """
        Analyze whether a user query needs context from their content history.
        
        Args:
            query: The user's query to analyze
            user_id: User ID for agent context (defaults to generic)
            
        Returns:
            Dict containing needs_context, confidence_score, and reasoning
        """
        try:
            # Create agent for intent analysis using the factory
            agent = create_agent(
                user_id=user_id,
                session_id=f"intent_{hash(query)}",
                notepad_context=None
            )
            
            # Format the prompt
            prompt = INTENT_ANALYSIS_PROMPT.format(query=query)
            
            # Generate intent analysis response using the agent
            response = agent.run(
                input=prompt,
                stream=False,
                add_to_memory=False
            )
            
            # Get the response content
            response_content = response.get_content_as_string() if response else ""
            
            # Try to parse JSON response
            try:
                result = json.loads(response_content)
                
                # Validate and sanitize the response
                validated_result = self._validate_intent_response(result)
                return validated_result
                
            except json.JSONDecodeError:
                # If JSON parsing fails, try to extract from text
                response_text = response_content.lower()
                
                # Look for clear indicators
                if any(indicator in response_text for indicator in ["true", "needs context", "personal", "user"]):
                    return {
                        "needs_context": True,
                        "confidence_score": 0.7,
                        "reasoning": "Content appears to need context based on response"
                    }
                elif any(indicator in response_text for indicator in ["false", "no context", "general", "public"]):
                    return {
                        "needs_context": False,
                        "confidence_score": 0.7,
                        "reasoning": "Content appears to be general knowledge based on response"
                    }
                else:
                    # Fallback to safe default
                    return {
                        "needs_context": True,
                        "confidence_score": 0.5,
                        "reasoning": "Could not parse response clearly, defaulting to context search for safety"
                    }
                    
        except Exception as e:
            print(f"[IntentAnalyzer] Error analyzing intent: {str(e)}")
            # Fallback: default to needs_context=True to be safe
            return {
                "needs_context": True,
                "confidence_score": 0.5,
                "reasoning": f"Intent analysis failed: {str(e)}. Defaulting to context search for safety."
            }
    
    def _validate_intent_response(self, response: Dict[str, Any]) -> Dict[str, Any]:
        """
        Validate and sanitize LLM response for intent analysis.
        
        Args:
            response: Raw response from LLM
            
        Returns:
            Validated and sanitized response
        """
        validated = {}
        
        # Ensure needs_context is boolean
        needs_context = response.get("needs_context", True)
        if isinstance(needs_context, str):
            needs_context = needs_context.lower() in ["true", "1", "yes", "y"]
        validated["needs_context"] = bool(needs_context)
        
        # Ensure confidence_score is valid float between 0-1
        confidence = response.get("confidence_score", 0.5)
        try:
            confidence = float(confidence)
            confidence = max(0.0, min(1.0, confidence))
        except (ValueError, TypeError):
            confidence = 0.5
        validated["confidence_score"] = confidence
        
        # Ensure reasoning exists and is string
        reasoning = response.get("reasoning", "Standard intent analysis completed")
        if not reasoning or not isinstance(reasoning, str):
            reasoning = "Standard intent analysis completed"
        validated["reasoning"] = reasoning.strip()
        
        return validated
    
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