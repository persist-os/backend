import os
from typing import Dict, Any

PROMPTS_DIR = os.path.dirname(os.path.abspath(__file__))

def parse_prompts() -> Dict[str, Any]:
    prompts = {}
    for root, dirs, files in os.walk(PROMPTS_DIR):
        rel_root = os.path.relpath(root, PROMPTS_DIR)
        # Handle subfolders (agent types)
        if rel_root != ".":
            prompt_type = rel_root.replace(os.sep, "_")
            # Only include agent types with both description.txt and instructions.txt
            if "description.txt" in files and "instructions.txt" in files:
                with open(os.path.join(root, "description.txt"), "r") as f:
                    description = f.read().strip()
                with open(os.path.join(root, "instructions.txt"), "r") as f:
                    instructions = f.read().strip()
                prompts[prompt_type] = {
                    "description": description,
                    "instructions": instructions
                }
        else:
            # Handle root-level .txt files
            for fname in files:
                if fname.endswith(".txt"):
                    key = fname.replace(".txt", "")
                    with open(os.path.join(root, fname), "r") as f:
                        prompts[key] = {"content": f.read().strip()}
    return prompts
