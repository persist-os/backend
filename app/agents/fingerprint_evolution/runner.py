"""
Fingerprint Evolution Agent Runner and Orchestration Logic.

Handles the execution of fingerprint evolution based on conversation summaries,
including incremental building and decision-making about completion.
"""

import logging
import traceback
from typing import Dict, Any, Optional, List
from datetime import datetime

from agno.agent import Agent
from app.agents.fingerprint_evolution.agent import (
    create_fingerprint_evolution_agent,
    FingerprintEvolution
)


logger = logging.getLogger(__name__)


class FingerprintEvolutionRunner:
    """Orchestrates the fingerprint evolution process."""
    
    def __init__(self):
        # Agent will be created with context for each request
        pass
    
    async def evolve_fingerprint(
        self, 
        conversation_summary: Dict[str, Any],
        current_fingerprint: Optional[Dict[str, Any]] = None,
        project_name: str = "",
        project_description: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Evolve project fingerprint based on conversation summary.
        
        Args:
            conversation_summary: Summary from conversation summarizer
            current_fingerprint: Current fingerprint state (if any)
            project_name: Name of the project
            project_description: Optional project description
            
        Returns:
            Dict containing the evolved fingerprint and decision
        """
        try:
            logger.info(f"Starting fingerprint evolution for project: {project_name}")
            
            # Prepare the evolution context
            evolution_context = self._prepare_evolution_context(
                conversation_summary,
                current_fingerprint,
                project_name,
                project_description
            )
            
            # Prepare agent dependencies (context for agno)
            agent_context = {
                "project_name": project_name,
                "current_fingerprint": current_fingerprint,
                "conversation_summary": conversation_summary
            }
            
            # Add content context if available
            if conversation_summary.get('project_context'):
                agent_context["content_context"] = conversation_summary['project_context']
                logger.info("Added project context to agent dependencies")
            
            # Create agent with context
            agent = create_fingerprint_evolution_agent(context=agent_context)
            
            # Execute the agent
            logger.info("Executing fingerprint evolution agent...")
            result = await agent.run(
                input=f"Evolve the project fingerprint based on this conversation summary:\n\n{evolution_context}"
            )
            
            # Process and validate the result
            evolution_data = self._process_agent_result(result)
            
            logger.info("Fingerprint evolution completed successfully")
            return {
                "success": True,
                "evolution": evolution_data,
                "metadata": {
                    "generated_at": datetime.now().isoformat(),
                    "project_name": project_name,
                    "agent_version": "1.0.0",
                    "evolution_trigger": evolution_data.get("evolution_trigger", "unknown")
                }
            }
            
        except Exception as e:
            logger.error(f"Failed to evolve fingerprint: {str(e)}")
            logger.error(traceback.format_exc())
            return {
                "success": False,
                "error": str(e),
                "metadata": {
                    "generated_at": datetime.now().isoformat(),
                    "project_name": project_name,
                    "agent_version": "1.0.0"
                }
            }
    
    def _prepare_evolution_context(
        self,
        conversation_summary: Dict[str, Any],
        current_fingerprint: Optional[Dict[str, Any]],
        project_name: str,
        project_description: Optional[str]
    ) -> str:
        """Prepare the evolution context for the agent."""
        
        context_parts = []
        
        # Add project information
        context_parts.append(f"PROJECT: {project_name}")
        if project_description:
            context_parts.append(f"DESCRIPTION: {project_description}")
        context_parts.append("")
        
        # Add current fingerprint state if available
        if current_fingerprint:
            context_parts.append("CURRENT FINGERPRINT STATE:")
            context_parts.append(f"- Domain: {current_fingerprint.get('domain', 'Not set')}")
            context_parts.append(f"- Complexity: {current_fingerprint.get('complexity_level', 'Not set')}")
            context_parts.append(f"- Collaboration: {current_fingerprint.get('collaboration_style', 'Not set')}")
            context_parts.append(f"- Core Intention: {current_fingerprint.get('core_intention', 'Not set')}")
            context_parts.append(f"- Working Style: {', '.join(current_fingerprint.get('working_style', []))}")
            context_parts.append("")
        else:
            context_parts.append("CURRENT FINGERPRINT STATE: None (starting fresh)")
            context_parts.append("")
        
        # Add conversation summary
        context_parts.append("CONVERSATION SUMMARY:")
        context_parts.append(f"- Segment ID: {conversation_summary.get('segment_id', 'unknown')}")
        context_parts.append(f"- Message Count: {conversation_summary.get('message_count', 0)}")
        context_parts.append(f"- Goal Clarity: {conversation_summary.get('goal_clarity', 'unknown')}")
        context_parts.append(f"- Emotional Tone: {conversation_summary.get('emotional_tone', 'unknown')}")
        context_parts.append("")
        
        # Add key insights
        key_insights = conversation_summary.get('key_insights', [])
        if key_insights:
            context_parts.append("KEY INSIGHTS:")
            for insight in key_insights:
                context_parts.append(f"- [{insight.get('insight_type', 'unknown')}] {insight.get('content', '')} (confidence: {insight.get('confidence', 0)})")
            context_parts.append("")
        
        # Add working style hints
        working_style_hints = conversation_summary.get('working_style_hints', [])
        if working_style_hints:
            context_parts.append("WORKING STYLE HINTS:")
            for hint in working_style_hints:
                context_parts.append(f"- {hint}")
            context_parts.append("")
        
        # Add collaboration preferences
        collaboration_preferences = conversation_summary.get('collaboration_preferences', [])
        if collaboration_preferences:
            context_parts.append("COLLABORATION PREFERENCES:")
            for pref in collaboration_preferences:
                context_parts.append(f"- {pref}")
            context_parts.append("")
        
        # Add time preferences
        time_preferences = conversation_summary.get('time_preferences', [])
        if time_preferences:
            context_parts.append("TIME PREFERENCES:")
            for pref in time_preferences:
                context_parts.append(f"- {pref}")
            context_parts.append("")
        
        # Add complexity indicators
        complexity_indicators = conversation_summary.get('complexity_indicators', [])
        if complexity_indicators:
            context_parts.append("COMPLEXITY INDICATORS:")
            for indicator in complexity_indicators:
                context_parts.append(f"- {indicator}")
            context_parts.append("")
        
        # Add next questions
        next_questions = conversation_summary.get('next_questions', [])
        if next_questions:
            context_parts.append("SUGGESTED NEXT QUESTIONS:")
            for question in next_questions:
                context_parts.append(f"- {question}")
            context_parts.append("")
        
        # Add summary
        summary = conversation_summary.get('summary', '')
        if summary:
            context_parts.append("CONVERSATION SUMMARY:")
            context_parts.append(summary)
        
        return "\n".join(context_parts)
    
    def _process_agent_result(self, result: Any) -> Dict[str, Any]:
        """Process and validate the agent result."""
        
        if isinstance(result, FingerprintEvolution):
            # Convert Pydantic model to dict
            evolution_data = result.dict()
        elif isinstance(result, dict):
            evolution_data = result
        else:
            # Try to extract data from agent response
            evolution_data = getattr(result, 'data', result)
            if not isinstance(evolution_data, dict):
                raise ValueError(f"Unexpected result type: {type(result)}")
        
        # Validate required fields
        required_fields = [
            'evolution_trigger', 'confidence_score', 'reasoning', 'learning_captured', 'decision'
        ]
        
        for field in required_fields:
            if field not in evolution_data:
                raise ValueError(f"Missing required field: {field}")
        
        # Ensure decision is properly formatted
        if 'decision' in evolution_data and isinstance(evolution_data['decision'], dict):
            decision = evolution_data['decision']
            if 'should_continue' not in decision:
                decision['should_continue'] = True
            if 'confidence_level' not in decision:
                decision['confidence_level'] = 0.5
            if 'missing_areas' not in decision:
                decision['missing_areas'] = []
            if 'next_focus' not in decision:
                decision['next_focus'] = []
            if 'reasoning' not in decision:
                decision['reasoning'] = "Continuing evolution based on available information"
        
        return evolution_data


# Create a global instance for easy access
fingerprint_evolution_runner = FingerprintEvolutionRunner()


async def evolve_fingerprint(
    conversation_summary: Dict[str, Any],
    current_fingerprint: Optional[Dict[str, Any]] = None,
    project_name: str = "",
    project_description: Optional[str] = None
) -> Dict[str, Any]:
    """
    Convenience function to evolve a project fingerprint.
    
    Args:
        conversation_summary: Summary from conversation summarizer
        current_fingerprint: Current fingerprint state (if any)
        project_name: Name of the project
        project_description: Optional project description
        
    Returns:
        Dict containing the evolved fingerprint and decision
    """
    return await fingerprint_evolution_runner.evolve_fingerprint(
        conversation_summary=conversation_summary,
        current_fingerprint=current_fingerprint,
        project_name=project_name,
        project_description=project_description
    )
