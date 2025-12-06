"""
Link Metadata API Endpoints

Pattern: PT:1 (Full-Stack API), L:II (API Integration)
Fetches Open Graph metadata for URLs (CORS-safe proxy)
"""

import logging
from fastapi import APIRouter, Request, HTTPException, Query
from typing import Optional
import aiohttp
from bs4 import BeautifulSoup

from app.auth.auth_service import auth_service

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/links", tags=["Link Metadata"])


@router.get("/metadata")
async def get_link_metadata(
    http_request: Request,
    url: str = Query(..., description="URL to fetch metadata for")
):
    """
    Fetch Open Graph metadata for a URL.
    
    Pattern: L:II (API Integration - auth via request, no userId in body)
    
    Args:
        url: URL to fetch metadata for
        http_request: FastAPI Request object (for auth)
    
    Returns:
        JSON with title, description, image, url
    """
    # Auth check (L:II)
    if http_request:
        auth_result = await auth_service.authenticate_request(http_request)
        if not auth_result:
            raise HTTPException(status_code=401, detail="Unauthorized")
    
    # Validate URL
    if not url.startswith(('http://', 'https://')):
        raise HTTPException(status_code=400, detail="Invalid URL format")
    
    try:
        # Fetch URL with timeout
        timeout = aiohttp.ClientTimeout(total=10)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.get(url, headers={
                'User-Agent': 'Mozilla/5.0 (compatible; HeyContext/1.0; +https://heycontext.com)'
            }) as response:
                if response.status != 200:
                    raise HTTPException(
                        status_code=response.status,
                        detail=f"Failed to fetch URL: {response.status}"
                    )
                
                html = await response.text()
                
                # Parse HTML for Open Graph tags
                soup = BeautifulSoup(html, 'html.parser')
                
                # Extract Open Graph metadata
                og_title = soup.find('meta', property='og:title')
                og_description = soup.find('meta', property='og:description')
                og_image = soup.find('meta', property='og:image')
                og_url = soup.find('meta', property='og:url')
                
                # Fallback to standard meta tags
                title_tag = soup.find('title')
                meta_description = soup.find('meta', attrs={'name': 'description'})
                
                # Build response
                metadata = {
                    'url': url,
                    'title': (
                        og_title.get('content') if og_title else
                        title_tag.text.strip() if title_tag else
                        url
                    ),
                    'description': (
                        og_description.get('content') if og_description else
                        meta_description.get('content') if meta_description else
                        None
                    ),
                    'image': og_image.get('content') if og_image else None,
                }
                
                # Resolve relative image URLs
                if metadata['image'] and not metadata['image'].startswith(('http://', 'https://')):
                    from urllib.parse import urljoin
                    metadata['image'] = urljoin(url, metadata['image'])
                
                return metadata
                
    except aiohttp.ClientError as e:
        logger.error(f"[LinkMetadata] Client error fetching {url}: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to fetch URL: {str(e)}")
    except Exception as e:
        logger.error(f"[LinkMetadata] Error fetching metadata for {url}: {e}")
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")

