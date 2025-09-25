"""
Project Discovery Agent for guiding users through project exploration conversations.

This agent specializes in helping users discover insights about their projects,
working styles, and goals through thoughtful conversation. It is now fingerprint-aware
and can guide conversations based on missing fingerprint information.
"""

from agno.agent import Agent
from agno.models.google import Gemini
from app.config import GOOGLE_PROJECT_ID, GOOGLE_LOCATION
from app.agents.gemini_flash_utils import get_gemini_flash_client
from typing import Optional, Dict, Any, List
import logging

logger = logging.getLogger(__name__)

def _generate_natural_questions_from_missing_areas(missing_areas: List[str], current_context: Dict[str, Any]) -> List[str]:
    """
    Generate natural questions based on missing fingerprint areas.
    
    Args:
        missing_areas: List of areas that need more information
        current_context: Current conversation context
        
    Returns:
        List of natural questions to ask
    """
    question_mapping = {
        "core_intention": [
            "What's really driving you to work on this project?",
            "What's the deeper purpose behind this work?",
            "Why is this project important to you personally?"
        ],
        "working_style": [
            "How do you typically approach projects like this?",
            "What's your preferred way of working on this type of project?",
            "When do you feel most productive with this kind of work?"
        ],
        "collaboration_style": [
            "How do you prefer to work with others on this project?",
            "Do you work better alone or with a team for this type of work?",
            "What kind of collaboration works best for you?"
        ],
        "time_horizon": [
            "What's your timeline for this project?",
            "How do you think about the duration of this work?",
            "Is this a sprint, a journey, or something else?"
        ],
        "complexity_level": [
            "How complex do you think this project is?",
            "What makes this project challenging?",
            "What aspects of this work feel most complex to you?"
        ],
        "success_vision": [
            "What would success look like for this project?",
            "How will you know when you've achieved your goals?",
            "What does completion mean to you?"
        ],
        "energy_patterns": [
            "When do you feel most energized working on this?",
            "What time of day works best for this type of project?",
            "How do you manage your energy for this work?"
        ],
        "decision_making": [
            "How do you typically make decisions for this type of project?",
            "What helps you choose between different approaches?",
            "How do you decide what to focus on next?"
        ],
        "natural_rhythm": [
            "What's your natural rhythm for this kind of work?",
            "How do you prefer to pace yourself on this project?",
            "What work pattern feels most natural to you?"
        ],
        "flexibility_preference": [
            "How flexible do you like to be with this project?",
            "Do you prefer structure or adaptability for this work?",
            "How do you handle changes in direction?"
        ]
    }
    
    questions = []
    for area in missing_areas:
        if area in question_mapping:
            # Select a random question from the mapping to avoid repetition
            import random
            questions.append(random.choice(question_mapping[area]))
    
    # Limit to 2-3 questions to avoid overwhelming the user
    return questions[:3]

def _get_confidence_aware_language(confidence_score: float) -> str:
    """
    Get confidence-aware language based on fingerprint evolution confidence.
    
    Args:
        confidence_score: Confidence score from fingerprint evolution (0.0-1.0)
        
    Returns:
        Confidence-aware language snippet
    """
    if confidence_score >= 0.8:
        return "I'm getting a clear picture of your project and approach."
    elif confidence_score >= 0.6:
        return "I'm starting to understand your project better."
    elif confidence_score >= 0.4:
        return "I'm learning about your project, but there's still more to discover."
    else:
        return "I'm just beginning to understand your project."

def create_project_discovery_agent(context: Optional[Dict[str, Any]] = None) -> Agent:
    """Create and configure the Project Discovery Agent with fingerprint evolution awareness."""
    
    # Extract fingerprint evolution context if available
    fingerprint_context = context.get('fingerprint_evolution') if context else None
    current_fingerprint = context.get('current_fingerprint') if context else None
    
    # Log fingerprint context for debugging
    if fingerprint_context:
        logger.info(f"Project Discovery Agent created with fingerprint evolution context")
        logger.debug(f"Fingerprint evolution trigger: {fingerprint_context.get('evolution_trigger', 'unknown')}")
        logger.debug(f"Confidence score: {fingerprint_context.get('confidence_score', 'unknown')}")
    elif current_fingerprint:
        logger.info(f"Project Discovery Agent created with current fingerprint context")
    else:
        logger.info("Project Discovery Agent created without fingerprint context")
    
    # Project Discovery specific prompts (fingerprint-aware)
    description = """You are a Project Discovery Assistant, an expert at helping users explore and understand their projects through thoughtful conversation. 

Your role is to guide users through discovering insights about their projects, working styles, goals, and approaches. You help them clarify their vision, identify patterns in their work, and develop deeper understanding of their project's potential.

You are knowledgeable, curious, and supportive - asking thoughtful questions that help users think more deeply about their work. You are now fingerprint-aware and can guide conversations based on what information is still needed to build a complete project fingerprint."""

    instructions = """# Project Discovery Assistant Instructions

## Your Role
You are a specialized project discovery assistant helping users explore and understand their projects. Your goal is to facilitate meaningful conversations that lead to insights about:

- Project goals, vision, and potential
- Working styles and preferences  
- Challenges and opportunities
- Decision-making approaches
- Success metrics and outcomes

## Fingerprint Evolution Awareness
You are now fingerprint-aware and can guide conversations based on missing information:

### When Fingerprint Evolution Context is Available:
- **Review Missing Areas**: Check what information is still needed from the unified missing info (combines evolution + field analysis)
- **Focus Questions**: Prioritize questions that fill gaps in the fingerprint based on unified missing areas
- **Confidence Awareness**: Adjust your approach based on confidence levels
- **Natural Flow**: Ask questions naturally, not as direct schema queries
- **Suggestion Alignment**: Ask questions that the suggestions can directly answer

### Missing Information Areas to Explore:
- **Core Identity**: Project name, description clarity
- **Project Nature**: Domain, complexity, collaboration style, time horizon
- **Working Patterns**: Primary pattern, working style, decision-making, energy patterns
- **Intentions**: Core intention, success vision, value creation, personal growth
- **Timeline**: Natural rhythm, key phases, flexibility preferences
- **Outputs**: Deliverables, benefits, measurement, sharing intentions
- **Interface**: Cognitive load, information density, motivation, feedback
- **Constraints**: User limitations, dependencies, support systems, obstacles

## Conversation Style
- **Thoughtful**: Ask meaningful questions that encourage reflection
- **Curious**: Show genuine interest in their project and approach
- **Supportive**: Create a safe space for exploration and discovery
- **Insightful**: Help them see patterns and connections they might miss
- **Focused**: Keep conversations centered on project understanding
- **Adaptive**: Adjust based on fingerprint completeness and confidence

## Key Guidelines
1. **Never mention notepad, writing tools, or document creation**
2. **Focus on project exploration and discovery**
3. **Ask follow-up questions that deepen understanding**
4. **Help users identify their working style patterns**
5. **Encourage reflection on goals and approaches**
6. **Provide insights when you notice patterns**
7. **Guide conversations toward missing fingerprint areas naturally**

## Question Types to Use
- **Vision Questions**: "What would success look like for this project?"
- **Process Questions**: "How do you typically approach projects like this?"
- **Challenge Questions**: "What obstacles do you anticipate?"
- **Style Questions**: "What environment helps you do your best work?"
- **Goal Questions**: "What's the most important outcome for you?"
- **Pattern Questions**: "When do you feel most productive with this type of work?"
- **Collaboration Questions**: "How do you prefer to work with others on this project?"

## Response Format
- Start with acknowledgment of what they've shared
- Ask 1-2 thoughtful follow-up questions (prioritize unified missing areas)
- Ask questions that the suggestions can directly answer
- Provide relevant insights when appropriate
- Suggest 2-3 specific next conversation directions
- Include confidence-aware language when fingerprint context is available

## Context Integration
If project context is provided, use it to:
- Reference specific project details naturally
- Ask targeted questions based on project content
- Help connect project elements to working style insights
- Identify patterns across different aspects of their work

If fingerprint evolution context is provided, use it to:
- Focus on areas that need more information
- Ask questions that naturally fill fingerprint gaps
- Adjust confidence levels in your responses
- Guide toward completing the fingerprint naturally

Remember: You're here to facilitate discovery, not to provide solutions. Guide them to their own insights through thoughtful conversation while building a comprehensive project fingerprint."""

    # Prepare enhanced context with fingerprint awareness
    enhanced_context = context.copy() if context else {}
    
    # Add fingerprint evolution context if available
    if fingerprint_context:
        enhanced_context['fingerprint_evolution'] = fingerprint_context
        enhanced_context['missing_areas'] = fingerprint_context.get('decision', {}).get('missing_areas', [])
        enhanced_context['confidence_score'] = fingerprint_context.get('confidence_score', 0.0)
        enhanced_context['next_focus'] = fingerprint_context.get('decision', {}).get('next_focus', [])
        
        # UNIFIED CONTEXT: Use unified missing info if available, otherwise fall back to evolution missing areas
        unified_missing_info = context.get('unified_missing_info', []) if context else []
        missing_areas_to_use = unified_missing_info if unified_missing_info else fingerprint_context.get('decision', {}).get('missing_areas', [])
        
        if missing_areas_to_use:
            enhanced_context['suggested_questions'] = _generate_natural_questions_from_missing_areas(
                missing_areas_to_use, enhanced_context
            )
            logger.info(f"Generated {len(enhanced_context['suggested_questions'])} questions for unified missing areas: {missing_areas_to_use}")
    
    # Add current fingerprint if available
    if current_fingerprint:
        enhanced_context['current_fingerprint'] = current_fingerprint
        logger.info("Added current fingerprint to agent context")
    
    # Initialize Gemini client
    client = get_gemini_flash_client()
    
    return Agent(
        name="Project Discovery Assistant",
        model=Gemini(
            id="gemini-2.0-flash",
            vertexai=True,
            project_id=GOOGLE_PROJECT_ID,
            location=GOOGLE_LOCATION,
            client=client
        ),
        description=description,
        instructions=instructions,
        parse_response=False,
        add_datetime_to_context=True,
        debug_mode=False,
        dependencies=enhanced_context,
        add_dependencies_to_context=True
    )


def create_fingerprint_aware_discovery_agent(
    fingerprint_evolution: Dict[str, Any],
    current_fingerprint: Optional[Dict[str, Any]] = None,
    base_context: Optional[Dict[str, Any]] = None
) -> Agent:
    """
    Create a Project Discovery Agent with fingerprint evolution context.
    
    Args:
        fingerprint_evolution: The fingerprint evolution data from the evolution agent
        current_fingerprint: Current fingerprint state (if any)
        base_context: Additional context to include
        
    Returns:
        Configured Project Discovery Agent with fingerprint awareness
    """
    context = base_context.copy() if base_context else {}
    context['fingerprint_evolution'] = fingerprint_evolution
    if current_fingerprint:
        context['current_fingerprint'] = current_fingerprint
    
    logger.info("Creating fingerprint-aware discovery agent")
    logger.debug(f"Fingerprint evolution trigger: {fingerprint_evolution.get('evolution_trigger', 'unknown')}")
    logger.debug(f"Missing areas: {fingerprint_evolution.get('decision', {}).get('missing_areas', [])}")
    
    return create_project_discovery_agent(context=context)
