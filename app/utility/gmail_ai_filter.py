import json
from typing import List, Dict, Set
from app.agents.gemini_flash_utils import get_gemini_flash_client
from agno.agent import Agent
from agno.models.google import Gemini
from app.config import GOOGLE_PROJECT_ID, GOOGLE_LOCATION
import os
import logging
import re
import asyncio
from app.utility.util_functions import load_prompt

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

PROMPT_TYPE = "gmail"  # Use the prompt type for util_functions
CONCURRENCY_LIMIT = 5  # Max number of concurrent Gemini calls

def load_gmail_prompt(filename: str) -> str:
    """
    Load a Gmail prompt file using util_functions.load_prompt.
    Args:
        filename (str): Name of the prompt file (with or without .txt)
    Returns:
        str: The contents of the prompt file
    """
    # Remove .txt if present
    if filename.endswith(".txt"):
        filename = filename[:-4]
    return load_prompt(f"{PROMPT_TYPE}/{filename}")

def has_minimal_content(message: Dict) -> bool:
    """
    Check if message has minimal content worth analyzing.
    Only filters out completely empty messages.
    """
    subject = message.get("subject", "").strip()
    snippet = message.get("snippet", "").strip()
    body = message.get("body", "").strip()
    from_field = message.get("from", "").strip()
    
    # Only filter if ALL fields are empty
    return bool(subject or snippet or body or from_field)

def format_messages_for_gemini(messages: List[Dict]) -> List[Dict]:
    return [
        {
            "subject": m.get("subject", ""),
            "from": m.get("from", ""),
            "snippet": m.get("snippet", ""),
            "body": m.get("body", ""),
            "date": m.get("date", ""),
            "id": m.get("id", ""),
        }
        for m in messages
    ]

def batch_list(items: List, batch_size: int):
    """
    Split a list into batches of specified size.
    """
    for i in range(0, len(items), batch_size):
        yield items[i:i + batch_size]

def _extract_json_array(response_text: str) -> str:
    """
    Extract JSON array from Gemini response, handling various formats.
    """
    # Remove markdown code blocks if present
    response_text = re.sub(r'```(?:json)?\s*', '', response_text)
    response_text = re.sub(r'```\s*$', '', response_text)
    
    # Find JSON array pattern
    json_pattern = r'\[.*?\]'
    match = re.search(json_pattern, response_text, re.DOTALL)
    
    if match:
        return match.group(0)
    
    # If no array found, try to clean up the response
    cleaned = response_text.strip()
    if cleaned.startswith('[') and cleaned.endswith(']'):
        return cleaned
    
    # Last resort: wrap in array if it looks like comma-separated values
    if ',' in cleaned and not cleaned.startswith('['):
        return f'[{cleaned}]'
    
    return cleaned

async def filter_relevant_gmail_messages_with_gemini(messages: List[Dict], persona: dict = None) -> Dict[str, str]:
    """
    Given a list of Gmail message dicts and an optional persona, returns a dict mapping message IDs to categories.
    Categories: partnership, media, business, community, none
    Persona is injected into the prompt for strict, creator-specific classification.
    Logs all key steps for debugging.
    Optimized to process batches in parallel with a concurrency limit.
    """
    # Only filter out emails with literally no content worth analyzing
    filtered_messages = [m for m in messages if has_minimal_content(m)]
    
    # Load prompt description and instructions using the new loader
    description = load_gmail_prompt("description")
    instructions = load_gmail_prompt("instructions")
    
    client = get_gemini_flash_client()
    agent = Agent(
        model=Gemini(
            id="gemini-2.0-flash",
            vertexai=True,
            project_id=GOOGLE_PROJECT_ID,
            location=GOOGLE_LOCATION,
            client=client
        ),
        instructions=instructions,
        description=description,
        add_datetime_to_instructions=True,
    )
    
    # Persona string for prompt
    persona_str = ""
    if persona:
        if isinstance(persona, dict):
            persona_str = json.dumps(persona, ensure_ascii=False, indent=2)
        else:
            persona_str = str(persona)
    
    semaphore = asyncio.Semaphore(CONCURRENCY_LIMIT)
    message_categories = {}
    batches = list(batch_list(filtered_messages, 30))

    async def process_batch(batch_msgs, batch_num):
        formatted = format_messages_for_gemini(batch_msgs)
        logger.info(f"[GMAIL AI CLASSIFIER][BATCH {batch_num}] Input size: {len(formatted)}")
        logger.info(f"[GMAIL AI CLASSIFIER][BATCH {batch_num}] Subjects: {[m['subject'] for m in formatted]}")
        
        # Updated prompt for category classification
        prompt = (
            f"You are an AI assistant for a creator. Classify each email into one of these categories: "
            "partnership (brand collaborations, sponsorships), media (press, interviews, speaking), "
            "business (consulting, networking), community (fan engagement, creator connections), "
            "or none (newsletters, promotions, automated messages). "
            "Be extremely strict: only classify as partnership/media/business/community if the email is clearly valuable and actionable. "
            "Most emails should be classified as 'none'. "
            f"Creator Persona: {persona_str}\n"
            "Here is a list of emails (as JSON):\n"
            f"{json.dumps([{k: m[k] for k in ('subject','from','snippet','date','id')} for m in formatted], ensure_ascii=False, indent=2)}\n\n"
            "Respond ONLY with a JSON array of category strings, no explanation. Each category must correspond to the email at the same index in the input list. "
            "Valid categories: 'partnership', 'media', 'business', 'community', 'none'"
        )
        
        logger.info(f"[GMAIL AI CLASSIFIER][BATCH {batch_num}] Prompt to Gemini (truncated): {prompt[:500]} ...")
        
        async with semaphore:
            try:
                response = await asyncio.to_thread(agent.run, prompt)
                if hasattr(response, 'text'):
                    response_text = response.text
                elif hasattr(response, 'get_content_as_string'):
                    response_text = response.get_content_as_string()
                else:
                    response_text = str(response)
                
                logger.info(f"[GMAIL AI CLASSIFIER][BATCH {batch_num}] Raw Gemini response: {response_text}")
                
                cleaned_response = _extract_json_array(response_text)
                logger.info(f"[GMAIL AI CLASSIFIER][BATCH {batch_num}] Cleaned Gemini response: {cleaned_response}")
                
                try:
                    result = json.loads(cleaned_response)
                    logger.info(f"[GMAIL AI CLASSIFIER][BATCH {batch_num}] Parsed Gemini result: {result}")
                    
                    batch_categories = {}
                    if isinstance(result, list):
                        for msg, category in zip(formatted, result):
                            if isinstance(category, str) and category in ['partnership', 'media', 'business', 'community', 'none']:
                                batch_categories[msg["id"]] = category
                            else:
                                # Default to 'none' for invalid categories
                                batch_categories[msg["id"]] = 'none'
                                logger.warning(f"[GMAIL AI CLASSIFIER][BATCH {batch_num}] Invalid category '{category}' for message {msg['id']}, defaulting to 'none'")
                        
                        logger.info(f"[GMAIL AI CLASSIFIER][BATCH {batch_num}] Category mapping for this batch: {batch_categories}")
                        return batch_categories
                    else:
                        logger.warning(f"[GMAIL AI CLASSIFIER][BATCH {batch_num}] Gemini result is not a list: {type(result)}")
                        return {}
                        
                except Exception as e:
                    logger.error(f"[GMAIL AI CLASSIFIER][BATCH {batch_num}] Failed to parse Gemini response: {e}. Cleaned response: {cleaned_response}")
                    return {}
                    
            except Exception as e:
                logger.error(f"[GMAIL AI CLASSIFIER][BATCH {batch_num}] Exception during Gemini call: {e}")
                return {}

    # Launch all batch tasks in parallel (with concurrency limit)
    tasks = [process_batch(batch, i+1) for i, batch in enumerate(batches)]
    all_results = await asyncio.gather(*tasks)
    
    for batch_categories in all_results:
        message_categories.update(batch_categories)
    
    logger.info(f"[GMAIL AI CLASSIFIER] FINAL category mapping: {message_categories}")
    
    # Log category breakdown for user transparency
    category_counts = {}
    for category in message_categories.values():
        category_counts[category] = category_counts.get(category, 0) + 1
    
    logger.info(f"[GMAIL AI CLASSIFIER] Category breakdown: {category_counts}")
    
    return message_categories 