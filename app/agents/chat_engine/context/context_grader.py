"""
Context Grader Module

Handles the grading of vector search results for relevance to user queries.
Uses LLM to evaluate and filter content for more targeted chat responses.
"""

import asyncio
from typing import List, Dict, Any, Optional
from pydantic import BaseModel

from app.agents.agent_factory import run_agent


# ✨ Pydantic Models for Structured Output
class ContentEvaluation(BaseModel):
    """Single content item evaluation result"""
    item_id: str
    relevance_score: float
    is_relevant: bool
    reason: str


class BulkEvaluationResponse(BaseModel):
    """Response containing multiple content evaluations"""
    evaluations: List[ContentEvaluation]


# DEPRECATED: Legacy helper - will be removed after migration
def create_context_grader_agent(user_id: str, session_id: Optional[str] = None, notepad_context: Optional[Dict[str, Any]] = None):
    """
    Create a context grader agent that evaluates search result relevance.
    
    Args:
        user_id: ID of the user making the request
        session_id: Optional session ID for tracking
        notepad_context: Optional notepad context for the agent
        
    Returns:
        Configured agent instance for context grading
    """
    agent_config = AgentConfig(
        agent_type="context_grader",
        provider=ModelProvider.GOOGLE,  # Using Google as default for context grading
        debug_mode=False,
        add_dependencies_to_context=True,
        add_datetime_to_context=False,
        required_prompts=["instructions"]  # We only need instructions for grading
    )
    
    return create_agent(
        user_id=user_id,
        session_id=session_id,
        agent_config=agent_config,
        notepad_context=notepad_context,
        response_model=None,  # No structured output - we'll parse manually
        parse_response=False  # Don't parse response - we'll handle it
    )


class ContextGrader:
    """Handles grading of vector search results for relevance"""
    
    def __init__(self):
        self.relevance_threshold = 0.6
        
    async def grade_bulk_items(self, query: str, items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        Grade multiple content items for relevance in a single LLM request.
        Now using structured output - NO MORE MANUAL JSON PARSING! 🎉
        """
        try:
            # Format content items for the prompt
            content_items_formatted = []
            for i, item in enumerate(items):
                item_id = f"item_{i+1}"
                full_content = item.get("content", "")
                content_items_formatted.append(f"""
--- {item_id} ---
Title: {item.get('title', '')}
Content Type: {item.get('contentType', '')}
Content:
{full_content}
""")
            
            content_items_text = "\n".join(content_items_formatted)
            
            print(f"[ContextGrader] Processing {len(items)} items in bulk (total content length: {len(content_items_text)} chars)")
            
            # ✨ Use run_agent with structured output (Google for reliability)
            result = await run_agent(
                user_id="context_grader",
                input=query,
                agent_type="context_grader",
                provider="google",  # Google for reliable structured output
                model_id="gemini-2.0-flash-exp",
                temperature=0.3,  # Lower temp for consistent grading
                max_tokens=2048,
                template_context={
                    "content_items": content_items_text,
                    "query": query
                },
                output_schema=BulkEvaluationResponse
            )
            
            # ✅ Get parsed Pydantic model - NO manual parsing!
            evaluations_response = result.run_output.content
            
            # Convert Pydantic models to dicts
            processed_results = []
            for evaluation in evaluations_response.evaluations:
                processed_results.append({
                    "relevance_score": evaluation.relevance_score,
                    "is_relevant": evaluation.is_relevant,
                    "reason": evaluation.reason
                })
            
            print(f"[ContextGrader] Successfully graded {len(processed_results)} items using structured output")
            return processed_results
                    
        except Exception as e:
            print(f"[ContextGrader] Error in bulk grading: {str(e)}")
            # Fallback: create default evaluations for all items
            fallback_results = []
            for i in range(len(items)):
                fallback_results.append({
                    "relevance_score": 0.0,
                    "is_relevant": False,
                    "reason": f"Bulk grading failed: {str(e)}"
                })
            return fallback_results

    async def grade_context_relevance(self, query: str, vector_results: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Grade vector search results for relevance to the query"""
        if not vector_results:
            return {
                "relevant_context": [],
                "grading_summary": {
                    "total_items": 0,
                    "relevant_items": 0,
                    "confidence_score": 0.0
                }
            }
        
        print(f"[ContextGrader] Starting bulk grading for {len(vector_results)} items")
        
        # Use bulk grading - now properly async!
        grading_results = await self.grade_bulk_items(query, vector_results)
        
        # Filter relevant items
        relevant_items = []
        for i, grading in enumerate(grading_results):
            if grading["is_relevant"]:
                item = vector_results[i].copy()
                item.update({
                    "relevance_score": grading["relevance_score"],
                    "relevance_reason": grading["reason"],
                    "summary": self._create_summary(item.get("content", ""))
                })
                relevant_items.append(item)
        
        # Calculate confidence score
        total_score = sum(g["relevance_score"] for g in grading_results)
        confidence_score = total_score / len(grading_results) if grading_results else 0.0
        
        print(f"[ContextGrader] Bulk grading complete: {len(relevant_items)}/{len(vector_results)} items relevant")
        
        return {
            "relevant_context": relevant_items,
            "grading_summary": {
                "total_items": len(vector_results),
                "relevant_items": len(relevant_items),
                "confidence_score": confidence_score
            }
        }
    
    def _create_summary(self, content: str) -> str:
        """Create a summary of content for display"""
        if not content:
            return ""
        if len(content) <= 200:
            return content
        return content[:200] + "..."

    def extract_user_context(self, vector_search_metadata: Dict[str, Any]) -> tuple[str, bool, Dict[str, Any]]:
        """
        Extract user context from vector search metadata, handling both graded and ungraded contexts.
        
        Returns:
            tuple: (user_context, context_was_graded, grading_metadata)
        """
        if not vector_search_metadata:
            return "", False, {}
            
        # Check if context was graded
        context_was_graded = vector_search_metadata.get("graded", False)
        
        if context_was_graded:
            print(f"[ContextGrader] Using graded context")
            # Use the pre-graded context directly
            context = vector_search_metadata.get("", "")
            grading_metadata = vector_search_metadata.get("grading_summary", {})
            
            # Log grading information
            if grading_metadata:
                print(f"[ContextGrader] Grading info: {grading_metadata.get('relevant_items', 0)}/{grading_metadata.get('total_items', 0)} items relevant, confidence: {grading_metadata.get('confidence_score', 0):.1%}")
            
            return context, True, grading_metadata
        else:
            print(f"[ContextGrader] Using ungraded context (fallback)")
            # Fallback to original context handling
            context = vector_search_metadata.get("", "")
            return context, False, {}

# Create singleton instance
context_grader = ContextGrader()

__all__ = ['context_grader', 'create_context_grader_agent', 'ContextGrader'] 