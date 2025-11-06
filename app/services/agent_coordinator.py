"""
Agent Coordinator

Executes multi-agent plans with dependency management.

Flow:
1. Receive execution plan (from planner)
2. Execute agents in dependency order
3. Pass outputs between dependent agents
4. Aggregate final results
"""

import logging
import asyncio
from typing import Dict, Any, List, Optional
from datetime import datetime

from app.agents.agent_factory import run_agent
from app.models.agent_coordination import (
    AgentExecutionPlan,
    AgentExecutionStep,
    AgentOutput
)
from app.services.prompt_formatters import PromptFormatters

logger = logging.getLogger(__name__)


class AgentCoordinator:
    """
    Coordinates multi-agent execution with dependency management.
    """
    
    async def execute_plan(
        self,
        plan: AgentExecutionPlan,
        widget_config: Dict[str, Any],
        existing_artifacts: List[Dict[str, Any]],
        sibling_families: List[Dict[str, Any]],
        project_id: str,
        user_id: str,
        execution_prompt: Optional[str] = None,
        session_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Execute multi-agent plan.
        
        Executes agents in dependency order, passing outputs between them.
        
        Args:
            plan: Execution plan with dependency-sorted steps
            widget_config: Widget configuration
            existing_artifacts: Existing artifacts (context)
            sibling_families: Sibling widget families (context)
            project_id: Project ID
            user_id: User ID
            execution_prompt: Optional execution context
        
        Returns:
            Dict with:
                - final_output: Aggregated output from all agents
                - agent_outputs: Individual agent outputs
                - execution_time_seconds: Total time
        """
        start_time = datetime.now()
        
        # Generate session ID if not provided (for tracking multi-agent conversation)
        if not session_id:
            widget_id = widget_config.get("_id") or widget_config.get("widget_id", "unknown")
            session_id = f"multiagent_{widget_id}_{int(start_time.timestamp())}"
        
        logger.info(
            f"[AGENT_COORD] Executing plan for {plan.family_name}: "
            f"{plan.total_agents} agents, {plan.max_depth} depth, session={session_id}"
        )
        
        # Storage for agent outputs (keyed by output_key)
        agent_outputs: Dict[str, AgentOutput] = {}
        
        # Track session summary across agent executions
        current_session_summary = None
        
        try:
            # Execute agents in dependency order
            for step in plan.steps:
                logger.info(
                    f"[AGENT_COORD] Executing agent {step.agent_id} ({step.role_name})"
                )
                
                # Get input from dependency (if exists)
                agent_input = None
                if step.input_from and step.input_from in agent_outputs:
                    dep_output = agent_outputs[step.input_from]
                    agent_input = dep_output.output_data
                    logger.info(
                        f"[AGENT_COORD] Agent {step.agent_id} receiving input from {step.input_from}"
                    )
                
                # Execute agent with session context
                agent_result = await self._execute_single_agent(
                    step=step,
                    agent_input=agent_input,
                    widget_config=widget_config,
                    existing_artifacts=existing_artifacts,
                    sibling_families=sibling_families,
                    project_id=project_id,
                    user_id=user_id,
                    execution_prompt=execution_prompt,
                    session_id=session_id,
                    session_summary=current_session_summary
                )
                
                # Store output
                agent_outputs[step.output_key] = agent_result
                
                # Update session summary for next agent (if available)
                if hasattr(agent_result, 'session_summary') and agent_result.session_summary:
                    current_session_summary = agent_result.session_summary
                    logger.info(
                        f"[AGENT_COORD] Updated session summary from {step.agent_id}"
                    )
                
                if not agent_result.success:
                    logger.error(
                        f"[AGENT_COORD] Agent {step.agent_id} failed: {agent_result.error}"
                    )
                    # Continue with other agents (graceful degradation)
            
            # Aggregate final output (last agent's output)
            final_step = plan.steps[-1]
            final_output = agent_outputs.get(final_step.output_key)
            
            execution_time = (datetime.now() - start_time).total_seconds()
            
            logger.info(
                f"[AGENT_COORD] Plan execution complete: "
                f"{len(agent_outputs)} agents executed, {execution_time:.2f}s"
            )
            
            return {
                "success": True,
                "final_output": final_output.output_data if final_output else {},
                "agent_outputs": {k: v.output_data for k, v in agent_outputs.items()},
                "execution_time_seconds": execution_time,
                "agents_executed": len(agent_outputs),
                "plan": plan
            }
            
        except Exception as e:
            logger.error(f"[AGENT_COORD] Execution failed: {e}", exc_info=True)
            return {
                "success": False,
                "error": str(e),
                "agent_outputs": {k: v.output_data for k, v in agent_outputs.items()},
                "execution_time_seconds": (datetime.now() - start_time).total_seconds()
            }
    
    async def _execute_single_agent(
        self,
        step: AgentExecutionStep,
        agent_input: Optional[Dict[str, Any]],
        widget_config: Dict[str, Any],
        existing_artifacts: List[Dict[str, Any]],
        sibling_families: List[Dict[str, Any]],
        project_id: str,
        user_id: str,
        execution_prompt: Optional[str],
        session_id: Optional[str] = None,
        session_summary: Optional[Any] = None
    ) -> AgentOutput:
        """
        Execute a single agent.
        
        Generates role-specific prompt and calls run_agent.
        """
        start_time = datetime.now()
        
        try:
            # Build agent-specific prompt with session context
            prompt = self._build_agent_prompt(
                step=step,
                agent_input=agent_input,
                widget_config=widget_config,
                existing_artifacts=existing_artifacts,
                sibling_families=sibling_families,
                execution_prompt=execution_prompt,
                session_summary=session_summary
            )
            
            # Execute agent via unified run_agent with session tracking
            result = await run_agent(
                user_id=user_id,
                input=prompt,
                agent_type=f"widget_agent_{step.agent_id}",
                provider="azure",
                model_id="llama-4-scout-17b-16e",
                project_id=project_id,
                widget_id=widget_config.get("_id") or widget_config.get("widget_id"),
                session_id=session_id  # Pass session ID for continuity
            )
            
            execution_time = (datetime.now() - start_time).total_seconds()
            
            # Parse output
            output_data = result.run_output.content if hasattr(result.run_output, 'content') else {}
            
            # Extract session summary if available
            session_summary_value = None
            if hasattr(result, 'run_output') and hasattr(result.run_output, 'session_summary'):
                session_summary_value = result.run_output.session_summary
            
            return AgentOutput(
                agent_id=step.agent_id,
                role_name=step.role_name,
                output_data=output_data if isinstance(output_data, dict) else {"content": output_data},
                execution_time_seconds=execution_time,
                success=True,
                session_summary=session_summary_value
            )
            
        except Exception as e:
            execution_time = (datetime.now() - start_time).total_seconds()
            logger.error(f"[AGENT_COORD] Agent {step.agent_id} failed: {e}", exc_info=True)
            
            return AgentOutput(
                agent_id=step.agent_id,
                role_name=step.role_name,
                output_data={},
                execution_time_seconds=execution_time,
                success=False,
                error=str(e),
                session_summary=None
            )
    
    def _build_agent_prompt(
        self,
        step: AgentExecutionStep,
        agent_input: Optional[Dict[str, Any]],
        widget_config: Dict[str, Any],
        existing_artifacts: List[Dict[str, Any]],
        sibling_families: List[Dict[str, Any]],
        execution_prompt: Optional[str],
        session_summary: Optional[Any] = None
    ) -> str:
        """
        Build role-specific prompt for agent.
        
        Prompt includes:
        - Agent's role and responsibilities
        - Input from previous agent (if dependency)
        - Context (artifacts, siblings)
        - Execution instructions
        """
        family_identity = widget_config.get("familyIdentity", {})
        
        prompt_parts = []
        
        # Role identity
        prompt_parts.append(f"You are the **{step.role_name}**.")
        prompt_parts.append(f"\nYou are part of the **{family_identity.get('familyName')}** family.")
        prompt_parts.append(f"\n**Your Responsibilities:**")
        for resp in step.responsibilities:
            prompt_parts.append(f"- {resp}")
        
        # Session context from previous agents
        if session_summary:
            prompt_parts.append(f"\n**Multi-Agent Session Context:**")
            if hasattr(session_summary, 'summary') and session_summary.summary:
                prompt_parts.append(f"Previous agents accomplished: {session_summary.summary}")
            if hasattr(session_summary, 'topics') and session_summary.topics:
                prompt_parts.append(f"Topics covered: {', '.join(session_summary.topics)}")
            logger.info(f"[AGENT_COORD] Including session context for {step.agent_id}")
        
        # Input from previous agent
        if agent_input:
            prompt_parts.append(f"\n**Direct Input from Previous Agent:**")
            prompt_parts.append(f"```json\n{agent_input}\n```")
        
        # Context
        prompt_parts.append(f"\n**Existing Artifacts:**")
        prompt_parts.append(PromptFormatters.format_artifacts_summary(existing_artifacts))
        
        prompt_parts.append(f"\n**Sibling Families:**")
        prompt_parts.append(PromptFormatters.format_siblings(sibling_families))
        
        # Execution context
        if execution_prompt:
            prompt_parts.append(f"\n**Execution Context:**")
            prompt_parts.append(execution_prompt)
        
        # Instructions
        prompt_parts.append(f"\n**Your Task:**")
        prompt_parts.append(f"Execute your responsibilities and produce output for the next agent in the family.")
        prompt_parts.append(f"\nReturn your output as structured JSON.")
        
        return "\n".join(prompt_parts)


# Singleton instance
_agent_coordinator: Optional['AgentCoordinator'] = None


def get_agent_coordinator() -> AgentCoordinator:
    """Get singleton coordinator instance."""
    global _agent_coordinator
    if _agent_coordinator is None:
        _agent_coordinator = AgentCoordinator()
    return _agent_coordinator
