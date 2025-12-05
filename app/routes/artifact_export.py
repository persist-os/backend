"""
Artifact Export API Endpoints

Pattern: PT:1 (Full-Stack API), L:II (API Integration)
"""

import logging
from fastapi import APIRouter, Request, HTTPException, Response
from fastapi.responses import Response as FastAPIResponse

from app.auth.auth_service import auth_service
from app.models.artifact_export_models import ArtifactExportRequest
from app.services.artifact_export_service import get_artifact_export_service

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/artifacts", tags=["Artifact Export"])


@router.post("/export")
async def export_artifact(
    request_body: ArtifactExportRequest,
    http_request: Request
):
    """
    Export artifact in specified format.
    
    Pattern: L:II (API Integration - auth via request, no userId in body)
    
    Args:
        request_body: Export request (artifact_id, format)
        http_request: FastAPI request (for auth)
        
    Returns:
        File download response with appropriate headers
    """
    try:
        # Authenticate request (L:II)
        auth_result = await auth_service.authenticate_request(http_request)
        user_id = auth_result.get("user_id") if isinstance(auth_result, dict) else str(auth_result)
        
        # Get export service
        export_service = get_artifact_export_service()
        
        # Export artifact
        try:
            file_content = await export_service.export_artifact(
                artifact_id=request_body.artifact_id,
                user_id=user_id,
                format=request_body.format
            )
        except FileNotFoundError as e:
            raise HTTPException(status_code=404, detail=str(e))
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))
        
        # Determine content type and filename
        content_type_map = {
            "pdf": "application/pdf",
            "csv": "text/csv",
            "json": "application/json",
            "markdown": "text/markdown",
            "excel": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            "eml": "message/rfc822",
        }
        
        content_type = content_type_map.get(request_body.format, "application/octet-stream")
        filename = f"artifact_{request_body.artifact_id}.{request_body.format}"
        
        # Return file download
        return Response(
            content=file_content,
            media_type=content_type,
            headers={
                "Content-Disposition": f"attachment; filename={filename}",
                "Cache-Control": "no-cache",
            }
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[ArtifactExport] Export failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Export failed: {str(e)}")

