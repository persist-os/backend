"""
Translation Agent

Provides AI-powered translation using Azure OpenAI via agent factory.
Clean, modular implementation following established patterns.
"""

import logging
from typing import List

from app.agents.agent_factory import create_agent, AgentConfig, ModelProvider
from app.models.translation_models import (
    TranslateRequest,
    TranslateResponse,
    BatchTranslateRequest,
    BatchTranslateResponse,
    DetectLanguageRequest,
    DetectLanguageResponse,
    LANGUAGE_NAMES
)

logger = logging.getLogger(__name__)


def _build_translation_prompt(
    source_text: str,
    source_lang: str,
    target_lang: str,
    context: str = None
) -> str:
    """Build prompt for single translation"""
    source_lang_name = LANGUAGE_NAMES.get(source_lang, source_lang)
    target_lang_name = LANGUAGE_NAMES.get(target_lang, target_lang)
    
    prompt = f"Translate from {source_lang_name} to {target_lang_name}.\n"
    
    if context:
        prompt += f"\nContext: {context}\n"
    
    prompt += f"\nText:\n{source_text}"
    
    return prompt


def _build_batch_translation_prompt(
    texts: List[str],
    source_lang: str,
    target_lang: str,
    context: str = None
) -> str:
    """Build prompt for batch translation"""
    source_lang_name = LANGUAGE_NAMES.get(source_lang, source_lang)
    target_lang_name = LANGUAGE_NAMES.get(target_lang, target_lang)
    
    numbered_texts = "\n".join([f"{i+1}. {text}" for i, text in enumerate(texts)])
    
    prompt = f"Translate from {source_lang_name} to {target_lang_name}.\n"
    prompt += "Return translations in the EXACT same format (numbered list).\n"
    
    if context:
        prompt += f"\nContext: {context}\n"
    
    prompt += f"\nTexts:\n{numbered_texts}"
    
    return prompt


def _build_detection_prompt(text: str) -> str:
    """Build prompt for language detection"""
    return f"Identify the language of this text. Return ONLY the ISO 639-1 language code (e.g., 'en', 'ko', 'ja').\n\nText:\n{text}"


def _parse_batch_response(response_text: str, expected_count: int) -> List[str]:
    """Parse numbered batch translation response"""
    lines = response_text.split('\n')
    translations = []
    
    for line in lines:
        line = line.strip()
        if line and line[0].isdigit():
            # Remove "1. " or "1) " prefix
            line = line.split('.', 1)[-1].split(')', 1)[-1].strip()
        if line:
            translations.append(line)
    
    # Pad if needed (shouldn't happen with good prompts)
    while len(translations) < expected_count:
        translations.append("")
        logger.warning(f"Padded missing translation at index {len(translations)}")
    
    return translations[:expected_count]


async def translate_single(request: TranslateRequest) -> TranslateResponse:
    """
    Translate a single text using Azure OpenAI
    
    Args:
        request: Translation request with source/target languages
        
    Returns:
        Translation response with translated text
    """
    try:
        # Build translation prompt
        prompt = _build_translation_prompt(
            source_text=request.sourceText,
            source_lang=request.sourceLang,
            target_lang=request.targetLang,
            context=request.context
        )
        
        # Create translation agent
        agent_config = AgentConfig(
            agent_type="translation",
            provider=ModelProvider.AZURE,
            # model_id is used as deployment name for AzureOpenAI; fallbacks handled in factory
            debug_mode=False,
            add_datetime_to_context=False
        )
        
        # Debug: Log the agent config before creating agent
        logger.info(f"[TranslationAgent] Creating agent with config:")
        logger.info(f"[TranslationAgent]   agent_type: {agent_config.agent_type}")
        logger.info(f"[TranslationAgent]   provider: {agent_config.provider}")
        logger.info(f"[TranslationAgent]   azure_api_key: {'SET' if agent_config.azure_api_key else 'None'}")
        logger.info(f"[TranslationAgent]   azure_endpoint: {agent_config.azure_endpoint if agent_config.azure_endpoint else 'None'}")
        logger.info(f"[TranslationAgent]   azure_deployment: {agent_config.azure_deployment if agent_config.azure_deployment else 'None'}")
        
        agent = create_agent(
            user_id="translation-service",
            agent_config=agent_config
        )
        
        # Run translation
        response = agent.run(prompt)
        translated_text = response.content.strip()
        
        target_lang_name = LANGUAGE_NAMES.get(request.targetLang, request.targetLang)
        logger.info(f"Translated to {target_lang_name} (length: {len(translated_text)})")
        
        return TranslateResponse(
            success=True,
            translatedText=translated_text,
            sourceLang=request.sourceLang,
            targetLang=request.targetLang,
            method="azure-openai"
        )
        
    except Exception as e:
        logger.error(f"Translation failed: {str(e)}", exc_info=True)
        return TranslateResponse(
            success=False,
            error=f"Translation failed: {str(e)}"
        )


async def translate_batch(request: BatchTranslateRequest) -> BatchTranslateResponse:
    """
    Translate multiple texts in a single request using Azure OpenAI
    
    Args:
        request: Batch translation request with multiple texts
        
    Returns:
        Batch translation response with all translations
    """
    try:
        # Build batch translation prompt
        prompt = _build_batch_translation_prompt(
            texts=request.texts,
            source_lang=request.sourceLang,
            target_lang=request.targetLang,
            context=request.context
        )
        
        # Create translation agent
        agent_config = AgentConfig(
            agent_type="translation",
            provider=ModelProvider.AZURE,
            debug_mode=False,
            add_datetime_to_context=False
        )
        
        agent = create_agent(
            user_id="translation-service",
            agent_config=agent_config
        )
        
        # Run batch translation
        response = agent.run(prompt)
        response_text = response.content.strip()
        
        # Parse numbered response
        translations = _parse_batch_response(response_text, len(request.texts))
        
        target_lang_name = LANGUAGE_NAMES.get(request.targetLang, request.targetLang)
        logger.info(f"Batch translated {len(translations)} texts to {target_lang_name}")
        
        return BatchTranslateResponse(
            success=True,
            translations=translations,
            sourceLang=request.sourceLang,
            targetLang=request.targetLang,
            method="azure-openai-batch"
        )
        
    except Exception as e:
        logger.error(f"Batch translation failed: {str(e)}", exc_info=True)
        return BatchTranslateResponse(
            success=False,
            error=f"Batch translation failed: {str(e)}"
        )


async def detect_language(request: DetectLanguageRequest) -> DetectLanguageResponse:
    """
    Detect the language of given text using Azure OpenAI
    
    Args:
        request: Language detection request with text
        
    Returns:
        Detection response with language code and name
    """
    try:
        # Build detection prompt
        prompt = _build_detection_prompt(request.text)
        
        # Create language detection agent
        agent_config = AgentConfig(
            agent_type="translation",
            provider=ModelProvider.AZURE,
            debug_mode=False,
            add_datetime_to_context=False,
            required_prompts=[],  # No prompts needed for detection
            custom_prompts={
                "description": "A language detection agent that identifies the language of text.",
                "instructions": "Return ONLY the ISO 639-1 language code without any explanation."
            }
        )
        
        agent = create_agent(
            user_id="translation-service",
            agent_config=agent_config
        )
        
        # Run detection
        response = agent.run(prompt)
        detected_code = response.content.strip().lower()
        detected_name = LANGUAGE_NAMES.get(detected_code, "Unknown")
        
        return DetectLanguageResponse(
            success=True,
            languageCode=detected_code,
            languageName=detected_name
        )
        
    except Exception as e:
        logger.error(f"Language detection failed: {str(e)}", exc_info=True)
        return DetectLanguageResponse(
            success=False,
            error=f"Language detection failed: {str(e)}"
        )

