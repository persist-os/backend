"""
ChatGPT Import Executor

Imports ChatGPT conversation data (streaming, no GCS storage).
"""

import logging
from typing import Dict, Any

from app.background_jobs.executors import register_executor
from app.background_jobs.types.job_types import JobType

logger = logging.getLogger(__name__)


@register_executor(JobType.CHATGPT_IMPORT)
async def execute_chatgpt_import(user_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    """
    Execute ChatGPT import (streaming version).
    
    Delegates to the dedicated chatgpt_import_executor module.
    """
    from app.background_jobs.chatgpt_import_executor import execute_chatgpt_import as _execute
    
    return await _execute(user_id, payload)

