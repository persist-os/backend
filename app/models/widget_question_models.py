"""
Widget Question Pydantic Models

Bridge between Python (snake_case) and Convex (camelCase).
Follows the same pattern as stardust_models.py and cognitive_field_models.py.
"""

from pydantic import BaseModel, Field, ConfigDict
from typing import Optional, List, Any


class WidgetQuestionCreate(BaseModel):
    """Model for creating a widget question."""
    widget_id: str = Field(alias="widgetId", description="Widget requesting input")
    project_id: str = Field(alias="projectId", description="Assignment ID")
    user_id: str = Field(alias="userId", description="User ID")
    question: str = Field(description="Question text")
    context: Optional[dict] = Field(default_factory=dict, description="Execution context")
    suggested_answers: Optional[List[str]] = Field(None, alias="suggestedAnswers", description="Suggested answers")
    
    model_config = ConfigDict(
        populate_by_name=True,
        use_enum_values=True
    )


class WidgetQuestionAnswer(BaseModel):
    """Model for answering a widget question."""
    question_id: str = Field(alias="questionId", description="Question ID")
    answer: str = Field(description="User's answer")
    
    model_config = ConfigDict(
        populate_by_name=True,
        use_enum_values=True
    )


class WidgetQuestion(BaseModel):
    """Full widget question model (read from Convex)."""
    id: str = Field(alias="_id", description="Question ID")
    widget_id: str = Field(alias="widgetId", description="Widget ID")
    project_id: str = Field(alias="projectId", description="Assignment ID")
    user_id: str = Field(alias="userId", description="User ID")
    question: str = Field(description="Question text")
    context: dict = Field(default_factory=dict, description="Execution context")
    suggested_answers: Optional[List[str]] = Field(None, alias="suggestedAnswers", description="Suggested answers")
    status: str = Field(description="Question status: pending, answered, cancelled")
    answer: Optional[str] = Field(None, description="User's answer")
    answered_at: Optional[float] = Field(None, alias="answeredAt", description="Answer timestamp")
    created_at: float = Field(alias="createdAt", description="Creation timestamp")
    
    model_config = ConfigDict(
        populate_by_name=True,
        use_enum_values=True,
        extra='ignore'  # Ignore Convex system fields like _creationTime
    )

