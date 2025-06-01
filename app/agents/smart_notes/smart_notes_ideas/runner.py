from app.agents.smart_notes_ideas.agent import idea_agent

async def run_idea_agent(context: dict) -> list:
    """
    Run the Smart Note Ideas Agent with a structured context.
    """
    notes_summary = context.get("notes_summary", "")
    analyses_summary = context.get("analyses_summary", "")
    platform = context.get("platform", "general")
    prompt = (
        f"Platform: {platform}\n"
        f"User's raw notes:\n{notes_summary}\n\n"
        f"Previous analyses:\n{analyses_summary}\n\n"
    )
    result = await idea_agent.arun(prompt)
    if isinstance(result, str):
        ideas = [i.strip("-• ") for i in result.split("\n") if i.strip()]
        return ideas
    return result
