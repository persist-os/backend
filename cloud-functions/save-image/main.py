import functions_framework
import requests
import os
from flask import request, jsonify
from google.cloud import storage
import uuid
from werkzeug.utils import secure_filename
import mimetypes
from datetime import datetime, timedelta

# Initialize GCS client
storage_client = storage.Client()

# Configuration - Two bucket support
DEFAULT_BUCKET = os.getenv("GCS_BUCKET_NAME", "content-uploads-454219")
SMART_NOTES_BUCKET = os.getenv("SMART_NOTES_BUCKET", "smart-notes-image-upload")
BACKEND_URL = os.getenv("BACKEND_URL", "https://content-backend-216038426364.us-central1.run.app")
MAX_FILE_SIZE = 10 * 1024 * 1024  # 10MB
ALLOWED_EXTENSIONS = {'jpg', 'jpeg', 'png', 'gif', 'webp'}

# CORS Origins (matching your FastAPI backend)
ALLOWED_ORIGINS = [
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    "http://localhost:8080", 
    "http://127.0.0.1:8080",
    "http://localhost:8000", 
    "http://127.0.0.1:8000",
    "https://content-backend-216038426364.us-central1.run.app",
    "https://heycontent-web-216038426364.us-central1.run.app",
    "https://backend.hicontent.co", 
    "http://backend.hicontent.co",
    "https://www.heycontent.co", 
    "http://www.heycontent.co",
    "https://heycontent.co"
]

def get_cors_headers(origin=None):
    """Get CORS headers with proper origin validation."""
    if origin and origin in ALLOWED_ORIGINS:
        allowed_origin = origin
    else:
        allowed_origin = ALLOWED_ORIGINS[0]  # fallback to localhost
    
    return {
        'Access-Control-Allow-Origin': allowed_origin,
        'Access-Control-Allow-Methods': 'POST, OPTIONS',
        'Access-Control-Allow-Headers': 'Content-Type, Authorization',
        'Access-Control-Max-Age': '3600',
        'Access-Control-Allow-Credentials': 'true'
    }

def get_bucket_name(source=None):
    """Determine which bucket to use based on source."""
    if source == 'smart-notes':
        return SMART_NOTES_BUCKET
    return DEFAULT_BUCKET

def allowed_file(filename):
    """Check if the file extension is allowed."""
    return '.' in filename and \
           filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def get_content_type(filename):
    """Get content type based on file extension."""
    content_type, _ = mimetypes.guess_type(filename)
    return content_type or 'application/octet-stream'

def generate_signed_url(bucket_name, blob_name, expiration_hours=24):
    """Generate a signed URL for the uploaded file."""
    try:
        bucket = storage_client.bucket(bucket_name)
        blob = bucket.blob(blob_name)
        
        # Generate signed URL valid for specified hours
        expiration = datetime.utcnow() + timedelta(hours=expiration_hours)
        signed_url = blob.generate_signed_url(expiration=expiration, method='GET')
        
        return signed_url
    except Exception as e:
        print(f"Error generating signed URL: {e}")
        return None

@functions_framework.cloud_event
def hello_gcs(cloud_event):
    """Process GCS bucket events and notify the backend."""
    data = cloud_event.data

    bucket = data["bucket"]
    name = data["name"]
    content_type = data.get("contentType", "unknown")
    size = data.get("size", "0")
    
    print(f"Processing file: {name} in bucket: {bucket}")
    
    # Only process actual image files, ignore metadata files
    if not content_type.startswith("image/"):
        print(f"Skipping non-image file: {name} ({content_type})")
        return

    payload = {
        "filename": name,
        "bucket": bucket,
        "contentType": content_type,
        "size": size,
        "eventType": cloud_event.get("type", "unknown")
    }

    endpoint = f"{BACKEND_URL}/api/save-image"

    try:
        print(f"Notifying backend: {endpoint}")
        response = requests.post(endpoint, json=payload, timeout=10)
        response.raise_for_status()
        print(f"Successfully notified backend. Response: {response.status_code}")
    except requests.exceptions.RequestException as e:
        print(f"Error notifying backend: {e}")
    except Exception as e:
        print(f"Unexpected error: {e}")

@functions_framework.http
def upload_image(request):
    """Handle direct HTTP image uploads with drag-and-drop support."""
    
    origin = request.headers.get('Origin')
    cors_headers = get_cors_headers(origin)
    
    # Handle CORS preflight requests
    if request.method == 'OPTIONS':
        return ('', 204, cors_headers)

    # Set CORS headers for actual requests
    headers = {**cors_headers, 'Content-Type': 'application/json'}

    try:
        # Validate request method
        if request.method != 'POST':
            return jsonify({'error': 'Only POST method allowed'}), 405, headers

        # Check if file is present
        if 'file' not in request.files:
            return jsonify({'error': 'No file provided'}), 400, headers

        file = request.files['file']
        
        if file.filename == '':
            return jsonify({'error': 'No file selected'}), 400, headers

        # Validate file type
        if not allowed_file(file.filename):
            return jsonify({
                'error': f'File type not allowed. Supported types: {", ".join(ALLOWED_EXTENSIONS)}'
            }), 400, headers

        # Check file size
        if hasattr(file, 'content_length') and file.content_length > MAX_FILE_SIZE:
            return jsonify({'error': f'File too large. Max size: {MAX_FILE_SIZE // (1024*1024)}MB'}), 400, headers

        # Get upload source to determine bucket
        source = request.form.get('source', 'general')
        bucket_name = get_bucket_name(source)
        
        print(f"Upload source: {source}, Using bucket: {bucket_name}")

        # Generate unique filename
        original_filename = secure_filename(file.filename)
        file_extension = original_filename.rsplit('.', 1)[1].lower()
        unique_filename = f"{uuid.uuid4()}.{file_extension}"
        
        # Determine storage path based on source
        storage_path = f"smart-notes/{unique_filename}" if source == 'smart-notes' else f"images/{unique_filename}"
        
        # Upload to GCS
        bucket = storage_client.bucket(bucket_name)
        blob = bucket.blob(storage_path)
        
        # Set content type
        content_type = get_content_type(original_filename)
        blob.content_type = content_type
        
        # Upload file
        file.seek(0)  # Reset file pointer
        blob.upload_from_file(file, content_type=content_type)
        
        # Generate signed URL (secure alternative to public URL)
        signed_url = generate_signed_url(bucket_name, storage_path)
        
        if not signed_url:
            return jsonify({
                'success': False,
                'error': 'Failed to generate access URL'
            }), 500, headers
        
        # Notify backend
        backend_payload = {
            "filename": unique_filename,
            "originalFilename": original_filename,
            "bucket": bucket_name,
            "contentType": content_type,
            "size": str(blob.size),
            "url": signed_url,
            "storagePath": storage_path,
            "source": source,
            "eventType": "direct_upload"
        }
        
        try:
            backend_response = requests.post(
                f"{BACKEND_URL}/api/save-image", 
                json=backend_payload, 
                timeout=10
            )
            backend_response.raise_for_status()
            print(f"Backend notified successfully: {backend_response.status_code}")
        except Exception as e:
            print(f"Warning: Failed to notify backend: {e}")
            # Continue anyway since the image was uploaded successfully

        return jsonify({
            'success': True,
            'data': {
                'filename': unique_filename,
                'originalFilename': original_filename,
                'url': signed_url,
                'contentType': content_type,
                'size': blob.size,
                'bucket': bucket_name,
                'source': source,
                'storagePath': storage_path
            }
        }), 200, headers

    except Exception as e:
        print(f"Error in upload_image: {e}")
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500, headers

# Entry point for GCS events (existing functionality)
def main(request=None):
    """Main entry point - routes to appropriate handler."""
    if request and hasattr(request, 'method'):
        # This is an HTTP request
        return upload_image(request)
    else:
        # This should not happen in the new setup, but keeping for safety
        return jsonify({'error': 'Invalid request'}), 400 