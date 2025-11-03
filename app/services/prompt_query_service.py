"""
Prompt Query Service

Intelligent querying and composition of prompt blocks from Convex.

Features:
- Tag-based prompt discovery
- Scope hierarchy (platform → project → widget → operation)
- Effectiveness-based ranking (learned prompts float to top)
- Redis caching for platform blocks (5 min TTL)
- Context variable substitution

Pattern:
- Follows CONVEX_SAVE_ABSOLUTE_LAW (uses ConvexResponse)
- Async-first design
- Fail-safe (returns sensible defaults on errors)
"""

import asyncio
import hashlib
import json
import logging
import re
from typing import Dict, Any, List, Optional
from pydantic import BaseModel, Field, ConfigDict

from app.convex_toolkit.api.base import call_convex_api
from app.convex_toolkit.convex_response_handler import unwrap_convex_response
from app.convex_toolkit.models.base import ConvexResponse
from app.rate_limiter.redis_client import execute_with_retry, get_redis_client

logger = logging.getLogger(__name__)


class PromptBlock(BaseModel):
    """
    Prompt block model (matches Convex schema).
    """
    id: str = Field(alias="_id")
    content: str
    type: str  # "block" | "fragment" | "complete" | "learned"
    tags: List[str]
    scope: str  # "platform" | "project" | "widget" | "operation" | "user"
    scope_id: Optional[str] = Field(default=None, alias="scopeId")
    effectiveness: float = 1.0
    usage_count: int = Field(default=0, alias="usageCount")
    success_rate: float = Field(default=1.0, alias="successRate")
    version: str = "1.0.0"
    parent_id: Optional[str] = Field(default=None, alias="parentId")
    created_by: str = Field(alias="createdBy")
    description: Optional[str] = None
    
    model_config = ConfigDict(
        populate_by_name=True,
        use_enum_values=True,
        extra='ignore'  # Ignore _creationTime and other Convex fields
    )


class PromptQueryContext(BaseModel):
    """
    Context for querying prompts.
    """
    # Identity
    user_id: str
    project_id: Optional[str] = None
    widget_id: Optional[str] = None
    operation: Optional[str] = None
    
    # Query parameters
    tags: List[str] = []
    scope_filter: Optional[str] = None  # If provided, only return this scope
    
    # Composition context
    template_vars: Dict[str, Any] = {}
    
    # Preferences
    prefer_learned: bool = True  # Prefer higher effectiveness blocks
    max_blocks: int = 10  # Limit number of blocks returned
    min_effectiveness: float = 0.5  # Filter out low-performing blocks


class PromptQueryService:
    """
    Service for querying and composing prompt blocks.
    
    Responsibilities:
    - Query Convex for relevant blocks
    - Rank by effectiveness
    - Compose complete prompts
    - Cache platform blocks
    """
    
    # Cache TTLs
    PLATFORM_BLOCKS_TTL = 300  # 5 minutes - platform blocks change rarely
    
    # Cache key prefix
    KEY_PLATFORM_BLOCKS = "prompts:platform"
    
    def __init__(self):
        self._last_query_blocks: List[PromptBlock] = []
    
    async def query_blocks(
        self,
        context: PromptQueryContext
    ) -> ConvexResponse[List[PromptBlock]]:
        """
        Query prompt blocks based on context.
        
        Algorithm:
        1. Query platform blocks (cached)
        2. Query project blocks (if project_id)
        3. Query widget blocks (if widget_id)
        4. Query operation blocks (if operation)
        5. Merge and rank by effectiveness
        6. Return top N blocks
        
        Args:
            context: Query context with tags, scope, preferences
            
        Returns:
            ConvexResponse containing list of PromptBlock objects
        """
        try:
            all_blocks: List[PromptBlock] = []
            
            # 1. Query platform blocks (cached)
            platform_blocks = await self._query_platform_blocks_cached(context.tags)
            if platform_blocks.success and platform_blocks.data:
                all_blocks.extend(platform_blocks.data)
            
            # 2. Query project blocks if applicable
            if context.project_id:
                project_blocks = await self._query_scope_blocks(
                    scope="project",
                    scope_id=context.project_id,
                    tags=context.tags
                )
                if project_blocks.success and project_blocks.data:
                    all_blocks.extend(project_blocks.data)
            
            # 3. Query widget blocks if applicable
            if context.widget_id:
                widget_blocks = await self._query_scope_blocks(
                    scope="widget",
                    scope_id=context.widget_id,
                    tags=context.tags
                )
                if widget_blocks.success and widget_blocks.data:
                    all_blocks.extend(widget_blocks.data)
            
            # 4. Query operation blocks if applicable
            if context.operation:
                operation_blocks = await self._query_scope_blocks(
                    scope="operation",
                    scope_id=context.operation,
                    tags=context.tags
                )
                if operation_blocks.success and operation_blocks.data:
                    all_blocks.extend(operation_blocks.data)
            
            # 5. Rank and filter
            ranked_blocks = self._rank_blocks(
                blocks=all_blocks,
                prefer_learned=context.prefer_learned,
                min_effectiveness=context.min_effectiveness
            )
            
            # 6. Limit results
            top_blocks = ranked_blocks[:context.max_blocks]
            
            # Store for tracking
            self._last_query_blocks = top_blocks
            
            logger.info(
                f"[PromptQuery] Found {len(top_blocks)} blocks "
                f"(platform={len(platform_blocks.data or [])}, "
                f"project={len(project_blocks.data or []) if context.project_id else 0}, "
                f"widget={len(widget_blocks.data or []) if context.widget_id else 0})"
            )
            
            return ConvexResponse(success=True, data=top_blocks)
            
        except Exception as e:
            logger.error(f"[PromptQuery] Query failed: {e}", exc_info=True)
            return ConvexResponse(success=False, error=f"Query failed: {str(e)}")
    
    async def _query_platform_blocks_cached(
        self,
        tags: List[str]
    ) -> ConvexResponse[List[PromptBlock]]:
        """
        Query platform blocks with caching.
        
        Platform blocks change rarely, so we cache aggressively.
        """
        # Create cache key from tags
        tags_key = hashlib.md5(json.dumps(sorted(tags)).encode()).hexdigest()
        cache_key = f"{self.KEY_PLATFORM_BLOCKS}:{tags_key}"
        
        # Try cache first
        try:
            redis_client = await get_redis_client()
            if redis_client:
                cached = await redis_client.get(cache_key)
                if cached:
                    blocks_data = json.loads(cached)
                    blocks = [PromptBlock(**b) for b in blocks_data]
                    logger.debug(f"[PromptQuery] Platform cache HIT - {len(blocks)} blocks")
                    return ConvexResponse(success=True, data=blocks)
        except Exception as e:
            logger.warning(f"[PromptQuery] Cache read failed: {e}")
        
        # Cache miss - query Convex
        logger.debug("[PromptQuery] Platform cache MISS - querying Convex")
        response = await self._query_scope_blocks(scope="platform", scope_id=None, tags=tags)
        
        # Cache for next time
        if response.success and response.data:
            try:
                redis_client = await get_redis_client()
                if redis_client:
                    blocks_json = json.dumps([b.model_dump() for b in response.data])
                    await redis_client.setex(
                        cache_key,
                        self.PLATFORM_BLOCKS_TTL,
                        blocks_json
                    )
            except Exception as e:
                logger.warning(f"[PromptQuery] Cache write failed: {e}")
        
        return response
    
    async def _query_scope_blocks(
        self,
        scope: str,
        scope_id: Optional[str],
        tags: List[str]
    ) -> ConvexResponse[List[PromptBlock]]:
        """
        Query blocks for a specific scope.
        
        Uses Convex queryPromptsByScope query.
        """
        try:
            # Build args - only include scopeId if it's not None
            args = {
                "scope": scope,
                "limit": 50
            }
            if scope_id is not None:
                args["scopeId"] = scope_id
            
            response = await call_convex_api(
                path="api/prompts/query/scope",
                method="POST",
                args=args
            )
            
            unwrapped = unwrap_convex_response(response, context=f"query_{scope}_blocks")
            
            # LAW #2: Use attributes, not .get()
            if not unwrapped.success:
                logger.warning(f"[PromptQuery] Query {scope} blocks failed: {unwrapped.error}")
                return ConvexResponse(success=False, error=unwrapped.error)
            
            # Parse into PromptBlock objects
            blocks = [PromptBlock(**block_data) for block_data in unwrapped.data]
            
            return ConvexResponse(success=True, data=blocks)
            
        except Exception as e:
            logger.error(f"[PromptQuery] Query {scope} blocks exception: {e}", exc_info=True)
            return ConvexResponse(success=False, error=f"Query failed: {str(e)}")
    
    def _rank_blocks(
        self,
        blocks: List[PromptBlock],
        prefer_learned: bool,
        min_effectiveness: float
    ) -> List[PromptBlock]:
        """
        Rank blocks by effectiveness and filter.
        
        Algorithm:
        1. Filter out blocks below min_effectiveness
        2. Sort by effectiveness (descending)
        3. Remove duplicates (keep highest effectiveness)
        4. Return ranked list
        """
        # Filter by effectiveness
        filtered = [b for b in blocks if b.effectiveness >= min_effectiveness]
        
        # Sort by effectiveness (higher is better)
        if prefer_learned:
            # Learned blocks with high effectiveness float to top
            sorted_blocks = sorted(
                filtered,
                key=lambda b: (
                    b.effectiveness,
                    1 if b.type == "learned" else 0,
                    b.usage_count
                ),
                reverse=True
            )
        else:
            # Just sort by effectiveness
            sorted_blocks = sorted(
                filtered,
                key=lambda b: b.effectiveness,
                reverse=True
            )
        
        # Remove duplicates by content (keep first, which has highest effectiveness)
        seen_content = set()
        unique_blocks = []
        for block in sorted_blocks:
            # Use first 100 chars as fingerprint
            fingerprint = block.content[:100]
            if fingerprint not in seen_content:
                seen_content.add(fingerprint)
                unique_blocks.append(block)
        
        return unique_blocks
    
    def compose_prompt(
        self,
        blocks: List[PromptBlock],
        context_vars: Dict[str, Any]
    ) -> str:
        """
        Compose a complete prompt from blocks with context substitution.
        
        Algorithm:
        1. Group blocks by type (system, instructions, fragments)
        2. Concatenate in logical order
        3. Substitute context variables
        4. Return complete prompt
        
        Args:
            blocks: List of prompt blocks to compose
            context_vars: Variables to substitute (e.g., {"artifacts": [...], "siblings": [...]})
            
        Returns:
            Complete prompt string
        """
        if not blocks:
            logger.warning("[PromptQuery] No blocks to compose, returning empty prompt")
            return ""
        
        # Group blocks by scope for logical ordering
        platform_blocks = [b for b in blocks if b.scope == "platform"]
        project_blocks = [b for b in blocks if b.scope == "project"]
        widget_blocks = [b for b in blocks if b.scope == "widget"]
        operation_blocks = [b for b in blocks if b.scope == "operation"]
        
        # Compose in hierarchy order: platform → project → widget → operation
        sections = []
        
        if platform_blocks:
            sections.append("\n\n".join(b.content for b in platform_blocks))
        
        if project_blocks:
            sections.append("\n\n".join(b.content for b in project_blocks))
        
        if widget_blocks:
            sections.append("\n\n".join(b.content for b in widget_blocks))
        
        if operation_blocks:
            sections.append("\n\n".join(b.content for b in operation_blocks))
        
        # Join all sections
        complete_prompt = "\n\n---\n\n".join(sections)
        
        # Substitute context variables
        complete_prompt = self._substitute_variables(complete_prompt, context_vars)
        
        logger.info(
            f"[PromptQuery] Composed prompt: {len(complete_prompt)} chars from {len(blocks)} blocks "
            f"(platform={len(platform_blocks)}, project={len(project_blocks)}, "
            f"widget={len(widget_blocks)}, operation={len(operation_blocks)})"
        )
        
        return complete_prompt
    
    def _substitute_variables(self, prompt: str, context_vars: Dict[str, Any]) -> str:
        """
        Substitute context variables in prompt.
        
        Supports:
        - {{variable_name}} - simple substitution
        - {{variable_name|default_value}} - with default
        
        Args:
            prompt: Prompt text with {{variables}}
            context_vars: Dictionary of variable values
            
        Returns:
            Prompt with variables substituted
        """
        # Find all {{variable}} patterns
        pattern = r'\{\{([^}|]+)(?:\|([^}]*))?\}\}'
        
        def replacer(match):
            var_name = match.group(1).strip()
            default_value = match.group(2).strip() if match.group(2) else ""
            
            # Get value from context_vars
            value = context_vars.get(var_name, default_value)
            
            # Convert to string if needed
            if isinstance(value, (list, dict)):
                # Use JSON for complex types
                return json.dumps(value, indent=2)
            else:
                return str(value)
        
        substituted = re.sub(pattern, replacer, prompt)
        
        return substituted
    
    def get_last_query_blocks(self) -> List[PromptBlock]:
        """
        Get the blocks used in the last query.
        
        Used for tracking/learning purposes.
        """
        return self._last_query_blocks
    
    async def invalidate_cache(self, scope: str = "all"):
        """
        Invalidate cached prompts.
        
        Args:
            scope: Which cache to invalidate ("platform" or "all")
        """
        try:
            redis_client = get_redis_client()
            if not redis_client:
                return
            
            if scope == "platform" or scope == "all":
                # Delete all platform cache keys
                pattern = f"{self.KEY_PLATFORM_BLOCKS}:*"
                keys = await execute_with_retry(
                    redis_client.keys, pattern, max_retries=1
                )
                if keys:
                    await execute_with_retry(
                        redis_client.delete, *keys, max_retries=1
                    )
                    logger.info(f"[PromptQuery] Invalidated {len(keys)} platform cache keys")
        except Exception as e:
            logger.warning(f"[PromptQuery] Cache invalidation failed: {e}")


# Singleton instance
_prompt_query_service: Optional[PromptQueryService] = None


def get_prompt_query_service() -> PromptQueryService:
    """
    Get the singleton PromptQueryService instance.
    """
    global _prompt_query_service
    if _prompt_query_service is None:
        _prompt_query_service = PromptQueryService()
    return _prompt_query_service

