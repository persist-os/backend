"""
Context Grading Service

Handles the business logic for grading vector search results for relevance.
Extracted from routes/chat.py to improve separation of concerns.
"""
import logging
import time
import uuid
from typing import List
from app.models.chat_models import GradeContextRequest, GradeContextResponse, RelevantContextItem, GradingSummary
from app.agents.chat_engine.context.context_grader import context_grader
from app.utility.log_sanitizer import sanitize_query, sanitize_user_id_for_log

logger = logging.getLogger(__name__)


class ContextGradingService:
    """Service for handling context grading business logic."""
    
    def __init__(self):
        self.context_grader = context_grader
    
    async def grade_context_relevance(self, request: GradeContextRequest) -> GradeContextResponse:
        """
        Grade vector search results for relevance to user query.
        
        Args:
            request: The context grading request
            
        Returns:
            GradeContextResponse with grading results
        """
        try:
            # Removed verbose user_id logging - not needed
            
            # Handle empty vector search results
            if not request.vector_search_results:
                return GradeContextResponse(
                    relevant_context=[],
                    grading_summary=GradingSummary(
                        total_items=0,
                        relevant_items=0,
                        confidence_score=0.0
                    ),
                    metadata={
                        "request_id": str(uuid.uuid4()),
                        "processing_time_ms": 0
                    }
                )
            
            # Record start time
            start_time = time.time()
            
            # Removed verbose query logging - not needed for production
            
            # Grade the context using the context_grader
            vector_results = [item.dict() for item in request.vector_search_results]
            grading_result = await self.context_grader.grade_context_relevance(request.query, vector_results)
            
            # Calculate processing time
            processing_time_ms = int((time.time() - start_time) * 1000)
            
            # Removed verbose completion logging - not needed for production
            
            # Format response
            relevant_items = [
                RelevantContextItem(**item) 
                for item in grading_result["relevant_context"]
            ]
            
            return GradeContextResponse(
                relevant_context=relevant_items,
                grading_summary=GradingSummary(**grading_result["grading_summary"]),
                metadata={
                    "request_id": str(uuid.uuid4()),
                    "processing_time_ms": processing_time_ms
                }
            )
            
        except Exception as e:
            logger.error(f"[ContextGradingService] Error processing grading request: {str(e)}", exc_info=True)
            raise Exception(f"Error grading context: {str(e)}")


# Create singleton instance
context_grading_service = ContextGradingService()
