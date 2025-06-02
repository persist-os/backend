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

def get_prompt_title(path):
    # For app/prompts/folder/filename.txt -> folder_filename
    # For app/prompts/filename.txt -> filename
    parts = path.split(os.sep)
    try:
        idx = parts.index("prompts")
        if len(parts) == idx + 2:
            # Directly under prompts
            return os.path.splitext(parts[-1])[0]
        elif len(parts) > idx + 2:
            folder = parts[idx + 1]
            filename = os.path.splitext(parts[-1])[0]
            return f"{folder}_{filename}"
    except ValueError:
        pass
    return os.path.splitext(os.path.basename(path))[0]

def split_text(text, max_length=2000):
    # Notion API requires each rich_text block to be <= 2000 Unicode code points.
    # This function splits the text safely, never breaking surrogate pairs or multi-byte characters.
    if not text:
        return [""]
    chunks = []
    codepoints = [c for c in text]
    start = 0
    while start < len(codepoints):
        end = start + max_length
        chunk = ''.join(codepoints[start:end])
        chunks.append(chunk)
        start = end
    return chunks

def sync_prompt(file_path):
    with open(file_path, "r") as f:
        content = f.read()

    rel_path = os.path.relpath(file_path)
    tags = get_path_tags(rel_path)
    title = get_prompt_title(rel_path)

    # Check for existing entry
    existing = notion.databases.query(
        database_id=database_id,
        filter={"property": "Prompt Title", "title": {"equals": title}}
    )

    chunks = split_text(content, 2000)
    properties = {
        "Prompt Title": {"title": [{"text": {"content": title}}]},
        "Prompt Content": {"rich_text": [{"text": {"content": chunks[0]}}]},
        "Source Path": {"rich_text": [{"text": {"content": rel_path}}]},
        "Last Updated": {
            "date": {"start": datetime.utcfromtimestamp(os.path.getmtime(file_path)).isoformat()}
        },
    }

    # Always set tags
    if tags:
        properties["Tags"] = {"multi_select": [{"name": tag} for tag in tags]}

    # If there are overflow chunks, add them to Prompt Continued
    if len(chunks) > 1:
        properties["Prompt Continued"] = {"rich_text": [
            {"text": {"content": chunk}} for chunk in chunks[1:]
        ]}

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
