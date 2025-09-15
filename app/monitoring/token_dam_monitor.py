"""Simple token dam monitoring system using Convex"""
import asyncio
from datetime import datetime
from app.convex_toolkit.api.base import call_convex_api

async def track_dam_trigger(conversation_id: str, tokens_processed: int):
    """Track dam trigger events and token processing via Convex"""
    await call_convex_api("tokenDamMutations:updateUsageStatistics", "POST", {
        "userId": "system", "tokensUsed": tokens_processed, "messagesProcessed": 1, "conversationId": conversation_id
    })

async def get_dam_statistics() -> dict:
    """Get current dam usage statistics from Convex"""
    response = await call_convex_api("tokenDamQueries:getTokenUsageStats", "GET", {"userId": "system"})
    if response.get("success") and response.get("data"):
        stats = response["data"].get("summary", {})
        return {"total_triggers": stats.get("totalMessagesAcrossPeriods", 0), "avg_tokens_processed": round(stats.get("totalTokensAcrossPeriods", 0) / max(stats.get("totalMessagesAcrossPeriods", 1), 1), 2), "avg_efficiency": round(stats.get("averageUsagePercentage", 0), 2)}
    return {"total_triggers": 0, "avg_tokens_processed": 0, "avg_efficiency": 0}

async def log_processing_efficiency(before_tokens: int, after_tokens: int):
    """Log token processing efficiency ratio to Convex processing history"""
    if before_tokens > 0:
        efficiency = (before_tokens - after_tokens) / before_tokens * 100
        await call_convex_api("tokenDamMutations:updateUsageStatistics", "POST", {
            "userId": "system", "tokensUsed": after_tokens, "messagesProcessed": 1, "conversationId": "efficiency_monitor"
        })
