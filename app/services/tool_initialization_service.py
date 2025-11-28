"""
Tool Initialization Service - Centralized tool initialization with user context.

Pattern: L:VI (Innovation Principle), PT:5 (Centralized Abstraction)

This service provides lazy, on-demand tool initialization with proper user context injection.
Replaces ad-hoc tool initialization throughout the codebase.
"""

import logging
from typing import Optional, Any, Dict
from app.services.tool_registry import get_tool_registry
from app.models.tool_registry import ToolMetadata

logger = logging.getLogger(__name__)


class ToolInitializationService:
    """
    Centralized service for tool initialization.
    
    Provides lazy initialization (on-demand) with user context injection.
    Singleton pattern - global instance.
    """
    
    def __init__(self):
        """Initialize service with tool registry reference."""
        self._tool_registry = get_tool_registry()
        self._initialized_tools: Dict[str, Dict[str, Any]] = {}  # Cache: {tool_name: {user_id: tool_instance}}
    
    async def initialize_tool(
        self,
        tool_name: str,
        user_id: str
    ) -> Optional[Any]:
        """
        Initialize a tool for a specific user.
        
        Pattern: PT:5 (Centralized Abstraction), lazy initialization (on-demand)
        
        Process:
        1. Lookup tool metadata from registry
        2. Check cache (avoid re-initialization for same user)
        3. Call init_function with user_id for credential fetching
        4. Cache initialized tool instance
        
        Args:
            tool_name: Tool identifier (e.g., "GmailTools")
            user_id: User ID for authentication/credentials
            
        Returns:
            Initialized tool instance or None if initialization fails
            
        Raises:
            ValueError: If tool not found in registry or initialization fails
        """
        # Check cache first (avoid re-initialization)
        cache_key = f"{tool_name}:{user_id}"
        if cache_key in self._initialized_tools:
            logger.debug(f"[ToolInit] Using cached tool instance: {tool_name} for user {user_id}")
            return self._initialized_tools[cache_key]
        
        # Lookup tool metadata from registry
        tool_metadata = self._tool_registry.get_tool_metadata(tool_name)
        if not tool_metadata:
            logger.error(f"[ToolInit] Tool '{tool_name}' not found in registry")
            raise ValueError(f"Tool '{tool_name}' not found in registry")
        
        logger.info(f"[ToolInit] Initializing tool: {tool_name} for user {user_id}")
        
        try:
            # Get init_function from metadata
            init_function = tool_metadata.init_function
            
            # Call init_function with user_id (for credential fetching)
            # Pattern: Follow existing GmailTools initialization pattern (L:I)
            if callable(init_function):
                # Check if function is async
                import inspect
                if inspect.iscoroutinefunction(init_function):
                    tool_instance = await init_function(user_id)
                else:
                    tool_instance = init_function(user_id)
            else:
                logger.error(f"[ToolInit] init_function for '{tool_name}' is not callable")
                raise ValueError(f"init_function for '{tool_name}' is not callable")
            
            # Cache initialized tool instance
            self._initialized_tools[cache_key] = tool_instance
            
            logger.info(f"[ToolInit] ✅ Successfully initialized tool: {tool_name} for user {user_id}")
            return tool_instance
            
        except Exception as e:
            logger.error(
                f"[ToolInit] Failed to initialize tool '{tool_name}' for user {user_id}: {e}",
                exc_info=True
            )
            raise ValueError(f"Cannot initialize tool '{tool_name}': {e}")
    
    def clear_cache(self, tool_name: Optional[str] = None, user_id: Optional[str] = None):
        """
        Clear tool cache.
        
        Args:
            tool_name: Optional tool name to clear (if None, clears all tools)
            user_id: Optional user ID to clear (if None, clears all users)
        """
        if tool_name and user_id:
            cache_key = f"{tool_name}:{user_id}"
            if cache_key in self._initialized_tools:
                del self._initialized_tools[cache_key]
                logger.info(f"[ToolInit] Cleared cache for {tool_name}:{user_id}")
        elif tool_name:
            # Clear all users for this tool
            keys_to_remove = [k for k in self._initialized_tools.keys() if k.startswith(f"{tool_name}:")]
            for key in keys_to_remove:
                del self._initialized_tools[key]
            logger.info(f"[ToolInit] Cleared cache for tool: {tool_name}")
        elif user_id:
            # Clear all tools for this user
            keys_to_remove = [k for k in self._initialized_tools.keys() if k.endswith(f":{user_id}")]
            for key in keys_to_remove:
                del self._initialized_tools[key]
            logger.info(f"[ToolInit] Cleared cache for user: {user_id}")
        else:
            # Clear all
            self._initialized_tools.clear()
            logger.info("[ToolInit] Cleared all tool cache")


# Global singleton instance
_tool_initialization_service_instance: Optional[ToolInitializationService] = None


def get_tool_initialization_service() -> ToolInitializationService:
    """
    Get global tool initialization service instance (singleton).
    
    Returns:
        ToolInitializationService instance
    """
    global _tool_initialization_service_instance
    if _tool_initialization_service_instance is None:
        _tool_initialization_service_instance = ToolInitializationService()
    return _tool_initialization_service_instance


# Convenience function
async def initialize_tool(tool_name: str, user_id: str) -> Optional[Any]:
    """
    Initialize a tool for a specific user.
    
    Convenience function that uses the global tool initialization service.
    
    Args:
        tool_name: Tool identifier (e.g., "GmailTools")
        user_id: User ID for authentication/credentials
        
    Returns:
        Initialized tool instance or None if initialization fails
    """
    service = get_tool_initialization_service()
    return await service.initialize_tool(tool_name, user_id)












