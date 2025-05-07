import os
import json

def load_comments_from_file(file_path: str):
    """Load comments from a JSON file."""
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        # Support both {"comments": [...]} and {"data": [...]} keys
        return data.get("comments") or data.get("data") or []
    except FileNotFoundError:
        print(f"Error: File not found at {file_path}")
        return []
    except json.JSONDecodeError:
        print(f"Error: Invalid JSON format in {file_path}")
        return []