from pydantic import BaseModel, Field, constr, conint
from typing import List, Optional

class AmbientInsightRequest(BaseModel):
    user_id: str = Field(..., description="The ID of the user to generate insights for")
    max_insights: conint(gt=0, le=10) = Field(10, description="Maximum number of insights to generate (1-10)")

class AmbientInsight(BaseModel):
    title: constr(min_length=1, max_length=50) = Field(..., description="Clear, specific title for the insight (max 50 characters)")
    content: constr(min_length=1, max_length=250) = Field(..., description="One-sentence explanation of the insight (max 250 characters)")
    category: constr(min_length=1, max_length=50) = Field(..., description="Category of the insight")
    recommendation: constr(min_length=1, max_length=250) = Field(..., description="Short, actionable recommendation related to the insight")

class AmbientInsightsResponse(BaseModel):
    status: str = Field(..., description="Status of the insights generation, e.g., 'success' or 'error'")
    insights: Optional[List[AmbientInsight]] = Field(None, description="List of generated insights")
    greetings: Optional[List[constr(min_length=1, max_length=100)]] = Field(None, description="List of 3 sophisticated, thought-provoking greetings")
    error: Optional[str] = Field(None, description="Error message if generation failed") 