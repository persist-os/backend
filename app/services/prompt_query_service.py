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
    artifact_type: Optional[str] = None  # e.g., "structured_list", "report" - loads artifact-specific instructions
    
    # Widget-specific context (NEW - for lazy generation)
    widget_config: Optional[Dict[str, Any]] = None  # Widget familyIdentity and agentRoster
    tool_info: Optional[Dict[str, Any]] = None  # Tool info from orchestrator (mentioned_systems, tools_available)
    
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
    
    def _get_prompt_generation_lock_key(self, widget_id: str, operation: str) -> str:
        """Generate Redis key for prompt generation lock."""
        return f"prompt_gen_lock:{widget_id}:{operation}"
    
    async def _load_prompts_from_files(
        self,
        agent_type: Optional[str] = None,
        widget_id: Optional[str] = None,
        operation: Optional[str] = None,
        artifact_type: Optional[str] = None,
        user_id: Optional[str] = None,
        execution_type: Optional[str] = None,  # Pattern 24: Tool-based execution routing
        tool_info: Optional[Dict[str, Any]] = None  # Tool info for prompt loading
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
        
        logger.warning(
            f"[PromptQuery] 🔍 Loading agent-specific prompts - "
            f"agent_type: {agent_type}, widget_id: {widget_id}, operation: {operation}, "
            f"selected folder: {folder_name}"
        )
        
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
        
        # ============================================================================
        # TIER 1.5: Artifact-specific blocks (if artifact_type provided)
        # ============================================================================
        # 🔴 CRITICAL FIX (TASK 0.2): Artifact-specific prompts ALWAYS load from
        # widget_artifact_executor/artifacts/{artifact_type}.txt
        # Don't use widget_id for artifact prompts - artifact type is independent of widget ID
        artifact_blocks_loaded = 0
        if artifact_type:
            # Artifact-specific prompts are ALWAYS in widget_artifact_executor/artifacts/
            # This is separate from widget-specific prompts (which use widget_id/system.txt, etc.)
            artifact_file_path = f"widget_artifact_executor/artifacts/{artifact_type}"
            try:
                content = load_prompt(artifact_file_path)
                if content and content.strip():
                    block = PromptBlock(
                        id=f"widget_artifact_executor_artifact_{artifact_type}",
                        content=content,
                        type="block",
                        tags=["widget_artifact_executor", "artifact", artifact_type, "instructions"],
                        scope="operation",  # Artifact prompts are operation-scoped, not widget-scoped
                        scope_id="artifact_generation",
                        effectiveness=1.0,  # Static files always 1.0 (vetted)
                        usage_count=0,
                        success_rate=1.0,
                        created_by="system",
                        description=f"{artifact_type} artifact instructions (artifact-specific)"
                    )
                    blocks.append(block)
                    artifact_blocks_loaded += 1
                    logger.info(f"[PromptQuery] ✅ Loaded artifact-specific instructions: {artifact_file_path}.txt")
            except FileNotFoundError:
                logger.debug(f"[PromptQuery] Artifact-specific file not found: {artifact_file_path}.txt (OK - using base instructions)")
            except Exception as e:
                logger.warning(f"[PromptQuery] Failed to load artifact-specific file {artifact_file_path}.txt: {e}")
            
            # Pattern 24: Tool-based execution - load tool-first prompts
            # Load tool execution prompts based on tool_info.mentioned_systems, not artifact type
            logger.debug(f"[PromptQuery] 🔍 Checking tool execution prompt loading - tool_info={tool_info}, artifact_type={artifact_type}")
            if tool_info and tool_info.get("tools_available"):
                mentioned_systems = tool_info.get("mentioned_systems", [])
                # Determine which tool execution prompt to load based on mentioned_systems
                if "gmail" in mentioned_systems:
                    tool_execution_path = f"widget_artifact_executor/artifacts/email_tool_execution"
                    try:
                        tool_content = load_prompt(tool_execution_path)
                        if tool_content and tool_content.strip():
                            tool_block = PromptBlock(
                                id="email_tool_execution",
                                content=tool_content,
                                type="block",
                                tags=["tool", "email", "execution"],
                                scope="operation",
                                scope_id="tool_execution",
                                effectiveness=1.0,
                                usage_count=0,
                                success_rate=1.0,
                                created_by="system",
                                description="Email tool execution instructions (tool-first)"
                            )
                            # Insert at position after platform blocks (0-5% position)
                            blocks.insert(platform_blocks_loaded, tool_block)
                            artifact_blocks_loaded += 1
                            logger.info(f"[PromptQuery] ✅ Loaded tool-first execution prompt: {tool_execution_path}.txt (position {platform_blocks_loaded})")
                    except FileNotFoundError:
                        logger.warning(f"[PromptQuery] Tool execution prompt not found: {tool_execution_path}.txt")
                    except Exception as e:
                        logger.warning(f"[PromptQuery] Failed to load tool execution prompt {tool_execution_path}.txt: {e}")
                
                # Load composition prompts (after tool execution) - only for Gmail
                if "gmail" in mentioned_systems:
                    composition_path = f"widget_artifact_executor/artifacts/email_composition"
                    try:
                        comp_content = load_prompt(composition_path)
                        if comp_content and comp_content.strip():
                            comp_block = PromptBlock(
                                id="email_composition",
                                content=comp_content,
                                type="block",
                                tags=["composition", "email"],
                                scope="operation",
                                scope_id="composition",
                                effectiveness=1.0,
                                usage_count=0,
                                success_rate=1.0,
                                created_by="system",
                                description="Email composition instructions (using tool results)"
                            )
                            blocks.append(comp_block)
                            artifact_blocks_loaded += 1
                            logger.info(f"[PromptQuery] ✅ Loaded composition prompt: {composition_path}.txt")
                    except FileNotFoundError:
                        logger.warning(f"[PromptQuery] Composition prompt not found: {composition_path}.txt")
                    except Exception as e:
                        logger.warning(f"[PromptQuery] Failed to load composition prompt {composition_path}.txt: {e}")
        
        # 🔍 DEBUG: Raw blocks array dump after loading
        logger.debug(f"[PromptQuery] RAW blocks array ({len(blocks)} blocks): {json.dumps([{
            'id': block.id,
            'type': block.type,
            'scope': block.scope,
            'content_preview': block.content[:200] + '...' if len(block.content) > 200 else block.content,
            'position': idx
        } for idx, block in enumerate(blocks)], indent=2)}")
        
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
            # 🔍 DEBUG: Raw PromptQueryContext dump at entry
            logger.debug(f"[PromptQuery] RAW PromptQueryContext: {json.dumps({
                'agent_type': context.agent_type,
                'widget_id': context.widget_id,
                'operation': context.operation,
                'artifact_type': context.artifact_type,
                'user_id': context.user_id
            }, indent=2)}")
            
            all_blocks: List[PromptBlock] = []
            
            # Extract execution_type from widget_config (Pattern 24)
            execution_type = None
            if context.widget_config:
                family_identity = context.widget_config.get("familyIdentity", {})
                execution_type = family_identity.get("executionType", "standard")
                logger.debug(f"[PromptQuery] 🔍 Extracted execution_type={execution_type} from widget_config.familyIdentity")
            else:
                logger.debug(f"[PromptQuery] ⚠️ No widget_config in context - cannot extract execution_type")
            
            # 1. TIER 1: Try loading agent-specific prompts from FILES FIRST (waterfall pattern)
            blocks_from_files = await self._load_prompts_from_files(
                agent_type=context.agent_type,
                widget_id=context.widget_id,
                operation=context.operation,
                artifact_type=context.artifact_type,  # Load artifact-specific instructions if provided
                user_id=context.user_id,  # Pass user_id for Gmail tokens check
                execution_type=execution_type,  # Pattern 24: Tool-based execution routing
                tool_info=context.tool_info  # Pass tool_info for tool-based prompt loading
            )
            
            if blocks_from_files:
                # Files found - use ONLY them (no Convex query needed)
                all_blocks.extend(blocks_from_files)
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
                
                # Query widget blocks from CONVEX if applicable (with lazy generation and locking)
                if context.widget_id and context.operation:
                    widget_blocks = await self._query_widget_prompts_from_convex(
                        widget_id=context.widget_id,
                        operation=context.operation,
                        widget_config=context.widget_config
                    )
                    
                    if not widget_blocks.success or not widget_blocks.data:
                        # No prompts found → Try lazy generation with lock
                        lock_key = self._get_prompt_generation_lock_key(
                            context.widget_id,
                            context.operation
                        )
                        
                        # Try to acquire lock (non-blocking - if lock exists, another request is generating)
                        lock_acquired = await execute_with_retry(
                            lambda redis_client: redis_client.set(
                                lock_key,
                                "locked",
                                nx=True,  # Only set if not exists
                                ex=30  # 30 second timeout
                            )
                        )
                        
                        if lock_acquired:
                            try:
                                # Double-check: Query again after acquiring lock (another request may have generated it)
                                widget_blocks = await self._query_widget_prompts_from_convex(
                                    widget_id=context.widget_id,
                                    operation=context.operation,
                                    widget_config=context.widget_config
                                )
                                
                                if not widget_blocks.success or not widget_blocks.data:
                                    # Still no prompts → Generate lazily
                                    logger.info(
                                        f"[PromptQuery] 🎯 Lazy generating widget prompts (lock acquired) - "
                                        f"widget_id={context.widget_id}, operation={context.operation}"
                                    )
                                    
                                    generation_success = await self._lazy_generate_widget_prompts(context)
                                    
                                    if generation_success:
                                        # Retry query after successful generation
                                        widget_blocks = await self._query_widget_prompts_from_convex(
                                            widget_id=context.widget_id,
                                            operation=context.operation,
                                            widget_config=context.widget_config
                                        )
                                    else:
                                        logger.warning(
                                            f"[PromptQuery] Lazy generation failed - "
                                            f"widget_id={context.widget_id}, operation={context.operation}"
                                        )
                                        # Return empty blocks (generation failed)
                                        widget_blocks = ConvexResponse(success=True, data=[])
                            finally:
                                # Always release lock
                                await execute_with_retry(
                                    lambda redis_client: redis_client.delete(lock_key)
                                )
                        else:
                            # Lock not acquired - another request is generating, wait briefly and retry query
                            logger.info(
                                f"[PromptQuery] Lock already held, waiting for generation - "
                                f"widget_id={context.widget_id}, operation={context.operation}"
                            )
                            await asyncio.sleep(1)  # Wait 1 second for generation to complete
                            
                            # Retry query (prompt should be generated by now)
                            widget_blocks = await self._query_widget_prompts_from_convex(
                                widget_id=context.widget_id,
                                operation=context.operation,
                                widget_config=context.widget_config
                            )
                    
                    if widget_blocks.success and widget_blocks.data:
                        all_blocks.extend(widget_blocks.data)
                        logger.info(f"[PromptQuery] Added {len(widget_blocks.data)} widget prompts from Convex")
                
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
            from app.rate_limiter.redis_client import execute_with_retry
            redis_client = await get_redis_client()
            if redis_client:
                cached = await execute_with_retry(
                    lambda client: client.get(cache_key),
                    client=redis_client
                )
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
                from app.rate_limiter.redis_client import execute_with_retry
                redis_client = await get_redis_client()
                if redis_client:
                    blocks_json = json.dumps([b.model_dump() for b in response.data])
                    await execute_with_retry(
                        lambda client: client.setex(cache_key, self.PLATFORM_BLOCKS_TTL, blocks_json),
                        client=redis_client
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
    
    async def _query_widget_prompts_from_convex(
        self,
        widget_id: str,
        operation: str,
        widget_config: Optional[Dict[str, Any]] = None
    ) -> ConvexResponse[List[PromptBlock]]:
        """
        Query widget-specific prompts from Convex.
        
        Specialized method for widget prompts with operation filtering.
        
        Args:
            widget_id: Widget ID (scopeId)
            operation: Operation type (e.g., "information_check")
            widget_config: Widget config (for fallback context)
        
        Returns:
            ConvexResponse containing list of PromptBlock objects
        """
        try:
            from app.convex_toolkit.api.prompts_convex import query_widget_prompts
            
            logger.info(f"[PromptQuery] Querying widget prompts for widget_id={widget_id}, operation={operation}")
            
            response = await query_widget_prompts(
                widget_id=widget_id,
                operation=operation
            )
            
            if not response.success:
                logger.warning(f"[PromptQuery] Widget prompt query failed: {response.error}")
                return ConvexResponse(success=False, error=response.error)
            
            if not response.data:
                logger.info(f"[PromptQuery] No widget prompts found for {widget_id} - {operation}")
                return ConvexResponse(success=True, data=[])
            
            # Parse into PromptBlock objects
            blocks = []
            for prompt_data in response.data:
                try:
                    # Ensure _id field is present
                    if "_id" not in prompt_data:
                        prompt_data["_id"] = prompt_data.get("id", "unknown")
                    if "createdBy" not in prompt_data:
                        prompt_data["createdBy"] = "system"
                    
                    block = PromptBlock(**prompt_data)
                    blocks.append(block)
                except Exception as e:
                    logger.warning(f"[PromptQuery] Failed to parse prompt block: {e}")
            
            logger.info(f"[PromptQuery] ✅ Found {len(blocks)} widget prompts from Convex")
            return ConvexResponse(success=True, data=blocks)
            
        except Exception as e:
            logger.error(f"[PromptQuery] Widget prompt query exception: {e}", exc_info=True)
            return ConvexResponse(success=False, error=f"Query failed: {str(e)}")
    
    async def _lazy_generate_widget_prompts(
        self,
        context: PromptQueryContext
    ) -> bool:
        """
        Lazily generate widget prompts on first use.
        
        Called when:
        - Widget execution happens for first time
        - Operation has no cached prompts
        
        Steps:
        1. Check if widget_config is provided
        2. Call widget_prompt_generator to generate prompts
        3. Save to Convex
        4. Return success status
        
        Args:
            context: Query context with widget_id, operation, widget_config
        
        Returns:
            True if generation successful, False otherwise
        """
        try:
            if not context.widget_config:
                logger.warning(
                    f"[PromptQuery] Cannot lazy generate prompts - no widget_config provided"
                )
                return False
            
            if not context.widget_id or not context.operation:
                logger.warning(
                    f"[PromptQuery] Cannot lazy generate prompts - missing widget_id or operation"
                )
                return False
            
            logger.info(
                f"[PromptQuery] 🎯 Lazy generating widget prompts for "
                f"widget_id={context.widget_id}, operation={context.operation}"
            )
            
            # Import here to avoid circular dependency
            from app.services.widget_prompt_generator import get_widget_prompt_generator
            
            generator = get_widget_prompt_generator()
            
            prompt_id = await generator.generate_widget_prompt(
                widget_config=context.widget_config,
                operation=context.operation,
                user_id=context.user_id
            )
            
            if prompt_id:
                logger.info(f"[PromptQuery] ✅ Lazy generation successful - prompt_id={prompt_id}")
                return True
            else:
                logger.error(f"[PromptQuery] Lazy generation failed - no prompt_id returned")
                return False
                
        except Exception as e:
            logger.error(f"[PromptQuery] Lazy generation exception: {e}", exc_info=True)
            return False
    
    async def fetch_cognitive_field_context(
        self,
        project_id: str,
        user_id: str,
        layers: Optional[List[str]] = None
    ) -> Dict[str, Any]:
        """
        Fetch cognitive field layers for prompt composition.
        
        Used for enriching widget prompts with project intelligence:
        - Layer 0: Project brief (mission, goals)
        - Layer 1: Technical context (stack, constraints)
        - Layer 2: Strategic vision (timeline, milestones)
        - Layer 3: User insights (personas, feedback)
        - Layer 4: Market context (competitors, trends)
        
        Args:
            project_id: Project ID
            user_id: User ID for ownership validation
            layers: Specific layers to fetch (default: all layers)
        
        Returns:
            Dict mapping layer names to content
        """
        try:
            from app.convex_toolkit.api.cognitive_convex import query_cognitive_field
            
            logger.info(f"[PromptQuery] Fetching cognitive field for project_id={project_id}")
            
            # Query cognitive fields for user (filtered by project if needed)
            response = await query_cognitive_field(
                user_id=user_id,
                filters={"projectId": project_id},
                limit=1
            )
            
            if not response.success or not response.data:
                logger.debug(f"[PromptQuery] No cognitive field found for project {project_id}")
                return {}
            
            # Get first result
            cognitive_fields = response.data if isinstance(response.data, list) else [response.data]
            if not cognitive_fields:
                return {}
            
            cognitive_field = cognitive_fields[0]
            context = {}
            
            # Extract layers from cognitive field
            layers_data = cognitive_field.get("layers", {})
            
            # If specific layers requested, filter to those
            if layers:
                for layer in layers:
                    if layer in layers_data:
                        context[layer] = layers_data[layer]
            else:
                # Return all layers
                context = layers_data
            
            logger.info(f"[PromptQuery] ✅ Fetched {len(context)} cognitive field layers")
            return context
            
        except Exception as e:
            logger.error(f"[PromptQuery] Cognitive field fetch exception: {e}", exc_info=True)
            return {}
    
    async def fetch_project_fingerprint(
        self,
        project_id: str
    ) -> Dict[str, Any]:
        """
        Fetch project fingerprint for prompt composition.
        
        Fingerprint contains 30+ dimensions of project characteristics:
        - Technical preferences (languages, frameworks)
        - User preferences (tone, style)
        - Quality standards (code quality, documentation)
        - Collaboration patterns (communication style)
        
        Args:
            project_id: Project ID
        
        Returns:
            Fingerprint data dict
        """
        try:
            from app.convex_toolkit.api.project_fingerprint import get_fingerprint_by_project
            
            logger.info(f"[PromptQuery] Fetching fingerprint for project_id={project_id}")
            
            fingerprint = await get_fingerprint_by_project(project_id=project_id)
            
            if not fingerprint:
                logger.debug(f"[PromptQuery] No fingerprint found for project {project_id}")
                return {}
            
            logger.info(f"[PromptQuery] ✅ Fetched project fingerprint")
            return fingerprint
            
        except Exception as e:
            logger.error(f"[PromptQuery] Fingerprint fetch exception: {e}", exc_info=True)
            return {}
    
    async def enrich_context_with_project_data(
        self,
        context: PromptQueryContext
    ) -> Dict[str, Any]:
        """
        Enrich prompt context with project data.
        
        Fetches and formats:
        - Cognitive field layers
        - Project fingerprint
        - Recent artifacts
        - Sibling widgets
        
        Returns:
            Enriched template_vars dict ready for prompt composition
        """
        enriched_vars = context.template_vars.copy()
        
        if not context.project_id:
            logger.debug("[PromptQuery] No project_id - skipping enrichment")
            return enriched_vars
        
        try:
            # Fetch cognitive field in parallel with fingerprint
            cog_field_task = self.fetch_cognitive_field_context(
                project_id=context.project_id,
                user_id=context.user_id
            )
            fingerprint_task = self.fetch_project_fingerprint(context.project_id)
            
            cog_field, fingerprint = await asyncio.gather(
                cog_field_task,
                fingerprint_task,
                return_exceptions=True
            )
            
            # Add cognitive field layers
            if isinstance(cog_field, dict):
                for layer_name, layer_content in cog_field.items():
                    enriched_vars[f"cognitive_field_layer_{layer_name}"] = layer_content
            
            # Add fingerprint
            if isinstance(fingerprint, dict):
                enriched_vars["fingerprint"] = fingerprint
            
            logger.info(f"[PromptQuery] ✅ Enriched context with {len(enriched_vars)} variables")
            return enriched_vars
            
        except Exception as e:
            logger.error(f"[PromptQuery] Context enrichment exception: {e}", exc_info=True)
            return enriched_vars
    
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
        
        # Log template variables before substitution
        if context_vars.get('first_user_message'):
            logger.warning(
                f"[PromptQuery] 🔍 Template vars before substitution - "
                f"first_user_message: '{context_vars.get('first_user_message', '')[:100]}', "
                f"has_placeholder: {bool('{{first_user_message}}' in complete_prompt or '{first_user_message}' in complete_prompt)}"
            )
        
        # Substitute context variables
        complete_prompt = self._substitute_variables(complete_prompt, context_vars)
        
        # Log after substitution to verify first_user_message was replaced
        if context_vars.get('first_user_message'):
            first_msg = context_vars.get('first_user_message', '')
            if first_msg[:50] in complete_prompt:
                logger.warning(
                    f"[PromptQuery] ✅ first_user_message was substituted in prompt - "
                    f"found: '{first_msg[:50]}'"
                )
            elif '{{first_user_message}}' in complete_prompt or '{first_user_message}' in complete_prompt:
                logger.error(
                    f"[PromptQuery] ❌ first_user_message variable NOT substituted - "
                    f"placeholder still in prompt! Variable: '{first_msg[:100]}'"
                )
            else:
                logger.warning(
                    f"[PromptQuery] ⚠️ Cannot verify first_user_message substitution - "
                    f"checking prompt content... Variable: '{first_msg[:100]}'"
                )
        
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

