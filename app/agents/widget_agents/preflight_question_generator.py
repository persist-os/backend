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


def _extract_structured_output(result: Any) -> PreflightQuestions:
    """
    Extract PreflightQuestions from run_agent result using gold standard pattern.
    
    Follows pattern from runner.py and orchestrator_service.py:
    1. Extract content from result.run_output.content
    2. Check if already parsed (isinstance check)
    3. If string, parse JSON manually
    4. If dict, create Pydantic model
    5. Validate result is not None/empty
    6. Raise error if validation fails
    """
    import json
    
    # Extract content from run_output (AgentInvocationResult)
    content = None
    if hasattr(result, 'run_output') and hasattr(result.run_output, 'content'):
        content = result.run_output.content
    elif hasattr(result, 'output_data'):
        content = result.output_data
    else:
        logger.error(f"[PREFLIGHT] No content found in result: {type(result)}")
        raise ValueError("Agent returned no output")
    
    # Check if already parsed (Pydantic model)
    if isinstance(content, PreflightQuestions):
        logger.info("[PREFLIGHT] ✅ Received structured PreflightQuestions from agent")
        questions = content
    elif isinstance(content, str):
        # Fallback: Parse JSON string manually
        logger.warning("[PREFLIGHT] Received string instead of structured output - parsing manually")
        try:
            content_dict = json.loads(content)
            questions = PreflightQuestions(**content_dict)
        except json.JSONDecodeError as e:
            logger.error(f"[PREFLIGHT] Failed to parse JSON: {e}", exc_info=True)
            logger.error(f"[PREFLIGHT] Content: {content[:500]}")
            raise ValueError(f"Failed to parse preflight questions JSON: {e}")
        except (ValueError, TypeError) as e:
            logger.error(f"[PREFLIGHT] Failed to create PreflightQuestions model: {e}", exc_info=True)
            raise ValueError(f"Failed to create PreflightQuestions model: {e}")
    elif isinstance(content, dict):
        # Already a dict, create model
        logger.info("[PREFLIGHT] Received dict - creating PreflightQuestions model")
        try:
            questions = PreflightQuestions(**content)
        except (ValueError, TypeError) as e:
            logger.error(f"[PREFLIGHT] Failed to create PreflightQuestions from dict: {e}", exc_info=True)
            raise ValueError(f"Failed to create PreflightQuestions from dict: {e}")
    else:
        logger.error(f"[PREFLIGHT] Unexpected content type: {type(content)}")
        raise ValueError(f"Unexpected content type: {type(content)}, expected PreflightQuestions, str, or dict")
    
    # Validate questions were actually generated
    if not questions or not isinstance(questions, PreflightQuestions):
        raise ValueError(f"Invalid questions object: {type(questions)}")
    
    if not questions.questions or len(questions.questions) == 0:
        raise ValueError("Preflight question generation returned empty list - generation failed")
    
    return questions


def _generate_fallback_questions(widget_config: Dict[str, Any]) -> PreflightQuestions:
    """Generate fallback questions when LLM generation fails."""
    mission = widget_config.get("familyIdentity", {}).get("mission", "")
    family_name = widget_config.get("familyIdentity", {}).get("familyName", "Widget")
    
    # Generate context-aware fallback questions
    fallback_questions = [
        "What specific outcome are you looking for?",
        "Are there any constraints or deadlines I should be aware of?",
        "What information should I prioritize?"
    ]
    
    # Add mission-specific question if mission exists
    if mission:
        fallback_questions.insert(0, f"Can you provide more details about: {mission[:100]}...")
    
    return PreflightQuestions(
        questions=fallback_questions,
        reasoning="Question generation failed - using fallback questions to ensure complete context",
        announcement=f"Generated standard questions for {family_name} to ensure complete context"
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
    
    USER REQUIREMENT: "make it happen always" - preflight questions are ALWAYS generated.
    There are NO exceptions - every widget execution will have preflight questions.
    
    Args:
        widget_config: Widget configuration with familyIdentity, agentRoster
        existing_artifacts: Existing artifacts in project
        sibling_families: Other widget families in project
        project_id: Project ID
        user_id: User ID
        execution_prompt: Optional execution context
    
    Returns:
        PreflightQuestions with questions and suggested answers (NEVER empty)
    
    Raises:
        ValueError: If generation fails completely after all retries
    """
    widget_id = widget_config.get("_id") or widget_config.get("widget_id")
    
    try:
        logger.info(
            f"[PREFLIGHT] Generating preflight questions for widget {widget_id} "
            f"(ALWAYS generated - no exceptions)"
        )
        
        # Generate questions with retry logic (3 attempts)
        max_attempts = 3
        last_error = None
        
        for attempt in range(max_attempts):
            try:
                logger.info(f"[PREFLIGHT] Attempt {attempt + 1}/{max_attempts}")
                
                # Run agent to generate questions
                result = await run_agent(
                    user_id=user_id,
                    input="",  # Prompt composed from Convex blocks
                    agent_type="preflight_question_generator",
                    provider="google",  # MANDATE: Always Google Gemini for structured output
                    model_id="gemini-2.0-flash-exp",  # Gemini 2.0 Flash Exp - better JSON generation
                    project_id=project_id,
                    widget_id=widget_id,
                    widget_config=widget_config,
                    operation="preflight_question_generation",
                    template_context={
                        "artifacts": PromptFormatters.format_artifacts_summary(existing_artifacts),
                        "siblings": PromptFormatters.format_siblings(sibling_families),
                        "execution_context": PromptFormatters.format_execution_context(execution_prompt)
                    },
                    output_schema=PreflightQuestions
                )
                
                # Extract structured output using gold standard pattern
                questions = _extract_structured_output(result)
                
                # CRITICAL: Validate at least one question generated
                if not questions.questions or len(questions.questions) == 0:
                    raise ValueError("Empty questions list - generation failed")
                
                # Success - log and return
                logger.info(
                    f"[PREFLIGHT] ✅ Generated {len(questions.questions)} questions: {questions.reasoning}"
                )
                
                # Post announcement to conversation if available
                conversation_id = widget_config.get("conversation_id")
                if conversation_id and questions.announcement:
                    try:
                        family_name = widget_config.get("familyIdentity", {}).get("familyName", "Widget")
                        await post_preflight_announcement(
                            project_id=project_id,
                            user_id=user_id,
                            widget_id=widget_id,
                            family_name=family_name,
                            announcement=questions.announcement,
                            conversation_id=conversation_id
                        )
                    except Exception as e:
                        logger.warning(f"[PREFLIGHT] Failed to post announcement: {e}")
                
                return questions
                
            except ValueError as e:
                # Validation errors - don't retry, use fallback
                logger.warning(f"[PREFLIGHT] Attempt {attempt + 1} validation error: {e}")
                last_error = e
                if attempt == max_attempts - 1:
                    # Last attempt - use fallback
                    break
                # Retry with next attempt
                continue
                
            except Exception as e:
                # Unexpected errors - retry with fallback
                logger.warning(
                    f"[PREFLIGHT] Attempt {attempt + 1}/{max_attempts} failed: {e}",
                    exc_info=True
                )
                last_error = e
                if attempt == max_attempts - 1:
                    # Last attempt - use fallback
                    break
                # Retry with next attempt
                continue
        
        # All attempts failed - generate fallback questions (ALWAYS return questions)
        logger.error(
            f"[PREFLIGHT] All {max_attempts} attempts failed - generating fallback questions. "
            f"Last error: {last_error}"
        )
        
        fallback_questions = _generate_fallback_questions(widget_config)
        
        # Post fallback announcement
        conversation_id = widget_config.get("conversation_id")
        if conversation_id and fallback_questions.announcement:
            try:
                family_name = widget_config.get("familyIdentity", {}).get("familyName", "Widget")
                await post_preflight_announcement(
                    project_id=project_id,
                    user_id=user_id,
                    widget_id=widget_id,
                    family_name=family_name,
                    announcement=fallback_questions.announcement,
                    conversation_id=conversation_id
                )
            except Exception as e:
                logger.warning(f"[PREFLIGHT] Failed to post fallback announcement: {e}")
        
        return fallback_questions
        
    except Exception as e:
        # Unexpected top-level error - still return fallback questions
        logger.error(
            f"[PREFLIGHT] Unexpected error generating questions: {e}",
            exc_info=True
        )
        
        # ALWAYS return questions (never None or empty)
        fallback_questions = _generate_fallback_questions(widget_config)
        logger.info(f"[PREFLIGHT] Returning fallback questions after error: {len(fallback_questions.questions)} questions")
        return fallback_questions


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

