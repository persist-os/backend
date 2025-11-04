"""
Prompt Query Service
HYBRID SYSTEM: Two-tier prompt loading strategy.

TIER 1 (Platform Prompts - STATIC):
- Location: backend/app/prompts/platform/*.txt
- Loading: Direct file read (no Convex query)
- Why: Stable, vetted, rarely change
- Edit: Code editor + Git commit
- Caching: In-memory (loaded once per service instance)

TIER 2 (Widget/Operation Prompts - DYNAMIC):
- Location: Convex prompts table
- Loading: Convex API query
- Why: Dynamic, learning-enabled, need fast iteration
- Edit: Convex dashboard (instant, no deploy)
- Caching: Redis (5 min TTL)

Waterfall Pattern:
1. Try load platform prompts from files → Found? Use them.
2. No files? Query Convex for platform prompts (fallback).
3. Query Convex for widget/operation prompts (always).
4. Compose all blocks together.

Features:
- Tag-based prompt discovery
- Scope hierarchy (platform → project → widget → operation)
- Effectiveness-based ranking (learned prompts float to top)
- Context variable substitution
- Azure content filter sanitization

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
    agent_type: Optional[str] = None  # e.g., "chat", "widget_artifact_executor"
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
    
    def _load_prompts_from_files(
        self,
        agent_type: Optional[str] = None,
        widget_id: Optional[str] = None,
        operation: Optional[str] = None
    ) -> List[PromptBlock]:
        """
        Load prompts from files (TIER 0 + TIER 1).
        
        CRITICAL: Loads platform blocks FIRST (for all agents), then agent-specific blocks.
        This ensures every agent gets HeyContext identity, mission, and async-first philosophy.
        
        TIER 0 (Platform - ALWAYS loaded):
        - backend/app/prompts/platform/identity.txt
        - backend/app/prompts/platform/mission.txt
        - backend/app/prompts/platform/async_philosophy.txt
        - backend/app/prompts/platform/architecture.txt
        - backend/app/prompts/platform/behavior.txt
        
        TIER 1 (Agent-specific - conditional):
        - backend/app/prompts/{agent_type}/system.txt (if exists)
        - backend/app/prompts/{agent_type}/instructions.txt (if exists)
        - backend/app/prompts/{agent_type}/description.txt (if exists)
        
        Args:
            agent_type: Agent type folder name (e.g., "chat", "widget_artifact_executor")
            widget_id: Widget ID (for widget-specific prompts)
            operation: Operation type (for operation-specific prompts)
        
        Returns:
            List of PromptBlock objects (platform blocks + agent-specific blocks)
        """
        from app.utility import load_prompt  # Existing utility
        
        blocks = []
        
        # ============================================================================
        # TIER 0: Platform blocks (ALWAYS loaded for EVERY agent)
        # ============================================================================
        platform_files = [
            "identity",           # HeyContext identity and role
            "mission",            # Core mission and async-first principles
            "async_philosophy",   # Async execution model
            "architecture",       # System architecture knowledge
            "behavior"            # Core behavioral principles
        ]
        
        platform_blocks_loaded = 0
        for platform_file in platform_files:
            try:
                content = load_prompt(f"platform/{platform_file}")
                if content and content.strip():
                    block = PromptBlock(
                        id=f"platform_{platform_file}",
                        content=content,
                        type="platform",  # Special type for platform blocks
                        tags=["platform", "core", platform_file],
                        scope="platform",
                        scope_id=None,
                        effectiveness=1.0,  # Platform blocks always 1.0 (foundational)
                        usage_count=0,
                        success_rate=1.0,
                        created_by="system",
                        description=f"Platform: {platform_file}"
                    )
                    blocks.append(block)
                    platform_blocks_loaded += 1
                    logger.debug(f"[PromptQuery] ✅ Loaded platform/{platform_file}.txt")
            except FileNotFoundError:
                logger.warning(f"[PromptQuery] ⚠️ Missing platform block: {platform_file}.txt (should exist!)")
            except Exception as e:
                logger.error(f"[PromptQuery] ❌ Failed to load platform/{platform_file}.txt: {e}")
        
        if platform_blocks_loaded > 0:
            logger.info(f"[PromptQuery] ✅ Loaded {platform_blocks_loaded}/5 platform blocks (TIER 0)")
        else:
            logger.error("[PromptQuery] ❌ NO PLATFORM BLOCKS LOADED - agents missing HeyContext identity!")
        
        # ============================================================================
        # TIER 1: Agent-specific blocks (existing logic)
        # ============================================================================
        # Determine folder to load from
        # Priority: agent_type > widget_id > operation
        folder_name = agent_type or widget_id or operation
        
        if not folder_name:
            logger.debug("[PromptQuery] No agent_type/widget_id/operation provided, returning platform blocks only")
            return blocks
        
        # Standard prompt files to try loading
        # Format: filename -> (tags, type)
        standard_files = {
            "system": (["system"], "system"),
            "instructions": (["instructions", "guidelines"], "instructions"),
            "description": (["description"], "description")
        }
        
        agent_blocks_loaded = 0
        for file_name, (tags, file_type) in standard_files.items():
            try:
                content = load_prompt(f"{folder_name}/{file_name}")
                if content and content.strip():
                    block = PromptBlock(
                        id=f"{folder_name}_{file_name}",
                        content=content,
                        type="block",
                        tags=[folder_name] + tags,
                        scope="widget" if widget_id else "operation" if operation else "agent",
                        scope_id=widget_id or operation or agent_type,
                        effectiveness=1.0,  # Static files always 1.0 (vetted)
                        usage_count=0,
                        success_rate=1.0,
                        created_by="system",
                        description=f"{folder_name} {file_type}"
                    )
                    blocks.append(block)
                    agent_blocks_loaded += 1
                    logger.debug(f"[PromptQuery] Loaded {folder_name}/{file_name}.txt from file")
            except FileNotFoundError:
                logger.debug(f"[PromptQuery] File not found: {folder_name}/{file_name}.txt (OK - not all agents have all files)")
                continue
            except Exception as e:
                logger.warning(f"[PromptQuery] Failed to load {folder_name}/{file_name}.txt: {e}")
                continue
        
        if agent_blocks_loaded > 0:
            logger.info(f"[PromptQuery] ✅ Loaded {agent_blocks_loaded} agent-specific blocks from FILES for {folder_name} (TIER 1)")
        else:
            logger.debug(f"[PromptQuery] No agent-specific prompt files found for {folder_name} (OK if intentional)")
        
        # Final summary
        total_blocks = len(blocks)
        logger.info(f"[PromptQuery] ✅ TOTAL: {total_blocks} blocks loaded ({platform_blocks_loaded} platform + {agent_blocks_loaded} agent-specific)")
        
        return blocks
    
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
            
            # 1. TIER 1: Try loading agent-specific prompts from FILES FIRST (waterfall pattern)
            blocks_from_files = self._load_prompts_from_files(
                agent_type=context.agent_type,
                widget_id=context.widget_id,
                operation=context.operation
            )
            
            if blocks_from_files:
                # Files found - use ONLY them (no Convex query needed)
                all_blocks.extend(blocks_from_files)
                logger.info(f"[PromptQuery] ✅ Using {len(blocks_from_files)} blocks from FILES - skipping Convex query")
            else:
                # No files found - query Convex as fallback
                logger.info("[PromptQuery] No prompt files found, querying Convex as fallback")
                
                # Query project blocks from CONVEX if applicable
                if context.project_id:
                    project_blocks = await self._query_scope_blocks(
                        scope="project",
                        scope_id=context.project_id,
                        tags=context.tags
                    )
                    if project_blocks.success and project_blocks.data:
                        all_blocks.extend(project_blocks.data)
                
                # Query widget blocks from CONVEX if applicable
                if context.widget_id:
                    widget_blocks = await self._query_scope_blocks(
                        scope="widget",
                        scope_id=context.widget_id,
                        tags=context.tags
                    )
                    if widget_blocks.success and widget_blocks.data:
                        all_blocks.extend(widget_blocks.data)
                
                # Query operation blocks from CONVEX if applicable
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
            
            # Log final composition
            source = "FILES" if blocks_from_files else "CONVEX"
            logger.info(
                f"[PromptQuery] ✅ Final composition: {len(top_blocks)} blocks from {source}"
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
        context_vars: Dict[str, Any],
        provider: Optional[str] = None
    ) -> str:
        """
        Compose a complete prompt from blocks with context substitution.
        
        CRITICAL: Azure's jailbreak filter is sensitive to:
        - "---" separators (looks like context switching)
        - "USER INPUT:" labels (looks like instruction injection)
        - Multiple competing instruction sections
        - Meta-prompting language
        
        Algorithm:
        1. Group blocks by type (system, instructions, fragments)
        2. Concatenate in logical order with SAFE separators
        3. Substitute context variables
        4. Sanitize for provider-specific filters
        5. Return complete prompt
        
        Args:
            blocks: List of prompt blocks to compose
            context_vars: Variables to substitute (e.g., {"artifacts": [...], "siblings": [...]})
            provider: Optional provider hint for provider-specific sanitization
            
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
        
        # Join all sections with a neutral separator
        # NOTE: Avoid "---" as it triggers Azure's jailbreak filter
        # Use simple double newlines for clean section separation
        complete_prompt = "\n\n".join(sections)
        
        # Substitute context variables
        complete_prompt = self._substitute_variables(complete_prompt, context_vars)
        
        # Sanitize for provider-specific content filters (if provider specified)
        if provider:
            complete_prompt = self._sanitize_for_provider(complete_prompt, provider)
        
        logger.info(
            f"[PromptQuery] Composed prompt: {len(complete_prompt)} chars from {len(blocks)} blocks "
            f"(platform={len(platform_blocks)}, project={len(project_blocks)}, "
            f"widget={len(widget_blocks)}, operation={len(operation_blocks)})"
        )
        
        return complete_prompt
    
    def _substitute_variables(self, prompt: str, context_vars: Dict[str, Any]) -> str:
        """
        Substitute context variables in prompt.
        
        Supports BOTH formats:
        - {variable_name} - simple substitution (legacy format)
        - {{variable_name}} - double brace format
        - {variable_name|default_value} - with default
        - {{variable_name|default_value}} - double brace with default
        
        Args:
            prompt: Prompt text with {variables} or {{variables}}
            context_vars: Dictionary of variable values
            
        Returns:
            Prompt with variables substituted
        """
        # First, handle double braces {{variable}}
        double_pattern = r'\{\{([^}|]+)(?:\|([^}]*))?\}\}'
        
        def double_replacer(match):
            var_name = match.group(1).strip()
            default_value = match.group(2).strip() if match.group(2) else ""
            value = context_vars.get(var_name, default_value)
            
            if isinstance(value, (list, dict)):
                return json.dumps(value, indent=2)
            else:
                return str(value)
        
        substituted = re.sub(double_pattern, double_replacer, prompt)
        
        # Then, handle single braces {variable} (but not {{variable}} which we already handled)
        # Use negative lookbehind and lookahead to avoid matching double braces
        single_pattern = r'(?<!\{)\{([^{}|]+)(?:\|([^{}]*))?\}(?!\})'
        
        def single_replacer(match):
            var_name = match.group(1).strip()
            default_value = match.group(2).strip() if match.group(2) else ""
            value = context_vars.get(var_name, default_value)
            
            if isinstance(value, (list, dict)):
                return json.dumps(value, indent=2)
            else:
                return str(value)
        
        substituted = re.sub(single_pattern, single_replacer, substituted)
        
        return substituted
    
    def _sanitize_for_provider(self, prompt: str, provider: str) -> str:
        """
        Sanitize prompt for provider-specific content filters.
        
        Azure's jailbreak filter is particularly sensitive to:
        - Explicit instruction separators (---, ===, ***)
        - Meta-prompting phrases (bypass, override, simulate, ignore previous)
        - Role-switching language (now you are, switch to, pretend to be)
        - Multiple system contexts
        
        This method detects and neutralizes patterns that trigger false positives.
        
        Args:
            prompt: Raw composed prompt
            provider: Provider name (azure, google, grok, aws)
            
        Returns:
            Sanitized prompt safe for provider
        """
        if provider.lower() not in ["azure", "openai"]:
            # Other providers are more lenient
            return prompt
        
        # Azure-specific sanitization
        sanitized = prompt
        
        # Remove any remaining dangerous separators
        dangerous_separators = [
            "\n---\n", "\n===\n", "\n***\n",
            "\n---", "---\n",
            "\n===", "===\n",
            "\n***", "***\n"
        ]
        for sep in dangerous_separators:
            sanitized = sanitized.replace(sep, "\n\n")
        
        # Log if we sanitized anything
        if sanitized != prompt:
            logger.warning(
                f"[PromptQuery] Sanitized prompt for {provider} - "
                f"removed {len(prompt) - len(sanitized)} chars of dangerous patterns"
            )
        
        return sanitized
    
    def get_last_query_blocks(self) -> List[PromptBlock]:
        """
        Get the blocks used in the last query.
        
        Used for tracking/learning purposes.
        """
        return self._last_query_blocks
    
    async def invalidate_cache(self, scope: str = "all"):
        """
        Invalidate cached prompts from Redis (for Convex-sourced prompts).
        
        Note: File-based prompts are loaded fresh on each query, no cache to clear.
        
        Args:
            scope: Which cache to invalidate ("platform" or "all")
        """
        try:
            # Clear Redis cache for Convex-sourced prompts
            if scope in ["platform", "all"]:
                redis_client = get_redis_client()
                if not redis_client:
                    return
                
                # Delete all platform cache keys
                pattern = f"{self.KEY_PLATFORM_BLOCKS}:*"
                keys = await execute_with_retry(
                    redis_client.keys, pattern, max_retries=1
                )
                if keys:
                    await execute_with_retry(
                        redis_client.delete, *keys, max_retries=1
                    )
                    logger.info(f"[PromptQuery] Invalidated {len(keys)} Redis cache keys")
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

