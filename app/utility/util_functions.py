import os
import json
import time
from datetime import datetime
from typing import Any, Dict, List, Optional, Union
from pathlib import Path


# --- File Operations ---

def load_prompts(type: str):
    """Load the required prompts for the agent."""
    required_prompts = ['description', 'instructions']
    prompts = {}
    for prompt_name in required_prompts:
        try:
            prompts[prompt_name] = load_prompt(f"{type}/{prompt_name}")
            print(f"Loaded prompt: {prompt_name}")
        except FileNotFoundError as e:
            print(f"Error: Required prompt file '{prompt_name}' not found")
            raise
    return prompts


def load_prompt(filename: str) -> str:
    """
    Load a prompt file from the prompts directory using an absolute path.

    Args:
        filename (str): Name of the prompt file without .txt extension

    Returns:
        str: The contents of the prompt file
    """
    current_dir = os.path.dirname(os.path.abspath(__file__))
    app_dir = os.path.dirname(current_dir)  # Go up one level to app directory
    prompt_path = os.path.join(app_dir, "prompts", f"{filename}.txt")
    try:
        with open(prompt_path, "r", encoding="utf-8") as f:
            return f.read().strip()
    except FileNotFoundError:
        print(f"Error: Prompt file not found: {prompt_path}")
        raise

def safe_json_load(file_path: Union[str, Path]) -> Dict[str, Any]:
    """
    Safely load a JSON file with error handling.

    Args:
        file_path: Path to the JSON file

    Returns:
        Dict containing the JSON data
    """
    try:
        with open(file_path, 'r') as f:
            return json.load(f)
    except json.JSONDecodeError as e:
        print(f"Error: Failed to decode JSON from {file_path}: {e}")
        raise
    except FileNotFoundError:
        print(f"Error: JSON file not found: {file_path}")
        raise

def safe_json_save(data: Dict[str, Any], file_path: Union[str, Path]) -> None:
    """
    Safely save data to a JSON file with error handling.

    Args:
        data: Dictionary to save
        file_path: Path where to save the JSON file
    """
    try:
        with open(file_path, 'w') as f:
            json.dump(data, f, indent=2)
    except Exception as e:
        print(f"Error: Failed to save JSON to {file_path}: {e}")
        raise

# --- Data Validation ---
def validate_required_fields(data: Dict[str, Any], required_fields: List[str]) -> bool:
    """
    Validate that all required fields are present in a dictionary.

    Args:
        data: Dictionary to validate
        required_fields: List of required field names

    Returns:
        bool: True if all required fields are present
    """
    missing_fields = [field for field in required_fields if field not in data]
    if missing_fields:
        print(f"Warning: Missing required fields: {missing_fields}")
        return False
    return True

# --- Error Handling ---
def safe_operation(func, *args, **kwargs):
    try:
        print(f"Executing: {func.__name__} with args: {args} and kwargs: {kwargs}")
        return func(*args, **kwargs)
    except Exception as e:
        print(f"Error in safe_operation for {func.__name__}: {e}")
        return None  # Ensure it does NOT retry infinitely


# --- Date/Time Utilities ---
def get_timestamp(format_str: str = "%Y-%m-%d_%H-%M-%S") -> str:
    """
    Get current timestamp in specified format.

    Args:
        format_str: DateTime format string

    Returns:
        Formatted timestamp string
    """
    return datetime.now().strftime(format_str)

def parse_datetime(date_str: str, format_str: str = "%Y-%m-%d %H:%M:%S") -> Optional[datetime]:
    """
    Safely parse a datetime string.

    Args:
        date_str: Date string to parse
        format_str: Expected datetime format

    Returns:
        datetime object or None if parsing fails
    """
    try:
        return datetime.strptime(date_str, format_str)
    except ValueError as e:
        print(f"Error parsing datetime {date_str}: {e}")
        return None


def standardize_timestamp(timestamp: Union[int, float, str, Any]) -> float:
    """
    Standardize timestamp to Unix timestamp in seconds for consistent storage.
    
    This is the single source of truth for timestamp normalization across the service.
    All timestamps in PersonaTrace objects and metadata use seconds format.
    
    Handles:
    - Unix timestamps in seconds (typical range)
    - Unix timestamps in milliseconds (> 1700000000000)
    - ISO string timestamps
    - Invalid timestamps (fallback to current time)
    
    Args:
        timestamp: Raw timestamp in various formats
        
    Returns:
        float: Unix timestamp in seconds (normalized format)
    """
    try:
        if isinstance(timestamp, (int, float)):
            # Check if timestamp is in milliseconds (> year 2024 in seconds would be > 1,700,000,000)
            if timestamp > 1700000000000:
                # Timestamp is in milliseconds, convert to seconds
                return float(timestamp / 1000)
            else:
                # Assume timestamp is already in seconds
                return float(timestamp)
        elif isinstance(timestamp, str):
            # Handle ISO string timestamps
            dt_obj = datetime.fromisoformat(timestamp.replace('Z', '+00:00'))
            return dt_obj.timestamp()
        else:
            # Fallback for unexpected types
            print(f"[TimestampUtils] Warning: Unexpected timestamp type {type(timestamp)}: {timestamp}")
            return time.time()
            
    except (ValueError, OSError, TypeError) as e:
        print(f"[TimestampUtils] Warning: Invalid timestamp {timestamp}: {e}")
        return time.time()

def transform_creator_data(response: Union[str, Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """Transform Convex API response into user info format."""
    try:
        # Handle string input
        if isinstance(response, str):
            response = json.loads(response)
            
        # Extract data field from response
        if isinstance(response, dict) and "data" in response:
            response = response["data"]
            
        return response
    except Exception as e:
        print(f"Error transforming creator data: {str(e)}")
        return None

def extract_agent_output(result):
    """
    Robustly extract the main content from an agent.run response, handling RunResponse, .output, .content, or fallback to str.
    Mirrors PlaygroundAgentWrapper logic.
    """
    try:
        from agno.run.response import RunResponse
    except ImportError:
        RunResponse = None

    if RunResponse and isinstance(result, RunResponse):
        return getattr(result, 'content', getattr(result, 'output', str(result)))
    if hasattr(result, 'output'):
        return result.output
    if hasattr(result, 'content'):
        return result.content
    return str(result)