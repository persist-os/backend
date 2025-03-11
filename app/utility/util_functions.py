import os
import json
from datetime import datetime
from typing import Any, Dict, List, Optional, Union
from pathlib import Path

# --- File Operations ---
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
        with open(prompt_path, "r") as f:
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
def safe_operation(operation: callable, *args, default_value: Any = None, **kwargs) -> Any:
    """
    Safely execute an operation with error handling.

    Args:
        operation: Function to execute
        *args: Positional arguments for the operation
        default_value: Value to return if operation fails
        **kwargs: Keyword arguments for the operation

    Returns:
        Result of the operation or default_value if it fails
    """
    try:
        return operation(*args, **kwargs)
    except Exception as e:
        print(f"Error in operation {operation.__name__}: {e}")
        return default_value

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

def transform_creator_data(response_str: str) -> Optional[Dict[str, Any]]:
    """
    Transform Convex API response into user info format.

    Args:
        response_str: Raw response string from Convex API

    Returns:
        Dict containing transformed user info or None if transformation fails
    """
    try:
        if response_str.startswith("Error:"):
            print(f"Warning: Could not get user info: {response_str}")
            return None

        raw_data = safe_operation(json.loads, response_str, default_value=None)
        if not raw_data or not raw_data.get("success") or not raw_data.get("data"):
            print("Warning: Could not parse user info JSON or missing required data")
            return None

        creator_data = raw_data["data"]
        user_info = {
            "id": creator_data.get("_id"),
            "name": creator_data.get("name"),
            "email": creator_data.get("email"),
            "is_active": creator_data.get("isActive", True),
            "created_at": creator_data.get("createdAt"),
            "updated_at": creator_data.get("updatedAt"),
            "social_accounts": [
                {
                    "platform": account.get("platform"),
                    "username": account.get("username"),
                    "metadata": account.get("metadata", {})
                }
                for account in creator_data.get("socialAccounts", [])
            ]
        }
        print("Successfully transformed creator data to user info format")
        return user_info
    except Exception as e:
        print(f"Error transforming creator data: {str(e)}")
        return None
