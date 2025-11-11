"""
Embedding Models and Constants

Pydantic models and type definitions for embedding operations.
Mirrors frontend types/embeddings.ts for full stack alignment.
"""

from typing import Literal, Optional, List, Dict, Any
from pydantic import BaseModel, Field
from enum import Enum

# Content types matching frontend types/embeddings.ts
# Note: "crystal" kept for backwards compatibility with existing Convex data
ContentType = Literal["conversation", "note", "crystal", "shard", "message"]

# Embedding operation types
EmbeddingOperation = Literal[
    "create_embedding_record",
    "batch_delete_embeddings",
    "delete_all_embeddings"
]

# Embedding dimension for text-embedding-004
EMBEDDING_DIMENSION = 768

# Default embedding model
EMBEDDING_MODEL = "text-embedding-004"

# All valid content types as constant tuple (matches frontend CONTENT_TYPES)
CONTENT_TYPES: tuple[str, ...] = ("conversation", "note", "crystal", "shard", "message")


class ContentTypeEnum(str, Enum):
    """Enum for content types"""
    CONVERSATION = "conversation"
    NOTE = "note"
    CRYSTAL = "crystal"  # Kept for backwards compatibility
    SHARD = "shard"
    MESSAGE = "message"


class EmbeddingOperationEnum(str, Enum):
    """Enum for embedding operations"""
    CREATE_EMBEDDING_RECORD = "create_embedding_record"
    BATCH_DELETE_EMBEDDINGS = "batch_delete_embeddings"
    DELETE_ALL_EMBEDDINGS = "delete_all_embeddings"


class EmbeddingMetadata(BaseModel):
    """Metadata for embeddings"""
    dimension: Optional[str] = None
    confidence_level: Optional[str] = None
    shard_status: Optional[str] = None
    created_at: Optional[float] = None
    source_type: Optional[str] = None
    extraction_method: Optional[str] = None


class EmbeddingRecord(BaseModel):
    """Embedding record model matching Convex schema"""
    userId: str = Field(..., description="User identifier")
    contentId: str = Field(..., description="Content identifier")
    contentType: ContentType = Field(..., description="Type of content")
    title: str = Field(..., description="Content title")
    content: str = Field(..., description="Content text")
    embedding: List[float] = Field(..., description="Embedding vector")
    metadata: Optional[Dict[str, Any]] = Field(default_factory=dict, description="Additional metadata")
    createdAt: Optional[float] = None
    updatedAt: Optional[float] = None


class EmbeddingMutationRequest(BaseModel):
    """Request model for embedding mutations"""
    operation: EmbeddingOperation
    userId: str
    contentId: Optional[str] = None
    contentType: Optional[ContentType] = None
    embedding: Optional[List[float]] = None
    title: Optional[str] = None
    content: Optional[str] = None
    metadata: Optional[Dict[str, Any]] = None
    contentIds: Optional[List[str]] = None


class EmbeddingMutationResponse(BaseModel):
    """Response model for embedding mutations"""
    success: bool
    data: Optional[Dict[str, Any]] = None
    error: Optional[str] = None


class SaveEmbeddingRequest(BaseModel):
    """Convenience request model for saving embeddings"""
    user_id: str
    content_id: str
    content_type: ContentType
    embedding: List[float]
    title: str = ""
    content: str = ""
    metadata: Optional[Dict[str, Any]] = None


class DeleteEmbeddingsRequest(BaseModel):
    """Request model for deleting embeddings"""
    user_id: str
    content_type: Optional[ContentType] = None
    content_ids: Optional[List[str]] = None

