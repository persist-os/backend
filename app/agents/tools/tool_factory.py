"""
Tool Factory - Centralized tool initialization and injection.

LAW VI Centralization: Eliminates duplicate tool initialization code.
Enables dynamic tool injection based on conversation context.
"""
from typing import Dict, Any, List, Optional, Type
import os
import logging
import threading
import asyncio
from pathlib import Path

logger = logging.getLogger(__name__)

# Tool imports - handle missing tools gracefully
try:
    from agno.tools.reddit import RedditTools
    REDDIT_TOOLS_AVAILABLE = True
except ImportError:
    REDDIT_TOOLS_AVAILABLE = False
    logger.warning("[ToolFactory] RedditTools not available - install agno package")

try:
    from agno.tools.gmail import GmailTools
    GMAIL_TOOLS_AVAILABLE = True
except ImportError:
    GMAIL_TOOLS_AVAILABLE = False
    logger.warning("[ToolFactory] GmailTools not available - install agno package")

try:
    from agno.tools.discord import DiscordTools
    DISCORD_TOOLS_AVAILABLE = True
except ImportError:
    DISCORD_TOOLS_AVAILABLE = False
    logger.warning("[ToolFactory] DiscordTools not available - install agno package")


class ToolFactory:
    """
    Centralized factory for initializing and injecting tools into agents.
    
    Responsibilities:
    1. Detect system mentions in conversation text
    2. Load configs from convergence_best_configs (Phase 2)
    3. Initialize tools dynamically based on system_name
    4. Inject tools into agent_config
    """
    
    # Tool Registry: Maps system_name → ToolClass
    TOOL_REGISTRY: Dict[str, Type] = {}
    
    # Credential Mappings: Maps system_name → env_var_names
    CREDENTIAL_MAPPINGS: Dict[str, Dict[str, str]] = {}
    
    # Systems that require user-specific OAuth tokens
    USER_TOKEN_SYSTEMS = {"gmail", "reddit"}
    
    # System name aliases (e.g., "email" → "gmail")
    SYSTEM_ALIASES = {"email": "gmail"}
    
    def __init__(self):
        """Initialize tool factory with registered tools."""
        self._initialize_registry()
    
    def _initialize_registry(self):
        """Initialize tool registry and credential mappings."""
        # Reddit tools
        if REDDIT_TOOLS_AVAILABLE:
            self.TOOL_REGISTRY["reddit"] = RedditTools
            self.CREDENTIAL_MAPPINGS["reddit"] = {
                "client_id": "REDDIT_CLIENT_ID",
                "client_secret": "REDDIT_CLIENT_SECRET",
                "username": "REDDIT_USERNAME",
                "password": "REDDIT_PASSWORD",
                "user_agent": "REDDIT_USER_AGENT",
            }
        
        # Gmail tools
        if GMAIL_TOOLS_AVAILABLE:
            self.TOOL_REGISTRY["gmail"] = GmailTools
            self.CREDENTIAL_MAPPINGS["gmail"] = {
                "credentials": "GMAIL_CREDENTIALS",
                "token": "GMAIL_TOKEN",
            }
        
        # Discord tools
        if DISCORD_TOOLS_AVAILABLE:
            self.TOOL_REGISTRY["discord"] = DiscordTools
            self.CREDENTIAL_MAPPINGS["discord"] = {
                "token": "DISCORD_BOT_TOKEN",
            }
    
    def detect_system_mentions(self, conversation_text: str) -> List[str]:
        """
        Detect system mentions in conversation text.
        
        Uses simple keyword matching (MVP). Can be enhanced with LLM in future.
        Handles aliases (e.g., "email" → "gmail").
        
        Args:
            conversation_text: User message or conversation history
        
        Returns:
            List of normalized system names mentioned (e.g., ["reddit", "gmail"])
        """
        if not conversation_text:
            return []
        
        mentioned_systems = []
        text_lower = conversation_text.lower()
        
        # Check each registered system and its aliases
        for system_name in self.TOOL_REGISTRY.keys():
            # Check direct mention
            if system_name in text_lower:
                mentioned_systems.append(system_name)
                logger.info(f"[ToolFactory] Detected system mention: {system_name}")
            # Check aliases
            for alias, normalized in self.SYSTEM_ALIASES.items():
                if alias in text_lower and normalized == system_name:
                    mentioned_systems.append(normalized)
                    logger.info(f"[ToolFactory] Detected system mention via alias: '{alias}' → '{normalized}'")
        
        # Remove duplicates while preserving order
        return list(dict.fromkeys(mentioned_systems))
    
    async def load_config_for_system(self, system_name: str) -> Optional[Dict[str, Any]]:
        """
        Load config from convergence_best_configs for a system.
        
        Follows Pattern 2 (Backend-to-Convex Bridge) and Pattern 10 (ConvexResponse handling).
        Fails gracefully if config not found or loading fails.
        
        Args:
            system_name: System name (e.g., "reddit")
        
        Returns:
            Config dict with model, temperature, tools, etc., or None if not found
        """
        try:
            from app.convex_toolkit.api.convergence_best_config_convex import get_best_config
            
            # Query Convex for best config (Pattern 2: Backend-to-Convex Bridge)
            response = await get_best_config(system_name=system_name)
            
            # Use Pattern 10: ConvexResponse handling (.success, .data attributes)
            if response.success and response.data:
                config = response.data
                config_params = config.get("config_params", {})
                logger.info(f"[ToolFactory] Loaded config for {system_name}: {config_params}")
                return config_params
            else:
                logger.warning(
                    f"[ToolFactory] No config found for {system_name}: "
                    f"{response.error or 'Config not found in Convex'}"
                )
                return None
                
        except Exception as e:
            logger.error(
                f"[ToolFactory] Failed to load config for {system_name}: {e}",
                exc_info=True
            )
            return None
    
    async def initialize_tools_for_system(
        self, 
        system_name: str, 
        user_id: Optional[str] = None
    ) -> Optional[Any]:
        """
        Initialize tools for a system using user-specific tokens from Convex or env vars.
        
        Priority:
        1. User tokens from Convex (if user_id provided and system requires user tokens)
        2. Environment variables (fallback for systems not requiring user tokens)
        
        Args:
            system_name: System name (e.g., "reddit", "gmail")
            user_id: Optional user ID for retrieving user-specific tokens
        
        Returns:
            Initialized tool instance if user tokens found, None otherwise.
            No fallback to env vars for systems requiring user tokens.
        """
        # Normalize system name (handle aliases like "email" → "gmail")
        normalized_name = self.SYSTEM_ALIASES.get(system_name, system_name)
        
        # Check if system requires user tokens
        if normalized_name in self.USER_TOKEN_SYSTEMS and user_id:
            # Try to get user-specific tokens from Convex
            user_tokens = await self._get_user_tokens_for_system(normalized_name, user_id)
            if user_tokens:
                # Initialize with user tokens
                return await self._initialize_tools_with_user_tokens(normalized_name, user_id, user_tokens)
            
            # No user tokens found - skip tool usage (no fallback)
            logger.warning(
                f"[ToolFactory] No user tokens found for {normalized_name} (user {user_id}). "
                f"Skipping tool initialization. User must connect their account first."
            )
            return None
        
        # For systems not requiring user tokens (e.g., Discord), use env vars
        # Get tool class from registry
        tool_class = self.TOOL_REGISTRY.get(normalized_name)
        if not tool_class:
            logger.warning(f"[ToolFactory] No tool class registered for {normalized_name}")
            return None
        
        # Get credential mappings
        credential_mapping = self.CREDENTIAL_MAPPINGS.get(normalized_name, {})
        if not credential_mapping:
            logger.warning(f"[ToolFactory] No credential mapping for {normalized_name}")
            return None
        
        # Load credentials from .env
        tool_config = {}
        missing_required = []
        
        for config_key, env_var_name in credential_mapping.items():
            env_value = os.getenv(env_var_name)
            if env_value:
                tool_config[config_key] = env_value
            else:
                # Log warning for missing env vars (some may be optional)
                logger.debug(f"[ToolFactory] Missing env var {env_var_name} for {normalized_name}")
                # Track missing vars (for now, we'll try to initialize with what we have)
                missing_required.append(env_var_name)
        
        # For reddit, client_id and client_secret are required
        if normalized_name == "reddit":
            if "client_id" not in tool_config or "client_secret" not in tool_config:
                logger.warning(
                    f"[ToolFactory] Missing required credentials for {normalized_name}: "
                    f"REDDIT_CLIENT_ID or REDDIT_CLIENT_SECRET not found"
                )
                return None
        
        # Validate that we have at least some credentials
        if not tool_config:
            logger.warning(f"[ToolFactory] No credentials found for {normalized_name}")
            return None
        
        # Initialize tools
        try:
            tools = tool_class(**tool_config)
            logger.info(f"[ToolFactory] Initialized tools for {normalized_name}")
            return tools
        except Exception as e:
            logger.error(
                f"[ToolFactory] Failed to initialize tools for {normalized_name}: {e}",
                exc_info=True
            )
            return None
    
    async def _get_user_tokens_for_system(
        self, 
        system_name: str, 
        user_id: str
    ) -> Optional[Dict[str, Any]]:
        """
        Retrieve user-specific tokens from Convex for a system.
        
        Returns:
            Token dictionary if found, None otherwise
        """
        if system_name == "gmail":
            from app.gmail_toolkit.token_handler import get_validated_gmail_tokens
            tokens, error = await get_validated_gmail_tokens(user_id)
            if tokens and not error:
                return tokens
            logger.warning(f"[ToolFactory] Failed to get Gmail tokens for user {user_id}: {error}")
            return None
        
        # Add reddit support when Reddit OAuth is implemented
        # elif system_name == "reddit":
        #     from app.convex_toolkit.api.reddit_tokens import get_reddit_token
        #     ...
        
        return None
    
    async def _initialize_tools_with_user_tokens(
        self,
        system_name: str,
        user_id: str,
        tokens: Dict[str, Any]
    ) -> Optional[Any]:
        """
        Initialize tools with user-specific tokens.
        
        For Gmail: Creates temporary token file from Convex tokens, initializes GmailTools.
        """
        if system_name == "gmail":
            return await self._initialize_gmail_tools_with_tokens(user_id, tokens)
        
        # Add reddit support when Reddit OAuth is implemented
        return None
    
    async def _initialize_gmail_tools_with_tokens(
        self,
        user_id: str,
        tokens: Dict[str, Any]
    ) -> Optional[GmailTools]:
        """
        Initialize GmailTools with user tokens from Convex.
        
        Uses credentials pattern (matches test_gmail_tools_isolated.py).
        Creates Credentials object directly from tokens - no temp files needed.
        """
        try:
            # Copy test file pattern exactly (test_gmail_tools_isolated.py:150-160)
            # Create Credentials object directly from Convex tokens (NO FILE NEEDED!)
            from app.gmail_toolkit.credentials import create_credentials_from_tokens
            
            logger.info(f"[ToolFactory] Creating Credentials object from Convex tokens for user {user_id}...")
            credentials = create_credentials_from_tokens(tokens)
            logger.info(f"[ToolFactory] ✅ Credentials object created")
            
            # Initialize GmailTools with credentials directly (no file needed!)
            # According to Agno docs: GmailTools(creds=Credentials) accepts pre-fetched credentials
            gmail_tools = GmailTools(creds=credentials)
            logger.info(
                f"[ToolFactory] ✅ Initialized GmailTools with user tokens for user {user_id} "
                f"(using credentials directly from Convex, no token file needed)"
            )
            
            return gmail_tools
            
        except Exception as e:
            logger.error(f"[ToolFactory] Failed to initialize GmailTools with user tokens: {e}", exc_info=True)
            return None
    
    async def get_tools_for_conversation(
        self,
        conversation_text: str,
        user_id: str
    ) -> Dict[str, Any]:
        """
        Get tools and config for systems mentioned in conversation.
        
        Combines system detection, config loading, and tool initialization.
        Fails gracefully if any step fails (continues with available tools).
        
        Args:
            conversation_text: User message or conversation history
            user_id: User ID for config loading (used for future user-specific configs)
        
        Returns:
            Dict with:
                - tools: List of initialized tool instances
                - config: Merged config from convergence_best_configs (first system's config)
                - mentioned_systems: List of detected system names
        """
        # 1. Detect system mentions
        mentioned_systems = self.detect_system_mentions(conversation_text)
        
        if not mentioned_systems:
            logger.info(f"[ToolFactory] No system mentions detected in conversation")
            return {
                "tools": [],
                "config": {},
                "mentioned_systems": []
            }
        
        # 2. Load configs for each mentioned system (parallel)
        configs = {}
        configs_loaded = 0
        configs_missing = []
        
        config_tasks = [
            self.load_config_for_system(system_name)
            for system_name in mentioned_systems
        ]
        config_results = await asyncio.gather(*config_tasks, return_exceptions=True)
        
        for system_name, config_result in zip(mentioned_systems, config_results):
            if isinstance(config_result, Exception):
                logger.warning(
                    f"[ToolFactory] Failed to load config for {system_name}: {config_result}"
                )
                configs_missing.append(system_name)
            elif config_result:
                configs[system_name] = config_result
                configs_loaded += 1
            else:
                # Config not found in convergence_best_configs (not an error - just missing optimization)
                logger.info(
                    f"[ToolFactory] No optimization config found for {system_name} in "
                    f"convergence_best_configs (will use default settings)"
                )
                configs_missing.append(system_name)
        
        # 3. Initialize tools for each mentioned system
        tools = []
        tools_initialized = 0
        tools_failed = []
        
        for system_name in mentioned_systems:
            tool_instance = await self.initialize_tools_for_system(system_name, user_id=user_id)
            if tool_instance:
                tools.append(tool_instance)
                tools_initialized += 1
            else:
                logger.warning(
                    f"[ToolFactory] Failed to initialize tools for {system_name}, skipping"
                )
                tools_failed.append(system_name)
        
        # 4. Merge configs (use first system's config as base)
        merged_config = configs.get(mentioned_systems[0], {}) if mentioned_systems else {}
        
        # Enhanced logging for clarity
        if configs_loaded > 0:
            logger.info(
                f"[ToolFactory] ✅ Loaded optimization configs for {configs_loaded} systems: "
                f"{list(configs.keys())}, applied config: {merged_config}"
            )
        else:
            logger.info(
                f"[ToolFactory] ℹ️ No optimization configs found for {mentioned_systems} "
                f"(will use default provider/model settings)"
            )
        
        if tools_initialized > 0:
            logger.info(
                f"[ToolFactory] ✅ Initialized {tools_initialized} tool instances for "
                f"{mentioned_systems}"
            )
        else:
            logger.warning(
                f"[ToolFactory] ⚠️ No tools initialized for {mentioned_systems} "
                f"(credentials may be missing or tools unavailable)"
            )
        
        # Log summary
        logger.info(
            f"[ToolFactory] Summary: {len(mentioned_systems)} systems mentioned, "
            f"{configs_loaded} configs loaded, {tools_initialized} tools initialized"
        )
        
        return {
            "tools": tools,
            "config": merged_config,
            "mentioned_systems": mentioned_systems
        }
    
    def inject_tools_into_agent_config(
        self,
        agent_config: Any,
        tools: List[Any],
        config: Dict[str, Any]
    ) -> Any:
        """
        Inject tools and config into agent_config.
        
        Modifies agent_config in place:
        - Sets agent_config.tools = tools
        - Sets agent_config.tool_choice = "auto"
        - Applies config to agent_config.model_settings (model, temperature, max_tokens)
        
        Args:
            agent_config: AgentConfig instance
            tools: List of tool instances
            config: Config dict from convergence_best_configs
        
        Returns:
            Modified agent_config (same instance, modified in place)
        """
        # Inject tools
        if tools:
            agent_config.tools = tools
            agent_config.tool_choice = "auto"  # Enable tool calling
            logger.info(f"[ToolFactory] Injected {len(tools)} tools into agent_config")
        
        # Apply config params (model, temperature, etc.)
        if config:
            # Apply model
            if "model" in config:
                agent_config.model_id = config["model"]
                logger.debug(f"[ToolFactory] Applied model: {config['model']}")
            
            # Apply temperature and max_tokens (requires AIModelConfig)
            if "temperature" in config or "max_completion_tokens" in config:
                # Create AIModelConfig if it doesn't exist
                if agent_config.model_settings is None:
                    from app.agents.agent_config import AIModelConfig
                    agent_config.model_settings = AIModelConfig()
                
                # Apply temperature
                if "temperature" in config:
                    agent_config.model_settings.temperature = config["temperature"]
                    logger.debug(f"[ToolFactory] Applied temperature: {config['temperature']}")
                
                # Apply max_completion_tokens (maps to max_tokens in AIModelConfig)
                if "max_completion_tokens" in config:
                    agent_config.model_settings.max_tokens = config["max_completion_tokens"]
                    logger.debug(
                        f"[ToolFactory] Applied max_tokens: {config['max_completion_tokens']}"
                    )
            
            logger.info(f"[ToolFactory] Applied config to agent_config: {list(config.keys())}")
        
        return agent_config


# Singleton instance
_tool_factory: Optional[ToolFactory] = None
_tool_factory_lock = threading.Lock()


def get_tool_factory() -> ToolFactory:
    """Get global tool factory instance (thread-safe)."""
    global _tool_factory
    if _tool_factory is None:
        with _tool_factory_lock:
            if _tool_factory is None:
                _tool_factory = ToolFactory()
    return _tool_factory

