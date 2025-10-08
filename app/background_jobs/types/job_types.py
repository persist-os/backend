from enum import Enum
from typing import Dict, Any, Optional, Literal
from dataclasses import dataclass
from datetime import datetime

class JobType(str, Enum):
    """Background job types"""
    SHARD_EXTRACTION = "shard_extraction"
    CRYSTAL_FORMATION = "crystal_formation"
    INTELLIGENCE_ANALYSIS = "intelligence_analysis"
    CHATGPT_IMPORT = "chatgpt_import"
    CONTEXT_ENRICHMENT_FEEDBACK = "context_enrichment_feedback"
    EVOLUTION_MAB_REWARD = "evolution_mab_reward"  # Crystal evolution MAB reward tracking
    FORMATION_MAB_REWARD = "formation_mab_reward"  # Crystal formation MAB reward tracking
    STARDUST_STREAM_DETECTION = "stardust_stream_detection"  # 🌟 Real-time stardust detection from shards

class JobStatus(str, Enum):
    """Job execution status"""
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"

class JobPriority(str, Enum):
    """Job priority levels"""
    LOW = "low"
    NORMAL = "normal"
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
class CrystalFormationPayload(JobPayload):
    """Payload for crystal formation jobs"""
    trigger_source: str = "dam"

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
class JobResult:
    """Generic job result"""
    success: bool
    data: Dict[str, Any]
    error: Optional[str] = None
    duration_seconds: Optional[float] = None

