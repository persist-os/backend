"""
Smart Notes Inline API Routes.

Provides endpoints for the inline AI assistant functionality:
- Generic writing (Ask AI Anything)
- Type-specific analysis (delegates to smart-note-typed)
- Idea suggestions (delegates to smart-note-ideas)
"""
from fastapi import APIRouter, HTTPException, Request, status
from typing import Dict, Any, Optional, List
from pydantic import BaseModel, Field
from app.agents.smart_notes_inline.generic_writing_agent import create_generic_writing_agent
from app.user_persona_toolkit.crystal_service import CrystalService
from app.convex_toolkit.api.crystal_shards_convex import search_shards_for_inline_writing
import logging
from app.models.smart_note_models import GenericWritingRequest, GenericWritingResponse, SmartNoteAnalysisRequest, NoteIdeaSuggestionsRequest


logger = logging.getLogger("smart_notes_inline")

# Router setup
router = APIRouter(
    prefix="/smart-notes-inline",
    tags=["Smart Notes Inline"],
    responses={404: {"description": "Not found"}},
)

def get_user_id(request: Request) -> str:
    """Extract user ID from request state."""
    user_id = getattr(request.state, "user_id", None)
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, 
            detail="User ID not found in request state (authentication failed)"
        )
    return user_id


def extract_search_params_from_note_context(
    note_title: Optional[str] = None,
    note_content: Optional[str] = None,
    platform: Optional[str] = None,
    tags: Optional[List[str]] = None,
    user_prompt: Optional[str] = None
) -> Dict[str, Any]:
    """
    Extract search parameters for Convex shard search from note context.
    No LLM calls - just keyword extraction for efficient Convex querying.
    
    Args:
        note_title: Title of the current note
        note_content: Content of the current note
        platform: Platform/context of the note
        tags: Tags associated with the note
        user_prompt: User's actual request/prompt (PRIMARY source for keywords)
        
    Returns:
        Dictionary with dimensions, tags, and keywords for Convex search
    """
    # Stopwords to filter out
    stopwords = {
        'the', 'a', 'an', 'and', 'or', 'but', 'in', 'on', 'at', 'to', 'for', 
        'of', 'with', 'by', 'from', 'as', 'is', 'was', 'are', 'were', 'been',
        'be', 'have', 'has', 'had', 'do', 'does', 'did', 'will', 'would', 'could',
        'should', 'may', 'might', 'can', 'this', 'that', 'these', 'those',
        'i', 'you', 'he', 'she', 'it', 'we', 'they', 'me', 'him', 'her', 'us', 'them',
        'my', 'your', 'his', 'its', 'our', 'their', 'what', 'which', 'who', 'when',
        'where', 'why', 'how', 'please', 'provide', 'give', 'any', 'some',
        'empty', 'currently', 'general', 'suggestions', 'write', 'help'
    }
    
    # Extract keywords from note context (convert to lowercase for matching)
    keywords = set()
    
    # PRIMARY: Extract keywords from user's prompt (most relevant)
    if user_prompt:
        prompt_keywords = [
            word.lower() for word in user_prompt.split() 
            if len(word) > 3 and word.lower() not in stopwords
        ]
        keywords.update(prompt_keywords)
        logger.info(f"[KeywordExtraction] From user prompt: {prompt_keywords}")
    
    # SECONDARY: Add significant words from title
    if note_title:
        title_keywords = [
            word.lower() for word in note_title.split() 
            if len(word) > 3 and word.lower() not in stopwords
        ]
        keywords.update(title_keywords)
    
    if platform:
        keywords.add(platform.lower())
    
    # TERTIARY: Only use note content if we have very few keywords from prompt
    if len(keywords) < 3 and note_content:
        content_sample = note_content[:300].lower()
        content_keywords = [
            word.lower() for word in content_sample.split() 
            if len(word) > 4 and word.lower() not in stopwords
        ]
        keywords.update(content_keywords[:5])  # Limit to top 5 from content
    
    # Potential dimensions based on common keywords (simple heuristics)
    dimension_mapping = {
        "career": ["work", "job", "career", "professional", "business", "startup", "company"],
        "creativity": ["creative", "art", "design", "writing", "music", "craft", "poem", "poetry", "story", "novel"],
        "relationships": ["relationship", "friend", "family", "connection", "social", "love", "romance", "dating"],
        "health": ["health", "fitness", "exercise", "wellness", "mental"],
        "learning": ["learn", "study", "education", "course", "skill"],
        "goals": ["goal", "objective", "target", "achieve", "accomplish"],
        "values": ["value", "principle", "believe", "important", "matter"],
    }
    
    # Detect likely dimensions
    detected_dimensions = []
    for dimension, dimension_keywords in dimension_mapping.items():
        if any(kw in keywords for kw in dimension_keywords):
            detected_dimensions.append(dimension)
    
    # Limit keywords to most relevant (top 10)
    keyword_list = list(keywords)[:10]
    
    logger.info(
        f"[NoteContextAnalysis] Extracted search params | "
        f"Dimensions: {detected_dimensions} | "
        f"Tags: {tags} | "
        f"Keywords: {keyword_list[:5]}"
    )
    
    return {
        "dimensions": detected_dimensions if detected_dimensions else None,
        "tags": tags if tags else None,
        "keywords": keyword_list if keyword_list else None
    }

@router.post("/generic-writing", response_model=GenericWritingResponse)
async def ask_ai_anything(
    request: Request,
    body: GenericWritingRequest
) -> GenericWritingResponse:
    """
    Generic writing agent endpoint for "Ask AI Anything" functionality.
    
    Takes the current note context and user prompt, returns content continuation
    that can be appended directly to the note body.
    """
    user_id = get_user_id(request)
    
    try:
        logger.info(f"🚀 [InlineWriting] STARTING NEW DYNAMIC SHARD SEARCH for user {user_id}")
        
        # Extract search parameters from note context AND user prompt
        search_params = extract_search_params_from_note_context(
            note_title=body.title,
            note_content=body.noteContent,
            platform=body.platform,
            tags=body.tags,
            user_prompt=body.userPrompt  # CRITICAL: Pass user's actual request
        )
        
        logger.info(f"📊 [InlineWriting] Extracted search params: {search_params}")
        
        # Search through ALL shards dynamically using Convex
        logger.info(f"🔍 [InlineWriting] Calling search_shards_for_inline_writing...")
        matched_shards = await search_shards_for_inline_writing(
            user_id=user_id,
            dimensions=search_params.get("dimensions"),
            tags=search_params.get("tags"),
            keywords=search_params.get("keywords"),
            limit=50  # Get top 50 matches from potentially thousands of shards
        )
        
        logger.info(
            f"✅ [InlineWriting] Dynamic shard search COMPLETE for user {user_id}: "
            f"Found {len(matched_shards)} relevant shards from full corpus"
        )
        
        # Use ContextEnrichmentService for proper user info and shard search
        from app.agents.shared.context_enrichment_service import context_enrichment_service
        
        # Prepare shard search parameters from our extracted search params
        shard_params = {
            "limit": 50,  # Get top 50 matches
            "dimensions": search_params.get("dimensions"),
            "tags": search_params.get("tags"), 
            "keywords": search_params.get("keywords"),
            "min_confidence": None  # No confidence filter
        }
        
        # Use context enrichment service with vector search for shards
        enrichment_result = await context_enrichment_service.enrich_context(
            user_id=user_id,
            user_message=body.userPrompt,  # Use user's prompt for vector search
            use_vector_search=True,
            vector_search_limit=5,
            vector_search_threshold=0.35,
            content_types=["note", "crystal", "conversation", "shard"],
            include_user_info=True,
            shard_params=shard_params
        )
        
        # Extract user info from enrichment result
        user_info = enrichment_result.get("user_data_raw")
        if not user_info:
            # Fallback if enrichment fails
            user_info = {
                "user": None,
                "crystals": {
                    "user_id": user_id,
                    "shards": matched_shards,
                    "crystals": []
                }
            }
        
        # Prepare notepad context for the agent
        notepad_context = {
            "content": body.noteContent,
            "title": body.title,
            "platform": body.platform,
            "tags": body.tags
        }
        
        # Create agent instance with context
        agent = create_generic_writing_agent(
            user_id=user_id,
            user_info=user_info,
            notepad_context=notepad_context
        )
        
        # Prepare the user message for the agent
        context_parts = []
        
        # Add note context
        if body.title:
            context_parts.append(f"Note Title: {body.title}")
        
        if body.platform:
            context_parts.append(f"Platform: {body.platform}")
            
        if body.tags:
            context_parts.append(f"Tags: {', '.join(body.tags)}")
        
        context_parts.append(f"Current Note Content:\n{body.noteContent}")
        context_parts.append(f"User Request: {body.userPrompt}")
        
        # Combine context into user message
        user_message = "\n\n".join(context_parts)
        
        # Use the enriched context from the service
        enriched_context = enrichment_result.get("user_info_formatted", "")
        if enriched_context:
            user_message = f"{enriched_context}\n\n=== USER MESSAGE ===\n{user_message}"
        
        # === DEBUG LOGGING (LOCAL ONLY) ===
        # Log complete context compilation for debugging
        import os
        is_local = os.getenv("ENVIRONMENT", "development") == "development"
        
        if is_local:
            logger.info("=" * 80)
            logger.info("📋 [DEBUG - LOCAL ONLY] COMPLETE CONTEXT COMPILATION")
            logger.info("=" * 80)
            
            # Log enrichment result structure
            metadata = enrichment_result.get("enrichment_metadata", {})
            
            logger.info(f"👤 USER INFO:")
            logger.info(f"   - User Info Fetched: {metadata.get('user_info_fetched', False)}")
            logger.info(f"   - Crystal Count: {metadata.get('crystal_count', 0)}")
            logger.info(f"   - Shard Count: {metadata.get('shard_count', 0)}")
            
            logger.info(f"🔍 SEARCH RESULTS:")
            logger.info(f"   - Vector Search: {metadata.get('vector_search_performed', False)}")
            logger.info(f"   - Shard Search: {metadata.get('shard_search_performed', False)}")
            logger.info(f"   - Relevant Content: {metadata.get('relevant_content_count', 0)}")
            logger.info(f"   - Relevant Shards: {metadata.get('relevant_shard_count', 0)}")
            
            # Log shard details from enrichment
            shard_results = enrichment_result.get("shard_results", [])
            if shard_results:
                logger.info(f"📝 ENRICHED SHARD DETAILS (showing first 3):")
                for idx, shard in enumerate(shard_results[:3], 1):
                    logger.info(f"   Shard {idx}:")
                    logger.info(f"      - Dimension: {shard.get('dimension', 'N/A')}")
                    logger.info(f"      - Quote Length: {len(shard.get('exact_quote', ''))} chars")
                    logger.info(f"      - Confidence: {shard.get('confidence_level', 'N/A')}")
                    logger.info(f"      - Tags: {shard.get('tags', [])}")
            else:
                logger.info("⚠️  No enriched shard results available")
            
            # Log note context
            logger.info(f"📄 NOTE CONTEXT:")
            logger.info(f"   - Title: {body.title or 'N/A'}")
            logger.info(f"   - Platform: {body.platform or 'N/A'}")
            logger.info(f"   - Tags: {body.tags or []}")
            logger.info(f"   - Content Length: {len(body.noteContent)} chars")
            logger.info(f"   - User Prompt Length: {len(body.userPrompt)} chars")
            
            # Log message metadata only (no actual content for privacy)
            logger.info(f"📨 COMPLETE COMPILED MESSAGE - Length: {len(user_message)} chars")
            
            logger.info("=" * 80)
            logger.info("END DEBUG CONTEXT")
            logger.info("=" * 80)
        
        # Run the generic writing agent with user message
        result = await agent.arun(
            user_message,
            user_id=user_id
        )
        
        # Extract continuation from result - now expects raw string content
        continuation = ""
        if isinstance(result, str):
            continuation = result
        elif hasattr(result, 'content'):
            # Handle RunOutput object from agno
            if isinstance(result.content, str):
                continuation = result.content
            else:
                continuation = str(result.content)
        else:
            continuation = str(result)
        
        if not continuation or not continuation.strip():
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Agent returned empty continuation"
            )
        
        logger.info(f"Successfully generated continuation for user {user_id}")
        
        return GenericWritingResponse(
            success=True,
            continuation=continuation,
            metadata={
                "user_id": user_id,
                "note_id": body.noteId,
                "platform": body.platform,
                "prompt_length": len(body.userPrompt),
                "note_length": len(body.noteContent)
            }
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error in generic writing: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to generate continuation: {str(e)}"
        )

@router.get("/health")
async def health_check() -> Dict[str, Any]:
    """Health check endpoint for smart notes inline system."""
    return {
        "success": True,
        "data": {
            "status": "healthy",
            "system": "smart_notes_inline",
            "endpoints": [
                "/generic-writing",
                "/smart-note-analysis", 
                "/note-idea-suggestions"
            ]
        }
    } 