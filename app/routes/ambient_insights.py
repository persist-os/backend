from fastapi import APIRouter, Depends, HTTPException, status
import logging
import traceback
import json

from app.models.ambient_insights_models import (
    AmbientInsightRequest,
    AmbientInsightsResponse
)
from app.agents.ambient_insights.ambient_insights_agent import (
    load_prompts,
    create_agent,
    _get_user_data
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/ambient_insights", tags=["Ambient_insights"])

@router.post("/generate", response_model=AmbientInsightsResponse)
async def generate_insights(request: AmbientInsightRequest) -> AmbientInsightsResponse:
    """
    Generate ambient insights for the user.
    
    This endpoint triggers the generation of strategic insights based on the user's
    notes, content performance, and platform trends.
    
    Args:
        request: The request containing the user ID and maximum number of insights to generate
    
    Returns:
        AmbientInsightsResponse containing the generated insights or an error message
    """
    try:
        logger.info(f"Generating insights for user {request.user_id}")
        user_data = await _get_user_data(request.user_id)
        prompts = load_prompts()
        context = {"user_id": request.user_id, "user_data": user_data}
        agent = create_agent(prompts, context)

        user_data_json = json.dumps(user_data, default=str)
        user_message = (
            f"=== BEGIN USER DATA JSON ===\n{user_data_json}\n=== END USER DATA JSON ===\n\n"
            "Based on the user data above, generate 6-10 personalized, actionable, and specific insights that are deeply tied to the user's unique context. "
            "Avoid generic advice and reference specific details from the data."
        )

        response = agent.run(user_message)

        if hasattr(response, 'text'):
            response_text = response.text
        elif hasattr(response, 'get_content_as_string'):
            response_text = response.get_content_as_string()
        else:
            response_text = str(response)

        return AmbientInsightsResponse.parse_raw(response_text)

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error in generate_insights endpoint for user {request.user_id}: {str(e)}")
        traceback.print_exc()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred while generating ambient insights. Please try again."
        )