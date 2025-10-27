"""
🧬 Fitness Calculator - Natural Selection Evolution System

Calculates fitness scores for entities using existing context usage logs.
This enables natural selection without requiring additional LLM calls.

The beautiful truth: We already have all the data we need for fitness calculation:
- Usage frequency from context usage logs
- Relevance scores from context grading
- Engagement scores from user interactions

This eliminates the need for expensive LLM-based fitness evaluation.
"""

import logging
from typing import List, Dict, Any, Optional
from datetime import datetime, timedelta

logger = logging.getLogger(__name__)


class FitnessCalculator:
    """
    Calculate fitness scores for entities using existing context usage data.
    
    This class leverages the rich context usage logs to calculate fitness scores
    without requiring additional LLM calls. It uses:
    - Usage frequency (how often entity is used)
    - Relevance scores (from context grading)
    - Engagement scores (from user interactions)
    """
    
    def __init__(self):
        """Initialize fitness calculator."""
        pass
    
    async def calculate_crystal_fitness(
        self, 
        user_id: str, 
        crystal_ids: List[str],
        time_window_days: int = 7
    ) -> List[float]:
        """
        Calculate fitness scores for crystals using context usage logs.
        
        Args:
            user_id: User identifier
            crystal_ids: List of crystal IDs to evaluate
            time_window_days: Number of days to look back for usage data
            
        Returns:
            List of fitness scores (0.0 to 1.0) for each crystal
        """
        try:
            # Get usage data from Convex
            usage_logs = await self._get_context_usage_logs(user_id, time_window_days)
            
            fitness_scores = []
            for crystal_id in crystal_ids:
                fitness = await self._calculate_single_crystal_fitness(
                    crystal_id, usage_logs
                )
                fitness_scores.append(fitness)
            
            logger.info(f"[FITNESS_CALCULATOR] Calculated fitness for {len(crystal_ids)} crystals")
            return fitness_scores
            
        except Exception as e:
            logger.error(f"[FITNESS_CALCULATOR] Failed to calculate crystal fitness: {e}")
            # Return neutral fitness scores on error
            return [0.5] * len(crystal_ids)
    
    async def calculate_stardust_fitness(
        self, 
        user_id: str, 
        stardust_ids: List[str],
        time_window_days: int = 7
    ) -> List[float]:
        """
        Calculate fitness scores for stardust using context usage logs.
        
        Args:
            user_id: User identifier
            stardust_ids: List of stardust IDs to evaluate
            time_window_days: Number of days to look back for usage data
            
        Returns:
            List of fitness scores (0.0 to 1.0) for each stardust
        """
        try:
            # Get usage data from Convex
            usage_logs = await self._get_context_usage_logs(user_id, time_window_days)
            
            fitness_scores = []
            for stardust_id in stardust_ids:
                fitness = await self._calculate_single_stardust_fitness(
                    stardust_id, usage_logs
                )
                fitness_scores.append(fitness)
            
            logger.info(f"[FITNESS_CALCULATOR] Calculated fitness for {len(stardust_ids)} stardust")
            return fitness_scores
            
        except Exception as e:
            logger.error(f"[FITNESS_CALCULATOR] Failed to calculate stardust fitness: {e}")
            # Return neutral fitness scores on error
            return [0.5] * len(stardust_ids)
    
    async def _calculate_single_crystal_fitness(
        self, 
        crystal_id: str, 
        usage_logs: List[Dict[str, Any]]
    ) -> float:
        """
        Calculate fitness for a single crystal using usage logs.
        
        Crystal fitness is based on:
        - Usage frequency (40% weight) - how often used
        - Relevance score (30% weight) - context grading score
        - Engagement score (30% weight) - user satisfaction
        
        Args:
            crystal_id: Crystal ID to evaluate
            usage_logs: List of context usage logs
            
        Returns:
            Fitness score between 0.0 and 1.0
        """
        # Find all usage logs that used this crystal
        crystal_usage_logs = []
        for log in usage_logs:
            for item in log.get("contextItemsUsed", []):
                if item.get("id") == crystal_id and item.get("type") == "crystal":
                    crystal_usage_logs.append(log)
                    break
        
        if not crystal_usage_logs:
            return 0.1  # Very low fitness if never used
        
        # Calculate usage frequency (40% weight)
        total_logs = len(usage_logs)
        usage_frequency = len(crystal_usage_logs) / max(total_logs, 1)
        
        # Calculate average relevance score (30% weight)
        relevance_scores = []
        for log in crystal_usage_logs:
            for item in log.get("contextItemsUsed", []):
                if item.get("id") == crystal_id and item.get("relevanceScore"):
                    relevance_scores.append(item["relevanceScore"])
        
        avg_relevance = sum(relevance_scores) / len(relevance_scores) if relevance_scores else 0.5
        
        # Calculate average engagement score (30% weight)
        engagement_scores = [
            log.get("engagementScore", 0.5) 
            for log in crystal_usage_logs 
            if log.get("engagementScore") is not None
        ]
        avg_engagement = sum(engagement_scores) / len(engagement_scores) if engagement_scores else 0.5
        
        # Weighted fitness score
        fitness = (
            usage_frequency * 0.4 +
            avg_relevance * 0.3 +
            avg_engagement * 0.3
        )
        
        # Ensure fitness is between 0.0 and 1.0
        return max(0.0, min(1.0, fitness))
    
    async def _calculate_single_stardust_fitness(
        self, 
        stardust_id: str, 
        usage_logs: List[Dict[str, Any]]
    ) -> float:
        """
        Calculate fitness for a single stardust using usage logs.
        
        Stardust fitness is based on:
        - Usage frequency (50% weight) - how often used
        - Promotion readiness (50% weight) - readiness to become crystal
        
        Args:
            stardust_id: Stardust ID to evaluate
            usage_logs: List of context usage logs
            
        Returns:
            Fitness score between 0.0 and 1.0
        """
        # Find all usage logs that used this stardust
        stardust_usage_logs = []
        for log in usage_logs:
            for item in log.get("contextItemsUsed", []):
                if item.get("id") == stardust_id and item.get("type") == "stardust":
                    stardust_usage_logs.append(log)
                    break
        
        if not stardust_usage_logs:
            return 0.1  # Very low fitness if never used
        
        # Calculate usage frequency (50% weight)
        total_logs = len(usage_logs)
        usage_frequency = len(stardust_usage_logs) / max(total_logs, 1)
        
        # Calculate promotion readiness (50% weight)
        # This is based on relevance scores and engagement
        relevance_scores = []
        engagement_scores = []
        
        for log in stardust_usage_logs:
            for item in log.get("contextItemsUsed", []):
                if item.get("id") == stardust_id:
                    if item.get("relevanceScore"):
                        relevance_scores.append(item["relevanceScore"])
                    if log.get("engagementScore"):
                        engagement_scores.append(log["engagementScore"])
        
        avg_relevance = sum(relevance_scores) / len(relevance_scores) if relevance_scores else 0.5
        avg_engagement = sum(engagement_scores) / len(engagement_scores) if engagement_scores else 0.5
        
        # Promotion readiness is combination of relevance and engagement
        promotion_readiness = (avg_relevance + avg_engagement) / 2
        
        # Weighted fitness score
        fitness = (
            usage_frequency * 0.5 +
            promotion_readiness * 0.5
        )
        
        # Ensure fitness is between 0.0 and 1.0
        return max(0.0, min(1.0, fitness))
    
    async def _get_context_usage_logs(
        self, 
        user_id: str, 
        time_window_days: int
    ) -> List[Dict[str, Any]]:
        """
        Get context usage logs for user within time window.
        
        Args:
            user_id: User identifier
            time_window_days: Number of days to look back
            
        Returns:
            List of context usage logs
        """
        try:
            from app.convex_toolkit.api.context_usage_convex import get_context_usage_logs
            
            # Calculate timestamp for time window
            cutoff_time = int((datetime.now() - timedelta(days=time_window_days)).timestamp() * 1000)
            
            # Use the new toolkit function
            response = await get_context_usage_logs(
                user_id=user_id,
                start_time=cutoff_time,
                limit=1000  # Large limit to get all logs in time window
            )
            
            if response.success and response.data:
                return response.data
            else:
                logger.warning(f"[FITNESS_CALCULATOR] Failed to get usage logs: {response.error}")
                return []
                
        except Exception as e:
            logger.error(f"[FITNESS_CALCULATOR] Error getting usage logs: {e}")
            return []
