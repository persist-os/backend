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
    name: str = None,
) -> dict:
    """
    Submit feedback to the Notion Prompt Feedback table.
    Ensures the prompt exists in the Prompt Library table by title.
    Args:
        prompt_title: The title of the prompt (must match library)
        name: Name for the feedback entry (required)
        feedback: Feedback text
        model_output: Model output text
        rating: Rating
    Returns:
        The created Notion page object, or error dict if prompt not found.
    """
    import logging
    logger = logging.getLogger("submit_feedback")
    logger.info(f"submit_feedback called with: prompt_title={prompt_title}, feedback={feedback}, model_output={model_output}, rating={rating}, name={name}")
    print(f"[DEBUG] submit_feedback called with: prompt_title={prompt_title}, feedback={feedback}, model_output={model_output}, rating={rating}, name={name}")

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

    return {"ok": False, "error": "Insufficient arguments for feedback submission."}

# Example usage:
# response = submit_feedback(
#     prompt_title="instagram_activity_instructions",
#     feedback="Great prompt, very clear!",
#     model_output="Sample model output...",
#     rating="⭐⭐⭐⭐⭐ 5 - Excellent",
#     name="User123",
# )
# print(response)
