"""
Chat orchestrator that handles routing different types of chat requests
to appropriate processors and agents.
"""
from typing import Dict, Any
from app.models.chat_models import ChatRequest
from app.agents.chat_engine.chat_agent import chat_agent
from app.agents.chat_engine.context.chat_context_processors import MentionsContextProcessor, AIInsightsContextProcessor

class ChatOrchestrator:
    """Orchestrates chat processing based on context type."""
    
    def __init__(self):
        self.mentions_processor = MentionsContextProcessor()
        self.ai_insights_processor = AIInsightsContextProcessor()
    
    async def process_chat_request(self, request: ChatRequest) -> Dict[str, Any]:
        """
        Process a chat request and route to appropriate handler.
        
        Args:
            request: The validated and prepared chat request
            
        Returns:
            Chat response dictionary
        """
        try:
            # Route based on context type
            if request.is_mentions_context:
                print(f"[ChatOrchestrator] Processing mentions context")
                result = await self.mentions_processor.process_mentions_context(
                    request, request.user_context
                )
            elif request.is_ai_insights_context:
                print(f"[ChatOrchestrator] Processing AI insights context")
                result = await self.ai_insights_processor.process_ai_insights_context(
                    request, request.user_context
                )
            else:
                print(f"[ChatOrchestrator] Processing general chat request")
                result = await self._process_general_chat(request)
            
            # Post-process the result
            return self._post_process_result(result, request)
            
        except Exception as e:
            print(f"[ChatOrchestrator] Error processing chat request: {str(e)}")
            import traceback
            traceback.print_exc()
            return {
                "response": "Something went wrong. Please try again later.",
                "status": "error",
                "session_id": request.session_id,
                "metadata": {"error": str(e)}
            }
    
    async def _process_general_chat(self, request: ChatRequest) -> Dict[str, Any]:
        """Process a general chat request without special context."""
        print(
            f"[ChatOrchestrator] General chat config - "
            f"has_user_context: {bool(request.user_context)}, "
            f"has_notepad: {bool(request.notepad_context)}, "
            f"has_files: {bool(request.file_attachments)}"
        )
        
        result = await chat_agent.process_message(
            input_text=request.query,
            user_id=request.user_id,
            is_first_message=request.is_first_message,
            session_id=request.session_id,
            user_info=request.user_context,
            notepad_context=request.notepad_context,
            file_attachments=request.file_attachments,
            # Pass project/widget context
            project_id=request.project_id,
            widget_id=request.widget_id,
            widget_output_id=request.widget_output_id,
            conversation_type=request.conversation_type
        )
        return result
    
    async def process_chat_request_stream(self, request: ChatRequest):
        """
        Process a streaming chat request and yield real-time response chunks.
        
        Args:
            request: The validated and prepared chat request
            
        Yields:
            SSE-formatted chunks: data: {json}\n\n
        """
        import json
        
        try:
            print(
                f"[ChatOrchestrator] Streaming chat config - "
                f"has_user_context: {bool(request.user_context)}, "
                f"has_notepad: {bool(request.notepad_context)}, "
                f"has_files: {bool(request.file_attachments)}"
            )
            
            # Stream the chat response from the agent
            async for chunk in chat_agent.process_message_stream(
                input_text=request.query,
                user_id=request.user_id,
                is_first_message=request.is_first_message,
                session_id=request.session_id,
                user_info=request.user_context,
                notepad_context=request.notepad_context,
                file_attachments=request.file_attachments,
                project_id=request.project_id,
                widget_id=request.widget_id,
                widget_output_id=request.widget_output_id,
                conversation_type=request.conversation_type
            ):
                yield chunk
            
        except Exception as e:
            print(f"[ChatOrchestrator] Error processing streaming request: {str(e)}")
            import traceback
            traceback.print_exc()
            error_data = json.dumps({"type": "error", "data": str(e)})
            yield f"data: {error_data}\n\n"
    
    def _post_process_result(self, result: Dict[str, Any], request: ChatRequest) -> Dict[str, Any]:
        """Post-process the chat result with common metadata and cleanup."""
        # Ensure metadata exists and is a dictionary
        if 'metadata' not in result or not isinstance(result['metadata'], dict):
            result['metadata'] = {}
        
        # Move suggestions to root level if they exist in metadata
        if 'suggestions' in result.get('metadata', {}):
            result['suggestions'] = result['metadata']['suggestions']
        
        # Ensure we don't have a leftover onboarding flag
        if result["metadata"].get("is_onboarding"):
            result["metadata"]["is_onboarding"] = False
        
        # Add grading metadata to final response
        if request.context_was_graded and request.grading_metadata:
            result['metadata']['context_graded'] = True
            result['metadata']['grading_summary'] = request.grading_metadata
            print(f"[ChatOrchestrator] Added grading metadata: {request.grading_metadata.get('relevant_items', 0)}/{request.grading_metadata.get('total_items', 0)} items relevant")
        else:
            result['metadata']['context_graded'] = False
        
        # Log session ID changes
        if result.get("session_id") != request.session_id:
            print(f"[ChatOrchestrator] Session ID changed from {request.session_id} to {result.get('session_id')}")
        else:
            print(f"[ChatOrchestrator] Returning session_id: {result.get('session_id')}")
        
        return result
