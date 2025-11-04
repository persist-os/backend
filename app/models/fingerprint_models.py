"""
Fingerprint Models

Pydantic models for project fingerprint extraction and updates.
"""
from pydantic import BaseModel, Field
from typing import Optional


class FingerprintUpdate(BaseModel):
    """
    Structured extraction from user messages.
    
    Designed for any assignment type (like Claude Projects):
    - Personal learning, creative work, professional projects
    - Research, life planning, anything!
    
    Captures BOTH the project AND how the user wants AI to help.
    """
    # Project understanding
    goals: Optional[str] = Field(None, description="What they want to achieve or create")
    constraints: Optional[str] = Field(None, description="Limitations (time, money, skills, resources)")
    timeline: Optional[str] = Field(None, description="When things need to happen (deadlines, milestones)")
    people: Optional[str] = Field(None, description="Who's involved or who this is for")
    requirements: Optional[str] = Field(None, description="Must-haves, preferences, technical needs")
    context: Optional[str] = Field(None, description="Why this matters, background, inspiration")
    
    # AI usage intent (A2A context for widgets)
    artifacts_needed: Optional[str] = Field(None, description="What artifacts/documents to generate (reports, plans, trackers, lists, etc.)")
    help_wanted: Optional[str] = Field(None, description="How AI should help (brainstorm, organize, track, research, write, etc.)")
    working_style: Optional[str] = Field(None, description="User's preferred way of working (async updates, check-ins, autonomous, collaborative)")
    
    def has_updates(self) -> bool:
        """Check if any field has content."""
        return any([
            self.goals, self.constraints, self.timeline,
            self.people, self.requirements, self.context,
            self.artifacts_needed, self.help_wanted, self.working_style
        ])
    
    def get_non_empty_fields(self) -> dict[str, str]:
        """Get dict of only non-empty fields."""
        return {
            field: value
            for field in [
                'goals', 'constraints', 'timeline', 'people', 'requirements', 'context',
                'artifacts_needed', 'help_wanted', 'working_style'
            ]
            if (value := getattr(self, field))
        }

