"""
Preflight Question Generator - Proactively generates questions widgets need.

PATTERN: Agent-based question generation (no exceptions)
PURPOSE: Anticipate all information widgets will need before execution starts
"""

import logging
from typing import Dict, Any, List, Optional
from pydantic import BaseModel, Field

from app.agents.agent_factory import run_agent
from app.agents.widget_agents.conversational_entity_factory import get_conversational_factory
from app.services.prompt_formatters import PromptFormatters

logger = logging.getLogger(__name__)


class PreflightQuestions(BaseModel):
    """Structured output for preflight question generation."""
    questions: List[str] = Field(
        description="List of questions to ask user before widget execution"
    )
    suggested_answers: Optional[List[List[str]]] = Field(
        None,
        description="Suggested answers for each question (parallel array)"
    )
    reasoning: str = Field(
        description="Why these questions are needed"
    )
    announcement: str = Field(
        description="Conversational announcement about what the preflight question generator is doing (e.g., 'Analyzing widget requirements and identifying information gaps. Generated 3 questions to ensure complete context.')"
    )


async def generate_preflight_questions(
    widget_config: Dict[str, Any],
    existing_artifacts: List[Dict[str, Any]],
    sibling_families: List[Dict[str, Any]],
    project_id: str,
    user_id: str,
    execution_prompt: Optional[str] = None
) -> PreflightQuestions:
    """
    Generate preflight questions that anticipate what widgets will need.
    
    This agent analyzes the widget's mission, existing artifacts, and context
    to proactively generate questions BEFORE execution starts.
    
    Args:
        widget_config: Widget configuration with familyIdentity, agentRoster
        existing_artifacts: Existing artifacts in project
        sibling_families: Other widget families in project
        project_id: Project ID
        user_id: User ID
        execution_prompt: Optional execution context
    
    Returns:
        PreflightQuestions with questions and suggested answers
    """
    try:
        logger.info(
            f"[PREFLIGHT] Generating preflight questions for widget "
            f"{widget_config.get('_id') or widget_config.get('widget_id')}"
        )
        
        # Run agent to generate questions
        result = await run_agent(
            user_id=user_id,
            input="",  # Prompt composed from Convex blocks
            agent_type="preflight_question_generator",
            provider="azure",  # Azure Llama 4 Scout for fast structured output
            model_id="llama-4-scout-17b-16e",
            project_id=project_id,
            widget_id=widget_config.get("_id") or widget_config.get("widget_id"),
            widget_config=widget_config,
            operation="preflight_question_generation",
            template_context={
                "artifacts": PromptFormatters.format_artifacts_summary(existing_artifacts),
                "siblings": PromptFormatters.format_siblings(sibling_families),
                "execution_context": PromptFormatters.format_execution_context(execution_prompt)
            },
            output_schema=PreflightQuestions
        )
        
        # Extract structured output
        questions = result.output_data
        
        if not questions:
            logger.warning("[PREFLIGHT] No output_data in result, using defaults")
            return PreflightQuestions(
                questions=["Please provide more context about what you want this widget to do."],
                reasoning="Unable to generate specific questions",
                announcement="Unable to generate preflight questions - defaulting to generic question."
            )
        
        logger.info(
            f"[PREFLIGHT] Generated {len(questions.questions)} questions: {questions.reasoning}"
        )
        
        # Post announcement to conversation if available
        conversation_id = widget_config.get("conversation_id")
        if conversation_id and questions.announcement:
            try:
                family_name = widget_config.get("familyIdentity", {}).get("familyName", "Widget")
                await post_preflight_announcement(
                    project_id=project_id,
                    user_id=user_id,
                    widget_id=widget_config.get("_id") or widget_config.get("widget_id"),
                    family_name=family_name,
                    announcement=questions.announcement,
                    conversation_id=conversation_id
                )
            except Exception as e:
                logger.warning(f"[PREFLIGHT] Failed to post announcement: {e}")
        
        return questions
        
    except Exception as e:
        logger.error(f"[PREFLIGHT] Error generating questions: {e}", exc_info=True)
        # Default fallback questions
        return PreflightQuestions(
            questions=["Please provide more context about your project."],
            reasoning=f"Error during question generation: {str(e)}",
            announcement=f"Error during question generation - defaulting to generic question."
        )


async def post_preflight_questions(
    project_id: str,
    user_id: str,
    widget_id: str,
    family_name: str,
    questions: PreflightQuestions,
    conversation_id: str  # REQUIRED: Chat always provides conversation_id
) -> None:
    """
    Post preflight questions to project conversation.
    
    Posts all questions as a single message with formatting.
    
    Args:
        project_id: Project ID
        user_id: User ID
        widget_id: Widget ID
        family_name: Widget family name
        questions: PreflightQuestions object
    """
    try:
        factory = get_conversational_factory()
        
        # Format questions as a single message
        if questions.questions:
            question_lines = [f"💭 **{family_name}** needs some information before starting:"]
            question_lines.append("")
            
            for idx, question in enumerate(questions.questions, 1):
                question_lines.append(f"{idx}. {question}")
                
                # Add suggested answers if available
                if questions.suggested_answers and idx <= len(questions.suggested_answers):
                    suggestions = questions.suggested_answers[idx - 1]
                    if suggestions:
                        question_lines.append(f"   *Suggested: {', '.join(suggestions)}*")
        else:
            # Empty questions - widget has sufficient context
            question_lines = [f"✅ **{family_name}** is ready to start - no additional information needed."]
        
        if questions.reasoning:
            question_lines.append("")
            question_lines.append(f"*{questions.reasoning}*")
        
        message = {
            "content": "\n".join(question_lines),
            "role": "assistant",
            "timestamp": int(__import__('time').time() * 1000),
            "contentType": "preflight_questions",
            "familyMetadata": {
                "familyId": widget_id,
                "familyName": family_name
            }
        }
        
        result = await factory._post_to_conversation(project_id, user_id, message, conversation_id)
        
        if result.success:
            logger.info(
                f"[PREFLIGHT] ✅ Posted {len(questions.questions)} questions "
                f"to conversation for widget {widget_id}"
            )
        else:
            logger.error(
                f"[PREFLIGHT] Failed to post questions: {result.error}"
            )
            
    except Exception as e:
            logger.error(
                f"[PREFLIGHT] Exception posting questions: {e}",
                exc_info=True
            )


async def post_preflight_announcement(
    project_id: str,
    user_id: str,
    widget_id: str,
    family_name: str,
    announcement: str,
    conversation_id: str
) -> None:
    """Post preflight question generator announcement to conversation."""
    try:
        factory = get_conversational_factory()
        result = await factory.post_widget_agent_announcement(
            project_id=project_id,
            user_id=user_id,
            widget_id=widget_id,
            family_name=family_name,
            agent_name="Preflight Question Generator",
            announcement=announcement,
            conversation_id=conversation_id
        )
        
        if result.success:
            logger.info(f"[PREFLIGHT] ✅ Posted announcement to conversation")
        else:
            logger.warning(f"[PREFLIGHT] Failed to post announcement: {result.error}")
    except Exception as e:
        logger.warning(f"[PREFLIGHT] Exception posting announcement: {e}")

