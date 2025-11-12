from enum import Enum
from typing import Dict, Any, Optional, Literal, List
from dataclasses import dataclass, field
from datetime import datetime

class JobType(str, Enum):
    """Background job types"""
    SHARD_EXTRACTION = "shard_extraction"
    COGNITIVE_FIELD_FORMATION = "cognitive_field_formation"
    CHATGPT_IMPORT = "chatgpt_import"
    CONTEXT_ENRICHMENT_FEEDBACK = "context_enrichment_feedback"
    CHAT_MODEL_FEEDBACK = "chat_model_feedback"  # Chat model selection MAB reward tracking
    FORMATION_MAB_REWARD = "formation_mab_reward"  # Cognitive field formation MAB reward tracking
    CONVERGENCE_OPTIMIZATION = "convergence_optimization"  # Convergence parameter optimization
    STARDUST_STREAM_DETECTION = "stardust_stream_detection"  # Real-time stardust detection
    STARDUST_PROMOTION = "stardust_promotion"  # Check and promote ready stardust to projects
    WIDGET_EXECUTION = "widget_execution"  # Background execution of widgets
    CHAT_POST_MESSAGE_TASKS = "chat_post_message_tasks"  # Post-message background operations for chat
    CONVERSATION_TITLE_GENERATION = "conversation_title_generation"  # Generate conversation titles
    CHAOS_GENERATION = "chaos_generation"  # Generate serendipitous chaos insights
    NATURAL_SELECTION_EVOLUTION = "natural_selection_evolution"  # Natural selection evolution using Convergence SDK
    EVOLUTION_MAB_REWARD = "evolution_mab_reward"  # Evolution MAB reward tracking
    COGNITIVE_FIELD_MERGE = "cognitive_field_merge"  # Usage-triggered cognitive field merging
    EMAIL_SEND = "email_send"  # Send email artifacts via Gmail API
    EMAIL_REPLY_CHECK = "email_reply_check"  # Check for replies to sent emails

class JobStatus(str, Enum):
    """Job execution status"""
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"

class JobPriority(str, Enum):
    """Job priority levels"""
    CRITICAL = "critical"  # User-facing operations (Phase 1)
    LOW = "low"
    NORMAL = "normal"      # Background operations (Phase 1)
    HIGH = "high"
    URGENT = "urgent"

@dataclass
class JobPayload:
    """Base job payload"""
    pass

@dataclass
class ShardExtractionPayload(JobPayload):
    """Payload for shard extraction jobs"""
    batch_content: list
    batch_size: int

@dataclass
class CognitiveFieldFormationPayload(JobPayload):
    """Payload for cognitive field formation jobs"""
    trigger_source: str = "dam"
    content: str = ""
    source_type: str = "chat"
    force_formation: bool = False
    max_fields: int = 10

@dataclass
class IntelligenceAnalysisPayload(JobPayload):
    """Payload for intelligence analysis jobs"""
    analysis_depth: Literal["fast", "standard", "deep"] = "standard"
    decision_id: Optional[str] = None  # MAB decision ID
    trigger_source: str = "bandit"

@dataclass
class ChatGPTImportPayload(JobPayload):
    """Payload for ChatGPT import jobs (streaming, no GCS storage)"""
    file_content_base64: str  # Base64-encoded file content
    filename: str
    file_size_mb: float = 0.0

@dataclass
class StardustStreamDetectionPayload(JobPayload):
    """
    Payload for stream-based stardust detection (real-time, low-confidence).
    
    Triggered after shard creation to detect embryonic stardust early.
    Complements batch detection which runs during crystal formation.
    """
    shard_ids: list  # Newly created shard IDs to analyze
    trigger_source: str = "shard_creation"  # Where detection was triggered

@dataclass
class WidgetExecutionPayload(JobPayload):
    """Payload for widget execution jobs
    
    Attributes:
        widget_id: ID of the widget to execute
        project_id: ID of the project context
        user_id: ID of the user who owns the widget
        conversation_id: Conversation ID from chat (REQUIRED - chat always provides it)
        scheduled: Whether this is a scheduled execution (vs manual)
        execution_prompt: Optional custom prompt for this execution
        metadata: Additional metadata for the execution
    """
    widget_id: str
    project_id: str
    user_id: str
    conversation_id: str  # REQUIRED: Chat always provides conversation_id
    scheduled: bool = False
    execution_prompt: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)

@dataclass
class ChatPostMessageTasksPayload(JobPayload):
    """Payload for chat post-message background tasks"""
    user_id: str
    session_id: str
    is_first_message: bool
    user_message: str
    ai_response: str
    user_info: Optional[str] = None
    enrichment_result: Optional[Dict[str, Any]] = None
    enrichment_metadata: Optional[Dict[str, Any]] = None
    memory_key: str = ""

@dataclass
class ConversationTitleGenerationPayload(JobPayload):
    """Payload for conversation title generation"""
    user_id: str
    session_id: str
    user_message: str
    ai_response: str
    user_info: Optional[str] = None

@dataclass
class NaturalSelectionEvolutionPayload(JobPayload):
    """Payload for natural selection evolution jobs"""
    entity_types: List[str] = field(default_factory=lambda: ["crystal", "stardust"])  # Types to evolve
    time_window_days: int = 7  # Days to look back for fitness calculation
    trigger_source: str = "scheduled"  # What triggered the evolution

@dataclass
class JobResult:
    """Generic job result"""
    success: bool
    data: Dict[str, Any]
    error: Optional[str] = None
    duration_seconds: Optional[float] = None
