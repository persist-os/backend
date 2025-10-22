"""
Translation API Routes

Provides AI-powered translation for all languages using Azure OpenAI via agent factory.
Translations are cached in Convex for instant reuse.
"""

from fastapi import APIRouter, HTTPException
import logging

from app.models.translation_models import (
    TranslateRequest,
    TranslateResponse,
    BatchTranslateRequest,
    BatchTranslateResponse,
    DetectLanguageRequest,
    DetectLanguageResponse,
    LanguagesResponse,
    LanguageInfo,
    LANGUAGE_NAMES
)
from app.agents.translation import translate_single, translate_batch, detect_language

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/translate", tags=["Translation"])


@router.post("/single", response_model=TranslateResponse)
async def translate_single_route(request: TranslateRequest) -> TranslateResponse:
    """
    Translate a single text using Azure OpenAI
    
    Returns the translated text in the target language.
    Called when Convex cache doesn't have the translation.
    """
    try:
        return await translate_single(request)
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Translation endpoint error: {str(e)}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Translation failed: {str(e)}")


@router.post("/batch", response_model=BatchTranslateResponse)
async def translate_batch_route(request: BatchTranslateRequest) -> BatchTranslateResponse:
    """
    Translate multiple texts in a single request using Azure OpenAI
    
    More efficient for translating entire pages at once.
    Returns translations in the same order as input.
    """
    try:
        return await translate_batch(request)
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Batch translation endpoint error: {str(e)}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Batch translation failed: {str(e)}")


@router.get("/languages", response_model=LanguagesResponse)
async def get_supported_languages() -> LanguagesResponse:
    """
    Get list of all supported languages
    
    Returns language codes and names that can be used for translation.
    """
    languages = [
        LanguageInfo(code=code, name=name)
        for code, name in sorted(LANGUAGE_NAMES.items(), key=lambda x: x[1])
    ]
    
    return LanguagesResponse(
        success=True,
        languages=languages,
        total=len(languages)
    )


@router.post("/detect", response_model=DetectLanguageResponse)
async def detect_language_route(request: DetectLanguageRequest) -> DetectLanguageResponse:
    """
    Detect the language of given text
    
    Uses Azure OpenAI to identify the language.
    Useful for auto-detecting source language.
    """
    try:
        return await detect_language(request)
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Language detection endpoint error: {str(e)}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Language detection failed: {str(e)}")
