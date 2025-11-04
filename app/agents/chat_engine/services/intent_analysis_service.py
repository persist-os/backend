"""
Intent Analysis Service

Handles the business logic for analyzing user queries to determine if they need context.
Extracted from routes/chat.py to improve separation of concerns.
"""
import time
import uuid
from typing import Dict, Any
from app.models.chat_models import IntentAnalysisRequest, IntentAnalysisResponse
from app.agents.chat_engine.chat_utilities.intent_analyzer import intent_analyzer
from app.utility.log_sanitizer import sanitize_query


class IntentAnalysisService:
    """Service for handling intent analysis business logic."""
    
    def __init__(self):
        self.intent_analyzer = intent_analyzer
    
    async def analyze_query_intent(self, request: IntentAnalysisRequest) -> IntentAnalysisResponse:
        """
        Analyze whether a user query needs context from their content history.
        
        Args:
            request: The intent analysis request
            
        Returns:
            IntentAnalysisResponse with analysis results
        """
        try:
            print(f"[IntentAnalysisService] Analyzing intent for user_id={request.user_id}")
            
            # Handle empty query
            if not request.query or not request.query.strip():
                return IntentAnalysisResponse(
                    needs_context=False,
                    confidence_score=0.9,
                    reasoning="Empty query does not need context",
                    metadata={
                        "request_id": str(uuid.uuid4()),
                        "processing_time_ms": 0,
                        "method": "empty_query_check"
                    }
                )
            
            # Record start time
            start_time = time.time()
            
            print(f"[IntentAnalysisService] Analyzing query: {sanitize_query(request.query)}")
            
            # Try quick heuristic check first
            heuristic_result = self.intent_analyzer.quick_heuristic_check(request.query)
            
            if heuristic_result:
                # Heuristic gave us a confident result
                processing_time_ms = int((time.time() - start_time) * 1000)
                
                print(f"[IntentAnalysisService] Heuristic analysis complete: needs_context={heuristic_result['needs_context']}, confidence={heuristic_result['confidence_score']}")
                
                return IntentAnalysisResponse(
                    needs_context=heuristic_result["needs_context"],
                    confidence_score=heuristic_result["confidence_score"],
                    reasoning=heuristic_result["reasoning"],
                    metadata={
                        "request_id": str(uuid.uuid4()),
                        "processing_time_ms": processing_time_ms,
                        "method": "heuristic_analysis"
                    }
                )
            else:
                # Need LLM analysis
                print(f"[IntentAnalysisService] Heuristic inconclusive, using LLM analysis")
                
                intent_result = await self.intent_analyzer.analyze_query_intent(request.query, request.user_id)
                
                processing_time_ms = int((time.time() - start_time) * 1000)
                
                print(f"[IntentAnalysisService] LLM analysis complete: needs_context={intent_result['needs_context']}, confidence={intent_result['confidence_score']}")
                
                return IntentAnalysisResponse(
                    needs_context=intent_result["needs_context"],
                    confidence_score=intent_result["confidence_score"],
                    reasoning=intent_result["reasoning"],
                    metadata={
                        "request_id": str(uuid.uuid4()),
                        "processing_time_ms": processing_time_ms,
                        "method": "llm_analysis"
                    }
                )
            
        except Exception as e:
            print(f"[IntentAnalysisService] Error processing intent analysis request: {str(e)}")
            import traceback
            traceback.print_exc()
            
            # Fallback to safe default
            return IntentAnalysisResponse(
                needs_context=True,
                confidence_score=0.5,
                reasoning=f"Intent analysis failed: {str(e)}. Defaulting to context search for safety.",
                metadata={
                    "request_id": str(uuid.uuid4()),
                    "processing_time_ms": 0,
                    "method": "error_fallback",
                    "error": str(e)
                }
            )


# Create singleton instance
intent_analysis_service = IntentAnalysisService()
