"""
Signed URL Service - Generate signed URLs for direct GCS uploads.

This service allows clients to upload large files directly to GCS,
bypassing the backend and avoiding load balancer size limits.
"""

import logging
from datetime import timedelta, datetime
from typing import Dict, Optional
from google.cloud import storage
from google.cloud import iam_credentials_v1
from google.auth import compute_engine
from google.auth.transport import requests
import os
import base64
import urllib.parse

logger = logging.getLogger(__name__)


class SignedUrlService:
    """Service for generating signed URLs for GCS uploads."""
    
    def __init__(self):
        """Initialize the signed URL service."""
        self.bucket_name = os.getenv('GCS_BUCKET_NAME')
        if not self.bucket_name:
            raise ValueError("GCS_BUCKET_NAME environment variable is required")
        logger.info(f"[SignedUrlService] Initializing with bucket: {self.bucket_name}")
        
        try:
            # Log Google Cloud credentials status
            creds_path = os.getenv('GOOGLE_APPLICATION_CREDENTIALS')
            logger.info(f"[SignedUrlService] GOOGLE_APPLICATION_CREDENTIALS: {creds_path}")
            
            self.storage_client = storage.Client()
            logger.info(f"[SignedUrlService] Storage client created successfully")
            
            self.bucket = self.storage_client.bucket(self.bucket_name)
            
            # Test bucket access
            if self.bucket.exists():
                logger.info(f"[SignedUrlService] ✓ Bucket {self.bucket_name} exists and is accessible")
            else:
                logger.warning(f"[SignedUrlService] ⚠️ Bucket {self.bucket_name} may not exist")
            
            logger.info(f"[SignedUrlService] ✓ Initialization complete")
        except Exception as e:
            logger.error(f"[SignedUrlService] ❌ Failed to initialize: {e}", exc_info=True)
            raise
    
    def generate_upload_url(
        self,
        file_path: str,
        content_type: str = 'application/zip',
        expiration_minutes: int = 30,
        max_size_bytes: Optional[int] = None
    ) -> Dict[str, str]:
        """
        Generate a signed URL for uploading a file directly to GCS using signBlob method.
        This works with Cloud Run's default service account credentials without needing a private key.
        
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
        logger.info(f"[generate_upload_url] Starting URL generation for: {file_path}")
        logger.info(f"[generate_upload_url] Parameters - content_type: {content_type}, expiration: {expiration_minutes}min, max_size: {max_size_bytes} bytes")
        
        try:
            # Get service account email from compute engine credentials
            logger.info(f"[generate_upload_url] Getting service account credentials...")
            credentials = compute_engine.Credentials()
            credentials.refresh(requests.Request())
            service_account_email = credentials.service_account_email
            logger.info(f"[generate_upload_url] Service account: {service_account_email}")
            
            # Initialize IAM credentials client
            logger.info(f"[generate_upload_url] Initializing IAM credentials client...")
            iam_client = iam_credentials_v1.IAMCredentialsClient()
            
            # Calculate expiration timestamp
            expiration_time = int(datetime.utcnow().timestamp()) + (expiration_minutes * 60)
            logger.info(f"[generate_upload_url] URL expires at: {datetime.fromtimestamp(expiration_time)}")
            
            # Build the string-to-sign for v4 signature
            # Format: HTTP_METHOD\n\n\nEXPIRATION\n/CANONICAL_RESOURCE
            string_to_sign = f"PUT\n\n{content_type}\n{expiration_time}\n/{self.bucket_name}/{file_path}"
            logger.info(f"[generate_upload_url] String to sign length: {len(string_to_sign)}")
            
            # Sign the string using signBlob
            logger.info(f"[generate_upload_url] Signing blob with IAM service...")
            response = iam_client.sign_blob(
                name=f"projects/-/serviceAccounts/{service_account_email}",
                payload=string_to_sign.encode("utf-8")
            )
            
            # Extract the signature
            signature = base64.b64encode(response.signed_blob).decode('utf-8')
            logger.info(f"[generate_upload_url] ✓ Signature generated successfully")
            
            # Build the signed URL
            signed_url = (
                f"https://storage.googleapis.com/{self.bucket_name}/{file_path}"
                f"?GoogleAccessId={service_account_email}"
                f"&Expires={expiration_time}"
                f"&Signature={urllib.parse.quote(signature)}"
            )
            
            # GCS URL format
            gcs_url = f"gs://{self.bucket_name}/{file_path}"
            
            result = {
                'upload_url': signed_url,
                'gcs_url': gcs_url,
                'file_path': file_path,
                'expires_in': expiration_minutes * 60,
                'content_type': content_type
            }
            
            logger.info(f"[generate_upload_url] ✓ Complete - URL expires in {expiration_minutes * 60} seconds")
            logger.info(f"[generate_upload_url] GCS URL: {gcs_url}")
            
            return result
            
        except Exception as e:
            logger.error(f"[generate_upload_url] ❌ Failed to generate signed URL for {file_path}: {e}", exc_info=True)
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
        logger.info(f"[verify_upload] Verifying file: {file_path}")
        
        try:
            blob = self.bucket.blob(file_path)
            logger.info(f"[verify_upload] Created blob object, checking existence...")
            
            if not blob.exists():
                logger.warning(f"[verify_upload] ⚠️ File does not exist: {file_path}")
                return {
                    'exists': False,
                    'size': 0,
                    'content_type': None,
                    'created': None
                }
            
            logger.info(f"[verify_upload] ✓ File exists, loading metadata...")
            
            # Reload to get metadata
            blob.reload()
            
            result = {
                'exists': True,
                'size': blob.size,
                'content_type': blob.content_type,
                'created': blob.time_created.isoformat() if blob.time_created else None,
                'gcs_url': f"gs://{self.bucket_name}/{file_path}"
            }
            
            logger.info(f"[verify_upload] ✓ File verified - Size: {blob.size / (1024*1024):.2f}MB, Type: {blob.content_type}")
            logger.info(f"[verify_upload] Created: {result['created']}")
            
            return result
            
        except Exception as e:
            logger.error(f"[verify_upload] ❌ Failed to verify upload for {file_path}: {e}", exc_info=True)
            raise


# Global service instance
_signed_url_service: Optional[SignedUrlService] = None


def get_signed_url_service() -> SignedUrlService:
    """Get or create the global signed URL service instance."""
    global _signed_url_service
    if _signed_url_service is None:
        _signed_url_service = SignedUrlService()
    return _signed_url_service

