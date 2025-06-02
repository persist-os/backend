import os
import glob
from notion_client import Client
from datetime import datetime

notion = Client(auth=os.environ["NOTION_TOKEN"])
database_id = os.environ["NOTION_DATABASE_ID"]

def get_path_tags(path):
    # Always return a list of tags.
    # For app/prompts/filename.txt, tag is filename (no extension)
    # For app/prompts/folder/filename.txt, tag is folder name
    parts = path.split(os.sep)
    try:
        idx = parts.index("prompts")
        # If file is directly under prompts
        if len(parts) == idx + 2:
            filename = os.path.splitext(parts[-1])[0]
            return [filename]
        # If file is in a subfolder
        elif len(parts) > idx + 2:
            return [parts[idx + 1]]
    except ValueError:
        pass
    return []

def split_text(text, max_length=2000):
    # Always split at max_length, never over
    if not text:
        return [""]
    return [text[i:i+max_length] for i in range(0, len(text), max_length)]

def sync_prompt(file_path):
    with open(file_path, "r") as f:
        content = f.read()

    filename = os.path.basename(file_path)
    title = os.path.splitext(filename)[0]
    rel_path = os.path.relpath(file_path)

    tags = get_path_tags(rel_path)
    use_case = ", ".join(tags) if tags else ""

    # Check for existing entry
    existing = notion.databases.query(
        database_id=database_id,
        filter={"property": "Prompt Title", "title": {"equals": title}}
    )

    properties = {
        "Prompt Title": {"title": [{"text": {"content": title}}]},
        "Prompt Content": {"rich_text": [{"text": {"content": chunk}} for chunk in split_text(content, 2000)]},
        "Source Path": {"rich_text": [{"text": {"content": rel_path}}]},
        "Last Updated": {
            "date": {"start": datetime.utcfromtimestamp(os.path.getmtime(file_path)).isoformat()}
        },
        "Use Case": {"rich_text": [{"text": {"content": use_case}}]},
    }

    # Always set tags
    if tags:
        properties["Tags"] = {"multi_select": [{"name": tag} for tag in tags]}

    if existing["results"]:
        # Overwrite all properties for the existing page
        notion.pages.update(
            page_id=existing["results"][0]["id"],
            properties=properties
        )
    else:
        notion.pages.create(
            parent={"database_id": database_id},
            properties=properties
        )

# Match .txt files anywhere under app/prompts
for path in glob.glob("app/prompts/**/*.txt", recursive=True):
    sync_prompt(path)
