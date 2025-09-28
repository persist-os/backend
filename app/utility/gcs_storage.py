"""
Google Cloud Storage utility for storing large file context messages.

This module handles uploading and downloading file context content to/from GCS
to avoid Convex database size limits while maintaining full content availability.
"""

import json
from typing import Optional, Dict, Any
from datetime import datetime
import logging

from app.services.file_context_service import file_context_service

logger = logging.getLogger(__name__)

class GCSFileContextStorage:
    """
    Handles storage and retrieval of file context messages in Google Cloud Storage.
    """
    
    def __init__(self, bucket_name: Optional[str] = None):
        """
        Initialize GCS storage client.
        
        Args:
            bucket_name: GCS bucket name. If None, uses environment variable or default.
        """
        # Use the file context service
        self.file_context_service = file_context_service
    
    async def store_file_context(
        self, 
        user_id: str, 
        conversation_id: str, 
        message_id: str, 
        file_context: str,
        metadata: Optional[Dict[str, Any]] = None
    ) -> str:
        """
        Store file context content in GCS and return the GCS URL.
        
        Args:
            user_id: User ID
            conversation_id: Conversation ID  
            message_id: Message ID
            file_context: The file context content to store
            metadata: Optional metadata to store with the content
            
        Returns:
            GCS URL for the stored content
        """
        return self.file_context_service.store_file_context(user_id, conversation_id, message_id, file_context, metadata)
    
    async def retrieve_file_context(self, gcs_url: str) -> Optional[Dict[str, Any]]:
        """
        Retrieve file context content from GCS URL.
        
        Args:
            gcs_url: GCS URL (gs://bucket/path format)
            
        Returns:
            Dictionary containing file context and metadata, or None if not found
        """
        return self.file_context_service.retrieve_file_context(gcs_url)
    
    async def delete_file_context(self, gcs_url: str) -> bool:
        """
        Delete file context from GCS.
        
        Args:
            gcs_url: GCS URL to delete
            
        Returns:
            True if deleted successfully, False otherwise
        """
        return self.file_context_service.delete_file_context(gcs_url)
    
    def generate_signed_url(self, gcs_url: str, expiration_hours: int = 24) -> Optional[str]:
        """
        Generate a signed URL for accessing the file context.
        
        Args:
            gcs_url: GCS URL
            expiration_hours: URL expiration time in hours
            
        Returns:
            Signed URL or None if error
        """
        return self.file_context_service.generate_signed_url(gcs_url, expiration_hours)


# Global instance
gcs_storage = GCSFileContextStorage()
