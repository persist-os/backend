"""
Project Handler - Handles PROJECT scope execution.

Responsibilities:
- Generate widgets + artifacts
- Auto-execute after generation
- Pre-flight questions (Phase 3)
"""

from app.models.execution_models import ExecutionConfig, ExecutionResult, ExecutionMode, ExecutionScope
from app.execution.factory import register_handler
import logging

logger = logging.getLogger(__name__)


@register_handler(ExecutionScope.PROJECT)
class ProjectHandler:
    """Handle PROJECT scope execution."""
    
    async def handle(self, config: ExecutionConfig) -> ExecutionResult:
        """
        Main entry point for PROJECT scope.
        
        Compliance:
            - LAW I: Copies ProjectWidgetsRunner pattern
            - LAW II: No userId in params (uses config)
        """
        if config.mode == ExecutionMode.GENERATE:
            return await self._generate_project_widgets(config)
        
        raise ValueError(f"Unsupported mode for PROJECT: {config.mode}")
    
    async def _generate_project_widgets(self, config: ExecutionConfig) -> ExecutionResult:
        """
        Generate widgets + artifacts for project.
        
        Copied from: ProjectWidgetsRunner.generate_and_save_widgets()
        
        Steps:
        1. Enrich context
        2. Generate widgets
        3. Generate artifacts
        4. Save to Convex
        5. Auto-execute (if configured)
        """
        try:
            logger.info(f"[PROJECT_HANDLER] Generating widgets for project {config.project_id}")
            
            # Import existing systems (reuse, don't rewrite)
            from app.agents.project_widgets.runner import project_widgets_runner
            
            # Use existing runner for now (Phase 1 MVP)
            # Phase 2: Will refactor to use universal prompts
            result = await project_widgets_runner.generate_and_save_widgets(
                project_fingerprint={},  # TODO: Get from config
                project_id=config.project_id,
                fingerprint_id=config.fingerprint_id,
                user_id=config.user_id,
                user_preferences=config.user_preferences
            )
            
            if not result.success:
                return ExecutionResult(
                    success=False,
                    error=result.error,
                    summary="Widget generation failed"
                )
            
            # Auto-execute if configured
            if config.auto_execute:
                from app.execution.decision_engine import get_decision_engine
                
                engine = await get_decision_engine()
                await engine.start_decision_loop(config.project_id, config.user_id)
            
            return ExecutionResult(
                success=True,
                data=result.metadata,
                summary=f"Generated widgets, auto_execute={config.auto_execute}"
            )
            
        except Exception as e:
            logger.error(f"[PROJECT_HANDLER] Generation failed: {e}", exc_info=True)
            return ExecutionResult(
                success=False,
                error=str(e),
                summary="Generation failed"
            )

