"""
Context Grader Module

Handles the grading of vector search results for relevance to user queries.
Uses LLM to evaluate and filter content for more targeted chat responses.
"""

import json
import asyncio
import os
from datetime import datetime
from typing import List, Dict, Any
from app.agents.chat_engine.agent_factory import create_agent

# Grading prompt template
GRADING_PROMPT = """
You are an expert content relevance evaluator. Your job is to determine if a piece of content is relevant to a user's query.

=== USER QUERY ===
{query}

=== CONTENT TO EVALUATE ===
Title: {title}
Content Type: {content_type}
Content:
{content}

=== EVALUATION INSTRUCTIONS ===
1. Carefully read the USER QUERY above
2. Analyze the CONTENT TO EVALUATE 
3. Rate relevance on a scale of 0.0 to 1.0 (where 1.0 = highly relevant, 0.0 = not relevant)
4. Only mark content as relevant if it has a score of 0.6 or higher
5. Be strict - content must directly help answer the user's query
6. Focus on the actual content, not just keywords in the title

=== RESPONSE FORMAT ===
You MUST respond with ONLY valid JSON in this EXACT format with curly braces:

{{
  "relevance_score": 0.0,
  "is_relevant": false,
  "reason": "Brief explanation of why this content is or isn't relevant to the query"
}}

CRITICAL: 
- Start with {{ and end with }}
- Use exactly this format
- No additional text before or after the JSON
- Score 0.6+ = relevant (is_relevant: true)
- Score below 0.6 = not relevant (is_relevant: false)
- Be precise and strict in your evaluation
"""

class ContextGrader:
    """Handles grading of vector search results for relevance"""
    
    def __init__(self):
        self.relevance_threshold = 0.6
        self.log_file = "grader_log.txt"
        
    def _log_grading_operation(self, query: str, item: Dict[str, Any], result: Dict[str, Any], raw_response: str = ""):
        """Log grading operation to file"""
        try:
            timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            
            log_entry = {
                "timestamp": timestamp,
                "query": query,
                "input_content": {
                    "title": item.get("title", ""),
                    "content_type": item.get("contentType", ""),
                    "content_preview": item.get("content", "")[:200] + "..." if len(item.get("content", "")) > 200 else item.get("content", ""),
                    "score": item.get("score", 0.0),
                    "item_id": item.get("_id", "unknown")
                },
                "grading_result": result
            }
            
            full_content = item.get("content", "")
            
            # Write to log file
            with open(self.log_file, "a", encoding="utf-8") as f:
                f.write(f"\n{'='*80}\n")
                f.write(f"GRADING OPERATION - {timestamp}\n")
                f.write(f"{'='*80}\n")
                f.write(f"Query: {query}\n")
                f.write(f"Content ID: {item.get('_id', 'unknown')}\n")
                f.write(f"Content Type: {item.get('contentType', '')}\n")
                f.write(f"Content Title: {item.get('title', '')}\n")
                f.write(f"Vector Score: {item.get('score', 0.0)}\n")
                f.write(f"Content Length: {len(full_content)} characters\n")
                f.write(f"\n--- FULL CONTENT ---\n")
                f.write(f"{full_content}\n")
                f.write(f"--- END CONTENT ---\n")
                if raw_response:
                    f.write(f"\n--- RAW LLM RESPONSE ---\n")
                    f.write(f"{raw_response}\n")
                    f.write(f"--- END RAW RESPONSE ---\n")
                f.write(f"\nGRADING RESULT:\n")
                f.write(f"Relevance Score: {result.get('relevance_score', 0.0)}\n")
                f.write(f"Is Relevant: {result.get('is_relevant', False)}\n")
                f.write(f"Reason: {result.get('reason', '')}\n")
                f.write(f"Status: {'✅ RELEVANT' if result.get('is_relevant', False) else '❌ NOT RELEVANT'}\n")
                f.write(f"{'='*80}\n\n")
                
            print(f"[ContextGrader] Logged grading operation to {self.log_file}")
            
        except Exception as e:
            print(f"[ContextGrader] Error logging grading operation: {str(e)}")
        
    def grade_single_item(self, query: str, item: Dict[str, Any]) -> Dict[str, Any]:
        """Grade a single content item for relevance"""
        try:
            # Create agent for grading using the factory
            agent = create_agent(
                user_id="context_grader",
                session_id=f"grading_{hash(query)}_{item.get('_id', 'unknown')}"
            )
            
            # Get full content (remove truncation to let LLM see everything)
            full_content = item.get("content", "")
            
            # Format the prompt with clear sections
            prompt = GRADING_PROMPT.format(
                query=query,
                title=item.get("title", ""),
                content_type=item.get("contentType", ""),
                content=full_content
            )
            
            print(f"[ContextGrader] Processing item: {item.get('_id', 'unknown')[:20]}... (content length: {len(full_content)} chars)")
            
            # Generate grading response using the agent
            response = agent.run(
                message=prompt,
                stream=False,
                add_to_memory=False
            )
            
            # Get the response content
            response_content = response.get_content_as_string() if response else ""
            
            print(f"[ContextGrader] Raw LLM response: {response_content[:200]}...")
            
            # Try to parse JSON response with better error handling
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
                    
                    # Additional cleaning for common issues
                    json_str = json_str.strip()
                    
                    print(f"[ContextGrader] Attempting to parse JSON: {json_str[:100]}...")
                    
                elif start_idx == -1 and end_idx == -1:
                    # Check if this looks like JSON fields without braces
                    if '"relevance_score"' in cleaned_response and '"is_relevant"' in cleaned_response and '"reason"' in cleaned_response:
                        print(f"[ContextGrader] JSON missing braces, attempting to fix...")
                        json_str = '{' + cleaned_response + '}'
                        print(f"[ContextGrader] Fixed JSON: {json_str[:100]}...")
                    else:
                        print(f"[ContextGrader] No valid JSON braces found and doesn't look like JSON fields")
                        raise ValueError("No JSON object found in response")
                
                elif start_idx == -1 and end_idx != -1:
                    # Missing opening brace
                    print(f"[ContextGrader] Missing opening brace, attempting to fix...")
                    json_str = '{' + cleaned_response
                    print(f"[ContextGrader] Fixed JSON: {json_str[:100]}...")
                
                elif start_idx != -1 and end_idx == -1:
                    # Missing closing brace
                    print(f"[ContextGrader] Missing closing brace, attempting to fix...")
                    json_str = cleaned_response + '}'
                    print(f"[ContextGrader] Fixed JSON: {json_str[:100]}...")
                
                else:
                    print(f"[ContextGrader] Invalid JSON structure")
                    raise ValueError("Invalid JSON structure in response")
                
                # Try to parse the JSON
                result = json.loads(json_str)
                
                # Validate required fields
                if not all(key in result for key in ['relevance_score', 'is_relevant', 'reason']):
                    print(f"[ContextGrader] JSON missing required fields: {list(result.keys())}")
                    raise ValueError("Missing required fields in JSON response")
                
                # Ensure correct data types
                result['relevance_score'] = float(result['relevance_score'])
                result['is_relevant'] = bool(result['is_relevant'])
                result['reason'] = str(result['reason'])
                
                print(f"[ContextGrader] Successfully parsed JSON: score={result['relevance_score']}, relevant={result['is_relevant']}")
                    
            except (json.JSONDecodeError, ValueError, KeyError) as e:
                print(f"[ContextGrader] JSON parsing failed: {str(e)}")
                print(f"[ContextGrader] Cleaned response for debugging: '{cleaned_response}'")
                print(f"[ContextGrader] Full raw response: '{response_content}'")
                
                # Enhanced fallback analysis
                response_text = response_content.lower()
                
                # Look for explicit relevance indicators
                if any(phrase in response_text for phrase in ['highly relevant', 'very relevant', 'definitely relevant']):
                    result = {
                        "relevance_score": 0.8,
                        "is_relevant": True,
                        "reason": "Content appears highly relevant based on response keywords"
                    }
                elif any(phrase in response_text for phrase in ['relevant', 'related', 'helpful']):
                    result = {
                        "relevance_score": 0.6,
                        "is_relevant": True,
                        "reason": "Content appears relevant based on response keywords"
                    }
                elif any(phrase in response_text for phrase in ['not relevant', 'irrelevant', 'unrelated']):
                    result = {
                        "relevance_score": 0.2,
                        "is_relevant": False,
                        "reason": "Content appears not relevant based on response keywords"
                    }
                else:
                    # Conservative fallback - mark as not relevant if we can't determine
                    result = {
                        "relevance_score": 0.3,
                        "is_relevant": False,
                        "reason": f"Could not parse response properly: {str(e)}"
                    }
                
                print(f"[ContextGrader] Using fallback result: {result}")
            
            except Exception as parsing_error:
                print(f"[ContextGrader] Unexpected parsing error: {str(parsing_error)}")
                result = {
                    "relevance_score": 0.0,
                    "is_relevant": False,
                    "reason": f"Unexpected parsing error: {str(parsing_error)}"
                }
            
            # Log the grading operation with raw response
            self._log_grading_operation(query, item, result, response_content)
            
            return result
                    
        except Exception as e:
            print(f"[ContextGrader] Error grading item: {str(e)}")
            # Fallback: consider it not relevant if grading fails
            result = {
                "relevance_score": 0.0,
                "is_relevant": False,
                "reason": f"Grading failed: {str(e)}"
            }
            
            # Log the failed grading operation
            self._log_grading_operation(query, item, result, "")
            
            return result

    async def grade_context_relevance(self, query: str, vector_results: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Grade vector search results for relevance to the query"""
        if not vector_results:
            # Log empty results
            timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            try:
                with open(self.log_file, "a", encoding="utf-8") as f:
                    f.write(f"\n{'='*80}\n")
                    f.write(f"EMPTY GRADING BATCH - {timestamp}\n")
                    f.write(f"{'='*80}\n")
                    f.write(f"Query: {query}\n")
                    f.write(f"Result: No vector search results to grade\n")
                    f.write(f"{'='*80}\n\n")
            except Exception as e:
                print(f"[ContextGrader] Error logging empty results: {str(e)}")
            
            return {
                "relevant_context": [],
                "grading_summary": {
                    "total_items": 0,
                    "relevant_items": 0,
                    "confidence_score": 0.0
                }
            }
        
        # Log the start of batch grading
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        try:
            with open(self.log_file, "a", encoding="utf-8") as f:
                f.write(f"\n{'='*100}\n")
                f.write(f"BATCH GRADING STARTED - {timestamp}\n")
                f.write(f"{'='*100}\n")
                f.write(f"Query: {query}\n")
                f.write(f"Total items to grade: {len(vector_results)}\n")
                f.write(f"{'='*100}\n")
        except Exception as e:
            print(f"[ContextGrader] Error logging batch start: {str(e)}")
        
        relevant_items = []
        
        # Create grading tasks for all items using asyncio.to_thread for parallelism
        grading_tasks = [
            asyncio.to_thread(self.grade_single_item, query, item) 
            for item in vector_results
        ]
        
        # Process all gradings in parallel
        grading_results = await asyncio.gather(*grading_tasks)
        
        # Filter relevant items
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
        
        # Log the batch summary
        try:
            with open(self.log_file, "a", encoding="utf-8") as f:
                f.write(f"\n{'='*100}\n")
                f.write(f"BATCH GRADING SUMMARY - {timestamp}\n")
                f.write(f"{'='*100}\n")
                f.write(f"Query: {query}\n")
                f.write(f"Total items processed: {len(vector_results)}\n")
                f.write(f"Relevant items found: {len(relevant_items)}\n")
                f.write(f"Overall confidence score: {confidence_score:.2f}\n")
                f.write(f"Success rate: {len(relevant_items)}/{len(vector_results)} ({len(relevant_items)/len(vector_results)*100:.1f}%)\n")
                f.write(f"{'='*100}\n\n")
        except Exception as e:
            print(f"[ContextGrader] Error logging batch summary: {str(e)}")
        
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
            context = vector_search_metadata.get("context", "")
            grading_metadata = vector_search_metadata.get("grading_summary", {})
            
            # Log grading information
            if grading_metadata:
                print(f"[ContextGrader] Grading info: {grading_metadata.get('relevant_items', 0)}/{grading_metadata.get('total_items', 0)} items relevant, confidence: {grading_metadata.get('confidence_score', 0):.1%}")
            
            return context, True, grading_metadata
        else:
            print(f"[ContextGrader] Using ungraded context (fallback)")
            # Fallback to original context handling
            context = vector_search_metadata.get("context", "")
            return context, False, {}

# Create singleton instance
context_grader = ContextGrader() 