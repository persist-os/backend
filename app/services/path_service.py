"""
Path Utility Service

Handles file path generation and manipulation.
Single Responsibility: Path operations only.
"""

import os
import logging
from typing import Optional

logger = logging.getLogger(__name__)

class PathService:
    """
    Handles file path generation and manipulation.
    Single Responsibility: Path operations only.
    """
    
    def generate_session_path(self, session_id: str, filename: str) -> str:
        """
        Generate session file path.
        
        Args:
            session_id: Session ID
            filename: Filename
            
        Returns:
            GCS file path
        """
        return f"sessions/{session_id}/{filename}"
    
    def generate_temp_path(self, user_id: str, filename: str) -> str:
        """
        Generate temporary file path for user.
        
        Args:
            user_id: User ID
            filename: Filename
            
        Returns:
            GCS file path
        """
        return f"sessions/temp_{user_id}/{filename}"
    
    def generate_file_context_path(self, user_id: str, conversation_id: str, message_id: str) -> str:
        """
        Generate file context path.
        
        Args:
            user_id: User ID
            conversation_id: Conversation ID
            message_id: Message ID
            
        Returns:
            GCS file path
        """
        return f"file-context/{user_id}/{conversation_id}/{message_id}.json"
    
    def resolve_filename_conflict(self, existing_files: list, original_filename: str) -> str:
        """
        Resolve filename conflicts by finding next available counter.
        
        Args:
            existing_files: List of existing file info dictionaries
            original_filename: Original filename
            
        Returns:
            Resolved filename with counter if needed
        """
        # Extract all existing filenames
        existing_names = {file_info['name'].split('/')[-1] for file_info in existing_files}
        
        # If no conflict, return original
        if original_filename not in existing_names:
            return original_filename
        
        # Find next available number
        base_name, extension = os.path.splitext(original_filename)
        counter = 1
        
        while f"{base_name}_{counter}{extension}" in existing_names:
            counter += 1
        
        return f"{base_name}_{counter}{extension}"
    
    def extract_filename_from_path(self, file_path: str) -> str:
        """
        Extract filename from full path.
        
        Args:
            file_path: Full file path
            
        Returns:
            Just the filename
        """
        return file_path.split('/')[-1]
    
    def get_session_id_from_path(self, file_path: str) -> Optional[str]:
        """
        Extract session ID from file path.
        
        Args:
            file_path: Full file path
            
        Returns:
            Session ID or None if not found
        """
        parts = file_path.split('/')
        if len(parts) >= 2 and parts[0] == 'sessions':
            return parts[1]
        return None


# Global instance
path_service = PathService()
