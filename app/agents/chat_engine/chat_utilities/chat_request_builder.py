"""
Request builder for chat requests.
Handles validation, authentication, mention parsing, and context extraction.
"""
from typing import Dict, Any, Union
from fastapi import Request
from app.models.chat_models import ChatRequest
from app.auth.auth_service import auth_service
from app.utility import validate_required_fields
from app.utility.log_sanitizer import sanitize_request_data, log_request_metadata
from app.agents.chat_engine.context.context_grader import context_grader
from app.agents.chat_engine.context.chat_context_processors import MentionResolver, ContentContextMerger


class ChatRequestBuilder:
    """Builds and validates chat requests with all necessary context."""
    
    def __init__(self):
        self.mention_resolver = MentionResolver()
        self.context_merger = ContentContextMerger()
    
    async def build_chat_request(self, request: ChatRequest, http_request: Request) -> Union[ChatRequest, Dict[str, Any]]:
        """Build a complete chat request from the incoming request."""
        try:
            # Log sanitized request metadata only
            sanitized_data = sanitize_request_data(request.dict())
            print(f"[ChatRequestBuilder] Building request: {sanitized_data}")
            
            # Validate basic requirements (only query is required initially)
            if not validate_required_fields(request.dict(), ['query']):
                print(f"[ChatRequestBuilder] Validation failed: missing required fields")
                return {"response": "Invalid request parameters", "status": "error"}
            
            # Check for empty query
            if not request.query or not request.query.strip():
                return {"response": "Query cannot be empty", "status": "error"}
            
            # Authenticate user and set user_id
            authenticated_user_id = await self._authenticate_user(http_request)
            request.user_id = authenticated_user_id
            
            # Validate the request
            request.validate()
            
            # Process notepad context
            self._process_notepad_context(request)
            
            # Parse and resolve @ mentions
            await self._process_mentions(request)
            
            # Extract user context
            self._extract_user_context(request)
            
            # Detect context types
            self._detect_context_types(request)
            
            # 🎯 CRITICAL: Fetch project_id from conversation for PostActions
            # Every conversation now has a project (Phase 1 unified assignments)
            if request.session_id and not request.project_id:
                await self._fetch_project_from_conversation(request)
            
            return request
            
        except Exception as e:
            print(f"[ChatRequestBuilder] Error building request: {str(e)}")
            return {"response": "Invalid request parameters", "status": "error"}
    
    async def _authenticate_user(self, http_request: Request) -> str:
        """Authenticate the user and return user ID."""
        # Get the authenticated user ID from request state (set by middleware)
        if hasattr(http_request.state, "user_id") and http_request.state.user_id:
            return http_request.state.user_id
        else:
            # Fallback authentication if middleware didn't run
            return await auth_service.authenticate_request(http_request)
    
    def _process_notepad_context(self, request: ChatRequest):
        """Process and normalize notepad context."""
        if request.notepad_context:
            request.notepad_context = {
                "title": request.notepad_context.get('title', 'No title'),
                "content": request.notepad_context.get('content', '')
            }
    
    async def _process_mentions(self, request: ChatRequest):
        """Parse and resolve @ mentions from the user message."""
        try:
            resolved_mentions, cleaned_query = await self.mention_resolver.parse_and_resolve_mentions(
                request.query, request.user_id
            )
            
            if resolved_mentions:
                # Merge @ mentions with existing content context
                request.content_context = self.context_merger.merge_content_context(
                    request.content_context, resolved_mentions
                )
                request.query = cleaned_query
                
        except Exception as e:
            print(f"[ChatRequestBuilder] Error parsing @ mentions: {str(e)}")
            # Continue without @ mention resolution if there's an error
    
    def _extract_user_context(self, request: ChatRequest):
        """Extract user context from vector search metadata."""
        has_vs_metadata = bool(request.vector_search_metadata)
        print(f"[ChatRequestBuilder] Vector search metadata present: {has_vs_metadata}")
        
        user_context, context_was_graded, grading_metadata = context_grader.extract_user_context(
            request.vector_search_metadata or {}
        )
        
        # Set the attributes directly now that they're defined in the model
        request.user_context = user_context
        request.context_was_graded = context_was_graded
        request.grading_metadata = grading_metadata
    
    def _detect_context_types(self, request: ChatRequest):
        """Detect different types of context in the request."""
        # AI insights context detection
        is_ai_insights_context = (
            request.content_context and 
            request.content_context.get('platform') == 'ai-insights' and 
            request.content_context.get('fullInsight')
        )
        
        # Mentions context detection
        is_mentions_context = (
            request.content_context and 
            request.content_context.get('mentions') and 
            len(request.content_context.get('mentions', [])) > 0
        )
        
        # Set the attributes directly now that they're defined in the model
        request.is_ai_insights_context = is_ai_insights_context
        request.is_mentions_context = is_mentions_context
    
    async def _fetch_project_from_conversation(self, request: ChatRequest):
        """
        Fetch project_id from conversation.
        
        CRITICAL: Every conversation now has a project (Phase 1 unified assignments).
        This ensures PostActions can access project_id for fingerprint updates
        and decision engine triggers.
        """
        try:
            from app.convex_toolkit.api.chat_convex import get_conversation_by_id
            
            result = await get_conversation_by_id(request.user_id, request.session_id)
            
            if result.get("success"):
                conversation = result.get("conversation", {})
                project_id = conversation.get("projectId")
                
                if project_id:
                    request.project_id = project_id
                    print(f"[ChatRequestBuilder] ✅ Fetched project_id from conversation: {project_id}")
                else:
                    print(f"[ChatRequestBuilder] ⚠️ Conversation {request.session_id} has no project_id")
            else:
                print(f"[ChatRequestBuilder] ⚠️ Could not fetch conversation: {result.get('error')}")
                
        except Exception as e:
            print(f"[ChatRequestBuilder] ❌ Error fetching project_id from conversation: {str(e)}")
            # Don't fail the request, just continue without project_id
