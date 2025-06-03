import os
import glob
from notion_client import Client
from dotenv import load_dotenv
from datetime import datetime
import sys
import os

# Robust import logic for both script and module execution
try:
    from .notion_base import notion, NOTION_PROMPT_LIBRARY_DATABASE_ID
    from ..prompts.prompt_parser import parse_prompts
except (ImportError, SystemError):
    # If running as a script (e.g., via GitHub Actions), patch sys.path for absolute imports
    sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '../..')))
    from app.notion_integration.notion_base import notion, NOTION_PROMPT_LIBRARY_DATABASE_ID
    from app.prompts.prompt_parser import parse_prompts

PROMPTS_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "prompts")

# Get all valid tag names from the database schema
NOTION_TAGS = {
    'Summarization', 'YouTube', 'Persona', 'RAG', 'Writing', 'Research', 'Programming', 'Creativity',
    'instagram_analysis', 'instagram_user', 'smart_note_gemini', 'smart_note', 'youtube', 'gmail', 'chat',
    'smart_notes_ideas', 'instagram_comments', 'instagram_media', 'instagram_activity', 'instagram_posts'
}

def get_last_modified(path):
    return datetime.utcfromtimestamp(os.path.getmtime(path)).isoformat()

def get_folder_name(path):
    # For app/prompts/folder/filename.txt -> folder
    parts = path.split(os.sep)
    try:
        idx = parts.index("prompts")
        if len(parts) > idx + 2:
            return parts[idx + 1]
        elif len(parts) == idx + 2:
            return os.path.splitext(parts[-1])[0]
    except ValueError:
        pass
    return os.path.splitext(os.path.basename(path))[0]

def split_text_for_notion(text, max_len=2000):
    # Split text into chunks <= max_len (Notion API limit)
    return [text[i:i+max_len] for i in range(0, len(text), max_len)]

def build_blocks(description=None, instructions=None, content=None):
    blocks = []
    # Description Section
    if description:
        blocks.append({
            "object": "block",
            "type": "heading_1",
            "heading_1": {"rich_text": [{"type": "text", "text": {"content": "Description"}}]}
        })
        for chunk in split_text_for_notion(description):
            blocks.append({
                "object": "block",
                "type": "paragraph",
                "paragraph": {"rich_text": [{"type": "text", "text": {"content": chunk}}]}
            })
        blocks.append({"object": "block", "type": "divider", "divider": {}})
    # Instructions Section
    if instructions:
        blocks.append({
            "object": "block",
            "type": "heading_1",
            "heading_1": {"rich_text": [{"type": "text", "text": {"content": "Instructions"}}]}
        })
        for chunk in split_text_for_notion(instructions):
            blocks.append({
                "object": "block",
                "type": "paragraph",
                "paragraph": {"rich_text": [{"type": "text", "text": {"content": chunk}}]}
            })
        blocks.append({"object": "block", "type": "divider", "divider": {}})
    # Single content (for root .txt files)
    if content:
        blocks.append({
            "object": "block",
            "type": "heading_1",
            "heading_1": {"rich_text": [{"type": "text", "text": {"content": "Prompt Content"}}]}
        })
        for chunk in split_text_for_notion(content):
            blocks.append({
                "object": "block",
                "type": "paragraph",
                "paragraph": {"rich_text": [{"type": "text", "text": {"content": chunk}}]}
            })
    return blocks

def remove_all_children(page_id):
    # Remove all children blocks from a Notion page (for update/replace)
    children = notion.blocks.children.list(page_id).get('results', [])
    for child in children:
        notion.blocks.delete(child['id'])

def sync_prompt_to_library(folder_name, entry, rel_path, last_mod):
    # Prepare Notion properties
    props = {
        "Prompt Title": {"title": [{"text": {"content": folder_name}}]},
        "Prompt Content": {"rich_text": []},
        "Prompt Continued": {"rich_text": []},
        "Source Path": {"rich_text": [{"text": {"content": rel_path}}]},
        "Last Updated": {"date": {"start": last_mod}},
    }
    # Set tags if matching
    if folder_name in NOTION_TAGS:
        props["Tags"] = {"multi_select": [{"name": folder_name}]}
    # Build blocks for body
    if isinstance(entry, dict) and "description" in entry and "instructions" in entry:
        blocks = build_blocks(description=entry["description"], instructions=entry["instructions"])
    elif isinstance(entry, dict) and "content" in entry:
        blocks = build_blocks(content=entry["content"])
    else:
        blocks = build_blocks(content=str(entry))
    # Check for existing page
    existing = notion.databases.query(
        database_id=NOTION_PROMPT_LIBRARY_DATABASE_ID,
        filter={"property": "Prompt Title", "title": {"equals": folder_name}}
    )
    if existing["results"]:
        page_id = existing["results"][0]["id"]
        remove_all_children(page_id)
        notion.blocks.children.append(page_id, children=blocks)
        notion.pages.update(page_id=page_id, properties=props)
        print(f"[sync_to_library] Updated Notion page for {folder_name}")
    else:
        notion.pages.create(
            parent={"database_id": NOTION_PROMPT_LIBRARY_DATABASE_ID},
            properties=props,
            children=blocks
        )
        print(f"[sync_to_library] Created Notion page for {folder_name}")

def main():
    prompts = parse_prompts()
    for folder_name, entry in prompts.items():
        # Figure out rel_path and last_mod for Source Path/Last Updated
        if "description" in entry and "instructions" in entry:
            rel_path = os.path.join(folder_name, "description.txt")
            last_mod = get_last_modified(os.path.join(PROMPTS_DIR, rel_path))
        elif "content" in entry:
            rel_path = os.path.join(folder_name + ".txt")
            last_mod = get_last_modified(os.path.join(PROMPTS_DIR, rel_path))
        else:
            rel_path = folder_name
            last_mod = datetime.utcnow().isoformat()
        sync_prompt_to_library(folder_name, entry, rel_path, last_mod)

if __name__ == "__main__":
    main()
