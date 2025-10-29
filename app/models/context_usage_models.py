"""
Context Usage Models - Perfect Alignment with Convex Types

Tracks which context items (crystals, shards, notes, conversations) were used
for which outputs (chat responses, widget outputs, etc.) to enable:
- Debugging: "Why did AI say X?" → trace to specific context items
- Analytics: "Which crystals are most useful?"
- Optimization: "Are we fetching items we don't use?"

Perfect alignment with convex/types/contextUsage.ts
"""

from pydantic import BaseModel, Field, ConfigDict
from typing import List, Optional, Dict, Any, Literal
from enum import Enum
import time


# =========================================================================
# 🌟 CONTEXT USAGE ENUMS (STRUCTURAL FIELDS)
# =========================================================================

class OutputType(str, Enum):
    """Output types for context usage tracking"""
    chat = "chat"
    chat_message = "chat_message"
    widget = "widget"
    widget_generation = "widget_generation"
    widget_output = "widget_output"
    note_generation = "note_generation"
    shard_extraction = "shard_extraction"
    cognitive_field_formation = "cognitive_field_formation"
    project_discovery = "project_discovery"


# =========================================================================
# 🌟 CONTEXT USAGE MODELS (PERFECT CONVEX ALIGNMENT)
# =========================================================================

class ContextItem(BaseModel):
    """Context item used in an output - matches contextItemValidator"""
    model_config = ConfigDict(
        str_strip_whitespace=True,
        validate_assignment=True,
        extra="forbid"
    )
    
    type: str = Field(..., description="Type of context item: crystal, shard, note, conversation")
    id: str = Field(..., description="Convex _id of the context item")
    relevanceScore: Optional[float] = Field(None, description="Relevance score from context grader (0-1)")
    relevanceReason: Optional[str] = Field(None, description="Why this item was relevant")
    source: str = Field(..., description="Source of the item: vector_search, project_items")
    wasGraded: bool = Field(..., description="Whether context grading was used")


class EnrichmentMetadata(BaseModel):
    """Enrichment metadata for context usage - matches enrichmentMetadataValidator"""
    model_config = ConfigDict(
        str_strip_whitespace=True,
        validate_assignment=True,
        extra="forbid"
    )
    
    strategy: Optional[str] = Field(None, description="MAB arm ID if applicable")
    threshold: float = Field(..., description="Relevance threshold used")
    limit: int = Field(..., description="Maximum items to fetch")
    contentTypes: List[str] = Field(..., description="Types of content fetched")
    totalItemsFetched: int = Field(..., description="Total items fetched")
    relevantItemsUsed: int = Field(..., description="Items that were actually used")


class ContextUsageLog(BaseModel):
    """Context usage log - matches contextUsageSchemaFields"""
    model_config = ConfigDict(
        str_strip_whitespace=True,
        validate_assignment=True,
        extra="forbid"
    )
    
    # Core identifiers
    userId: str = Field(..., description="User identifier")
    timestamp: int = Field(default_factory=lambda: int(time.time() * 1000), description="Timestamp in milliseconds")
    
    # Output identification
    outputType: OutputType = Field(..., description="Type of output generated")
    outputId: str = Field(..., description="ID of the output (conversation_id, widget_output_id, etc.)")
    
    # Context items used (with rich metadata)
    contextItemsUsed: List[ContextItem] = Field(..., description="List of context items used")
    
    # Enrichment metadata (strategy used)
    enrichmentMetadata: EnrichmentMetadata = Field(..., description="Metadata about enrichment strategy")
    
    # Outcome tracking (optional, for MAB feedback)
    engagementScore: Optional[float] = Field(None, description="Engagement score for chat responses")
    userFeedback: Optional[str] = Field(None, description="Explicit user feedback if provided")
    rewardScore: Optional[float] = Field(None, description="Reward score derived from analytics (0-1)")


# =========================================================================
# 🌟 REQUEST/RESPONSE MODELS
# =========================================================================

class GetUsageLogsRequest(BaseModel):
    """Request model for getting context usage logs"""
    model_config = ConfigDict(
        str_strip_whitespace=True,
        validate_assignment=True,
        extra="forbid"
    )
    
    userId: str = Field(..., description="User identifier")
    startTime: Optional[int] = Field(None, description="Start timestamp in milliseconds")
    endTime: Optional[int] = Field(None, description="End timestamp in milliseconds")
    limit: Optional[int] = Field(50, description="Maximum number of logs to return")
    outputType: Optional[OutputType] = Field(None, description="Filter by output type")


class GetUsageLogsResponse(BaseModel):
    """Response model for getting context usage logs"""
    model_config = ConfigDict(
        str_strip_whitespace=True,
        validate_assignment=True,
        extra="forbid"
    )
    
    success: bool = Field(..., description="Whether the request was successful")
    data: Optional[List[ContextUsageLog]] = Field(None, description="List of context usage logs")
    error: Optional[str] = Field(None, description="Error message if unsuccessful")
    message: Optional[str] = Field(None, description="Additional message")


# =========================================================================
# 🌟 UTILITY MODELS
# =========================================================================

class ContextUsageStats(BaseModel):
    """Statistics about context usage"""
    model_config = ConfigDict(
        str_strip_whitespace=True,
        validate_assignment=True,
        extra="forbid"
    )
    
    total_logs: int = Field(..., description="Total number of usage logs")
    by_output_type: Dict[str, int] = Field(..., description="Count by output type")
    avg_engagement_score: Optional[float] = Field(None, description="Average engagement score")
    most_used_context_types: Dict[str, int] = Field(..., description="Most used context item types")


class ContextItemUsageSummary(BaseModel):
    """Summary of usage for a specific context item"""
    model_config = ConfigDict(
        str_strip_whitespace=True,
        validate_assignment=True,
        extra="forbid"
    )
    
    item_id: str = Field(..., description="Context item ID")
    item_type: str = Field(..., description="Context item type")
    usage_count: int = Field(..., description="Number of times used")
    avg_relevance_score: Optional[float] = Field(None, description="Average relevance score")
    avg_engagement_score: Optional[float] = Field(None, description="Average engagement score")
    last_used: Optional[int] = Field(None, description="Last usage timestamp")
