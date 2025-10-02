"""
File Service Layer

This module handles file operations using the GCP implementation.
Follows SRP: Single responsibility for file operations and business logic.
"""

import os
import json
import logging
from typing import Optional, Dict, Any, List, Union
from datetime import datetime

from app.services.gcp_implementation import gcp_implementation

logger = logging.getLogger(__name__)

class FileService:
    """
    Handles file operations using GCP implementation.
    Single Responsibility: File operations and business logic, no GCP details.
    """
    
    def __init__(self):
        """Initialize file service with GCP implementation."""
        self.gcp = gcp_implementation
    
    def upload_file(self, file_path: str, content: Union[bytes, str], content_type: str = 'application/octet-stream') -> str:
        """
        Upload file content to GCS.
        
        Args:
            file_path: Path within bucket to store file
            content: File content (bytes or string)
            content_type: MIME type of the content
            
        Returns:
            GCS URL of uploaded file
        """
        if isinstance(content, str):
            return self.gcp.upload_string(file_path, content, content_type)
        else:
            return self.gcp.upload_bytes(file_path, content, content_type)
    
    def download_file(self, gcs_url: str) -> bytes:
        """
        Download file content from GCS.
        
        Args:
            gcs_url: GCS URL of file to download
            
        Returns:
            File content as bytes
        """
        return self.gcp.download_bytes(gcs_url)
    
    def download_file_to_local(self, gcs_url: str, local_path: str) -> str:
        """
        Download file from GCS to local filesystem.
        
        Args:
            gcs_url: GCS URL of file to download
            local_path: Local path to save file
            
        Returns:
            Local file path
        """
        return self.gcp.download_to_file(gcs_url, local_path)
    
    def list_files(self, prefix: str) -> List[Dict[str, Any]]:
        """
        List files in bucket with given prefix.
        
        Args:
            prefix: Prefix to filter files
            
        Returns:
            List of file metadata dictionaries
        """
        blobs = self.gcp.list_blobs(prefix)
        files = []
        
        for blob in blobs:
            if blob.name.endswith('/'):  # Skip directories
                continue
            
            file_info = {
                'name': blob.name,
                'size': blob.size,
                'content_type': blob.content_type or 'application/octet-stream',
                'time_created': blob.time_created.isoformat() if blob.time_created else None,
                'updated': blob.updated.isoformat() if blob.updated else None,
                'etag': blob.etag
            }
            files.append(file_info)
        
        return files
    
    def move_file(self, source_gcs_url: str, target_file_path: str) -> str:
        """
        Move file from source to target path within bucket.
        
        Args:
            source_gcs_url: Source GCS URL
            target_file_path: Target file path within bucket
            
        Returns:
            New GCS URL
        """
        return self.gcp.move_blob(source_gcs_url, target_file_path)
    
    def delete_file(self, gcs_url: str) -> bool:
        """
        Delete file from GCS.
        
        Args:
            gcs_url: GCS URL of file to delete
            
        Returns:
            True if deleted successfully, False otherwise
        """
        return self.gcp.delete_blob(gcs_url)
    
    def file_exists(self, gcs_url: str) -> bool:
        """
        Check if file exists in GCS.
        
        Args:
            gcs_url: GCS URL to check
            
        Returns:
            True if file exists, False otherwise
        """
        return self.gcp.blob_exists(gcs_url)
    
    def get_file_metadata(self, gcs_url: str) -> Optional[Dict[str, Any]]:
        """
        Get file metadata from GCS.
        
        Args:
            gcs_url: GCS URL of file
            
        Returns:
            Dictionary containing file metadata or None if not found
        """
        return self.gcp.get_blob_metadata(gcs_url)
    
    def generate_signed_url(self, gcs_url: str, expiration_hours: int = 24) -> Optional[str]:
        """
        Generate a signed URL for accessing the file.
        
        Args:
            gcs_url: GCS URL
            expiration_hours: URL expiration time in hours
            
        Returns:
            Signed URL or None if error
        """
        return self.gcp.generate_signed_url(gcs_url, expiration_hours)
    


# Global instance
file_service = FileService()
