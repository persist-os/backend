"""
Ambient Insights Module

This module provides ambient insights generation functionality through both
the original single-agent approach and the new multi-agent team system.
"""

from .ambient_insights_agent import generate_insights
from .agents import connection_agent, reminder_agent, trend_agent, gap_agent
from .insight_team import InsightTeam, generate_insights_with_team
from .tools import CONVEX_TOOLS

__all__ = [
    'generate_insights', 
    'connection_agent', 'reminder_agent', 'trend_agent', 'gap_agent',
    'InsightTeam', 'generate_insights_with_team',
    'CONVEX_TOOLS'
]
