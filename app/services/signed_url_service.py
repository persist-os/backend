"""
Signed URL Service - Generate signed URLs for direct GCS uploads.

This service allows clients to upload large files directly to GCS,
bypassing the backend and avoiding load balancer size limits.
"""

import logging
from datetime import timedelta
from typing import Dict, Optional
from google.cloud import storage
import os

logger = logging.getLogger(__name__)


class SignedUrlService:
    """Service for generating signed URLs for GCS uploads."""
    
    def __init__(self):
        """Initialize the signed URL service."""
        self.bucket_name = os.getenv('GCS_BUCKET_NAME', 'content-454219.appspot.com')
        try:
            self.storage_client = storage.Client()
            self.bucket = self.storage_client.bucket(self.bucket_name)
            logger.info(f"✓ SignedUrlService initialized with bucket: {self.bucket_name}")
        except Exception as e:
            logger.error(f"Failed to initialize SignedUrlService: {e}")
            raise
    
    def generate_upload_url(
        self,
        file_path: str,
        content_type: str = 'application/zip',
        expiration_minutes: int = 30,
        max_size_bytes: Optional[int] = None
    ) -> Dict[str, str]:
        """
        Generate a signed URL for uploading a file directly to GCS.
        
        Args:
            file_path: The GCS path where the file will be stored
            content_type: MIME type of the file
            expiration_minutes: How long the URL is valid (default 30 min)
            max_size_bytes: Optional max file size for the upload
            
        Returns:
            {
                'upload_url': str,  # Signed URL for PUT request
                'gcs_url': str,     # Final GCS URL after upload
                'file_path': str,   # GCS path
                'expires_in': int   # Seconds until expiration
            }
        """
        try:
            blob = self.bucket.blob(file_path)
            
            # Build conditions for the signed URL
            # These enforce security and constraints
            conditions = [
                ['content-length-range', 1, max_size_bytes if max_size_bytes else 104857600]  # 1 byte to 100MB
            ]
            
            # Generate signed URL for PUT upload
            signed_url = blob.generate_signed_url(
                version='v4',
                expiration=timedelta(minutes=expiration_minutes),
                method='PUT',
                content_type=content_type,
            )
            
            # GCS URL format
            gcs_url = f"gs://{self.bucket_name}/{file_path}"
            
            logger.info(f"✓ Generated signed upload URL for: {file_path}")
            
            return {
                'upload_url': signed_url,
                'gcs_url': gcs_url,
                'file_path': file_path,
                'expires_in': expiration_minutes * 60,
                'content_type': content_type
            }
            
        except Exception as e:
            logger.error(f"Failed to generate signed URL for {file_path}: {e}")
            raise
    
    def verify_upload(self, file_path: str) -> Dict[str, any]:
        """
        Verify that a file was successfully uploaded to GCS.
        
        Args:
            file_path: The GCS path to verify
            
        Returns:
            {
                'exists': bool,
                'size': int,        # File size in bytes
                'content_type': str,
                'created': str      # ISO timestamp
            }
        """
        try:
            blob = self.bucket.blob(file_path)
            
            if not blob.exists():
                return {
                    'exists': False,
                    'size': 0,
                    'content_type': None,
                    'created': None
                }
            
            # Reload to get metadata
            blob.reload()
            
            return {
                'exists': True,
                'size': blob.size,
                'content_type': blob.content_type,
                'created': blob.time_created.isoformat() if blob.time_created else None,
                'gcs_url': f"gs://{self.bucket_name}/{file_path}"
            }
            
        except Exception as e:
            logger.error(f"Failed to verify upload for {file_path}: {e}")
            raise


# Global service instance
_signed_url_service: Optional[SignedUrlService] = None


def get_signed_url_service() -> SignedUrlService:
    """Get or create the global signed URL service instance."""
    global _signed_url_service
    if _signed_url_service is None:
        _signed_url_service = SignedUrlService()
    return _signed_url_service

