from app.notion_integration.notion_base import (
    notion,
    NOTION_PROMPT_FEEDBACK_DATABASE_ID,
    NOTION_PROMPT_LIBRARY_DATABASE_ID,
)

# Notion property keys for Prompt Feedback
FEEDBACK_PROPERTIES = {
    "Name": "title",  # Notion's 'title' property
    "Prompt Title": "gYyx",
    "Feedback": "m|aM",
    "Model Output": "G?b=",
    "Rating": "?%3E%7D%7C",  # select
}

# Notion property key for Prompt Library title
LIBRARY_PROMPT_TITLE_PROP = "title"

def prompt_exists_in_library(prompt_title: str) -> bool:
    """Check if a prompt with the given title exists in the Prompt Library table."""
    response = notion.databases.query(
        database_id=NOTION_PROMPT_LIBRARY_DATABASE_ID,
        filter={
            "property": "Prompt Title",
            "title": {"equals": prompt_title},
        },
        page_size=1,
    )
    return bool(response.get("results"))

def submit_feedback(
    prompt_title: str = None,
    feedback: str = None,
    model_output: str = None,
    rating: str = None,
    name: str = None,  # Required for both feedback and edit requests
    # Edit request arguments:
    request_title: str = None,
    old_prompt: str = None,
    new_prompt: str = None,
    description_changes: str = None,
    instruction_changes: str = None,
    edited_by: str = None,
) -> dict:
    """
    Submit feedback or edit request to the respective Notion tables.
    Ensures the prompt exists in the Prompt Library table by title.
    Args:
        prompt_title: The title of the prompt (must match library)
        request_title: Title for the edit request
        old_prompt: Old prompt text
        new_prompt: New prompt text
        description_changes: Description changes text
        instruction_changes: Instruction changes text
        edited_by: Name of the editor
        name: Name for the feedback entry (required for both feedback and edit requests)
        feedback: Feedback text (feedback only)
        model_output: Model output text (feedback only)
        rating: Rating (feedback only)
    Returns:
        The created Notion page object, or error dict if prompt not found.
    """
    import logging
    logger = logging.getLogger("submit_feedback")
    logger.info(f"submit_feedback called with: prompt_title={prompt_title}, feedback={feedback}, model_output={model_output}, rating={rating}, name={name}")
    print(f"[DEBUG] submit_feedback called with: prompt_title={prompt_title}, feedback={feedback}, model_output={model_output}, rating={rating}, name={name}")

    # If all edit request arguments are provided, submit to Prompt Edit Requests DB
    if all([request_title, prompt_title, old_prompt, new_prompt, description_changes, instruction_changes, edited_by, name]):
        try:
            justification_md = f"""
## Old Prompt\n{old_prompt}\n\n## New Prompt\n{new_prompt}\n\n## Description Changes\n{description_changes}\n\n## Instruction Changes\n{instruction_changes}\n"""
            properties = {
                'title': [{"text": {"content": request_title}}],
                'J<Jk': [{"text": {"content": prompt_title}}],  # Prompt Title
                'Sg|z': [{"text": {"content": justification_md}}],  # Justification
                '%60qLv': [{"text": {"content": edited_by}}],  # Edited By
                '^Ev}': {"name": "Pending"},  # Status
                'wM:AD': False,  # Synced
                'Name': [{"text": {"content": name}}],
            }
            notion_properties = {
                'Request Title': {"title": properties['title']},
                'Prompt Title': {"rich_text": properties['J<Jk']},
                'Justification': {"rich_text": properties['Sg|z']},
                'Edited By': {"rich_text": properties['%60qLv']},
                'Status': {"select": properties['^Ev}']},
                'Synced': {"checkbox": properties['wM:AD']},
                'Name': {"rich_text": properties['Name']},
            }
            logger.info(f"Prepared Notion properties for edit request: {notion_properties}")
            print(f"[DEBUG] Prepared Notion properties for edit request: {notion_properties}")
            result = notion.pages.create(
                parent={"database_id": "20758668c71f80d2b786e7bb510ce0dd"},
                properties=notion_properties,
            )
            logger.info(f"Notion create result: {result}")
            print(f"[DEBUG] Notion create result: {result}")
            return {"ok": True, "result": result}
        except Exception as e:
            logger.error(f"Exception during Notion edit request submission: {e}")
            print(f"[DEBUG] Exception during Notion edit request submission: {e}")
            return {"ok": False, "error": str(e)}

    # Otherwise, fallback to legacy feedback logic
    if prompt_title and name and feedback and model_output and rating:
        if not prompt_exists_in_library(prompt_title):
            logger.error(f"Prompt '{prompt_title}' not found in library.")
            print(f"[DEBUG] Prompt '{prompt_title}' not found in library.")
            return {"ok": False, "error": f"Prompt '{prompt_title}' not found in library."}
        try:
            properties = {
                FEEDBACK_PROPERTIES["Name"]: [{"text": {"content": name}}],
                FEEDBACK_PROPERTIES["Prompt Title"]: [{"text": {"content": prompt_title}}],
                FEEDBACK_PROPERTIES["Feedback"]: [{"text": {"content": feedback}}],
                FEEDBACK_PROPERTIES["Model Output"]: [{"text": {"content": model_output}}],
                FEEDBACK_PROPERTIES["Rating"]: {"name": rating},
            }
            notion_properties = {
                "Name": {"title": properties[FEEDBACK_PROPERTIES["Name"]]},
                "Prompt Title": {"rich_text": properties[FEEDBACK_PROPERTIES["Prompt Title"]]},
                "Feedback": {"rich_text": properties[FEEDBACK_PROPERTIES["Feedback"]]},
                "Model Output": {"rich_text": properties[FEEDBACK_PROPERTIES["Model Output"]]},
                "Rating": {"select": properties[FEEDBACK_PROPERTIES["Rating"]]},
            }
            logger.info(f"Prepared Notion properties: {notion_properties}")
            print(f"[DEBUG] Prepared Notion properties: {notion_properties}")
            result = notion.pages.create(
                parent={"database_id": NOTION_PROMPT_FEEDBACK_DATABASE_ID},
                properties=notion_properties,
            )
            logger.info(f"Notion create result: {result}")
            print(f"[DEBUG] Notion create result: {result}")
            return {"ok": True, "result": result}
        except Exception as e:
            logger.error(f"Exception during Notion feedback submission: {e}")
            print(f"[DEBUG] Exception during Notion feedback submission: {e}")
            return {"ok": False, "error": str(e)}

    return {"ok": False, "error": "Insufficient arguments for either feedback or edit request."}

# Example usage:
# response = submit_feedback(
#     prompt_title="instagram_activity_instructions",
#     feedback="Great prompt, very clear!",
#     model_output="Sample model output...",
#     rating="⭐⭐⭐⭐⭐ 5 - Excellent",
#     name="User123",
# )
# print(response)
