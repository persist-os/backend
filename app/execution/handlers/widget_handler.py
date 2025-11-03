"""
Widget Handler - Handles WIDGET scope execution.

Responsibilities:
- Execute single widget
- Generate artifacts
- Track completion
"""

from app.models.execution_models import ExecutionConfig, ExecutionResult, ExecutionMode, ExecutionScope
from app.execution.factory import register_handler
import logging

logger = logging.getLogger(__name__)


@register_handler(ExecutionScope.WIDGET)
class WidgetHandler:
    """Handle WIDGET scope execution."""
    
    async def handle(self, config: ExecutionConfig) -> ExecutionResult:
        """Main entry point for WIDGET scope."""
        if config.mode == ExecutionMode.EXECUTE:
            return await self._execute_widget(config)
        
        raise ValueError(f"Unsupported mode for WIDGET: {config.mode}")
    
    async def _execute_widget(self, config: ExecutionConfig) -> ExecutionResult:
        """
        Execute single widget.
        
        Copied from: widget_api_service.run_widget()
        
        Phase 1 MVP: Wrap existing executor
        Phase 2: Use universal prompts
        """
        try:
            if not config.widget_id:
                raise ValueError("widget_id required for WIDGET scope")
            
            logger.info(f"[WIDGET_HANDLER] Executing widget {config.widget_id}")
            
            # Use existing executor (reuse Phase 1)
            from app.agents.widget_agents.artifact_executor_v2 import execute_widget
            
            result = await execute_widget(
                widget_id=config.widget_id,
                project_id=config.project_id,
                user_id=config.user_id,
                execution_prompt=config.execution_prompt
            )
            
            # After widget completes, trigger next decision
            from app.execution.decision_engine import get_decision_engine
            engine = await get_decision_engine()
            await engine.decide_next_action(config.project_id, config.user_id)
            
            return ExecutionResult(
                success=True,
                data=result,
                summary=f"Widget {config.widget_id} executed"
            )
            
        except Exception as e:
            logger.error(f"[WIDGET_HANDLER] Execution failed: {e}", exc_info=True)
            return ExecutionResult(
                success=False,
                error=str(e),
                summary="Widget execution failed"
            )

