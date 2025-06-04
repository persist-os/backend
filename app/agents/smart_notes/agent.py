"""
Smart Note Agent configuration module.

Sets up the Smart Note analysis agents using the Gemini model. Loads prompts, initializes the Gemini client, and configures 
the agents with appropriate settings and response models. Implements the 7-agent architecture for smart note processing.
"""
from agno.agent import Agent
from agno.models.google import Gemini
from app.config import GOOGLE_PROJECT_ID, GOOGLE_LOCATION
from app.agents.gemini_flash_utils import get_gemini_flash_client
from app.utility.util_functions import load_prompt
from .models import (
    AudiencePlatformOutput,
    PillarIntentOutput,
    StyleFormatOutput,
    TimingTrendOutput,
    BrandOptimizationOutput,
    ContentRemixOutput,
    ClarityFrictionOutput
)

# Initialize Gemini client
client = get_gemini_flash_client()

# 1. Audience Platform Agent
audience_platform_agent = Agent(
    name="Audience Platform Agent",
    model=Gemini(
        id="gemini-2.0-flash-exp",
        vertexai=True,
        project_id=GOOGLE_PROJECT_ID,
        location=GOOGLE_LOCATION,
        client=client,
    ),
    response_model=AudiencePlatformOutput,
    parse_response=True,
    description=load_prompt("smart_note_team/audience_platform/description"),
    instructions=load_prompt("smart_note_team/audience_platform/instructions"),
    add_datetime_to_instructions=True,
    debug_mode=True
)

# 2. Content Pillar Intent Agent
pillar_intent_agent = Agent(
    name="Content Pillar Intent Agent",
    model=Gemini(
        id="gemini-2.0-flash-exp",
        vertexai=True,
        project_id=GOOGLE_PROJECT_ID,
        location=GOOGLE_LOCATION,
        client=client,
    ),
    response_model=PillarIntentOutput,
    parse_response=True,
    description=load_prompt("smart_note_team/content_pillar_intent/description"),
    instructions=load_prompt("smart_note_team/content_pillar_intent/instructions"),
    add_datetime_to_instructions=True,
    debug_mode=True
)

# 3. Style Format Environment Agent
style_format_agent = Agent(
    name="Style Format Environment Agent",
    model=Gemini(
        id="gemini-2.0-flash-exp",
        vertexai=True,
        project_id=GOOGLE_PROJECT_ID,
        location=GOOGLE_LOCATION,
        client=client,
    ),
    response_model=StyleFormatOutput,
    parse_response=True,
    description=load_prompt("smart_note_team/style_format_environment/description"),
    instructions=load_prompt("smart_note_team/style_format_environment/instructions"),
    add_datetime_to_instructions=True,
    debug_mode=True
)

# 4. Timing and Trend Agent
timing_trend_agent = Agent(
    name="Timing and Trend Agent",
    model=Gemini(
        id="gemini-2.0-flash-exp",
        vertexai=True,
        project_id=GOOGLE_PROJECT_ID,
        location=GOOGLE_LOCATION,
        client=client,
    ),
    response_model=TimingTrendOutput,
    parse_response=True,
    description=load_prompt("smart_note_team/timing_and_trend/description"),
    instructions=load_prompt("smart_note_team/timing_and_trend/instructions"),
    add_datetime_to_instructions=True,
    debug_mode=True
)

# 5. Brand Optimization Agent
brand_optimization_agent = Agent(
    name="Brand Optimization Agent",
    model=Gemini(
        id="gemini-2.0-flash-exp",
        vertexai=True,
        project_id=GOOGLE_PROJECT_ID,
        location=GOOGLE_LOCATION,
        client=client,
    ),
    response_model=BrandOptimizationOutput,
    parse_response=True,
    description=load_prompt("smart_note_team/brand_optimization/description"),
    instructions=load_prompt("smart_note_team/brand_optimization/instructions"),
    add_datetime_to_instructions=True,
    debug_mode=True
)

# 6. Content Remix Agent
content_remix_agent = Agent(
    name="Content Remix Agent",
    model=Gemini(
        id="gemini-2.0-flash-exp",
        vertexai=True,
        project_id=GOOGLE_PROJECT_ID,
        location=GOOGLE_LOCATION,
        client=client,
    ),
    response_model=ContentRemixOutput,
    parse_response=True,
    description=load_prompt("smart_note_team/content_remix/description"),
    instructions=load_prompt("smart_note_team/content_remix/instructions"),
    add_datetime_to_instructions=True,
    debug_mode=True
)

# 7. Clarity Friction Agent
clarity_friction_agent = Agent(
    name="Clarity Friction Agent",
    model=Gemini(
        id="gemini-2.0-flash-exp",
        vertexai=True,
        project_id=GOOGLE_PROJECT_ID,
        location=GOOGLE_LOCATION,
        client=client,
    ),
    response_model=ClarityFrictionOutput,
    parse_response=True,
    description=load_prompt("smart_note_team/fallback_clarity/description"),
    instructions=load_prompt("smart_note_team/fallback_clarity/instructions"),
    add_datetime_to_instructions=True,
    debug_mode=True
)
