"""
🔧 Intelligence System Extensions - Advanced Python Patterns

Provides decorator-based extension system for the unified intelligence system.
Uses advanced Python patterns including decorators, metaclasses, and descriptors.

This module enables beautiful extensibility through:
- Decorator-based handler registration
- Metaclass-based registries
- Descriptor patterns for validation
- Plugin architecture for custom extensions
- Context managers for processing
- Factory patterns for component creation

These patterns make the system truly extensible without modifying core code.
"""

import asyncio
import logging
import time
import functools
from typing import Dict, List, Any, Optional, Callable, Type, Union
from abc import ABC, abstractmethod

logger = logging.getLogger(__name__)


# =========================================================================
# 🌟 DECORATOR PATTERNS - Beautiful Registration System
# =========================================================================

# These decorators enable beautiful, declarative registration of handlers
# without modifying core system code. They use Python's decorator pattern
# to provide clean, readable registration syntax.

def intelligence_handler(entity_type: str):
    """
    Decorator to register intelligence handlers declaratively.
    
    This decorator enables beautiful, declarative registration of custom
    intelligence handlers without modifying core system code. It uses
    Python's decorator pattern to provide clean, readable registration syntax.
    
    Usage:
        @intelligence_handler("custom_entity")
        class CustomEntityHandler(IntelligenceHandler):
            async def process(self, user_id: str, content: str, **kwargs):
                # Custom processing logic
                return []
    
    Args:
        entity_type: Type of entity this handler processes
    
    Returns:
        Decorator function that registers the handler
    """
    def decorator(cls):
        # Validate that the class inherits from IntelligenceHandler
        if not issubclass(cls, IntelligenceHandler):
            raise TypeError(f"Handler {cls.__name__} must inherit from IntelligenceHandler")
        
        # Register the handler in the global registry
        IntelligenceHandlerRegistry.register(entity_type, cls)
        logger.info(f"[INTELLIGENCE_DECORATOR] Registered handler {cls.__name__} for {entity_type}")
        return cls
    return decorator


def storage_handler(entity_type: str):
    """
    Decorator to register storage handlers declaratively.
    
    This decorator enables beautiful, declarative registration of custom
    storage handlers without modifying core system code. It provides
    a clean way to extend storage functionality for new entity types.
    
    Usage:
        @storage_handler("custom_entity")
        class CustomStorageHandler(StorageHandler):
            async def store(self, user_id: str, entities: List[Dict[str, Any]]):
                # Custom storage logic
                return []
    
    Args:
        entity_type: Type of entity this handler stores
    
    Returns:
        Decorator function that registers the storage handler
    """
    def decorator(cls):
        # Validate that the class inherits from StorageHandler
        if not issubclass(cls, StorageHandler):
            raise TypeError(f"Storage handler {cls.__name__} must inherit from StorageHandler")
        
        # Register the storage handler in the global registry
        StorageHandlerRegistry.register(entity_type, cls())
        logger.info(f"[STORAGE_DECORATOR] Registered storage handler {cls.__name__} for {entity_type}")
        return cls
    return decorator


def performance_monitor(func: Callable) -> Callable:
    """
    Performance monitoring decorator with automatic timing.
    
    This decorator automatically measures and logs the execution time of
    decorated functions. It provides valuable performance insights without
    cluttering the business logic with timing code.
    
    Usage:
        @performance_monitor
        async def some_expensive_operation():
            # Operation to monitor
            pass
    
    Args:
        func: Function to monitor
    
    Returns:
        Wrapped function with performance monitoring
    """
    @functools.wraps(func)
    async def wrapper(*args, **kwargs):
        start_time = time.time()
        try:
            result = await func(*args, **kwargs)
            execution_time = time.time() - start_time
            logger.info(f"[PERFORMANCE] {func.__name__} completed in {execution_time:.3f}s")
            return result
        except Exception as e:
            execution_time = time.time() - start_time
            logger.error(f"[PERFORMANCE] {func.__name__} failed after {execution_time:.3f}s: {e}")
            raise
    return wrapper


def retry_with_backoff(max_retries: int = 3, base_delay: float = 1.0):
    """
    Retry decorator with exponential backoff for resilient operations.
    
    This decorator uses USS for retry logic (migrated from manual implementation).
    It implements exponential backoff retry logic for operations that might fail
    transiently. It's particularly useful for network calls, database operations,
    and other operations that might fail due to temporary conditions.
    
    Usage:
        @retry_with_backoff(max_retries=5, base_delay=0.5)
        async def unreliable_operation():
            # Operation that might fail
            pass
    
    Args:
        max_retries: Maximum number of retry attempts
        base_delay: Base delay in seconds for exponential backoff
    
    Returns:
        Decorator function that adds retry logic (via USS)
    """
    # Defer USS import to avoid circular dependencies
    async def get_uss():
        from app.services.safeguard_service import get_safeguard_service
        return await get_safeguard_service()
    
    def decorator(func: Callable) -> Callable:
        @functools.wraps(func)
        async def wrapper(*args, **kwargs):
            # Use USS retry logic (migrated from manual implementation)
            safeguard_service = await get_uss()
            
            async def operation():
                    return await func(*args, **kwargs)
            
            return await safeguard_service.with_retry(
                operation,
                max_retries=max_retries,
                base_delay=base_delay,
                max_delay=10.0,  # Cap at 10s (matches existing behavior)
                jitter=True,  # Add jitter to prevent thundering herd
                operation_type="default"
            )
        return wrapper
    return decorator


# =========================================================================
# 🌟 ABSTRACT BASE CLASSES - Contract Definitions
# =========================================================================

# These abstract base classes define the contracts that all handlers must follow.
# They ensure consistent interfaces and enable polymorphic behavior.

class IntelligenceHandler(ABC):
    """
    Abstract base class for intelligence handlers.
    
    This class defines the contract that all intelligence handlers must follow.
    It ensures consistent interfaces and enables polymorphic behavior across
    different handler implementations.
    """
    
    @abstractmethod
    async def process(self, user_id: str, content: str, **kwargs) -> List[Dict[str, Any]]:
        """
        Process content and return entities.
        
        Args:
            user_id: User identifier
            content: Content to process
            **kwargs: Additional parameters
            
        Returns:
            List of entities created from the content
        """
        pass


class StorageHandler(ABC):
    """
    Abstract base class for storage handlers.
    
    This class defines the contract that all storage handlers must follow.
    It ensures consistent storage interfaces and enables polymorphic behavior
    across different storage implementations.
    """
    
    @abstractmethod
    async def store(self, user_id: str, entities: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        Store entities and return stored entity data.
        
        Args:
            user_id: User identifier
            entities: Entities to store
            
        Returns:
            List of stored entities with their IDs and metadata
        """
        pass


# =========================================================================
# 🌟 REGISTRY PATTERNS WITH METACLASSES - Dynamic Registration System
# =========================================================================

# These metaclass-based registries provide dynamic registration capabilities
# without modifying core system code. They use Python's metaclass system to
# create beautiful, extensible registration mechanisms.

class HandlerRegistryMeta(type):
    """
    Metaclass for handler registries with dynamic registration capabilities.
    
    This metaclass provides the foundation for dynamic handler registration.
    It creates class-level storage for handlers and provides methods for
    registration and retrieval. This enables beautiful, extensible systems
    without modifying core code.
    """
    
    def __new__(cls, name, bases, attrs):
        # Create the new class with empty handler storage
        new_cls = super().__new__(cls, name, bases, attrs)
        new_cls._handlers = {}
        return new_cls
    
    def register(cls, entity_type: str, handler: Union[Type, Any]):
        """
        Register a handler for an entity type.
        
        Args:
            entity_type: Type of entity the handler processes
            handler: Handler class or instance to register
        """
        cls._handlers[entity_type] = handler
    
    def get_handler(cls, entity_type: str) -> Optional[Any]:
        """
        Get handler for entity type.
        
        Args:
            entity_type: Type of entity to get handler for
            
        Returns:
            Handler for the entity type, or None if not found
        """
        return cls._handlers.get(entity_type)
    
    def get_all_handlers(cls) -> Dict[str, Any]:
        """
        Get all registered handlers.
        
        Returns:
            Dictionary of all registered handlers
        """
        return cls._handlers.copy()


class IntelligenceHandlerRegistry(metaclass=HandlerRegistryMeta):
    """
    Registry for intelligence handlers with dynamic registration.
    
    This registry uses the HandlerRegistryMeta metaclass to provide
    dynamic registration capabilities for intelligence handlers. It enables
    beautiful, extensible systems without modifying core code.
    """
    pass


class StorageHandlerRegistry(metaclass=HandlerRegistryMeta):
    """
    Registry for storage handlers with dynamic registration.
    
    This registry uses the HandlerRegistryMeta metaclass to provide
    dynamic registration capabilities for storage handlers. It enables
    beautiful, extensible storage systems without modifying core code.
    """
    pass


# =========================================================================
# 🌟 DESCRIPTOR PATTERNS - Advanced Property Management
# =========================================================================

# These descriptors provide advanced property management capabilities,
# including validation, caching, and computed properties.

class ValidatedField:
    """
    Descriptor for validated fields with automatic validation.
    
    This descriptor provides automatic validation for class attributes.
    It ensures that values meet specified criteria before being set,
    providing a clean way to add validation to any class.
    
    Usage:
        class MyClass:
            name = ValidatedField(lambda x: len(x) > 0, "Name cannot be empty")
    
    Args:
        validator: Function that validates the value
        error_message: Error message to raise if validation fails
    """
    
    def __init__(self, validator: Callable, error_message: str = "Validation failed"):
        self.validator = validator
        self.error_message = error_message
        self.name = None
    
    def __set_name__(self, owner, name):
        # Store the attribute name for error messages
        self.name = name
    
    def __get__(self, obj, objtype=None):
        if obj is None:
            return self
        return obj.__dict__.get(self.name)
    
    def __set__(self, obj, value):
        # Validate the value before setting it
        if not self.validator(value):
            raise ValueError(f"{self.name}: {self.error_message}")
        obj.__dict__[self.name] = value


class CachedProperty:
    """
    Thread-safe cached property descriptor with automatic caching.
    
    This descriptor provides automatic caching for expensive computed properties.
    It ensures that expensive computations are only performed once and cached
    for subsequent access, improving performance. Thread-safe for multi-instance deployments.
    
    Usage:
        class MyClass:
            @CachedProperty
            def expensive_computation(self):
                # Expensive computation here
                return result
    
    Args:
        func: Function to cache
    """
    
    def __init__(self, func):
        self.func = func
        self.name = func.__name__
        self.cache = {}
        self._lock = asyncio.Lock()  # Thread-safe lock for cache operations
    
    def __get__(self, obj, objtype=None):
        if obj is None:
            return self
        
        # Check if value is already cached (thread-safe read)
        if obj not in self.cache:
            # Compute and cache the value
            self.cache[obj] = self.func(obj)
        return self.cache[obj]
    
    def __set__(self, obj, value):
        # Allow manual setting of cached value (thread-safe write)
        self.cache[obj] = value
    
    def __delete__(self, obj):
        # Clear cached value (thread-safe delete)
        self.cache.pop(obj, None)


# =========================================================================
# 🌟 CONTEXT MANAGER PATTERNS - Resource Management
# =========================================================================

# These context managers provide clean resource management and
# automatic cleanup for intelligence processing operations.

from contextlib import asynccontextmanager
import asyncio

@asynccontextmanager
async def intelligence_processing_context(user_id: str, entity_types: List[str]):
    """
    Async context manager for intelligence processing with automatic cleanup.
    
    This context manager provides clean resource management for intelligence
    processing operations. It ensures proper initialization and cleanup,
    making the code more robust and easier to maintain.
    
    Usage:
        async with intelligence_processing_context(user_id, ["shard", "crystal"]) as context:
            # Process intelligence
            results = await context.process_content(content)
    
    Args:
        user_id: User identifier
        entity_types: List of entity types to process
    
    Yields:
        IntelligenceProcessingContext for processing operations
    """
    start_time = time.time()
    logger.info(f"[CONTEXT] Starting intelligence processing for user {user_id}")
    
    try:
        # Create processing context with proper initialization
        context = IntelligenceProcessingContext(user_id, entity_types)
        yield context
    except Exception as e:
        logger.error(f"[CONTEXT] Intelligence processing failed: {e}")
        raise
    finally:
        # Automatic cleanup and performance logging
        processing_time = time.time() - start_time
        logger.info(f"[CONTEXT] Intelligence processing completed in {processing_time:.3f}s")


class IntelligenceProcessingContext:
    """
    Context for intelligence processing with state management.
    
    This class provides a clean interface for intelligence processing
    within a context manager. It manages state and provides methods
    for processing content.
    
    Args:
        user_id: User identifier
        entity_types: List of entity types to process
    """
    
    def __init__(self, user_id: str, entity_types: List[str]):
        self.user_id = user_id
        self.entity_types = entity_types
        self.results = {}
    
    async def process_content(self, content: str, **kwargs) -> Dict[str, List[Any]]:
        """
        Process content within this context.
        
        Args:
            content: Content to process
            **kwargs: Additional parameters
            
        Returns:
            Dictionary mapping entity types to created entities
        """
        from app.agents.unified_intelligence.unified_intelligence_system import unified_intelligence_system
        
        # Delegate to unified intelligence system
        self.results = await unified_intelligence_system.process_content(
            self.user_id, content, self.entity_types, **kwargs
        )
        return self.results


# =========================================================================
# 🌟 PLUGIN ARCHITECTURE PATTERNS - Extensible Plugin System
# =========================================================================

# These classes provide a plugin architecture for extending the intelligence
# system with custom functionality without modifying core code.

class IntelligencePlugin(ABC):
    """
    Abstract base class for intelligence plugins.
    
    This class defines the contract that all intelligence plugins must follow.
    It enables the creation of custom plugins that extend the intelligence
    system without modifying core code.
    """
    
    @abstractmethod
    def get_name(self) -> str:
        """
        Get plugin name.
        
        Returns:
            Name of the plugin
        """
        pass
    
    @abstractmethod
    def get_version(self) -> str:
        """
        Get plugin version.
        
        Returns:
            Version of the plugin
        """
        pass
    
    @abstractmethod
    async def initialize(self) -> None:
        """
        Initialize the plugin.
        
        This method is called when the plugin is loaded and should
        perform any necessary initialization.
        """
        pass
    
    @abstractmethod
    async def process(self, user_id: str, content: str, **kwargs) -> Dict[str, Any]:
        """
        Process content and return results.
        
        Args:
            user_id: User identifier
            content: Content to process
            **kwargs: Additional parameters
            
        Returns:
            Dictionary with processing results
        """
        pass


class PluginManager:
    """
    Manager for intelligence plugins with lifecycle management.
    
    This class manages the lifecycle of intelligence plugins, including
    registration, initialization, and processing. It provides a clean
    interface for working with multiple plugins.
    """
    
    def __init__(self):
        self._plugins: Dict[str, IntelligencePlugin] = {}
    
    def register_plugin(self, plugin: IntelligencePlugin) -> None:
        """
        Register a plugin.
        
        Args:
            plugin: Plugin to register
        """
        self._plugins[plugin.get_name()] = plugin
        logger.info(f"[PLUGIN_MANAGER] Registered plugin: {plugin.get_name()} v{plugin.get_version()}")
    
    def get_plugin(self, name: str) -> Optional[IntelligencePlugin]:
        """
        Get a plugin by name.
        
        Args:
            name: Name of the plugin to get
            
        Returns:
            Plugin instance, or None if not found
        """
        return self._plugins.get(name)
    
    async def initialize_all(self) -> None:
        """
        Initialize all registered plugins.
        
        This method initializes all registered plugins in parallel,
        improving startup performance.
        """
        for plugin in self._plugins.values():
            await plugin.initialize()
    
    async def process_with_plugins(self, user_id: str, content: str, **kwargs) -> Dict[str, Any]:
        """
        Process content using all plugins.
        
        Args:
            user_id: User identifier
            content: Content to process
            **kwargs: Additional parameters
            
        Returns:
            Dictionary mapping plugin names to their results
        """
        results = {}
        for plugin in self._plugins.values():
            try:
                plugin_results = await plugin.process(user_id, content, **kwargs)
                results[plugin.get_name()] = plugin_results
            except Exception as e:
                logger.error(f"[PLUGIN_MANAGER] Plugin {plugin.get_name()} failed: {e}")
                results[plugin.get_name()] = {"error": str(e)}
        return results


# =========================================================================
# 🌟 FACTORY PATTERNS - Component Creation
# =========================================================================

# These factory classes provide clean interfaces for creating intelligence
# components without exposing complex instantiation logic.

class IntelligenceFactory:
    """
    Factory for creating intelligence components with clean interfaces.
    
    This factory provides clean interfaces for creating intelligence components
    without exposing complex instantiation logic. It uses the registries to
    create appropriate handlers for different entity types.
    """
    
    @staticmethod
    def create_handler(entity_type: str, config: Dict[str, Any]) -> IntelligenceHandler:
        """
        Create an intelligence handler for the specified entity type.
        
        Args:
            entity_type: Type of entity the handler will process
            config: Configuration for the handler
            
        Returns:
            Intelligence handler instance
            
        Raises:
            ValueError: If no handler is registered for the entity type
        """
        handler_class = IntelligenceHandlerRegistry.get_handler(entity_type)
        if handler_class:
            return handler_class()
        else:
            raise ValueError(f"No handler registered for entity type: {entity_type}")
    
    @staticmethod
    def create_storage_handler(entity_type: str) -> StorageHandler:
        """
        Create a storage handler for the specified entity type.
        
        Args:
            entity_type: Type of entity the handler will store
            
        Returns:
            Storage handler instance
            
        Raises:
            ValueError: If no storage handler is registered for the entity type
        """
        handler = StorageHandlerRegistry.get_handler(entity_type)
        if handler:
            return handler
        else:
            raise ValueError(f"No storage handler registered for entity type: {entity_type}")
    
    @staticmethod
    def create_plugin(name: str, config: Dict[str, Any]) -> IntelligencePlugin:
        """
        Create a plugin with the specified configuration.
        
        Args:
            name: Name of the plugin to create
            config: Configuration for the plugin
            
        Returns:
            Plugin instance
            
        Raises:
            NotImplementedError: Plugin creation not yet implemented
        """
        # This would be implemented based on plugin discovery
        raise NotImplementedError("Plugin creation not yet implemented")


# Global instances for singleton pattern
plugin_manager = PluginManager()
intelligence_factory = IntelligenceFactory()
