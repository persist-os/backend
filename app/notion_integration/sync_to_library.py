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

def get_tags_for_entry(entry):
    """Extract tags from entry, including both parent and child folder names."""
    tags = set()
    
    # Add all path parts as tags
    if entry.get('tags'):
        for part in entry['tags']:
            if part and part.lower() not in ['prompts', 'prompt']:  # Skip common non-tag directory names
                tags.add(part)
    
    # Add the folder name as a tag if it's not already included
    folder_name = entry.get('path', '').split(os.sep)[-1]
    if folder_name and folder_name not in tags:
        tags.add(folder_name)
    
    # Ensure we only return valid Notion tags
    return [{"name": tag} for tag in tags if tag in NOTION_TAGS]

def sync_prompt_to_library(prompt_key, entry):
    # Get the display name (last part of the path)
    display_name = entry.get('path', prompt_key).split(os.sep)[-1]
    
    # Prepare Notion properties
    props = {
        "Prompt Title": {"title": [{"text": {"content": display_name}}]},
        "Source Path": {"rich_text": [{"text": {"content": entry.get('path', prompt_key)}}]},
        "Last Updated": {"date": {"start": datetime.utcnow().isoformat()}},
    }
    
    # Set tags from the entry
    tags = get_tags_for_entry(entry)
    if tags:
        props["Tags"] = {"multi_select": tags}
    
    # Build blocks for body
    if "description" in entry and "instructions" in entry:
        blocks = build_blocks(description=entry["description"], instructions=entry["instructions"])
    elif "content" in entry:
        blocks = build_blocks(content=entry["content"])
    else:
        blocks = build_blocks(content=str(entry))
    
    # Add a subtitle showing the full path for nested entries
    if entry.get('is_nested', False):
        blocks.insert(0, {
            "object": "block",
            "type": "paragraph",
            "paragraph": {
                "rich_text": [{
                    "type": "text",
                    "text": {
                        "content": f"Category: {entry['path']}",
                        "link": None
                    },
                    "annotations": {
                        "color": "gray"
                    }
                }]
            }
        })
    
    # Check for existing page by both Prompt Title and Source Path
    source_path = entry.get('path', '')
    
    # First try to find by Source Path (most reliable)
    existing = notion.databases.query(
        database_id=NOTION_PROMPT_LIBRARY_DATABASE_ID,
        filter={
            "and": [
                {"property": "Source Path", "rich_text": {"equals": source_path}},
                {"property": "Prompt Title", "title": {"equals": display_name}}
            ]
        }
    )
    
    # If not found by both, try just by Source Path
    if not existing["results"] and source_path:
        existing = notion.databases.query(
            database_id=NOTION_PROMPT_LIBRARY_DATABASE_ID,
            filter={"property": "Source Path", "rich_text": {"equals": source_path}}
        )
    
    # If still not found, try just by Prompt Title
    if not existing["results"]:
        existing = notion.databases.query(
            database_id=NOTION_PROMPT_LIBRARY_DATABASE_ID,
            filter={"property": "Prompt Title", "title": {"equals": display_name}}
        )
    
    if existing["results"]:
        # If multiple matches found, use the first one
        page_id = existing["results"][0]["id"]
        remove_all_children(page_id)
        notion.blocks.children.append(page_id, children=blocks)
        notion.pages.update(page_id=page_id, properties=props)
        print(f"[sync_to_library] Updated Notion page '{display_name}' (ID: {page_id})")
    else:
        # Create new page if no existing match found
        new_page = notion.pages.create(
            parent={"database_id": NOTION_PROMPT_LIBRARY_DATABASE_ID},
            properties=props,
            children=blocks
        )
        print(f"[sync_to_library] Created new Notion page for '{display_name}' (ID: {new_page['id']})")

def main():
    prompts = parse_prompts()
    for prompt_key, entry in prompts.items():
        try:
            sync_prompt_to_library(prompt_key, entry)
        except Exception as e:
            print(f"[sync_to_library] Error syncing {prompt_key}: {str(e)}")

if __name__ == "__main__":
    main()
