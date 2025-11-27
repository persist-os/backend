"""
Agent Prompt Builder - Centralized Prompt Building Service

Builds prompts for widget agents with:
- Role identity and responsibilities
- Session context from previous agents
- Input from previous agent (if dependency)
- Existing artifacts and sibling families
- Execution context
- Artifact schema requirements with layout enforcement
- Artifact type-specific structure guidance

Used by: agent_coordinator, any widget agent execution
"""

import logging
import threading
from typing import Dict, Any, List, Optional

from app.models.agent_coordination import AgentExecutionStep
from app.services.prompt_formatters import PromptFormatters
from app.services.widget_context_coordinator import WidgetContextCoordinator
from app.services.artifact_validator import get_artifact_validator

logger = logging.getLogger(__name__)


class AgentPromptBuilder:
    """
    Centralized service for building agent prompts.
    
    Handles prompt building logic that was previously in agent_coordinator.py.
    """
    
    async def build_agent_prompt(
        self,
        step: AgentExecutionStep,
        agent_input: Optional[Dict[str, Any]],
        widget_config: Dict[str, Any],
        coordinator: WidgetContextCoordinator,
        sibling_families: List[Dict[str, Any]],
        execution_prompt: Optional[str],
        session_summary: Optional[Any],
        artifact_type: str,
        project_id: str,
        user_id: str,
        execution_id: str,
        dependency_artifact_ids: List[str],
        tools: Optional[List[Any]] = None  # Phase 4: Add tools parameter for tool usage instructions
    ) -> str:
        """
        Build agent-specific prompt with session context.
        
        Args:
            step: Agent execution step
            agent_input: Input from previous agent (if dependency)
            widget_config: Widget configuration
            coordinator: Widget context coordinator
            sibling_families: Sibling widget families (context)
            execution_prompt: Optional execution context
            session_summary: Session summary from previous agents
            artifact_type: Artifact type identifier
            project_id: Project ID
            user_id: User ID
            execution_id: Execution ID for coordinator
            dependency_artifact_ids: Dependency artifact IDs
            
        Returns:
            Complete prompt string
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
            logger.info(f"[PROMPT_BUILDER] Including session context for {step.agent_id}")
        
        # Input from previous agent
        if agent_input:
            prompt_parts.append(f"\n**Direct Input from Previous Agent:**")
            prompt_parts.append(f"```json\n{agent_input}\n```")
        
        # Context - Get artifacts from coordinator
        context = await coordinator.get_context_for_agent(
            agent_id=step.agent_id,
            step=step.role_name,
            dependencies=dependency_artifact_ids,
            project_id=project_id,
            user_id=user_id,
            execution_id=execution_id
        )
        existing_artifacts = context.get("existing_artifacts", [])
        prompt_parts.append(f"\n**Existing Artifacts:**")
        prompt_parts.append(PromptFormatters.format_artifacts_summary(existing_artifacts))
        
        prompt_parts.append(f"\n**Sibling Families:**")
        prompt_parts.append(PromptFormatters.format_siblings(sibling_families))
        
        # Execution context
        if execution_prompt:
            prompt_parts.append(f"\n**Execution Context:**")
            prompt_parts.append(execution_prompt)
        
        # CRITICAL: Tool usage instructions MUST come BEFORE artifact schema
        # This ensures agents call tools first, then use tool results to populate artifact
        if tools:
            tool_names = [getattr(tool, '__name__', str(type(tool).__name__)) for tool in tools]
            prompt_parts.append(f"\n**🔧 AVAILABLE TOOLS (CRITICAL - USE THESE FIRST):**")
            prompt_parts.append(f"You have {len(tools)} tool(s) available: {', '.join(tool_names)}")
            prompt_parts.append(f"\n**MANDATORY TOOL USAGE (STEP 1 - REQUIRED):**")
            prompt_parts.append(f"1. **YOU MUST CALL THE TOOLS IMMEDIATELY** to fetch real data")
            prompt_parts.append(f"2. **WAIT FOR TOOL RESULT** - Do not proceed until you have real data from the tool")
            prompt_parts.append(f"3. **USE REAL DATA** from tool result - Do NOT use placeholder values like 'Unknown', 'TBD', or 'N/A'")
            prompt_parts.append(f"4. **Example:** If you have GmailTools, call GmailTools.get_latest_emails() NOW, wait for result, then use that data")
            prompt_parts.append(f"5. **Tool results are REAL DATA** - use them to populate artifact fields with actual values")
            prompt_parts.append(f"\n**CRITICAL:** You MUST see tool execution in your response BEFORE generating artifact JSON. Do NOT generate JSON without calling tools first.")
            prompt_parts.append(f"\n**ONLY AFTER TOOL CALL COMPLETES:** Use the tool result data to populate the artifact structure below.")
        
        # Artifact schema instructions with EXPLICIT layout requirements
        # These come AFTER tool instructions to ensure tools are called first
        prompt_parts.append(f"\n**Artifact Type:** {artifact_type}")
        prompt_parts.append(f"\n**Output Schema Requirements (STEP 2 - AFTER TOOL CALL):**")
        prompt_parts.append("Your output MUST match the artifact schema exactly.")
        prompt_parts.append("Generate STRUCTURED DATA ONLY - no prose, no explanations.")
        prompt_parts.append("Your output will be parsed as a Pydantic model - it MUST be valid JSON.")
        
        # CRITICAL: Explicit layout requirements with zero tolerance (using centralized service)
        validator = get_artifact_validator()
        allowed_layouts = validator.get_allowed_layouts(artifact_type)
        if len(allowed_layouts) == 1:
            required_layout = f'"{allowed_layouts[0]}" (ONLY - NO EXCEPTIONS)'
        else:
            required_layout = ' OR '.join(f'"{layout}"' for layout in allowed_layouts)
        prompt_parts.append(f"\n**CRITICAL LAYOUT REQUIREMENT:**")
        prompt_parts.append(f"The `dataModel.layout` field MUST be EXACTLY: {required_layout}")
        prompt_parts.append("FORBIDDEN layouts: 'standard', 'single_column', 'sections', 'grid', or any other value")
        prompt_parts.append("Using ANY other layout value will cause rendering failure - ZERO TOLERANCE")
        
        # Add artifact type-specific structure guidance (using centralized layout)
        default_layout = validator.get_default_layout(artifact_type)
        if artifact_type == "structured_list":
            prompt_parts.append(f"\nStructure: {{title, type, dataModel: {{layout: 'table'|'cards', fields}}, data: [{{...}}], tags}}")
        elif artifact_type == "report":
            prompt_parts.append(f"\nStructure: {{title, type, dataModel: {{layout: '{default_layout}', sections}}, data: {{markdown, sections}}, tags}}")
        elif artifact_type == "analysis":
            prompt_parts.append(f"\nStructure: {{title, type, dataModel: {{layout: '{default_layout}', showCharts, chartType}}, data: {{insights, chartData}}, tags}}")
        elif artifact_type == "summary":
            prompt_parts.append(f"\nStructure: {{title, type, dataModel: {{layout: '{default_layout}', metrics}}, data: {{keyMetrics, summaryText}}, tags}}")
        elif artifact_type == "tracker":
            prompt_parts.append(f"\nStructure: {{title, type, dataModel: {{layout: '{default_layout}', trackers}}, data: {{entries}}, tags}}")
        elif artifact_type == "timeline":
            prompt_parts.append(f"\nStructure: {{title, type, dataModel: {{layout: '{default_layout}', eventTypes, groupBy}}, data: {{events}}, tags}}")
        elif artifact_type == "email":
            prompt_parts.append(f"\nStructure: {{title, type, dataModel: {{layout: '{default_layout}'}}, data: {{to, subject, body, status}}, tags}}")
        
        # Instructions
        prompt_parts.append(f"\n**Your Task:**")
        prompt_parts.append(f"Execute your responsibilities and produce output for the next agent in the family.")
        if tools:
            prompt_parts.append(f"**REMEMBER:** Use the available tools to fetch real data, then generate the artifact with that data.")
        prompt_parts.append(f"\nReturn your output as structured JSON matching the {artifact_type} schema.")
        prompt_parts.append(f"\n**REMEMBER:** `dataModel.layout` MUST be EXACTLY {required_layout} - NO OTHER VALUES")
        
        return "\n".join(prompt_parts)


# Singleton instance
_agent_prompt_builder: Optional[AgentPromptBuilder] = None
_prompt_builder_lock = threading.Lock()


def get_agent_prompt_builder() -> AgentPromptBuilder:
    """Get singleton agent prompt builder instance (thread-safe)."""
    global _agent_prompt_builder
    if _agent_prompt_builder is None:
        with _prompt_builder_lock:
            if _agent_prompt_builder is None:
                _agent_prompt_builder = AgentPromptBuilder()
    return _agent_prompt_builder

