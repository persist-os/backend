import os
from app.utility import load_prompt
from typing import List, Dict

def load_prompts(prompt_names: List[str], prompt_dir: str) -> Dict[str, str]:
    """
    Loads prompts from the specified directory.

    Args:
        prompt_names (List[str]): A list of prompt names to load.
        prompt_dir (str): The directory to load the prompts from.

    Returns:
        Dict[str, str]: A dictionary of loaded prompts.

    Raises:
        FileNotFoundError: If any of the prompt files are not found.
    """
    prompts = {}
    for prompt_name in prompt_names:
        try:
            prompts[prompt_name] = load_prompt(f"{prompt_dir}/{prompt_name}")
        except FileNotFoundError as e:
            print(f"Error: Required prompt file '{prompt_name}' not found in /app/prompts/{prompt_dir}/")
            raise
    return prompts

def load_instagram_prompts():
    """Load the required prompts for the Instagram agent."""
    comments_prompts = {}
    user_prompts = {}
    media_prompts = {}
    post_prompts = {}
    activity_prompts = {}

    try:
        comments_prompts["description"] = load_prompt(f"instagram_comments/description")
        comments_prompts["instructions"] = load_prompt(f"instagram_comments/instructions")
    except FileNotFoundError:
        pass

    try:
        user_prompts["description"] = load_prompt(f"instagram_user/description")
        user_prompts["instructions"] = load_prompt(f"instagram_user/instructions")
    except FileNotFoundError:
        pass

    try:
        media_prompts["description"] = load_prompt(f"instagram_media/description")
        media_prompts["instructions"] = load_prompt(f"instagram_media/instructions")
    except FileNotFoundError:
        pass

    try:
        post_prompts["description"] = load_prompt(f"instagram_posts/description")
        post_prompts["instructions"] = load_prompt(f"instagram_posts/instructions")
    except FileNotFoundError:
        pass

    try:
        activity_prompts["description"] = load_prompt(f"instagram_activity/description")
        activity_prompts["instructions"] = load_prompt(f"instagram_activity/instructions")
    except FileNotFoundError:
        pass

    return comments_prompts, user_prompts, media_prompts, post_prompts, activity_prompts