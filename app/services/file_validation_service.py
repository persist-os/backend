"""
File Validation Service

Handles all file validation business rules.
Single Responsibility: File validation only.
"""

import logging
from typing import List, Tuple

logger = logging.getLogger(__name__)

class FileValidationService:
    """
    Handles file validation business rules.
    Single Responsibility: File validation only.
    """
    
    def __init__(self):
        """Initialize file validation service with business rules."""
        self.max_file_size = 10 * 1024 * 1024  # 10MB
        self.allowed_types = [
            # Text files
            'text/plain',
            'text/csv', 
            'text/markdown',
            'text/html',
            'application/json',
            
            # Documents
            'application/pdf',
            'application/msword',
            'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
            'application/vnd.ms-excel',
            'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
            'application/vnd.ms-powerpoint',
            'application/vnd.openxmlformats-officedocument.presentationml.presentation',
            
            # Images
            'image/jpeg',
            'image/jpg',
            'image/png',
            'image/gif',
            'image/webp',
            'image/bmp',
            'image/tiff',
            'image/svg+xml',
            
            # Videos
            'video/mp4',
            'video/avi',
            'video/mov',
            'video/wmv',
            'video/flv',
            'video/webm',
            'video/mkv',
            'video/quicktime',
            
            # Audio
            'audio/mp3',
            'audio/wav',
            'audio/ogg',
            'audio/m4a',
            'audio/aac',
            
            # Archives
            'application/zip',
            'application/x-rar-compressed',
            'application/x-7z-compressed'
        ]
    
    def validate_file_size(self, file_size: int) -> Tuple[bool, str]:
        """
        Validate file size against business rules.
        
        Args:
            file_size: File size in bytes
            
        Returns:
            Tuple of (is_valid, error_message)
        """
        if file_size > self.max_file_size:
            return False, f"File size exceeds {self.max_file_size // (1024 * 1024)}MB limit"
        return True, ""
    
    def validate_file_type(self, content_type: str) -> Tuple[bool, str]:
        """
        Validate file type against business rules.
        
        Args:
            content_type: MIME type of the file
            
        Returns:
            Tuple of (is_valid, error_message)
        """
        if content_type not in self.allowed_types:
            return False, "File type not supported. Please upload a document or image."
        return True, ""
    
    def validate_file(self, file_size: int, content_type: str) -> Tuple[bool, str]:
        """
        Validate file against all business rules.
        
        Args:
            file_size: File size in bytes
            content_type: MIME type of the file
            
        Returns:
            Tuple of (is_valid, error_message)
        """
        # Validate file size
        is_size_valid, size_error = self.validate_file_size(file_size)
        if not is_size_valid:
            return False, size_error
        
        # Validate file type
        is_type_valid, type_error = self.validate_file_type(content_type)
        if not is_type_valid:
            return False, type_error
        
        return True, ""


# Global instance
file_validation_service = FileValidationService()
