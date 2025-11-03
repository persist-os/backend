"""
Execution Handlers

Import all handlers to register them with factory.
"""

from app.execution.handlers.project_handler import ProjectHandler
from app.execution.handlers.widget_handler import WidgetHandler
from app.execution.handlers.assignment_handler import AssignmentHandler

__all__ = [
    "ProjectHandler",
    "WidgetHandler",
    "AssignmentHandler"
]

