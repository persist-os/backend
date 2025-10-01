"""
Race condition testing helpers.

Provides utilities for testing concurrent operations and race conditions.
"""
import asyncio
import time
from typing import List, Callable, Any, Dict, Optional
from dataclasses import dataclass
from enum import Enum


class RaceOutcome(Enum):
    """Possible outcomes for a race condition test."""
    SUCCESS = "success"
    FAILURE = "failure"
    TIMEOUT = "timeout"
    BLOCKED = "blocked"


@dataclass
class RaceResult:
    """Result from a concurrent operation."""
    task_id: str
    outcome: RaceOutcome
    duration: float
    result: Any = None
    error: Optional[str] = None
    started_at: float = 0
    completed_at: float = 0


class RaceConditionTester:
    """Helper for testing race conditions and concurrent operations."""
    
    def __init__(self):
        self.results: List[RaceResult] = []
        self._task_counter = 0
    
    async def run_concurrent(
        self,
        tasks: List[Callable],
        timeout: Optional[float] = None
    ) -> List[RaceResult]:
        """
        Run multiple tasks concurrently and collect results.
        
        Args:
            tasks: List of async callables to run concurrently
            timeout: Optional timeout for all tasks
            
        Returns:
            List of RaceResult objects
        """
        self.results = []
        
        async def wrapped_task(task_func, task_id):
            """Wrap a task to capture its result."""
            result = RaceResult(
                task_id=task_id,
                outcome=RaceOutcome.SUCCESS,
                duration=0,
                started_at=time.time()
            )
            
            try:
                result.result = await task_func()
                result.outcome = RaceOutcome.SUCCESS
            except asyncio.TimeoutError:
                result.outcome = RaceOutcome.TIMEOUT
                result.error = "Task timed out"
            except Exception as e:
                result.outcome = RaceOutcome.FAILURE
                result.error = str(e)
            finally:
                result.completed_at = time.time()
                result.duration = result.completed_at - result.started_at
                self.results.append(result)
            
            return result
        
        # Create wrapped tasks
        wrapped_tasks = [
            wrapped_task(task, f"task_{i}")
            for i, task in enumerate(tasks)
        ]
        
        # Run all tasks concurrently
        if timeout:
            await asyncio.wait_for(
                asyncio.gather(*wrapped_tasks, return_exceptions=True),
                timeout=timeout
            )
        else:
            await asyncio.gather(*wrapped_tasks, return_exceptions=True)
        
        return self.results
    
    async def run_sequential_rapid(
        self,
        task_factory: Callable,
        count: int,
        delay_between: float = 0.01
    ) -> List[RaceResult]:
        """
        Run tasks sequentially but rapidly (simulates rapid user actions).
        
        Args:
            task_factory: Function that returns a task to run
            count: Number of tasks to run
            delay_between: Delay between starting tasks (seconds)
            
        Returns:
            List of RaceResult objects
        """
        self.results = []
        
        for i in range(count):
            task = task_factory()
            task_id = f"rapid_{i}"
            
            result = RaceResult(
                task_id=task_id,
                outcome=RaceOutcome.SUCCESS,
                duration=0,
                started_at=time.time()
            )
            
            try:
                result.result = await task
                result.outcome = RaceOutcome.SUCCESS
            except Exception as e:
                result.outcome = RaceOutcome.FAILURE
                result.error = str(e)
            finally:
                result.completed_at = time.time()
                result.duration = result.completed_at - result.started_at
                self.results.append(result)
            
            # Small delay before next task
            if i < count - 1:
                await asyncio.sleep(delay_between)
        
        return self.results
    
    async def run_staggered(
        self,
        tasks: List[Callable],
        stagger_delay: float = 0.1
    ) -> List[RaceResult]:
        """
        Run tasks with staggered start times.
        
        Args:
            tasks: List of async callables
            stagger_delay: Delay between starting each task
            
        Returns:
            List of RaceResult objects
        """
        self.results = []
        running_tasks = []
        
        async def start_task_delayed(task_func, task_id, delay):
            """Start a task after a delay."""
            await asyncio.sleep(delay)
            
            result = RaceResult(
                task_id=task_id,
                outcome=RaceOutcome.SUCCESS,
                duration=0,
                started_at=time.time()
            )
            
            try:
                result.result = await task_func()
                result.outcome = RaceOutcome.SUCCESS
            except Exception as e:
                result.outcome = RaceOutcome.FAILURE
                result.error = str(e)
            finally:
                result.completed_at = time.time()
                result.duration = result.completed_at - result.started_at
                self.results.append(result)
            
            return result
        
        # Start tasks with staggered delays
        for i, task in enumerate(tasks):
            delayed_task = start_task_delayed(task, f"stagger_{i}", i * stagger_delay)
            running_tasks.append(delayed_task)
        
        # Wait for all tasks to complete
        await asyncio.gather(*running_tasks, return_exceptions=True)
        
        return self.results
    
    def get_successful_tasks(self) -> List[RaceResult]:
        """Get all tasks that completed successfully."""
        return [r for r in self.results if r.outcome == RaceOutcome.SUCCESS]
    
    def get_failed_tasks(self) -> List[RaceResult]:
        """Get all tasks that failed."""
        return [r for r in self.results if r.outcome == RaceOutcome.FAILURE]
    
    def get_timeout_tasks(self) -> List[RaceResult]:
        """Get all tasks that timed out."""
        return [r for r in self.results if r.outcome == RaceOutcome.TIMEOUT]
    
    def assert_only_one_succeeded(self, error_message: str = "Multiple tasks succeeded"):
        """Assert that exactly one task succeeded."""
        successful = self.get_successful_tasks()
        assert len(successful) == 1, f"{error_message}\nSuccessful tasks: {len(successful)}"
    
    def assert_at_least_one_succeeded(self, error_message: str = "No tasks succeeded"):
        """Assert that at least one task succeeded."""
        successful = self.get_successful_tasks()
        assert len(successful) >= 1, f"{error_message}\nSuccessful tasks: {len(successful)}"
    
    def assert_all_completed(self, error_message: str = "Some tasks did not complete"):
        """Assert that all tasks completed (success or failure, not timeout/blocked)."""
        incomplete = [
            r for r in self.results 
            if r.outcome in [RaceOutcome.TIMEOUT, RaceOutcome.BLOCKED]
        ]
        assert len(incomplete) == 0, f"{error_message}\nIncomplete tasks: {len(incomplete)}"
    
    def get_task_timing_analysis(self) -> Dict[str, Any]:
        """Get timing analysis of all tasks."""
        if not self.results:
            return {"error": "No results to analyze"}
        
        durations = [r.duration for r in self.results]
        
        return {
            "total_tasks": len(self.results),
            "successful": len(self.get_successful_tasks()),
            "failed": len(self.get_failed_tasks()),
            "timed_out": len(self.get_timeout_tasks()),
            "min_duration": min(durations) if durations else 0,
            "max_duration": max(durations) if durations else 0,
            "avg_duration": sum(durations) / len(durations) if durations else 0,
            "total_duration": max([r.completed_at for r in self.results]) - min([r.started_at for r in self.results])
        }
    
    def reset(self):
        """Reset the tester for a new test."""
        self.results = []
        self._task_counter = 0

