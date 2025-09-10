"""
Ambient Insight Agents

Direct Agent instances for ambient insights following the Smart Notes pattern.
Creates all four specialized agents (Connection, Reminder, Trend, Gap) with
Convex tools integration.
"""

from app.agents.ambient_insights.agent_factory import create_ambient_insight_agent

# 1. Connection Agent - Finds semantic connections and relationships
connection_agent = create_ambient_insight_agent(
    name="Connection Insight Agent",
    prompt_path="ambient_insights/agents/connection"
)

# 2. Reminder Agent - Identifies forgotten or neglected content
reminder_agent = create_ambient_insight_agent(
    name="Reminder Insight Agent", 
    prompt_path="ambient_insights/agents/reminder"
)

# 3. Trend Agent - Identifies patterns and emerging trends
trend_agent = create_ambient_insight_agent(
    name="Trend Insight Agent",
    prompt_path="ambient_insights/agents/trend"
)

# 4. Gap Agent - Finds missing connections and opportunities
gap_agent = create_ambient_insight_agent(
    name="Gap Insight Agent",
    prompt_path="ambient_insights/agents/gap"
)
