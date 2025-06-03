from typing import List, Optional, Union
from datetime import datetime, date
from .notion_base import notion, NOTION_AGENT_PROPOSAL_DATABASE_ID

# Helper to format multi-select property
# Assumes input is a list of option names
def format_multi_select(option_names: List[str]):
    return [{"name": name} for name in option_names]

# Helper to format rich_text
# Accepts plain string
def format_rich_text(text: str):
    return [{"type": "text", "text": {"content": text}}] if text else []

# Helper to format date
# Accepts date or datetime or ISO string
def format_date(dt: Union[str, date, datetime]):
    if isinstance(dt, (date, datetime)):
        return {"start": dt.isoformat()}
    elif isinstance(dt, str):
        return {"start": dt}
    return None

# Main function to submit a proposal
def submit_agent_proposal(
    title: str,
    justification: Optional[str] = None,
    name: Optional[str] = None,
    target_users: Optional[List[str]] = None,
    use_cases: Optional[str] = None,
    description: Optional[str] = None,
    status: Optional[str] = None,  # Should be one of the allowed status options
    instructions: Optional[str] = None,
    submission_date: Optional[Union[str, date, datetime]] = None,
):
    properties = {
        "Title": {"title": [{"type": "text", "text": {"content": title}}]},
    }
    if justification:
        properties["Justification"] = {"rich_text": format_rich_text(justification)}
    if name:
        # Store the name as rich_text since Notion 'Name' property is now treated as text
        properties["Name"] = {"rich_text": format_rich_text(name)}
    if target_users:
        properties["Target Users"] = {"multi_select": format_multi_select(target_users)}
    if use_cases:
        properties["Use Cases"] = {"rich_text": format_rich_text(use_cases)}
    if description:
        properties["Description"] = {"rich_text": format_rich_text(description)}
    if status:
        properties["Status"] = {"status": {"name": status}}
    if instructions:
        properties["Instructions"] = {"rich_text": format_rich_text(instructions)}
    if submission_date:
        properties["Submission Date"] = {"date": format_date(submission_date)}

    return notion.pages.create(
        parent={"database_id": NOTION_AGENT_PROPOSAL_DATABASE_ID},
        properties=properties
    )

# Example usage (remove or comment out in production):
# submit_agent_proposal(
#     title="My Agent Proposal",
#     justification="This agent will help ...",
#     name="John Doe",
#     target_users=["Business Professionals", "Developers"],
#     use_cases="Automate content creation.",
#     description="An agent that ...",
#     status="Draft",
#     instructions="Please review.",
#     submission_date=datetime.now(),
# )
