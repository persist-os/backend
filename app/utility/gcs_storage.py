"""
Google Cloud Storage utility for storing large file context messages.

This module handles uploading and downloading file context content to/from GCS
to avoid Convex database size limits while maintaining full content availability.
"""

import os
import json
import uuid
from typing import Optional, Dict, Any
from datetime import datetime, timedelta
import logging
from google.cloud import storage
from google.cloud.exceptions import NotFound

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
        self.bucket_name = bucket_name or os.getenv('GCS_BUCKET_NAME', 'content-image-storage')
        self.client = storage.Client()
        self.bucket = self.client.bucket(self.bucket_name)
        
        # Ensure bucket exists
        self._ensure_bucket_exists()
    
    def _ensure_bucket_exists(self):
        """Ensure the GCS bucket exists, create if it doesn't."""
        try:
            self.bucket.reload()
            logger.info(f"[GCSStorage] Using existing bucket: {self.bucket_name}")
        except NotFound:
            logger.info(f"[GCSStorage] Creating new bucket: {self.bucket_name}")
            self.bucket = self.client.create_bucket(self.bucket_name)
            logger.info(f"[GCSStorage] Bucket created successfully")
    
    def _generate_file_path(self, user_id: str, conversation_id: str, message_id: str) -> str:
        """
        Generate a structured file path for storing file context.
        
        Args:
            user_id: User ID
            conversation_id: Conversation ID
            message_id: Message ID
            
        Returns:
            GCS file path
        """
        return f"file-context/{user_id}/{conversation_id}/{message_id}.json"
    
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
        try:
            file_path = self._generate_file_path(user_id, conversation_id, message_id)
            
            # Prepare content data
            content_data = {
                "file_context": file_context,
                "user_id": user_id,
                "conversation_id": conversation_id,
                "message_id": message_id,
                "stored_at": datetime.utcnow().isoformat(),
                "metadata": metadata or {}
            }
            
            # Convert to JSON
            json_content = json.dumps(content_data, indent=2)
            
            # Upload to GCS
            blob = self.bucket.blob(file_path)
            blob.upload_from_string(
                json_content,
                content_type='application/json'
            )
            
            # Generate public URL (or signed URL if needed)
            gcs_url = f"gs://{self.bucket_name}/{file_path}"
            
            logger.info(f"[GCSStorage] Stored file context for user {user_id}, conversation {conversation_id}, message {message_id}")
            logger.info(f"[GCSStorage] GCS URL: {gcs_url}")
            
            return gcs_url
            
        except Exception as e:
            logger.error(f"[GCSStorage] Error storing file context: {str(e)}")
            raise
    
    async def retrieve_file_context(self, gcs_url: str) -> Optional[Dict[str, Any]]:
        """
        Retrieve file context content from GCS URL.
        
        Args:
            gcs_url: GCS URL (gs://bucket/path format)
            
        Returns:
            Dictionary containing file context and metadata, or None if not found
        """
        try:
            # Parse GCS URL
            if not gcs_url.startswith('gs://'):
                logger.error(f"[GCSStorage] Invalid GCS URL format: {gcs_url}")
                return None
            
            # Extract bucket and path from URL
            url_parts = gcs_url[5:].split('/', 1)  # Remove 'gs://' and split
            if len(url_parts) != 2:
                logger.error(f"[GCSStorage] Invalid GCS URL format: {gcs_url}")
                return None
            
            bucket_name, file_path = url_parts
            
            # Get blob
            bucket = self.client.bucket(bucket_name)
            blob = bucket.blob(file_path)
            
            # Download content
            content = blob.download_as_text()
            content_data = json.loads(content)
            
            logger.info(f"[GCSStorage] Retrieved file context from {gcs_url}")
            return content_data
            
        except NotFound:
            logger.warning(f"[GCSStorage] File context not found: {gcs_url}")
            return None
        except Exception as e:
            logger.error(f"[GCSStorage] Error retrieving file context from {gcs_url}: {str(e)}")
            return None
    
    async def delete_file_context(self, gcs_url: str) -> bool:
        """
        Delete file context from GCS.
        
        Args:
            gcs_url: GCS URL to delete
            
        Returns:
            True if deleted successfully, False otherwise
        """
        try:
            # Parse GCS URL
            if not gcs_url.startswith('gs://'):
                logger.error(f"[GCSStorage] Invalid GCS URL format: {gcs_url}")
                return False
            
            # Extract bucket and path from URL
            url_parts = gcs_url[5:].split('/', 1)
            if len(url_parts) != 2:
                logger.error(f"[GCSStorage] Invalid GCS URL format: {gcs_url}")
                return False
            
            bucket_name, file_path = url_parts
            
            # Delete blob
            bucket = self.client.bucket(bucket_name)
            blob = bucket.blob(file_path)
            blob.delete()
            
            logger.info(f"[GCSStorage] Deleted file context: {gcs_url}")
            return True
            
        except NotFound:
            logger.warning(f"[GCSStorage] File context not found for deletion: {gcs_url}")
            return True  # Consider it successful if already deleted
        except Exception as e:
            logger.error(f"[GCSStorage] Error deleting file context {gcs_url}: {str(e)}")
            return False
    
    def generate_signed_url(self, gcs_url: str, expiration_hours: int = 24) -> Optional[str]:
        """
        Generate a signed URL for accessing the file context.
        
        Args:
            gcs_url: GCS URL
            expiration_hours: URL expiration time in hours
            
        Returns:
            Signed URL or None if error
        """
        try:
            # Parse GCS URL
            if not gcs_url.startswith('gs://'):
                logger.error(f"[GCSStorage] Invalid GCS URL format: {gcs_url}")
                return None
            
            # Extract bucket and path from URL
            url_parts = gcs_url[5:].split('/', 1)
            if len(url_parts) != 2:
                logger.error(f"[GCSStorage] Invalid GCS URL format: {gcs_url}")
                return None
            
            bucket_name, file_path = url_parts
            
            # Generate signed URL
            bucket = self.client.bucket(bucket_name)
            blob = bucket.blob(file_path)
            
            expiration = datetime.utcnow() + timedelta(hours=expiration_hours)
            signed_url = blob.generate_signed_url(
                version="v4",
                expiration=expiration,
                method="GET"
            )
            
            logger.info(f"[GCSStorage] Generated signed URL for {gcs_url}")
            return signed_url
            
        except Exception as e:
            logger.error(f"[GCSStorage] Error generating signed URL for {gcs_url}: {str(e)}")
            return None


# Global instance
gcs_storage = GCSFileContextStorage()
