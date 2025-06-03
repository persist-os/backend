import os
from app.notion_integration.notion_base import notion, NOTION_PROMPT_EDIT_REQUEST_DATABASE_ID

# Notion property keys for the Prompt Edit Requests database
EDIT_REQUEST_PROPERTIES = {
    "Request Title": "title",  # Notion's 'title' property
    "Prompt Title": "Prompt Title",  # rich_text
    "Edited By": "Edited By",  # rich_text
    "Justification": "Justification",  # rich_text
    "Status": "Status",  # select
    "Synced": "Synced",  # checkbox
}

def submit_edit_request(request_title: str, prompt_title: str, edited_by: str, justification: str, old_prompt: str, new_prompt: str, status: str = "Pending", synced: bool = False):
    """
    Submit an edit request to the Prompt Edit Requests Notion database.
    - request_title: Short summary/title for the edit request (title property)
    - prompt_title: The title of the prompt being edited (rich_text)
    - edited_by: Name or identifier of the editor (rich_text)
    - justification: The justification for the edit (rich_text)
    - old_prompt: The previous prompt content (will be added as a block)
    - new_prompt: The new proposed prompt content (will be added as a block)
    - status: One of the allowed status options (default 'Pending')
    - synced: Whether this edit has been synced (default False)
    """
    properties = {
        EDIT_REQUEST_PROPERTIES["Request Title"]: {"title": [{"text": {"content": request_title}}]},
        EDIT_REQUEST_PROPERTIES["Prompt Title"]: {"rich_text": [{"text": {"content": prompt_title}}]},
        EDIT_REQUEST_PROPERTIES["Edited By"]: {"rich_text": [{"text": {"content": edited_by}}]},
        EDIT_REQUEST_PROPERTIES["Justification"]: {"rich_text": [{"text": {"content": justification}}]},
        EDIT_REQUEST_PROPERTIES["Status"]: {"select": {"name": status}},
        EDIT_REQUEST_PROPERTIES["Synced"]: {"checkbox": synced},
    }
    # Children blocks: old and new prompt content, clearly labeled
    children = [
        {"object": "block", "type": "heading_1", "heading_1": {"rich_text": [{"type": "text", "text": {"content": "Old Prompt"}}]}},
        {"object": "block", "type": "paragraph", "paragraph": {"rich_text": [{"type": "text", "text": {"content": old_prompt[:2000]}}]}},
    ]
    # Split new_prompt if needed
    children.append({"object": "block", "type": "heading_1", "heading_1": {"rich_text": [{"type": "text", "text": {"content": "New Prompt"}}]}})
    # Split new_prompt into ≤2000 char blocks
    for i in range(0, len(new_prompt), 2000):
        children.append({
            "object": "block",
            "type": "paragraph",
            "paragraph": {"rich_text": [{"type": "text", "text": {"content": new_prompt[i:i+2000]}}]}
        })
    result = notion.pages.create(
        parent={"database_id": NOTION_PROMPT_EDIT_REQUEST_DATABASE_ID},
        properties=properties,
        children=children
    )
    return result
