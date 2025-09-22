"""
Timer management utilities for crystal dam.

Simple functions like start_timer, cancel_timer, and has_timer.
"""
import asyncio
import logging
from typing import Dict, Callable, Awaitable

logger = logging.getLogger(__name__)


class TimerManager:
    """Manages timers for user dams."""
    
    def __init__(self):
        self._user_timers: Dict[str, asyncio.Task] = {}
    
    def has_timer(self, user_id: str) -> bool:
        """Check if user has an active timer."""
        return user_id in self._user_timers
    
    def start_timer(
        self, 
        user_id: str, 
        wait_seconds: int, 
        callback: Callable[[str], Awaitable[None]]
    ) -> None:
        """Start a timer for a user if not already running."""
        if not self.has_timer(user_id):
            self._user_timers[user_id] = asyncio.create_task(
                self._timer_process(user_id, wait_seconds, callback)
            )
    
    def cancel_timer(self, user_id: str) -> None:
        """Cancel timer for a user."""
        if user_id in self._user_timers:
            self._user_timers[user_id].cancel()
            self._user_timers.pop(user_id, None)
    
    async def _timer_process(
        self, 
        user_id: str, 
        wait_seconds: int, 
        callback: Callable[[str], Awaitable[None]]
    ) -> None:
        """Handle timer process."""
        try:
            await asyncio.sleep(wait_seconds)
            await callback(user_id)
        except asyncio.CancelledError:
            pass
        finally:
            self._user_timers.pop(user_id, None)
    
    def get_active_count(self) -> int:
        """Get count of active timers."""
        return len(self._user_timers)
