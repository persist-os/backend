"""
Execution Factory - Universal execution entry point.

Replaces:
- ProjectWidgetsRunner (533 lines)
- AssignmentOrchestrator (786 lines)
- WidgetRunner + service (200+ lines)

Pattern: Like agent_factory.py
- Single entry point: execute(config)
- Handler registry by scope
- Clean, extensible
"""

from app.models.execution_models import (
    ExecutionConfig,
    ExecutionResult,
    ExecutionScope,
    ExecutionMode
)
import logging
from typing import Dict, Callable, Any

logger = logging.getLogger(__name__)

# Handler registry (populated by handlers)
SCOPE_HANDLERS: Dict[ExecutionScope, Callable] = {}


def register_handler(scope: ExecutionScope):
    """Decorator to register execution handlers."""
    def decorator(handler_class):
        SCOPE_HANDLERS[scope] = handler_class
        return handler_class
    return decorator


async def execute(config: ExecutionConfig) -> ExecutionResult:
    """
    Universal execution entry point.
    
    This ONE function replaces three separate systems.
    
    Args:
        config: ExecutionConfig defining what to execute
    
    Returns:
        ExecutionResult with success status and data
    
    Examples:
        # Generate project widgets
        result = await execute(ExecutionConfig(
            scope=ExecutionScope.PROJECT,
            mode=ExecutionMode.GENERATE,
            user_id="user123",
            project_id="proj123",
            fingerprint_id="fp123"
        ))
        
        # Coordinate assignment
        result = await execute(ExecutionConfig(
            scope=ExecutionScope.ASSIGNMENT,
            mode=ExecutionMode.COORDINATE,
            user_id="user123",
            project_id="proj123"
        ))
        
        # Execute single widget
        result = await execute(ExecutionConfig(
            scope=ExecutionScope.WIDGET,
            mode=ExecutionMode.EXECUTE,
            user_id="user123",
            project_id="proj123",
            widget_id="widget123"
        ))
    
    Compliance:
        - LAW I: Follows agent_factory.py pattern (registry + config)
        - LAW II: Handlers use auth_service (no userId in params)
        - LAW IV: Handlers use locks for atomicity
    """
    logger.info(
        f"[EXECUTION] {config.scope.value}.{config.mode.value} "
        f"for project={config.project_id}"
    )
    
    try:
        # Get handler for scope
        handler_class = SCOPE_HANDLERS.get(config.scope)
        if not handler_class:
            raise ValueError(f"No handler registered for scope: {config.scope}")
        
        # Create handler instance
        handler = handler_class()
        
        # Execute with handler
        result = await handler.handle(config)
        
        logger.info(f"[EXECUTION] SUCCESS - {result.summary}")
        return result
        
    except Exception as e:
        logger.error(f"[EXECUTION] FAILED: {e}", exc_info=True)
        return ExecutionResult(
            success=False,
            error=str(e),
            summary=f"Execution failed: {str(e)}",
            config=config
        )


# Singleton instances (like orchestrator)
_handler_instances: Dict[ExecutionScope, Any] = {}


def get_handler(scope: ExecutionScope):
    """Get singleton handler instance."""
    if scope not in _handler_instances:
        handler_class = SCOPE_HANDLERS.get(scope)
        if handler_class:
            _handler_instances[scope] = handler_class()
    return _handler_instances.get(scope)

