"""
Prompt loading utilities for the Smart Note agent.

Loads required prompt templates from disk for agent initialization. Raises if any required prompt is missing.
"""
from app.utility.util_functions import load_prompt
from typing import Dict

PROMPT_DIR = "smart_note_gemini"
REQUIRED_PROMPTS = ["description", "instructions"]

def load_smart_note_prompts() -> Dict[str, str]:
    """
    Loads the description and instruction prompt templates for the Smart Note agent from disk.

    Returns:
        Dict[str, str]: Dictionary mapping prompt names to their string contents.

    Raises:
        FileNotFoundError: If any required prompt file is missing.

    All required prompts are loaded from the PROMPT_DIR directory. If any prompt is missing, an exception is raised.
    """
    prompts = {}
    for prompt_name in REQUIRED_PROMPTS:
        prompt_path_id = f"{PROMPT_DIR}/{prompt_name}"
        prompts[prompt_name] = load_prompt(prompt_path_id)
    return prompts
