import os
from typing import Dict, Any

PROMPTS_DIR = os.path.dirname(os.path.abspath(__file__))

def parse_prompts() -> Dict[str, Any]:
    prompts = {}
    for root, dirs, files in os.walk(PROMPTS_DIR):
        rel_root = os.path.relpath(root, PROMPTS_DIR)
        
        # Skip the root directory itself
        if rel_root == ".":
            # Handle root-level .txt files
            for fname in files:
                if fname.endswith(".txt") and fname not in ["description.txt", "instructions.txt"]:
                    key = fname.replace(".txt", "")
                    with open(os.path.join(root, fname), "r") as f:
                        prompts[key] = {
                            "content": f.read().strip(),
                            "path": rel_root,
                            "is_nested": False
                        }
            continue
            
        # Handle nested prompt directories (e.g., smart_note_team/content_remix)
        parts = rel_root.split(os.sep)
        is_nested = len(parts) > 1
        
        # Only process directories with both description.txt and instructions.txt
        if "description.txt" in files and "instructions.txt" in files:
            with open(os.path.join(root, "description.txt"), "r") as f:
                description = f.read().strip()
            with open(os.path.join(root, "instructions.txt"), "r") as f:
                instructions = f.read().strip()
                
            # Create a unique key that includes the full path
            prompt_key = rel_root.replace(os.sep, "_")
            
            prompts[prompt_key] = {
                "description": description,
                "instructions": instructions,
                "path": rel_root,
                "is_nested": is_nested,
                "tags": parts  # Store path parts for tag generation
            }
    
    return prompts
