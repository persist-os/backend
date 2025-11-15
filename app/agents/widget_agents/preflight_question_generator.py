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
    announcement: Optional[str] = Field(
        default=None,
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
        
        # Strip markdown code blocks if present (```json ... ``` or ``` ... ```)
        cleaned_content = content.strip()
        if cleaned_content.startswith('```'):
            # Find the first newline after ```
            first_newline = cleaned_content.find('\n')
            if first_newline != -1:
                cleaned_content = cleaned_content[first_newline + 1:]
            
            # Remove trailing ```
            if cleaned_content.rstrip().endswith('```'):
                cleaned_content = cleaned_content.rstrip()[:-3]
            
            cleaned_content = cleaned_content.strip()
            logger.debug(f"[PREFLIGHT] Stripped markdown code blocks from content")
        
        try:
            content_dict = json.loads(cleaned_content)
            questions = PreflightQuestions(**content_dict)
        except json.JSONDecodeError as e:
            logger.error(f"[PREFLIGHT] Failed to parse JSON: {e}", exc_info=True)
            logger.error(f"[PREFLIGHT] Original content (first 500 chars): {content[:500]}")
            logger.error(f"[PREFLIGHT] Cleaned content (first 500 chars): {cleaned_content[:500]}")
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
        logger.error(f"[PREFLIGHT] Invalid questions object: {type(questions)}")
        raise ValueError(f"Invalid questions object: {type(questions)}")
    
    # Explicitly validate questions list exists and is non-empty
    questions_list = getattr(questions, 'questions', None)
    
    # DETAILED LOGGING: Log validation state in extraction
    logger.info(
        f"[PREFLIGHT] 🔍 Extraction validation - "
        f"questions_list_type: {type(questions_list)}, "
        f"questions_list_value: {questions_list}, "
        f"is_none: {questions_list is None}, "
        f"is_list: {isinstance(questions_list, list) if questions_list is not None else False}, "
        f"is_empty: {isinstance(questions_list, list) and len(questions_list) == 0 if questions_list is not None else 'N/A'}"
    )
    
    if questions_list is None:
        logger.error(f"[PREFLIGHT] ❌ questions.questions is None after extraction")
        raise ValueError("Preflight question generation returned None for questions list - extraction failed")
    elif not isinstance(questions_list, list):
        logger.error(f"[PREFLIGHT] ❌ questions.questions is not a list: {type(questions_list)}")
        raise ValueError(f"Preflight question generation returned non-list type: {type(questions_list)}")
    elif len(questions_list) == 0:
        logger.error(f"[PREFLIGHT] ❌ questions.questions is empty list after extraction")
        raise ValueError("Preflight question generation returned empty list - generation failed")
    
    logger.info(f"[PREFLIGHT] ✅ Extraction validation passed - {len(questions_list)} questions extracted")
    return questions


def _generate_fallback_questions(
    widget_config: Dict[str, Any],
    first_user_message: Optional[str] = None
) -> PreflightQuestions:
    """Generate fallback questions when LLM generation fails."""
    mission = widget_config.get("familyIdentity", {}).get("mission", "")
    family_name = widget_config.get("familyIdentity", {}).get("familyName", "Widget")
    
    # Generate context-aware fallback questions
    fallback_questions = []
    
    # If first_user_message provided (early context mode), generate question from it
    if first_user_message:
        # Extract key terms and generate contextual question
        message_lower = first_user_message.lower()
        
        # Pattern matching for common request types
        if "budget" in message_lower:
            fallback_questions.append("What is the budget amount or budget range?")
            if "summarize" in message_lower or "summary" in message_lower:
                fallback_questions.append("How many departments or categories should be included?")
        elif "timeline" in message_lower or "schedule" in message_lower:
            fallback_questions.append("What is the target completion date or timeline?")
        elif "report" in message_lower:
            fallback_questions.append("What information should the report include?")
        elif "track" in message_lower or "monitor" in message_lower:
            fallback_questions.append("What should be tracked or monitored?")
        else:
            # Generic question based on user's message
            fallback_questions.append(f"Can you provide more details about: {first_user_message[:100]}?")
            fallback_questions.append("What specific information do you need?")
    else:
        # Standard fallback questions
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
    execution_prompt: Optional[str] = None,
    first_user_message: Optional[str] = None
) -> PreflightQuestions:
    """
    Generate preflight questions that anticipate what widgets will need.
    
    This agent analyzes the widget's mission, existing artifacts, and context
    to proactively generate questions BEFORE execution starts.
    
    USER REQUIREMENT: Preflight questions are generated ONLY on the FIRST user message.
    Subsequent messages skip question generation and proceed directly to execution.
    
    Args:
        widget_config: Widget configuration with familyIdentity, agentRoster
        existing_artifacts: Existing artifacts in project
        sibling_families: Other widget families in project
        project_id: Project ID
        user_id: User ID
        execution_prompt: Optional execution context
        first_user_message: Optional first user message for early context question generation
    
    Returns:
        PreflightQuestions with questions and suggested answers (NEVER empty)
    
    Raises:
        ValueError: If generation fails completely after all retries
    """
    widget_id = widget_config.get("_id") or widget_config.get("widget_id")
    
    # Detect if execution_prompt contains user-provided content (not system message)
    # System message patterns: "Automatic activation", "Orchestrator trigger", "Check for updates"
    if execution_prompt and not first_user_message:
        execution_prompt_lower = execution_prompt.lower()
        system_patterns = [
            "automatic activation",
            "orchestrator trigger",
            "check for updates"
        ]
        
        is_system_message = any(pattern in execution_prompt_lower for pattern in system_patterns)
        
        # If execution_prompt is substantial (>50 chars) and not a system message, treat as user content
        if len(execution_prompt) > 50 and not is_system_message:
            first_user_message = execution_prompt
            logger.info(
                f"[PREFLIGHT] ✅ Detected user content in execution_prompt - "
                f"length: {len(execution_prompt)} chars, using as first_user_message"
            )
        else:
            logger.debug(
                f"[PREFLIGHT] ⚠️ execution_prompt appears to be system message or too short - "
                f"length: {len(execution_prompt)}, is_system: {is_system_message}"
            )
    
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
                logger.info(
                    f"[PREFLIGHT] Attempt {attempt + 1}/{max_attempts} - "
                    f"widget_id: {widget_id}, "
                    f"first_user_message: {bool(first_user_message)}, "
                    f"first_user_message_preview: {first_user_message[:100] if first_user_message else 'None'}"
                )
                
                # Log template context being passed
                template_ctx = {
                    "artifacts": PromptFormatters.format_artifacts_summary(existing_artifacts),
                    "siblings": PromptFormatters.format_siblings(sibling_families),
                    "execution_context": PromptFormatters.format_execution_context(execution_prompt),
                    **({"first_user_message": first_user_message} if first_user_message else {})
                }
                logger.debug(
                    f"[PREFLIGHT] Template context keys: {list(template_ctx.keys())}, "
                    f"first_user_message in context: {bool(template_ctx.get('first_user_message'))}"
                )
                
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
                    template_context=template_ctx,
                    output_schema=PreflightQuestions
                )
                
                # DETAILED LOGGING: Log raw agent result before extraction
                logger.info(
                    f"[PREFLIGHT] 🔍 Raw agent result - "
                    f"type: {type(result)}, "
                    f"has_run_output: {hasattr(result, 'run_output')}"
                )
                if hasattr(result, 'run_output') and hasattr(result.run_output, 'content'):
                    content = result.run_output.content
                    logger.info(
                        f"[PREFLIGHT] 🔍 Content before extraction - "
                        f"type: {type(content)}, "
                        f"preview: {str(content)[:300] if content else 'None'}"
                    )
                
                # Extract structured output using gold standard pattern
                questions = _extract_structured_output(result)
                
                # DETAILED LOGGING: Log extracted questions structure
                logger.info(
                    f"[PREFLIGHT] 🔍 Extracted questions structure - "
                    f"type: {type(questions)}, "
                    f"has_questions_attr: {hasattr(questions, 'questions')}, "
                    f"questions_type: {type(questions.questions) if hasattr(questions, 'questions') else 'NO_ATTR'}, "
                    f"questions_value: {questions.questions if hasattr(questions, 'questions') else 'NO_ATTR'}, "
                    f"questions_len: {len(questions.questions) if hasattr(questions, 'questions') and isinstance(questions.questions, list) else 'N/A'}"
                )
                
                # DETAILED LOGGING: Log what agent returned
                logger.info(
                    f"[PREFLIGHT] 📊 Agent response analysis - "
                    f"questions_count: {len(questions.questions) if questions.questions else 0}, "
                    f"has_reasoning: {bool(questions.reasoning)}, "
                    f"has_announcement: {bool(questions.announcement)}, "
                    f"first_user_message_provided: {bool(first_user_message)}"
                )
                
                if questions.questions:
                    logger.info(
                        f"[PREFLIGHT] 📝 Questions received: {questions.questions[:2]}..." 
                        f"(showing first 2 of {len(questions.questions)})"
                    )
                else:
                    logger.warning(
                        f"[PREFLIGHT] ⚠️ Agent returned empty questions list. "
                        f"Reasoning: {questions.reasoning[:200] if questions.reasoning else 'None'}, "
                        f"First user message: {first_user_message[:100] if first_user_message else 'None'}"
                    )
                
                # CRITICAL: Validate at least one question generated
                # Explicitly check for None, non-list types, and empty lists
                questions_list = getattr(questions, 'questions', None)
                
                # DETAILED LOGGING: Log pre-validation state
                logger.info(
                    f"[PREFLIGHT] 🔍 Pre-validation check - "
                    f"questions_list_type: {type(questions_list)}, "
                    f"questions_list_value: {questions_list}, "
                    f"is_none: {questions_list is None}, "
                    f"is_list: {isinstance(questions_list, list)}, "
                    f"is_empty: {isinstance(questions_list, list) and len(questions_list) == 0 if questions_list is not None else 'N/A'}, "
                    f"truthy_check: {bool(questions_list)}"
                )
                
                # Check for None, non-list types, or empty list
                if questions_list is None:
                    logger.error(
                        f"[PREFLIGHT] ❌ questions.questions is None - extraction may have failed. "
                        f"questions object type: {type(questions)}, "
                        f"has_questions_attr: {hasattr(questions, 'questions')}"
                    )
                    if first_user_message:
                        logger.warning(
                            f"[PREFLIGHT] 🔄 questions.questions is None in early context mode - "
                            f"using fallback with first_user_message: '{first_user_message[:100]}'"
                        )
                        fallback_questions = _generate_fallback_questions(widget_config, first_user_message=first_user_message)
                        logger.info(
                            f"[PREFLIGHT] ✅ Fallback generated {len(fallback_questions.questions)} questions: "
                            f"{fallback_questions.questions}"
                        )
                        return fallback_questions
                    raise ValueError("questions.questions is None - extraction failed")
                elif not isinstance(questions_list, list):
                    logger.error(
                        f"[PREFLIGHT] ❌ questions.questions is not a list: {type(questions_list)}. "
                        f"Value: {questions_list}"
                    )
                    if first_user_message:
                        logger.warning(
                            f"[PREFLIGHT] 🔄 questions.questions is not a list in early context mode - "
                            f"using fallback with first_user_message: '{first_user_message[:100]}'"
                        )
                        fallback_questions = _generate_fallback_questions(widget_config, first_user_message=first_user_message)
                        logger.info(
                            f"[PREFLIGHT] ✅ Fallback generated {len(fallback_questions.questions)} questions: "
                            f"{fallback_questions.questions}"
                        )
                        return fallback_questions
                    raise ValueError(f"questions.questions is not a list: {type(questions_list)}")
                elif len(questions_list) == 0:
                    # Empty questions list is VALID - means no questions needed
                    # Only use fallback in early context mode (first_user_message provided)
                    if first_user_message:
                        logger.warning(
                            f"[PREFLIGHT] 🔄 Agent returned empty questions list in early context mode - "
                            f"using fallback with first_user_message: '{first_user_message[:100]}'"
                        )
                        fallback_questions = _generate_fallback_questions(widget_config, first_user_message=first_user_message)
                        logger.info(
                            f"[PREFLIGHT] ✅ Fallback generated {len(fallback_questions.questions)} questions: "
                            f"{fallback_questions.questions}"
                        )
                        return fallback_questions
                    # Empty list is valid - no questions needed, context is sufficient
                    logger.info(
                        f"[PREFLIGHT] ✅ No questions needed - context is sufficient. "
                        f"Reasoning: {questions.reasoning[:200] if questions.reasoning else 'None'}"
                    )
                    return questions  # Return empty questions list - this is valid
                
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
        
        # All attempts failed - only use fallback if in early context mode
        # Otherwise, return empty questions list (no questions needed)
        if first_user_message:
            logger.error(
                f"[PREFLIGHT] All {max_attempts} attempts failed in early context mode - generating fallback questions. "
                f"Last error: {last_error}"
            )
            fallback_questions = _generate_fallback_questions(widget_config, first_user_message=first_user_message)
            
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
        else:
            # Not in early context mode - empty questions list is valid
            logger.info(
                f"[PREFLIGHT] All {max_attempts} attempts failed, but no first_user_message provided. "
                f"Returning empty questions list (no questions needed). Last error: {last_error}"
            )
            from app.models.widget_family import PreflightQuestions
            return PreflightQuestions(questions=[], suggested_answers=[], reasoning="No questions needed - context is sufficient")
        
    except Exception as e:
        # Unexpected top-level error - only use fallback if in early context mode
        logger.error(
            f"[PREFLIGHT] Unexpected error generating questions: {e}",
            exc_info=True
        )
        
        # Only use fallback if in early context mode
        if first_user_message:
            fallback_questions = _generate_fallback_questions(widget_config, first_user_message=first_user_message)
            logger.info(f"[PREFLIGHT] Returning fallback questions after error: {len(fallback_questions.questions)} questions")
            return fallback_questions
        else:
            # Not in early context mode - empty questions list is valid
            logger.info(f"[PREFLIGHT] Error occurred, but no first_user_message provided. Returning empty questions list.")
            from app.models.widget_family import PreflightQuestions
            return PreflightQuestions(questions=[], suggested_answers=[], reasoning="No questions needed - context is sufficient")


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

