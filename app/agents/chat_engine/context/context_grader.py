"""
Context Grader Module

Handles the grading of vector search results for relevance to user queries.
Uses LLM to evaluate and filter content for more targeted chat responses.
"""

import json
import asyncio
from typing import List, Dict, Any, Optional
from app.agents.agent_factory import create_agent, AgentConfig, ModelProvider
from app.utility import load_prompts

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
        # Load prompts for context grading
        self.prompts = load_prompts(type="context_grader")
        
    def grade_bulk_items(self, query: str, items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Grade multiple content items for relevance in a single LLM request"""
        try:
            # Create agent for grading using the factory
            agent = create_context_grader_agent(
                user_id="context_grader",
                session_id=f"bulk_grading_{hash(query)}_{len(items)}"
            )
            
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
            
            # Create the full prompt with query and content items
            full_prompt = f"""
=== USER QUERY ===
{query}

=== CONTENT ITEMS TO EVALUATE ===
{content_items_text}

{self.prompts['instructions']}
"""
            
            print(f"[ContextGrader] Processing {len(items)} items in bulk (total content length: {len(content_items_text)} chars)")
            
            # Generate grading response using the agent
            response = agent.run(
                input=full_prompt,
                stream=False,
                add_to_memory=False
            )
            
            # Get the response content
            response_content = response.get_content_as_string() if response else ""
            
            print(f"[ContextGrader] Raw LLM response: {response_content[:200]}...")
            
            # Parse the bulk response
            try:
                # Clean the response - remove any markdown formatting and whitespace
                cleaned_response = response_content.strip()
                
                # Remove markdown code blocks if present
                if cleaned_response.startswith('```json'):
                    cleaned_response = cleaned_response[7:]
                elif cleaned_response.startswith('```'):
                    cleaned_response = cleaned_response[3:]
                    
                if cleaned_response.endswith('```'):
                    cleaned_response = cleaned_response[:-3]
                
                cleaned_response = cleaned_response.strip()
                
                # Try to find and extract JSON object
                start_idx = cleaned_response.find('{')
                end_idx = cleaned_response.rfind('}')
                
                if start_idx != -1 and end_idx != -1 and end_idx > start_idx:
                    json_str = cleaned_response[start_idx:end_idx + 1]
                    json_str = json_str.strip()
                    print(f"[ContextGrader] Attempting to parse bulk JSON: {json_str[:100]}...")
                else:
                    print(f"[ContextGrader] No valid JSON braces found in bulk response")
                    raise ValueError("No JSON object found in bulk response")
                
                # Parse the JSON
                result = json.loads(json_str)
                
                # Validate required fields
                if 'evaluations' not in result:
                    print(f"[ContextGrader] Bulk JSON missing 'evaluations' field: {list(result.keys())}")
                    raise ValueError("Missing 'evaluations' field in bulk JSON response")
                
                evaluations = result['evaluations']
                if not isinstance(evaluations, list):
                    raise ValueError("'evaluations' field must be a list")
                
                # Validate each evaluation
                processed_results = []
                for i, evaluation in enumerate(evaluations):
                    if not all(key in evaluation for key in ['item_id', 'relevance_score', 'is_relevant', 'reason']):
                        print(f"[ContextGrader] Evaluation {i} missing required fields: {list(evaluation.keys())}")
                        # Create fallback evaluation
                        processed_results.append({
                            "relevance_score": 0.0,
                            "is_relevant": False,
                            "reason": f"Missing required fields in evaluation {i}"
                        })
                    else:
                        # Ensure correct data types
                        processed_results.append({
                            "relevance_score": float(evaluation['relevance_score']),
                            "is_relevant": bool(evaluation['is_relevant']),
                            "reason": str(evaluation['reason'])
                        })
                
                print(f"[ContextGrader] Successfully parsed bulk JSON: {len(processed_results)} evaluations")
                return processed_results
                    
            except (json.JSONDecodeError, ValueError, KeyError) as e:
                print(f"[ContextGrader] Bulk JSON parsing failed: {str(e)}")
                print(f"[ContextGrader] Cleaned response for debugging: '{cleaned_response}'")
                print(f"[ContextGrader] Full raw response: '{response_content}'")
                
                # Fallback: create default evaluations for all items
                fallback_results = []
                for i in range(len(items)):
                    fallback_results.append({
                        "relevance_score": 0.3,
                        "is_relevant": False,
                        "reason": f"Bulk parsing failed: {str(e)}"
                    })
                
                print(f"[ContextGrader] Using fallback results for all {len(items)} items")
                return fallback_results
            
            except Exception as parsing_error:
                print(f"[ContextGrader] Unexpected bulk parsing error: {str(parsing_error)}")
                # Fallback: create default evaluations for all items
                fallback_results = []
                for i in range(len(items)):
                    fallback_results.append({
                        "relevance_score": 0.0,
                        "is_relevant": False,
                        "reason": f"Unexpected bulk parsing error: {str(parsing_error)}"
                    })
                return fallback_results
                    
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
        
        # Use bulk grading instead of individual grading
        grading_results = await asyncio.to_thread(self.grade_bulk_items, query, vector_results)
        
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