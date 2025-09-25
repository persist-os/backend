"""
Fingerprint Evolution Agent Runner and Orchestration Logic.

Handles the execution of fingerprint evolution based on conversation history,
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
        conversation_history: List[Dict[str, str]],
        current_fingerprint: Optional[Dict[str, Any]] = None,
        project_name: str = "",
        project_description: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Evolve project fingerprint based on conversation history.
        
        Args:
            conversation_history: Raw conversation messages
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
                conversation_history,
                current_fingerprint,
                project_name,
                project_description
            )
            
            # Prepare agent dependencies (context for agno)
            agent_context = {
                "project_name": project_name,
                "current_fingerprint": current_fingerprint,
                "conversation_history": conversation_history
            }
            
            # Create agent with context
            agent = create_fingerprint_evolution_agent(context=agent_context)
            
            # Execute the agent
            logger.info("Executing fingerprint evolution agent...")
            result = agent.run(
                input=f"Evolve the project fingerprint based on this conversation history:\n\n{evolution_context}"
            )
            
            # Process and validate the result
            evolution_data = self._process_agent_result(result)
            
            # Validate confidence progression
            previous_confidence = None
            if current_fingerprint:
                previous_confidence = current_fingerprint.get('confidence_score', 0.0)
            
            current_confidence = evolution_data.get('confidence_score', 0.0)
            confidence_validation = self._validate_confidence_progression(
                current_confidence, previous_confidence
            )
            
            # Add validation results to metadata
            evolution_data['confidence_validation'] = confidence_validation
            
            logger.info("Fingerprint evolution completed successfully")
            return {
                "success": True,
                "evolution": evolution_data,
                "metadata": {
                    "generated_at": datetime.now().isoformat(),
                    "project_name": project_name,
                    "agent_version": "1.0.0",
                    "evolution_trigger": evolution_data.get("evolution_trigger", "unknown"),
                    "confidence_progression": confidence_validation["confidence_progression"],
                    "confidence_warnings": confidence_validation["warnings"],
                    "confidence_recommendations": confidence_validation["recommendations"]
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
        conversation_history: List[Dict[str, str]],
        current_fingerprint: Optional[Dict[str, Any]],
        project_name: str,
        project_description: Optional[str]
    ) -> str:
        """Prepare the evolution context for the agent from conversation history, focusing on recent messages."""
        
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
            context_parts.append(f"- Previous Confidence: {current_fingerprint.get('confidence_score', 0.0)}")
            context_parts.append("")
        else:
            context_parts.append("CURRENT FINGERPRINT STATE: None (starting fresh)")
            context_parts.append("")
        
        # Focus on recent conversation messages for incremental learning
        context_parts.append("RECENT CONVERSATION MESSAGES (Focus on these for incremental insights):")
        
        # Take the most recent 8 messages for focused analysis
        recent_messages = conversation_history[-8:] if len(conversation_history) > 8 else conversation_history
        
        for i, message in enumerate(recent_messages, 1):
            role = message.get('role', 'unknown')
            content = message.get('content', '')
            timestamp = message.get('timestamp', '')
            context_parts.append(f"{i}. [{role.upper()}] {timestamp}: {content}")
        
        context_parts.append("")
        context_parts.append(f"CONVERSATION CONTEXT:")
        context_parts.append(f"- Total messages: {len(conversation_history)}")
        context_parts.append(f"- Recent messages analyzed: {len(recent_messages)}")
        if len(conversation_history) > 8:
            context_parts.append(f"- Earlier messages: {len(conversation_history) - 8} (not analyzed in this evolution)")
        
        context_parts.append("")
        context_parts.append("EVOLUTION INSTRUCTIONS:")
        context_parts.append("- Focus on incremental improvements to existing fingerprint fields")
        context_parts.append("- Extract insights primarily from the recent messages above")
        context_parts.append("- Build confidence in existing understanding rather than adding many new fields")
        context_parts.append("- Note specific incremental updates and new insights gained")
        
        return "\n".join(context_parts)
    
    def _process_agent_result(self, result: Any) -> Dict[str, Any]:
        """Process and validate the agent result following Agno v2.0 patterns."""
        
        # Handle Agno v2.0 RunOutput object
        if hasattr(result, 'content') and hasattr(result, 'metadata'):
            # This is a RunOutput object from Agno v2.0
            logger.info(f"Processing Agno v2.0 RunOutput: content type={type(result.content)}")
            
            if isinstance(result.content, FingerprintEvolution):
                evolution_data = result.content.dict()
            elif isinstance(result.content, dict):
                evolution_data = result.content
            else:
                # Try to parse JSON if it's a string
                try:
                    import json
                    if isinstance(result.content, str):
                        evolution_data = json.loads(result.content)
                    else:
                        evolution_data = result.content
                except (json.JSONDecodeError, TypeError):
                    raise Exception("Failed to parse evolution data from agent response")
        elif isinstance(result, FingerprintEvolution):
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
            'evolution_trigger', 'confidence_score', 'confidence_progression', 'reasoning', 
            'learning_captured', 'decision'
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
            if 'confidence_increase' not in decision:
                decision['confidence_increase'] = 0.1
            if 'missing_areas' not in decision:
                decision['missing_areas'] = []
            if 'next_focus' not in decision:
                decision['next_focus'] = []
            if 'incremental_ready' not in decision:
                decision['incremental_ready'] = True
            if 'reasoning' not in decision:
                decision['reasoning'] = "Continuing evolution based on available information"
        
        # Validate confidence progression
        confidence_score = evolution_data.get('confidence_score', 0.0)
        confidence_progression = evolution_data.get('confidence_progression', 0.0)
        
        if confidence_progression < 0:
            logger.warning(f"Confidence progression is negative: {confidence_progression}")
            evolution_data['confidence_progression'] = 0.0
        
        # Ensure new fields have default values if missing
        if 'incremental_updates' not in evolution_data:
            evolution_data['incremental_updates'] = []
        if 'new_insights' not in evolution_data:
            evolution_data['new_insights'] = []
        if 'fields_improved' not in evolution_data:
            evolution_data['fields_improved'] = []
        
        return evolution_data
    
    def _validate_confidence_progression(
        self, 
        current_confidence: float, 
        previous_confidence: Optional[float] = None
    ) -> Dict[str, Any]:
        """Validate that confidence is progressing appropriately."""
        
        validation_result = {
            "is_valid": True,
            "confidence_progression": 0.0,
            "warnings": [],
            "recommendations": []
        }
        
        if previous_confidence is not None:
            confidence_progression = current_confidence - previous_confidence
            validation_result["confidence_progression"] = confidence_progression
            
            # Check for concerning patterns
            if confidence_progression < -0.1:
                validation_result["warnings"].append(
                    f"Significant confidence decrease: {confidence_progression:.2f}"
                )
                validation_result["is_valid"] = False
            
            elif confidence_progression < 0:
                validation_result["warnings"].append(
                    f"Minor confidence decrease: {confidence_progression:.2f}"
                )
            
            elif confidence_progression == 0:
                validation_result["warnings"].append(
                    "No confidence progression - evolution may not be adding value"
                )
                validation_result["recommendations"].append(
                    "Focus on extracting more specific insights from recent messages"
                )
            
            elif confidence_progression > 0.3:
                validation_result["recommendations"].append(
                    f"Large confidence increase: {confidence_progression:.2f} - verify accuracy"
                )
        
        return validation_result


# Create a global instance for easy access
fingerprint_evolution_runner = FingerprintEvolutionRunner()


async def evolve_fingerprint(
    conversation_history: List[Dict[str, str]],
    current_fingerprint: Optional[Dict[str, Any]] = None,
    project_name: str = "",
    project_description: Optional[str] = None
) -> Dict[str, Any]:
    """
    Convenience function to evolve a project fingerprint.
    
    Args:
        conversation_history: Raw conversation messages
        current_fingerprint: Current fingerprint state (if any)
        project_name: Name of the project
        project_description: Optional project description
        
    Returns:
        Dict containing the evolved fingerprint and decision
    """
    return await fingerprint_evolution_runner.evolve_fingerprint(
        conversation_history=conversation_history,
        current_fingerprint=current_fingerprint,
        project_name=project_name,
        project_description=project_description
    )
