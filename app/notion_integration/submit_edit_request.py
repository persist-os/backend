import os
from app.notion_integration.notion_base import notion, NOTION_PROMPT_EDIT_REQUEST_DATABASE_ID

# Notion property keys for the Prompt Edit Requests database
EDIT_REQUEST_PROPERTIES = {
    "Request Title": "title",  # Notion's 'title' property
    "Prompt Title": "Prompt Title",  # rich_text
    "Justification": "Justification",  # rich_text
    "Status": "Status",  # select
    "Synced": "Synced",  # checkbox
}

def submit_edit_request(
    name: str,
    request_title: str,
    prompt_title: str,
    justification: str,
    old_description: str = None,
    new_description: str = None,
    old_instructions: str = None,
    new_instructions: str = None,
    status: str = "Pending",
    synced: bool = False
):
    """
    Submit an edit request to the Prompt Edit Requests Notion database.
    - name: Name for the edit request entry (Notion Name property)
    - request_title: Short summary/title for the edit request (title property)
    - prompt_title: The title of the prompt being edited (rich_text)
    - justification: The justification for the edit (rich_text)
    - old_description: Previous description (block)
    - new_description: New description (block)
    - old_instructions: Previous instructions (block)
    - new_instructions: New instructions (block)
    - status: One of the allowed status options (default 'Pending')
    - synced: Whether this edit has been synced (default False)
    """
    properties = {
        "Request Title": {"title": [{"text": {"content": request_title}}]},  # Notion title property
        "Name": {"rich_text": [{"text": {"content": name}}]},               # Notion rich_text property
        "Prompt Title": {"rich_text": [{"text": {"content": prompt_title}}]},
        "Justification": {"rich_text": [{"text": {"content": justification}}]},
        "Status": {"select": {"name": status}},
        "Synced": {"checkbox": synced},
    }
    # Children blocks: old and new content, clearly labeled
    children = []

    # Old Description
    if old_description:
        children.append({"object": "block", "type": "heading_2", "heading_2": {"rich_text": [{"type": "text", "text": {"content": "Old Description"}}]}})
        for i in range(0, len(old_description), 2000):
            children.append({
                "object": "block",
                "type": "paragraph",
                "paragraph": {"rich_text": [{"type": "text", "text": {"content": old_description[i:i+2000]}}]}
            })
    # New Description
    if new_description:
        children.append({"object": "block", "type": "heading_2", "heading_2": {"rich_text": [{"type": "text", "text": {"content": "New Description"}}]}})
        for i in range(0, len(new_description), 2000):
            children.append({
                "object": "block",
                "type": "paragraph",
                "paragraph": {"rich_text": [{"type": "text", "text": {"content": new_description[i:i+2000]}}]}
            })
    # Old Instructions
    if old_instructions:
        children.append({"object": "block", "type": "heading_2", "heading_2": {"rich_text": [{"type": "text", "text": {"content": "Old Instructions"}}]}})
        for i in range(0, len(old_instructions), 2000):
            children.append({
                "object": "block",
                "type": "paragraph",
                "paragraph": {"rich_text": [{"type": "text", "text": {"content": old_instructions[i:i+2000]}}]}
            })
    # New Instructions
    if new_instructions:
        children.append({"object": "block", "type": "heading_2", "heading_2": {"rich_text": [{"type": "text", "text": {"content": "New Instructions"}}]}})
        for i in range(0, len(new_instructions), 2000):
            children.append({
                "object": "block",
                "type": "paragraph",
                "paragraph": {"rich_text": [{"type": "text", "text": {"content": new_instructions[i:i+2000]}}]}
            })

    result = notion.pages.create(
        parent={"database_id": NOTION_PROMPT_EDIT_REQUEST_DATABASE_ID},
        properties=properties,
        children=children
    )
    return result
