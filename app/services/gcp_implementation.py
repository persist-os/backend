"""
GCP Implementation Layer

This module handles all GCP-specific operations and implementation details.
Follows SRP: Single responsibility for GCP operations only.
"""

import os
import io
import logging
from typing import Optional, List, Dict, Any, Union
from datetime import datetime, timedelta
from google.cloud import storage
from google.cloud.exceptions import NotFound

logger = logging.getLogger(__name__)

class GCPImplementation:
    """
    Handles all GCP-specific operations and implementation details.
    Single Responsibility: Only GCP operations, no business logic.
    """

    def __init__(self, bucket_name: Optional[str] = None):
        """
        Initialize GCP client and bucket lazily.

        Args:
            bucket_name: GCS bucket name. If None, uses environment variable or default.
        """
        self.bucket_name = bucket_name or os.getenv('GCS_BUCKET_NAME', 'content-image-storage')
        self._client: Optional[storage.Client] = None
        self._bucket = None
        self._initialized = False

    @property
    def client(self) -> storage.Client:
        """Lazily initialize and return the GCS client."""
        if self._client is None:
            self._client = storage.Client()
        return self._client

    @property
    def bucket(self):
        """Lazily initialize and return the GCS bucket."""
        if not self._initialized:
            self._bucket = self.client.bucket(self.bucket_name)
            self._ensure_bucket_exists()
            self._initialized = True
        return self._bucket
    
    def _ensure_bucket_exists(self):
        """Ensure the GCS bucket exists, create if it doesn't."""
        try:
            self._bucket.reload()
            logger.debug(f"[GCPImplementation] Using existing bucket: {self.bucket_name}")
        except NotFound:
            logger.info(f"[GCPImplementation] Creating new bucket: {self.bucket_name}")
            self._bucket = self.client.create_bucket(self.bucket_name)
            logger.info(f"[GCPImplementation] Bucket created successfully")
    
    def _parse_gcs_url(self, gcs_url: str) -> tuple[str, str]:
        """
        Parse GCS URL into bucket name and file path.
        
        Args:
            gcs_url: GCS URL (gs://bucket/path format)
            
        Returns:
            Tuple of (bucket_name, file_path)
            
        Raises:
            ValueError: If URL format is invalid
        """
        if not gcs_url.startswith('gs://'):
            raise ValueError(f"Invalid GCS URL format: {gcs_url}")
        
        url_parts = gcs_url[5:].split('/', 1)  # Remove 'gs://' and split
        if len(url_parts) != 2:
            raise ValueError(f"Invalid GCS URL format: {gcs_url}")
        
        return url_parts[0], url_parts[1]
    
    def _generate_gcs_url(self, file_path: str) -> str:
        """
        Generate GCS URL from file path.
        
        Args:
            file_path: File path within bucket
            
        Returns:
            GCS URL (gs://bucket/path format)
        """
        return f"gs://{self.bucket_name}/{file_path}"
    
    def upload_bytes(self, file_path: str, content: bytes, content_type: str = 'application/octet-stream') -> str:
        """
        Upload bytes to GCS.
        
        Args:
            file_path: Path within bucket to store file
            content: File content as bytes
            content_type: MIME type of the content
            
        Returns:
            GCS URL of uploaded file
        """
        blob = self.bucket.blob(file_path)
        blob.upload_from_file(io.BytesIO(content), content_type=content_type)
        return self._generate_gcs_url(file_path)
    
    def upload_string(self, file_path: str, content: str, content_type: str = 'application/octet-stream') -> str:
        """
        Upload string to GCS.
        
        Args:
            file_path: Path within bucket to store file
            content: File content as string
            content_type: MIME type of the content
            
        Returns:
            GCS URL of uploaded file
        """
        blob = self.bucket.blob(file_path)
        blob.upload_from_string(content, content_type=content_type)
        return self._generate_gcs_url(file_path)
    
    def download_bytes(self, gcs_url: str) -> bytes:
        """
        Download file content from GCS as bytes.
        
        Args:
            gcs_url: GCS URL of file to download
            
        Returns:
            File content as bytes
        """
        bucket_name, file_path = self._parse_gcs_url(gcs_url)
        bucket = self.client.bucket(bucket_name)
        blob = bucket.blob(file_path)
        
        if not blob.exists():
            raise FileNotFoundError(f"File not found in GCS: {gcs_url}")
        
        # Add 5-minute timeout for large files (100MB at 1MB/s = 100s, with buffer)
        return blob.download_as_bytes(timeout=300)
    
    def download_to_file(self, gcs_url: str, local_path: str) -> str:
        """
        Download file from GCS to local filesystem.
        
        Args:
            gcs_url: GCS URL of file to download
            local_path: Local path to save file
            
        Returns:
            Local file path
        """
        bucket_name, file_path = self._parse_gcs_url(gcs_url)
        bucket = self.client.bucket(bucket_name)
        blob = bucket.blob(file_path)
        
        if not blob.exists():
            raise FileNotFoundError(f"File not found in GCS: {gcs_url}")
        
        # Add 5-minute timeout for large files
        blob.download_to_filename(local_path, timeout=300)
        return local_path
    
    def list_blobs(self, prefix: str) -> List[storage.Blob]:
        """
        List blobs in bucket with given prefix.
        
        Args:
            prefix: Prefix to filter blobs
            
        Returns:
            List of blob objects
        """
        return list(self.bucket.list_blobs(prefix=prefix))
    
    def move_blob(self, source_gcs_url: str, target_file_path: str) -> str:
        """
        Move blob from source to target path within bucket.
        
        Args:
            source_gcs_url: Source GCS URL
            target_file_path: Target file path within bucket
            
        Returns:
            New GCS URL
        """
        bucket_name, source_path = self._parse_gcs_url(source_gcs_url)
        bucket = self.client.bucket(bucket_name)
        source_blob = bucket.blob(source_path)
        
        if not source_blob.exists():
            raise FileNotFoundError(f"Source file not found: {source_gcs_url}")
        
        # Copy to new location
        target_blob = bucket.blob(target_file_path)
        target_blob.upload_from_file(
            io.BytesIO(source_blob.download_as_bytes()),
            content_type=source_blob.content_type
        )
        
        # Delete original
        source_blob.delete()
        
        return self._generate_gcs_url(target_file_path)
    
    def delete_blob(self, gcs_url: str) -> bool:
        """
        Delete blob from GCS.
        
        Args:
            gcs_url: GCS URL of blob to delete
            
        Returns:
            True if deleted successfully, False otherwise
        """
        try:
            bucket_name, file_path = self._parse_gcs_url(gcs_url)
            bucket = self.client.bucket(bucket_name)
            blob = bucket.blob(file_path)
            blob.delete()
            return True
        except NotFound:
            return True  # Consider it successful if already deleted
        except Exception:
            return False
    
    def blob_exists(self, gcs_url: str) -> bool:
        """
        Check if blob exists in GCS.
        
        Args:
            gcs_url: GCS URL to check
            
        Returns:
            True if blob exists, False otherwise
        """
        try:
            bucket_name, file_path = self._parse_gcs_url(gcs_url)
            bucket = self.client.bucket(bucket_name)
            blob = bucket.blob(file_path)
            return blob.exists()
        except Exception:
            return False
    
    def get_blob_metadata(self, gcs_url: str) -> Optional[Dict[str, Any]]:
        """
        Get blob metadata from GCS.
        
        Args:
            gcs_url: GCS URL of blob
            
        Returns:
            Dictionary containing blob metadata or None if not found
        """
        try:
            bucket_name, file_path = self._parse_gcs_url(gcs_url)
            bucket = self.client.bucket(bucket_name)
            blob = bucket.blob(file_path)
            
            if not blob.exists():
                return None
            
            blob.reload()
            
            return {
                'name': blob.name,
                'size': blob.size,
                'content_type': blob.content_type,
                'time_created': blob.time_created.isoformat() if blob.time_created else None,
                'updated': blob.updated.isoformat() if blob.updated else None,
                'etag': blob.etag
            }
        except Exception:
            return None
    
    def generate_signed_url(self, gcs_url: str, expiration_hours: int = 24) -> Optional[str]:
        """
        Generate a signed URL for accessing the blob.
        
        Args:
            gcs_url: GCS URL
            expiration_hours: URL expiration time in hours
            
        Returns:
            Signed URL or None if error
        """
        try:
            bucket_name, file_path = self._parse_gcs_url(gcs_url)
            bucket = self.client.bucket(bucket_name)
            blob = bucket.blob(file_path)
            
            if not blob.exists():
                return None
            
            expiration = datetime.utcnow() + timedelta(hours=expiration_hours)
            return blob.generate_signed_url(
                version="v4",
                expiration=expiration,
                method="GET"
            )
        except Exception:
            return None


# Global instance
gcp_implementation = GCPImplementation()
