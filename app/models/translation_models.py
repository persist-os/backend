from pydantic import BaseModel, Field
from typing import List, Optional

# Language name mapping
LANGUAGE_NAMES = {
    "ko": "Korean",
    "ja": "Japanese",
    "zh": "Chinese (Simplified)",
    "zh-TW": "Chinese (Traditional)",
    "es": "Spanish",
    "fr": "French",
    "de": "German",
    "it": "Italian",
    "pt": "Portuguese",
    "ru": "Russian",
    "ar": "Arabic",
    "hi": "Hindi",
    "th": "Thai",
    "vi": "Vietnamese",
    "id": "Indonesian",
    "tr": "Turkish",
    "pl": "Polish",
    "nl": "Dutch",
    "sv": "Swedish",
    "no": "Norwegian",
    "da": "Danish",
    "fi": "Finnish",
    "cs": "Czech",
    "hu": "Hungarian",
    "ro": "Romanian",
    "uk": "Ukrainian",
    "el": "Greek",
    "he": "Hebrew",
    "fa": "Persian",
    "bn": "Bengali",
    "ta": "Tamil",
    "te": "Telugu",
    "mr": "Marathi",
    "ur": "Urdu",
    "ms": "Malay",
    "fil": "Filipino",
}


class TranslateRequest(BaseModel):
    """Request to translate a single text"""
    sourceText: str = Field(..., min_length=1, max_length=5000)
    sourceLang: str = Field(default="en", description="ISO 639-1 language code")
    targetLang: str = Field(..., description="ISO 639-1 language code")
    context: Optional[str] = Field(None, description="Optional context for better translation")


class BatchTranslateRequest(BaseModel):
    """Request to translate multiple texts"""
    texts: List[str] = Field(..., min_items=1, max_items=50)
    sourceLang: str = Field(default="en")
    targetLang: str = Field(...)
    context: Optional[str] = None


class TranslateResponse(BaseModel):
    """Response for single translation"""
    success: bool
    translatedText: Optional[str] = None
    sourceLang: Optional[str] = None
    targetLang: Optional[str] = None
    method: Optional[str] = None
    error: Optional[str] = None


class BatchTranslateResponse(BaseModel):
    """Response for batch translation"""
    success: bool
    translations: Optional[List[str]] = None
    sourceLang: Optional[str] = None
    targetLang: Optional[str] = None
    method: Optional[str] = None
    error: Optional[str] = None


class LanguageInfo(BaseModel):
    """Language information"""
    code: str
    name: str


class LanguagesResponse(BaseModel):
    """Response for supported languages"""
    success: bool
    languages: List[LanguageInfo]
    total: int


class DetectLanguageRequest(BaseModel):
    """Request to detect language"""
    text: str = Field(..., min_length=1)


class DetectLanguageResponse(BaseModel):
    """Response for language detection"""
    success: bool
    languageCode: Optional[str] = None
    languageName: Optional[str] = None
    error: Optional[str] = None

