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
CONCURRENCY_LIMIT = 2  # Max number of concurrent Gemini calls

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

def batch_list(lst, n):
    for i in range(0, len(lst), n):
        yield lst[i:i + n]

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

def _extract_json_array(text: str) -> str:
    """
    Extracts a JSON array from a string that may be wrapped in Markdown code block (```json ... ``` or ``` ... ```).
    Returns the cleaned JSON string.
    """
    match = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", text)
    if match:
        logger.warning("[GMAIL AI FILTER] Gemini response contained a Markdown code block. Stripping for JSON parsing.")
        return match.group(1).strip()
    return text.strip()

def has_minimal_content(email):
    """Only filter out emails that literally have no content worth analyzing."""
    subject = email.get("subject", "").strip()
    body = email.get("body", "").strip()
    snippet = email.get("snippet", "").strip()
    from_addr = email.get("from", "").strip()
    
    # Must have a from address
    if not from_addr:
        return False
    
    # Must have some content to analyze
    if not subject and not body and not snippet:
        return False
    
    return True

async def filter_relevant_gmail_messages_with_gemini(messages: List[Dict], persona: dict = None) -> Set[str]:
    """
    Given a list of Gmail message dicts and an optional persona, returns a set of message IDs marked as relevant by Gemini.
    Persona is injected into the prompt for strict, creator-specific filtering.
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
    relevant_message_ids = set()
    batches = list(batch_list(filtered_messages, 50))

    async def process_batch(batch_msgs, batch_num):
        formatted = format_messages_for_gemini(batch_msgs)
        logger.info(f"[GMAIL AI FILTER][BATCH {batch_num}] Input size: {len(formatted)}")
        logger.info(f"[GMAIL AI FILTER][BATCH {batch_num}] Subjects: {[m['subject'] for m in formatted]}")
        # Concise, creator-focused prompt
        prompt = (
            f"You are an AI assistant for a creator. Only flag emails that are directly actionable, urgent, or represent a unique opportunity for this creator's business, collaborations, or critical personal matters. "
            "Be extremely strict: ignore newsletters, promotions, marketing, sales, generic updates, and anything not requiring a direct, personal response. "
            "Err on the side of marking emails as NOT relevant. Most emails should be marked NOT relevant. "
            f"Creator Persona: {persona_str}\n"
            "Here is a list of emails (as JSON):\n"
            f"{json.dumps([{k: m[k] for k in ('subject','from','snippet','date','id')} for m in formatted], ensure_ascii=False, indent=2)}\n\n"
            "Respond ONLY with a JSON array of booleans, no explanation. Each boolean must correspond to the email at the same index in the input list."
        )
        logger.info(f"[GMAIL AI FILTER][BATCH {batch_num}] Prompt to Gemini (truncated): {prompt[:500]} ...")
        async with semaphore:
            try:
                response = await asyncio.to_thread(agent.run, prompt)
                if hasattr(response, 'text'):
                    response_text = response.text
                elif hasattr(response, 'get_content_as_string'):
                    response_text = response.get_content_as_string()
                else:
                    response_text = str(response)
                logger.info(f"[GMAIL AI FILTER][BATCH {batch_num}] Raw Gemini response: {response_text}")
                cleaned_response = _extract_json_array(response_text)
                logger.info(f"[GMAIL AI FILTER][BATCH {batch_num}] Cleaned Gemini response: {cleaned_response}")
                try:
                    result = json.loads(cleaned_response)
                    logger.info(f"[GMAIL AI FILTER][BATCH {batch_num}] Parsed Gemini result: {result}")
                    batch_relevant_ids = []
                    if isinstance(result, list):
                        for msg, is_relevant in zip(formatted, result):
                            if (isinstance(is_relevant, bool) and is_relevant) or (isinstance(is_relevant, str) and is_relevant.lower() == "true"):
                                batch_relevant_ids.append(msg["id"])
                        logger.info(f"[GMAIL AI FILTER][BATCH {batch_num}] Relevant message IDs for this batch: {batch_relevant_ids}")
                        return batch_relevant_ids
                    else:
                        logger.warning(f"[GMAIL AI FILTER][BATCH {batch_num}] Gemini result is not a list: {type(result)}")
                        return []
                except Exception as e:
                    logger.error(f"[GMAIL AI FILTER][BATCH {batch_num}] Failed to parse Gemini response: {e}. Cleaned response: {cleaned_response}")
                    return []
            except Exception as e:
                logger.error(f"[GMAIL AI FILTER][BATCH {batch_num}] Exception during Gemini call: {e}")
                return []

    # Launch all batch tasks in parallel (with concurrency limit)
    tasks = [process_batch(batch, i+1) for i, batch in enumerate(batches)]
    all_results = await asyncio.gather(*tasks)
    for batch_ids in all_results:
        relevant_message_ids.update(batch_ids)
    logger.info(f"[GMAIL AI FILTER] FINAL relevant message IDs: {sorted(list(relevant_message_ids))}")
    return relevant_message_ids 