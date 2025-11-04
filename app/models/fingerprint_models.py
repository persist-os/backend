"""
Fingerprint Models

Pydantic models for project fingerprint extraction and updates.

✅ FOLLOWS CONVEX_SAVE_ABSOLUTE_LAW.md LAW #4:
- Pydantic aliases MUST match TypeScript camelCase exactly
"""
from pydantic import BaseModel, Field, ConfigDict
from typing import Optional


class FingerprintUpdate(BaseModel):
    """
    Structured extraction from user messages.
    
    Designed for any assignment type (like Claude Projects):
    - Personal learning, creative work, professional projects
    - Research, life planning, anything!
    
    Captures BOTH the project AND how the user wants AI to help.
    
    ✅ CONVEX ALIGNMENT: All fields use alias to map snake_case → camelCase
    """
    # Project understanding
    goals: Optional[str] = Field(None, alias="goals", description="What they want to achieve or create")
    constraints: Optional[str] = Field(None, alias="constraints", description="Limitations (time, money, skills, resources)")
    timeline: Optional[str] = Field(None, alias="timeline", description="When things need to happen (deadlines, milestones)")
    people: Optional[str] = Field(None, alias="people", description="Who's involved or who this is for")
    requirements: Optional[str] = Field(None, alias="requirements", description="Must-haves, preferences, technical needs")
    context: Optional[str] = Field(None, alias="context", description="Why this matters, background, inspiration")
    
    # AI usage intent (A2A context for widgets)
    artifacts_needed: Optional[str] = Field(None, alias="artifactsNeeded", description="What artifacts/documents to generate (reports, plans, trackers, lists, etc.)")
    help_wanted: Optional[str] = Field(None, alias="helpWanted", description="How AI should help (brainstorm, organize, track, research, write, etc.)")
    working_style: Optional[str] = Field(None, alias="workingStyle", description="User's preferred way of working (async updates, check-ins, autonomous, collaborative)")
    
    model_config = ConfigDict(
        populate_by_name=True,  # ✅ CRITICAL - allows both snake_case and camelCase
        use_enum_values=True
    )
    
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

