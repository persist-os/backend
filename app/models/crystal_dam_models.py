from enum import Enum
from typing import Optional, Dict
import time

from pydantic import BaseModel, Field


class ContentSource(Enum):
    CHAT = "chat"
    NOTE = "note"
    CHATGPT = "chatgpt"


class DamContent(BaseModel):
    user_id: str
    content: str
    source: ContentSource
    source_id: Optional[str] = None  # conversation_id, note_id, etc.
    metadata: Dict = Field(default_factory=dict)
    timestamp: float = Field(default_factory=time.time)
    
    # Context tracking for project/widget linkage
    project_id: Optional[str] = None
    widget_id: Optional[str] = None
    conversation_id: Optional[str] = None
    
    # Bulk import mode for high-volume processing (ChatGPT imports, etc.)
    bulk_import_mode: bool = False
    
    def get_formatted_content(self) -> str:
        """Format content with source header."""
        header = f"=== {self.source.value.upper()}"
        if self.source_id:
            header += f" (ID: {self.source_id})"
        header += " ==="
        
        return f"{header}\n{self.content}"
