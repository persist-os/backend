"""
Widget Family Models

Widget ≠ Single Agent
Widget = FAMILY OF AGENTS that can dynamically spawn

A "Task Tracker Widget" is actually a family containing:
- Task Extractor Agent
- Priority Setter Agent
- Blocker Identifier Agent

CRITICAL: Widgets and artifacts are FULLY SEPARATE.
NO artifact relationships in these models.
Relationships discovered at runtime during widget execution.
"""

from pydantic import BaseModel, Field, ConfigDict
from typing import List, Optional, Dict, Any, Literal


class AgentRole(BaseModel):
    """
    Individual agent within a widget family.
    
    Agents are spawned dynamically as needed.
    """
    agent_id: str = Field(..., alias="agentId", description="Unique agent ID within family")
    role_name: str = Field(..., alias="roleName", description="Agent's role (e.g., 'Task Extractor')")
    personality: str = Field(..., description="How this agent works")
    responsibilities: List[str] = Field(..., description="What this agent does")
    spawn_condition: str = Field(..., alias="spawnCondition", description="When to spawn this agent")
    artifact_type: Optional[str] = Field(None, alias="artifactType", description="Artifact type this agent generates")
    
    # ✅ PHASE 3: Agent-level tool override (overrides family tool if specified)
    tool_name: Optional[str] = Field(None, alias="toolName", description="Tool assigned to this agent (overrides family tool)")
    
    model_config = ConfigDict(populate_by_name=True, use_enum_values=True)


class FamilyIdentity(BaseModel):
    """
    Core identity of a widget family.
    
    Defines the family's collective mission and collaboration style.
    """
    family_name: str = Field(..., alias="familyName", description="Family name (e.g., 'Research Coordinator Family')")
    mission: str = Field(..., description="Family's collective purpose")
    collaboration_style: str = Field(..., alias="collaborationStyle", description="How family members work together")
    quality_standard: str = Field(..., alias="qualityStandard", description="Quality expectations")
    
    model_config = ConfigDict(populate_by_name=True, use_enum_values=True)


class WidgetFamily(BaseModel):
    """
    Complete widget family configuration.
    
    This is the NEW widget model - not a single tool, but a family of agents.
    
    CRITICAL: NO artifact relationships here.
    Artifacts and widgets are FULLY SEPARATE.
    Linkages created during artifact persistence (widget_id stored when artifacts are saved).
    """
    widget_id: str = Field(..., alias="widgetId", description="Widget ID")
    
    # Family Identity
    family_identity: FamilyIdentity = Field(..., alias="familyIdentity", description="Family identity")
    
    # Agent Roster (can spawn dynamically)
    agent_roster: List[AgentRole] = Field(..., alias="agentRoster", description="Agents in this family")
    
    # ❌ NO ARTIFACT RELATIONSHIPS HERE
    # Artifacts discovered at runtime during widget execution (via discover_project_artifacts())
    
    # ❌ NO SIBLING AWARENESS HERE  
    # Sibling relationships discovered at runtime during widget execution (via discover_sibling_families())
    
    # Legacy Widget Fields (for backward compatibility during transition)
    title: str = Field(..., description="Widget display title")
    description: str = Field(..., description="Widget description")
    widget_type: str = Field(..., alias="widgetType", description="Widget type")
    priority: int = Field(..., description="Priority 1-10")
    
    # ✅ PHASE 3: Tool assignment (persistent tool assignment)
    assigned_tool: Optional[str] = Field(None, alias="assignedTool", description="Tool assigned to this widget family")
    
    model_config = ConfigDict(populate_by_name=True, use_enum_values=True, extra='allow')


class ArtifactShell(BaseModel):
    """
    Empty artifact template created at project creation.
    
    NO FAKE DATA - just structure.
    NO WIDGET RELATIONSHIPS - fully separate.
    """
    artifact_id: str = Field(..., alias="artifactId", description="Artifact ID")
    artifact_name: str = Field(..., alias="artifactName", description="Artifact name")
    artifact_type: Literal["structured_list", "report", "analysis", "summary", "tracker", "timeline", "email"] = Field(..., alias="artifactType")
    
    # Structure defines schema (NO DATA)
    # Note: renamed from "schema" to avoid shadowing BaseModel.schema()
    structure: Dict[str, Any] = Field(..., description="Artifact structure definition")
    
    # ❌ NO FAMILY RELATIONSHIPS HERE
    # Linkages created during artifact persistence (widget_id stored when artifacts are saved)
    
    # Purpose
    purpose: str = Field(..., description="What this artifact tracks/contains")
    
    # Template Marker
    is_template: bool = Field(True, alias="isTemplate", description="Marks as empty shell")
    version: int = Field(0, description="Artifact version (0 = template)")
    
    model_config = ConfigDict(populate_by_name=True, use_enum_values=True)

