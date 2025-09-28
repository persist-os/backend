"""
File Context Service

Handles file context operations for storing large content in GCS.
Single Responsibility: File context operations only.
"""

import json
import logging
from typing import Optional, Dict, Any
from datetime import datetime

from app.services.file_service import file_service
from app.services.path_service import path_service

logger = logging.getLogger(__name__)

class FileContextService:
    """
    Handles file context operations for storing large content in GCS.
    Single Responsibility: File context operations only.
    """
    
    def __init__(self):
        """Initialize file context service with dependencies."""
        self.file_service = file_service
        self.path_service = path_service
    
    def store_file_context(self, user_id: str, conversation_id: str, message_id: str, file_context: str, metadata: Optional[Dict[str, Any]] = None) -> str:
        """
        Store file context content in GCS.
        
        Args:
            user_id: User ID
            conversation_id: Conversation ID  
            message_id: Message ID
            file_context: The file context content to store
            metadata: Optional metadata to store with the content
            
        Returns:
            GCS URL for the stored content
        """
        file_path = self.path_service.generate_file_context_path(user_id, conversation_id, message_id)
        
        # Prepare content data
        content_data = {
            "file_context": file_context,
            "user_id": user_id,
            "conversation_id": conversation_id,
            "message_id": message_id,
            "stored_at": datetime.utcnow().isoformat(),
            "metadata": metadata or {}
        }
        
        # Convert to JSON and upload
        json_content = json.dumps(content_data, indent=2)
        gcs_url = self.file_service.upload_file(file_path, json_content, 'application/json')
        
        logger.info(f"[FileContextService] Stored file context for user {user_id}, conversation {conversation_id}, message {message_id}")
        return gcs_url
    
    def retrieve_file_context(self, gcs_url: str) -> Optional[Dict[str, Any]]:
        """
        Retrieve file context content from GCS URL.
        
        Args:
            gcs_url: GCS URL (gs://bucket/path format)
            
        Returns:
            Dictionary containing file context and metadata, or None if not found
        """
        try:
            content = self.file_service.download_file(gcs_url)
            content_data = json.loads(content.decode('utf-8'))
            
            logger.info(f"[FileContextService] Retrieved file context from {gcs_url}")
            return content_data
            
        except FileNotFoundError:
            logger.warning(f"[FileContextService] File context not found: {gcs_url}")
            return None
        except Exception as e:
            logger.error(f"[FileContextService] Error retrieving file context from {gcs_url}: {str(e)}")
            return None
    
    def delete_file_context(self, gcs_url: str) -> bool:
        """
        Delete file context from GCS.
        
        Args:
            gcs_url: GCS URL to delete
            
        Returns:
            True if deleted successfully, False otherwise
        """
        success = self.file_service.delete_file(gcs_url)
        
        if success:
            logger.info(f"[FileContextService] Deleted file context: {gcs_url}")
        else:
            logger.warning(f"[FileContextService] File context not found for deletion: {gcs_url}")
        
        return success
    
    def generate_signed_url(self, gcs_url: str, expiration_hours: int = 24) -> Optional[str]:
        """
        Generate a signed URL for accessing the file context.
        
        Args:
            gcs_url: GCS URL
            expiration_hours: URL expiration time in hours
            
        Returns:
            Signed URL or None if error
        """
        signed_url = self.file_service.generate_signed_url(gcs_url, expiration_hours)
        
        if signed_url:
            logger.info(f"[FileContextService] Generated signed URL for {gcs_url}")
        else:
            logger.warning(f"[FileContextService] Could not generate signed URL for {gcs_url}")
        
        return signed_url


# Global instance
file_context_service = FileContextService()
