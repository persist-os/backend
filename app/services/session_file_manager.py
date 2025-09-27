"""
Session-based File Management System

Manages files for each conversation session, downloading them from GCS
to secure session-specific directories and providing them to the AI agent.
"""

import os
import io
import shutil
import logging
import json
from typing import Dict, List, Optional, Any
from datetime import datetime, timedelta
from google.cloud import storage
import tempfile
import uuid
# Removed file_content_extractor import - now passing raw file content directly

logger = logging.getLogger(__name__)

class SessionFileManager:
    """Manages files for conversation sessions."""
    
    def __init__(self, base_dir: str = None):
        self.base_dir = base_dir or os.path.join(tempfile.gettempdir(), "chat_sessions")
        self.gcs_client = storage.Client()
        self.session_files: Dict[str, List[Dict[str, Any]]] = {}
        self.session_dirs: Dict[str, str] = {}
        self.metadata_file = os.path.join(self.base_dir, "session_metadata.json")
        
        # Ensure base directory exists
        os.makedirs(self.base_dir, exist_ok=True)
        
        # Load existing metadata
        self._load_metadata()
    
    def _load_metadata(self) -> None:
        """Load session metadata from disk."""
        try:
            if os.path.exists(self.metadata_file):
                with open(self.metadata_file, 'r') as f:
                    data = json.load(f)
                    self.session_files = data.get('session_files', {})
                    self.session_dirs = data.get('session_dirs', {})
                logger.info(f"[SessionFileManager] Loaded metadata for {len(self.session_files)} sessions")
            else:
                logger.info("[SessionFileManager] No existing metadata found")
        except Exception as e:
            logger.error(f"Error loading session metadata: {str(e)}")
            self.session_files = {}
            self.session_dirs = {}
    
    def _save_metadata(self) -> None:
        """Save session metadata to disk."""
        try:
            data = {
                'session_files': self.session_files,
                'session_dirs': self.session_dirs
            }
            with open(self.metadata_file, 'w') as f:
                json.dump(data, f, indent=2)
            logger.debug(f"[SessionFileManager] Saved metadata for {len(self.session_files)} sessions")
        except Exception as e:
            logger.error(f"Error saving session metadata: {str(e)}")
    
    def add_file_to_session(self, session_id: str, file_metadata: Dict[str, Any]) -> str:
        """
        Download a file from GCS to the session directory and track it.
        
        Args:
            session_id: The conversation session ID
            file_metadata: File metadata from upload response
            
        Returns:
            Local file path
        """
        try:
            # Create session directory if it doesn't exist
            session_dir = self._get_session_dir(session_id)
            
            # Download file from GCS
            gcs_url = file_metadata.get('gcs_url', '')
            if not gcs_url.startswith('gs://'):
                raise ValueError(f"Invalid GCS URL: {gcs_url}")
            
            # Parse GCS URL
            path_parts = gcs_url[5:].split('/', 1)
            if len(path_parts) != 2:
                raise ValueError(f"Invalid GCS URL format: {gcs_url}")
            
            bucket_name, blob_path = path_parts
            bucket = self.gcs_client.bucket(bucket_name)
            blob = bucket.blob(blob_path)
            
            if not blob.exists():
                raise FileNotFoundError(f"File not found in GCS: {gcs_url}")
            
            # Generate local filename preserving original name
            filename = file_metadata.get('original_filename', 'unknown_file')
            file_extension = os.path.splitext(filename)[1]
            # Use just the file ID for local storage (new format)
            local_filename = file_metadata.get('file_id', str(uuid.uuid4()))
            local_path = os.path.join(session_dir, local_filename)
            
            # Download file
            blob.download_to_filename(local_path)
            
            # Track file in session
            file_info = {
                'file_id': file_metadata.get('file_id'),
                'original_filename': filename,
                'content_type': file_metadata.get('content_type', ''),
                'file_size': file_metadata.get('file_size', 0),
                'local_path': local_path,
                'gcs_url': gcs_url,
                'added_at': datetime.utcnow().isoformat()
            }
            
            if session_id not in self.session_files:
                self.session_files[session_id] = []
            
            self.session_files[session_id].append(file_info)
            
            # Save metadata to disk
            self._save_metadata()
            
            logger.info(f"[SessionFileManager] Added file to session {session_id}: {filename} -> {local_path}")
            logger.info(f"[SessionFileManager] Session {session_id} now has {len(self.session_files[session_id])} files")
            return local_path
            
        except Exception as e:
            logger.error(f"Error adding file to session {session_id}: {str(e)}")
            raise
    
    def get_session_files(self, session_id: str) -> List[Dict[str, Any]]:
        """
        Get all files for a session.
        
        Args:
            session_id: The conversation session ID
            
        Returns:
            List of file information dictionaries
        """
        return self.session_files.get(session_id, [])
    
    def get_files_for_agent(self, session_id: str) -> List[Dict[str, Any]]:
        """
        Get file content for the AI agent by downloading and extracting content from GCS files.
        
        Args:
            session_id: The conversation session ID
            
        Returns:
            List of dictionaries containing file content and metadata
        """
        logger.info(f"[SessionFileManager] Downloading and extracting content from GCS for session {session_id}")
        
        try:
            # Get all files from GCS for this session
            files = self._get_files_from_gcs_by_session(session_id)
            
            if not files:
                logger.info(f"[SessionFileManager] No files found in GCS for session {session_id}")
                return []
            
            # Download and extract content from each file
            file_contents = []
            logger.info(f"[SessionFileManager] 🔍 [CONTENT DEBUG] Processing {len(files)} files for content extraction")
            
            for i, file_metadata in enumerate(files):
                try:
                    logger.info(f"[SessionFileManager] 🔍 [CONTENT DEBUG] Processing file {i+1}/{len(files)}: {file_metadata.get('original_filename', 'Unknown')}")
                    logger.info(f"  - File ID: {file_metadata.get('file_id')}")
                    logger.info(f"  - Content type: {file_metadata.get('content_type')}")
                    logger.info(f"  - File size: {file_metadata.get('file_size')}")
                    logger.info(f"  - GCS URL: {file_metadata.get('gcs_url')}")
                    
                    local_path = self._download_file_to_session(session_id, file_metadata)
                    logger.info(f"[SessionFileManager] 🔍 [CONTENT DEBUG] Downloaded to: {local_path}")
                    
                    # Pass raw file content directly to AI (no parsing/extraction)
                    logger.info(f"[SessionFileManager] 🔍 [CONTENT DEBUG] Passing raw file content to AI for {file_metadata.get('original_filename', 'Unknown')}")
                    
                    # Read the raw file content
                    try:
                        with open(local_path, 'rb') as f:
                            raw_content = f.read()
                        
                        # For PDFs, pass as binary data reference
                        if file_metadata.get('content_type') == 'application/pdf':
                            file_content = f"[PDF FILE: {file_metadata.get('original_filename', 'Unknown')}] - Raw PDF content available for AI processing"
                        else:
                            # For text files, read as text
                            try:
                                with open(local_path, 'r', encoding='utf-8') as f:
                                    file_content = f.read()
                            except:
                                file_content = f"[FILE: {file_metadata.get('original_filename', 'Unknown')}] - Binary file content available"
                        
                        file_info = {
                            'filename': file_metadata.get('original_filename', 'Unknown'),
                            'original_filename': file_metadata.get('original_filename', 'Unknown'),
                            'content_type': file_metadata.get('content_type', 'application/octet-stream'),
                            'file_size': file_metadata.get('file_size', 0),
                            'content': file_content,
                            'content_length': len(raw_content),
                            'local_path': local_path
                        }
                        file_contents.append(file_info)
                        logger.info(f"[SessionFileManager] 🔍 [CONTENT DEBUG] ✅ Successfully prepared file for AI: {len(raw_content)} bytes")
                    except Exception as e:
                        logger.error(f"[SessionFileManager] 🔍 [CONTENT DEBUG] ❌ Failed to read file {file_metadata.get('original_filename', 'Unknown')}: {str(e)}")
                        
                except Exception as e:
                    logger.error(f"[SessionFileManager] 🔍 [CONTENT DEBUG] Failed to process {file_metadata.get('original_filename', 'Unknown')}: {str(e)}")
                    import traceback
                    traceback.print_exc()
            
            logger.info(f"[SessionFileManager] Processed {len(file_contents)} files for session {session_id}")
            return file_contents
            
        except Exception as e:
            logger.error(f"[SessionFileManager] Error getting files for session {session_id}: {str(e)}")
            return []
    
    def _get_files_from_gcs_by_session(self, session_id: str) -> List[Dict[str, Any]]:
        """
        Get all files from GCS for a specific session.
        
        Args:
            session_id: The conversation session ID
            
        Returns:
            List of file metadata dictionaries
        """
        try:
            # List all blobs in the bucket with session_id prefix
            bucket_name = os.getenv('GCS_BUCKET_NAME', 'content-image-storage')
            bucket = self.gcs_client.bucket(bucket_name)
            
            logger.info(f"[SessionFileManager] 🔍 [GCS DEBUG] Searching for files in GCS bucket: {bucket_name}")
            logger.info(f"[SessionFileManager] 🔍 [GCS DEBUG] Looking for files with prefix: sessions/{session_id}/")
            
            # Look for files with session_id in the path (files are stored as sessions/{session_id}/...)
            # Also check for files in the user's general folder that might have been uploaded before conversation creation
            blobs = bucket.list_blobs(prefix=f"sessions/{session_id}/")
            
            # If no files found in session folder, also check the general folder for this user
            # This handles cases where files were uploaded before the conversation was created
            session_files = []
            for blob in blobs:
                if not blob.name.endswith('/'):  # Skip directories
                    session_files.append(blob)
            
            if not session_files:
                logger.info(f"[SessionFileManager] 🔍 [GCS DEBUG] No files found in session folder, checking other locations...")
                
                # Check general folder (legacy)
                general_blobs = bucket.list_blobs(prefix="sessions/general/")
                for blob in general_blobs:
                    if not blob.name.endswith('/'):  # Skip directories
                        session_files.append(blob)
                        logger.info(f"[SessionFileManager] 🔍 [GCS DEBUG] Found file in general folder: {blob.name}")
                
                # Check user-specific temp folder (new approach)
                # We need to get the user_id to search the correct temp folder
                # For now, we'll check all temp_* folders and match by user
                temp_blobs = bucket.list_blobs(prefix="sessions/temp_")
                for blob in temp_blobs:
                    if not blob.name.endswith('/'):  # Skip directories
                        session_files.append(blob)
                        logger.info(f"[SessionFileManager] 🔍 [GCS DEBUG] Found file in temp folder: {blob.name}")
            
            blobs = session_files
            
            files = []
            blob_count = 0
            for blob in blobs:
                blob_count += 1
                logger.info(f"[SessionFileManager] 🔍 [GCS DEBUG] Found blob {blob_count}: {blob.name}")
                logger.info(f"  - Size: {blob.size}")
                logger.info(f"  - Content type: {blob.content_type}")
                logger.info(f"  - Created: {blob.time_created}")
                
                if blob.name.endswith('/'):  # Skip directories
                    logger.info(f"[SessionFileManager] 🔍 [GCS DEBUG] Skipping directory: {blob.name}")
                    continue
                
                # Parse the path: sessions/{session_id}/{file_id}_{original_filename} or sessions/general/{file_id}_{original_filename}
                path_parts = blob.name.split('/')
                logger.info(f"[SessionFileManager] 🔍 [GCS DEBUG] Path parts: {path_parts}")
                
                # Check if this is a valid sessions path
                if len(path_parts) < 3 or path_parts[0] != 'sessions':
                    logger.info(f"[SessionFileManager] 🔍 [GCS DEBUG] Skipping blob (not in sessions): {blob.name}")
                    continue
                
                # Accept files from session folder, general folder, or temp folders
                if path_parts[1] not in [session_id, 'general'] and not path_parts[1].startswith('temp_'):
                    logger.info(f"[SessionFileManager] 🔍 [GCS DEBUG] Skipping blob (wrong session): {blob.name}")
                    continue
                    
                # Extract file metadata from blob
                gcs_filename = path_parts[2]  # Full filename from GCS
                logger.info(f"[SessionFileManager] 🔍 [GCS DEBUG] Processing filename: {gcs_filename}")
                
                # Parse filename format: just {file_id} (new format)
                # For backward compatibility, also handle {file_id}_{original_filename} format
                if '_' in gcs_filename and not gcs_filename.startswith('temp_'):
                    # Old format: {file_id}_{original_filename}
                    file_id, original_filename = gcs_filename.split('_', 1)
                    logger.info(f"[SessionFileManager] 🔍 [GCS DEBUG] Parsed (old format) - File ID: {file_id}, Original: {original_filename}")
                else:
                    # New format: just {file_id}
                    file_id = gcs_filename
                    # We'll need to get the original filename from metadata or use a default
                    original_filename = file_id  # Will be updated from metadata if available
                    logger.info(f"[SessionFileManager] 🔍 [GCS DEBUG] Parsed (new format) - File ID: {file_id}, Original: {original_filename}")
                
                # Debug content type detection
                detected_content_type = blob.content_type or 'application/octet-stream'
                logger.info(f"[SessionFileManager] 🔍 [GCS DEBUG] Blob content type: {blob.content_type}")
                logger.info(f"[SessionFileManager] 🔍 [GCS DEBUG] Using content type: {detected_content_type}")
                
                file_metadata = {
                    'file_id': file_id,
                    'original_filename': original_filename,
                    'filename': original_filename,  # For AI access
                    'content_type': detected_content_type,
                    'file_size': blob.size,
                    'gcs_url': f"gs://{bucket_name}/{blob.name}",
                    'uploaded_at': blob.time_created.isoformat() if blob.time_created else None,
                    'session_id': session_id,
                    'source_folder': path_parts[1]  # Track whether file came from session or general folder
                }
                files.append(file_metadata)
                logger.info(f"[SessionFileManager] 🔍 [GCS DEBUG] Added file metadata: {file_metadata}")
                
                # If file is from general or temp folder, move it to the session folder
                if path_parts[1] in ['general'] or path_parts[1].startswith('temp_'):
                    try:
                        new_blob_name = f"sessions/{session_id}/{gcs_filename}"
                        new_blob = bucket.blob(new_blob_name)
                        new_blob.upload_from_file(
                            io.BytesIO(blob.download_as_bytes()),
                            content_type=blob.content_type
                        )
                        blob.delete()
                        logger.info(f"[SessionFileManager] 🔍 [GCS DEBUG] Moved file from {path_parts[1]} to session folder: {blob.name} -> {new_blob_name}")
                        # Update the metadata with the new URL
                        file_metadata['gcs_url'] = f"gs://{bucket_name}/{new_blob_name}"
                    except Exception as e:
                        logger.error(f"[SessionFileManager] 🔍 [GCS DEBUG] Failed to move file from {path_parts[1]} folder: {str(e)}")
            
            logger.info(f"[SessionFileManager] 🔍 [GCS DEBUG] Found {len(files)} files in GCS for session {session_id} (checked {blob_count} blobs)")
            return files
            
        except Exception as e:
            logger.error(f"[SessionFileManager] Error getting files from GCS for session {session_id}: {str(e)}")
            return []
    
    def _download_file_to_session(self, session_id: str, file_metadata: Dict[str, Any]) -> str:
        """
        Download a single file from GCS to the session directory.
        
        Args:
            session_id: The conversation session ID
            file_metadata: File metadata dictionary
            
        Returns:
            Local file path
        """
        # Create session directory if it doesn't exist
        session_dir = self._get_session_dir(session_id)
        
        # Parse GCS URL
        gcs_url = file_metadata.get('gcs_url', '')
        if not gcs_url.startswith('gs://'):
            raise ValueError(f"Invalid GCS URL: {gcs_url}")
        
        path_parts = gcs_url[5:].split('/', 1)
        if len(path_parts) != 2:
            raise ValueError(f"Invalid GCS URL format: {gcs_url}")
        
        bucket_name, blob_path = path_parts
        bucket = self.gcs_client.bucket(bucket_name)
        blob = bucket.blob(blob_path)
        
        if not blob.exists():
            raise FileNotFoundError(f"File not found in GCS: {gcs_url}")
        
        # Generate local filename preserving original name
        filename = file_metadata.get('original_filename', 'unknown_file')
        file_extension = os.path.splitext(filename)[1]
        # Use just the file ID for local storage (new format)
        local_filename = file_metadata.get('file_id', str(uuid.uuid4()))
        local_path = os.path.join(session_dir, local_filename)
        
        # Download file
        logger.info(f"[SessionFileManager] 🔍 [GCS DEBUG] Downloading file from GCS: {gcs_url}")
        logger.info(f"[SessionFileManager] 🔍 [GCS DEBUG] Local path: {local_path}")
        blob.download_to_filename(local_path)
        logger.info(f"[SessionFileManager] 🔍 [GCS DEBUG] ✅ Successfully downloaded file to: {local_path}")
        
        return local_path
    
    def _get_session_dir(self, session_id: str) -> str:
        """Get or create session directory."""
        if session_id not in self.session_dirs:
            session_dir = os.path.join(self.base_dir, session_id)
            os.makedirs(session_dir, exist_ok=True)
            self.session_dirs[session_id] = session_dir
        
        return self.session_dirs[session_id]
    
    def cleanup_session(self, session_id: str) -> None:
        """
        Clean up files for a session.
        
        Args:
            session_id: The conversation session ID
        """
        try:
            if session_id in self.session_dirs:
                session_dir = self.session_dirs[session_id]
                if os.path.exists(session_dir):
                    shutil.rmtree(session_dir)
                    logger.info(f"Cleaned up session directory: {session_dir}")
            
            # Remove from tracking
            if session_id in self.session_files:
                del self.session_files[session_id]
            if session_id in self.session_dirs:
                del self.session_dirs[session_id]
            
            # Save metadata to disk
            self._save_metadata()
                
        except Exception as e:
            logger.error(f"Error cleaning up session {session_id}: {str(e)}")
    
    def cleanup_old_sessions(self, max_age_hours: int = 24) -> None:
        """
        Clean up sessions older than max_age_hours.
        
        Args:
            max_age_hours: Maximum age in hours before cleanup
        """
        try:
            cutoff_time = datetime.utcnow() - timedelta(hours=max_age_hours)
            
            for session_id, files in list(self.session_files.items()):
                if files:
                    # Check if any file is older than cutoff
                    oldest_file_time = min(
                        datetime.fromisoformat(f['added_at'].replace('Z', '+00:00'))
                        for f in files
                    )
                    
                    if oldest_file_time < cutoff_time:
                        self.cleanup_session(session_id)
                        logger.info(f"Cleaned up old session: {session_id}")
            
            # Save metadata after cleanup
            self._save_metadata()
                        
        except Exception as e:
            logger.error(f"Error cleaning up old sessions: {str(e)}")

# Global instance
session_file_manager = SessionFileManager()
