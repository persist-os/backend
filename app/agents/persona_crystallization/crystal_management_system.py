"""
Crystal Management System (Refactored)

Orchestrates crystal lifecycle management using modular components:
- Vector-based crystal matching (crystal_matching.py)
- Evolution tracking and merging (crystal_evolution.py)
- Formation system integration for proper tracking
- Crystal cap enforcement and archiving

This system ensures crystals evolve intelligently rather than proliferate endlessly.
"""

import logging
from typing import List, Dict, Optional, Tuple
from datetime import datetime, timedelta

from app.models.crystal_models import Crystal, CrystalShard
from app.convex_toolkit.api.crystal_convex import get_crystals, mutate_crystal_data
from app.convex_toolkit.api.formation_convex import mutate_formation_data, start_formation
from app.utility.id_validation import (
    is_valid_convex_id, validate_convex_id, handle_legacy_id, 
    formation_run_id_validator, ValidationPatterns
)
from .crystal_matching import find_crystal_matches, parse_agent_crystal_recommendation
from .crystal_evolution import evolve_existing_crystal

logger = logging.getLogger(__name__)

class CrystalManagementSystem:
    """Manages crystal lifecycle to prevent endless creation and ensure proper evolution."""
    
    def __init__(self):
        self.max_crystals_per_user = 50  # Cap to prevent explosion
        self.max_crystals_per_dimension = 8  # Dimension-specific cap
        self.similarity_threshold = 0.75  # For crystal matching
        self.evolution_confidence_threshold = 0.1  # When to trigger evolution
        
    async def process_crystal_formation_with_management(
        self, 
        user_id: str, 
        new_crystals: List[Crystal],
        source_shards: List[CrystalShard],
        formation_run_id: Optional[str]
    ) -> Tuple[List[Crystal], Dict[str, any]]:
        """
        Process crystal formation with proper management using vector search and modular components:
        1. Use vector search to find matching crystals
        2. Evolve existing crystals vs create new ones
        3. Track everything in formation system
        4. Enforce caps and maintain quality
        """
        try:
            logger.info(f"🔮 [CRYSTAL MGMT] Processing {len(new_crystals)} crystals for user {user_id} (formation: {formation_run_id})")
            
            # Step 1: Create or get formation run ID
            actual_run_id = await self._ensure_formation_run(user_id, formation_run_id, {
                "crystal_count": len(new_crystals),
                "shard_count": len(source_shards)
            })
            
            # Step 1: Create context query from source shards for better matching
            context_query = self._create_context_query_from_shards(source_shards)
            
            # Step 2: Process each new crystal with vector-based matching
            processed_crystals = []
            stats = {
                "crystals_updated": 0,
                "crystals_created": 0,
                "crystals_merged": 0,
                "crystals_archived": 0,
                "evolution_events": 0,
                "vector_matches_found": 0,
                "agent_recommendations_used": 0,
                "formation_run_id": actual_run_id  # Include the actual formation run ID
            }
            
            for i, new_crystal in enumerate(new_crystals, 1):
                logger.info(f"🔮 [CRYSTAL MGMT] Processing crystal {i}/{len(new_crystals)}: '{new_crystal.name}'")
                
                result = await self._process_single_crystal_with_vector_search(
                    user_id, new_crystal, source_shards, context_query, actual_run_id
                )
                
                if result:
                    processed_crystals.append(result["crystal"])
                    stats[f"crystals_{result['action']}"] += 1
                    if result.get("evolution_event"):
                        stats["evolution_events"] += 1
                    if result.get("vector_match_used"):
                        stats["vector_matches_found"] += 1
                    if result.get("agent_recommendation_used"):
                        stats["agent_recommendations_used"] += 1
                    
                    logger.info(f"✅ [CRYSTAL MGMT] Crystal processed: {result['action'].upper()} '{result['crystal'].name}'")
                else:
                    logger.error(f"❌ [CRYSTAL MGMT] Failed to process crystal '{new_crystal.name}'")
            
            # Step 3: Enforce caps and archive old crystals if needed
            await self._enforce_crystal_caps(user_id, actual_run_id)
            
            # Step 4: Track formation completion
            await self._track_formation_event(user_id, actual_run_id, "crystal_processing_completed", stats)
            
            logger.info(f"✅ [CRYSTAL MGMT] Processed crystals: {stats}")
            return processed_crystals, stats
            
        except Exception as e:
            logger.error(f"❌ [CRYSTAL MGMT] Error processing crystals: {str(e)}")
            # Use the original formation_run_id if actual_run_id creation failed
            run_id_to_use = locals().get('actual_run_id', formation_run_id)
            await self._track_formation_event(user_id, run_id_to_use, "crystal_processing_failed", {
                "error": str(e)
            })
            return [], {"error": str(e)}

    async def _get_existing_crystals(self, user_id: str) -> List[Crystal]:
        """Get all existing crystals for user."""
        try:
            response = await get_crystals(user_id, limit=1000)
            if response.get("success"):
                crystal_data = response.get("data", [])
                crystals = []
                for data in crystal_data:
                    if isinstance(data, dict):
                        crystal = Crystal(**data)
                        # Store the Convex document ID for archiving operations
                        if "_id" in data:
                            crystal._convex_document_id = data["_id"]
                        crystals.append(crystal)
                return crystals
            return []
        except Exception as e:
            logger.error(f"Error fetching existing crystals: {str(e)}")
            return []

    async def _process_single_crystal_with_vector_search(
        self, 
        user_id: str, 
        new_crystal: Crystal, 
        source_shards: List[CrystalShard],
        context_query: str,
        formation_run_id: str
    ) -> Optional[Dict]:
        """
        Process a single crystal using vector search for intelligent matching.
        """
        try:
            # Check for agent recommendation first
            agent_rec = parse_agent_crystal_recommendation(new_crystal)
            agent_recommendation_used = False
            
            if agent_rec and agent_rec.get("action") in ["UPDATE", "MERGE"]:
                logger.info(f"🤖 [CRYSTAL MGMT] Agent recommendation: {agent_rec}")
                # Try to find the specific crystal the agent recommended
                target_crystal = await self._find_crystal_by_id(user_id, agent_rec.get("crystal_id"))
                if target_crystal:
                    evolved_crystal = await evolve_existing_crystal(
                        user_id, target_crystal, new_crystal, source_shards, formation_run_id, "strengthened"
                    )
                    await self._update_crystal_in_database(user_id, evolved_crystal)
                    agent_recommendation_used = True
                    return {
                        "crystal": evolved_crystal,
                        "action": "updated",
                        "evolution_event": True,
                        "vector_match_used": False,
                        "agent_recommendation_used": True
                    }
            
            # Use vector search to find matching crystals
            matches = await find_crystal_matches(user_id, new_crystal, context_query)
            
            if matches:
                # Use the best match
                best_match, match_score, match_reason = matches[0]
                logger.info(f"🎯 [CRYSTAL MGMT] Vector match found: '{best_match.name}' (score: {match_score:.3f}, reason: {match_reason})")
                
                # Evolve the existing crystal
                evolved_crystal = await evolve_existing_crystal(
                    user_id, best_match, new_crystal, source_shards, formation_run_id, "strengthened"
                )
                await self._update_crystal_in_database(user_id, evolved_crystal)
                
                return {
                    "crystal": evolved_crystal,
                    "action": "updated",
                    "evolution_event": True,
                    "vector_match_used": True,
                    "agent_recommendation_used": agent_recommendation_used,
                    "match_score": match_score,
                    "match_reason": match_reason
                }
            else:
                # Create new crystal
                created_crystal = await self._create_new_crystal_with_management(
                    user_id, new_crystal, source_shards, formation_run_id
                )
                await self._save_crystal_to_database(user_id, created_crystal)
                
                return {
                    "crystal": created_crystal,
                    "action": "created",
                    "evolution_event": False,
                    "vector_match_used": False,
                    "agent_recommendation_used": agent_recommendation_used
                }
                
        except Exception as e:
            logger.error(f"Error processing crystal with vector search: {str(e)}")
            return None

    def _create_context_query_from_shards(self, shards: List[CrystalShard]) -> str:
        """Create a context query from source shards for better vector matching."""
        try:
            # Combine shard quotes and sources for context
            context_parts = []
            
            for shard in shards[:5]:  # Use top 5 shards for context
                if hasattr(shard, 'exact_quote') and shard.exact_quote:
                    context_parts.append(shard.exact_quote[:200])  # First 200 chars
                elif hasattr(shard, 'quote') and shard.quote:
                    context_parts.append(shard.quote[:200])  # Fallback for legacy
                if hasattr(shard, 'source') and shard.source:
                    context_parts.append(f"from {shard.source}")
            
            return " ".join(context_parts)
        except Exception as e:
            logger.error(f"Error creating context query: {str(e)}")
            return ""

    async def _ensure_formation_run(self, user_id: str, formation_run_id: Optional[str], initial_data: Dict) -> str:
        """
        Ensure we have a valid Convex formation run ID.
        Creates a new formation run if none provided or if the provided ID is not a valid Convex ID.
        """
        try:
            # If we have a valid Convex ID, use it as-is
            if formation_run_id and is_valid_convex_id(formation_run_id):
                logger.info(f"🔮 [CRYSTAL MGMT] Using existing formation run: {formation_run_id}")
                return formation_run_id
            
            # Create a new formation run with proper Convex ID
            formation_data = {
                "userId": user_id,
                "status": "running",
                "input_shard_count": initial_data.get("shard_count", 0),
                "trigger_type": "manual_trigger",
                "formation_version": "v2.0",
                "started_at": int(datetime.now().timestamp() * 1000),
                # Include additional tracking fields
                "crystal_count": initial_data.get("crystal_count", 0),
            }
            
            response = await start_formation(user_id, formation_data)
            
            if response.success:
                # The response.data contains the new formation run ID (Convex-generated)
                new_run_id = response.data
                logger.info(f"🔮 [CRYSTAL MGMT] Created new formation run: {new_run_id}")
                return new_run_id
            else:
                error_msg = response.error or 'Unknown error'
                logger.error(f"Failed to create formation run: {error_msg}")
                raise Exception(f"Failed to create formation run: {error_msg}")
                
        except Exception as e:
            logger.error(f"Error ensuring formation run: {str(e)}")
            raise Exception(f"Cannot proceed without valid formation run: {str(e)}")

    async def _find_crystal_by_id(self, user_id: str, crystal_id: str) -> Optional[Crystal]:
        """Find a specific crystal by ID."""
        try:
            response = await get_crystals(user_id, limit=1000)
            if response.get("success"):
                crystal_data = response.get("data", [])
                for data in crystal_data:
                    if isinstance(data, dict) and data.get("crystal_id") == crystal_id:
                        return Crystal(**data)
            return None
        except Exception as e:
            logger.error(f"Error finding crystal by ID: {str(e)}")
            return None

    async def _track_formation_event(self, user_id: str, formation_run_id: str, event_type: str, data: Dict):
        """Track events in the formation system."""
        try:
            # Handle case where formation_run_id might be a response dict instead of a string
            if isinstance(formation_run_id, dict):
                if formation_run_id.get("success") and formation_run_id.get("data"):
                    formation_run_id = formation_run_id["data"]
                    logger.debug(f"Extracted formation_run_id from response dict: {formation_run_id}")
                else:
                    logger.warning(f"Invalid formation_run_id dict for tracking event {event_type}: {formation_run_id}")
                    return
            
            # Validate formation_run_id before proceeding
            if not formation_run_id or formation_run_id == "None" or not is_valid_convex_id(formation_run_id):
                logger.warning(f"Invalid formation_run_id for tracking event {event_type}: {formation_run_id}")
                return
            
            # Map data fields to only include fields allowed by the Convex validator
            allowed_fields = {
                "clusters_formed", "completed_at", "crystals_created", "crystals_failed", 
                "duration_ms", "error_message", "formation_version", "input_shard_count", 
                "started_at", "status", "trigger_type", "userId",
                # Additional tracking fields now supported by schema
                "crystal_count", "crystals_updated", "crystals_merged", "crystals_archived",
                "evolution_events", "vector_matches_found", "agent_recommendations_used"
            }
            
            # Build the formation data with only allowed fields
            formation_data = {
                "formation_version": "v2.0",
                "input_shard_count": data.get("shard_count", data.get("input_shard_count", 0)),
                "started_at": int(datetime.now().timestamp() * 1000),
                "status": "running",
                "trigger_type": "manual_trigger",
                "userId": user_id,
            }
            
            # Add only allowed fields from the data
            for key, value in data.items():
                if key in allowed_fields and key not in formation_data:
                    formation_data[key] = value
            
            logger.debug(f"Tracking formation event {event_type} for run {formation_run_id}")
            await mutate_formation_data(
                operation="track_event",
                user_id=user_id,
                runId=formation_run_id,
                data=formation_data
            )
        except Exception as e:
            logger.warning(f"Failed to track formation event {event_type}: {str(e)}")
            # Don't fail the whole operation if tracking fails

    async def _update_crystal_in_database(self, user_id: str, crystal: Crystal):
        """Update crystal in Convex database."""
        try:
            crystal_data = crystal.to_convex_payload()
            crystal_data["userId"] = user_id
            
            # Remove archival fields from regular updates - archival should only happen through _archive_crystal
            crystal_data.pop('archived', None)
            crystal_data.pop('archived_at', None)
            
            response = await mutate_crystal_data(
                table="crystals",
                operation="update",
                crystalId=crystal.crystal_id,
                data={
                    "userId": user_id,
                    "crystal_id": crystal.crystal_id,
                    **crystal_data
                }
            )
            
            if not response.get("success"):
                raise Exception(f"Database update failed: {response.get('error')}")
                
        except Exception as e:
            logger.error(f"Error updating crystal in database: {str(e)}")
            raise

    async def _create_new_crystal_with_management(
        self, 
        user_id: str, 
        new_crystal: Crystal,
        source_shards: List[CrystalShard],
        formation_run_id: str
    ) -> Crystal:
        """
        Create a new crystal with all programmatic fields properly set.
        """
        try:
            logger.info(f"🆕 [CRYSTAL MGMT] Creating new crystal '{new_crystal.name}'")
            
            # Set programmatic fields
            now = int(datetime.now().timestamp() * 1000)
            
            # Generate unique crystal ID
            new_crystal.crystal_id = f"crystal_{user_id}_{now}"
            
            # Shard linkage (CRITICAL)
            new_crystal.shardIds = [s.convex_id for s in source_shards if s.convex_id]
            
            # Evolution tracking - use 'created' for initial creation and include required triggering_shard_id
            triggering_shard_id = next((s.convex_id for s in source_shards if s.convex_id), None)
            if triggering_shard_id:
                new_crystal.evolution_history = [{
                    "timestamp": now,
                    "change_type": "created",  # Use 'created' for initial crystal formation
                    "description": f"Initial crystal formation from {len(source_shards)} shards",
                    "triggering_shard_id": triggering_shard_id  # Required field - use first available shard ID
                }]
            else:
                # If no shard IDs available, don't add evolution history for now
                new_crystal.evolution_history = []
            
            # Usage and observation tracking
            new_crystal.observation_count = len(source_shards)
            new_crystal.usage_count = 1
            new_crystal.usage_frequency = 0.0  # Will be calculated over time
            new_crystal.last_used = now
            new_crystal.last_evolution = now
            
            # Time span calculation
            new_crystal.time_span_days = self._calculate_time_span_from_shards(source_shards)
            
            # Evidence strength
            new_crystal.evidence_strength = self._calculate_evidence_strength_from_shards(source_shards)
            
            # Timestamps
            new_crystal.createdAt = now
            new_crystal.updatedAt = now
            new_crystal.next_review_due = int((datetime.now() + timedelta(days=30)).timestamp() * 1000)
            
            # Relationship fields (initially empty, will be populated by relationship update)
            new_crystal.related_crystals = []
            new_crystal.conflicting_crystals = []
            new_crystal.contradicting_shards = []
            
            # Save to database
            await self._save_crystal_to_database(user_id, new_crystal)
            
            return new_crystal
            
        except Exception as e:
            logger.error(f"Error creating crystal: {str(e)}")
            raise

    def _merge_insights(self, existing: str, new: str) -> str:
        """Intelligently merge core insights."""
        if not existing:
            return new
        if not new:
            return existing
        
        # Simple merge - in production could use LLM for intelligent merging
        if len(new) > len(existing):
            return f"{new} (evolved from: {existing[:100]}...)"
        else:
            return f"{existing} (reinforced by: {new[:100]}...)"

    def _merge_analysis(self, existing: str, new: str) -> str:
        """Intelligently merge detailed analysis."""
        if not existing:
            return new
        if not new:
            return existing
        
        return f"{existing}\n\n--- Updated Analysis ---\n{new}"

    def _calculate_evidence_strength(self, existing_crystal: Crystal, new_shards: List[CrystalShard]) -> str:
        """Calculate evidence strength based on shard count and quality."""
        total_shards = existing_crystal.observation_count + len(new_shards)
        
        if total_shards >= 20:
            return "overwhelming"
        elif total_shards >= 10:
            return "strong"
        elif total_shards >= 5:
            return "moderate"
        else:
            return "weak"

    def _calculate_evidence_strength_from_shards(self, shards: List[CrystalShard]) -> str:
        """Calculate evidence strength for new crystal."""
        shard_count = len(shards)
        
        if shard_count >= 15:
            return "overwhelming"
        elif shard_count >= 8:
            return "strong"
        elif shard_count >= 4:
            return "moderate"
        else:
            return "weak"

    def _calculate_confidence_score(self, existing: Crystal, new: Crystal) -> str:
        """Calculate updated confidence score."""
        # Simple logic - could be more sophisticated
        existing_scores = {"developing": 1, "moderate": 2, "high": 3, "very_high": 4}
        new_scores = {"developing": 1, "moderate": 2, "high": 3, "very_high": 4}
        
        existing_val = existing_scores.get(existing.confidence_score, 1)
        new_val = new_scores.get(new.confidence_score, 1)
        
        # Average and boost slightly for reinforcement
        avg_val = min(4, (existing_val + new_val) / 2 + 0.5)
        
        score_map = {1: "developing", 2: "moderate", 3: "high", 4: "very_high"}
        return score_map[int(avg_val)]

    def _calculate_time_span(self, existing_crystal: Crystal, new_shards: List[CrystalShard]) -> int:
        """Calculate time span covered by crystal evidence."""
        try:
            # Get timestamps from shards
            timestamps = []
            
            # Add existing time span (approximate)
            if existing_crystal.createdAt:
                timestamps.append(existing_crystal.createdAt)
            
            # Add new shard timestamps
            for shard in new_shards:
                if hasattr(shard, 'createdAt') and shard.createdAt:
                    timestamps.append(shard.createdAt)
                elif hasattr(shard, 'extraction_timestamp') and shard.extraction_timestamp:
                    timestamps.append(shard.extraction_timestamp)
            
            if len(timestamps) < 2:
                return existing_crystal.time_span_days or 1
            
            min_time = min(timestamps)
            max_time = max(timestamps)
            
            # Convert to days
            return max(1, int((max_time - min_time) / (1000 * 60 * 60 * 24)))
            
        except Exception as e:
            logger.error(f"Error calculating time span: {str(e)}")
            return existing_crystal.time_span_days or 1

    def _calculate_time_span_from_shards(self, shards: List[CrystalShard]) -> int:
        """Calculate time span for new crystal from shards."""
        try:
            timestamps = []
            
            for shard in shards:
                if hasattr(shard, 'createdAt') and shard.createdAt:
                    timestamps.append(shard.createdAt)
                elif hasattr(shard, 'extraction_timestamp') and shard.extraction_timestamp:
                    timestamps.append(shard.extraction_timestamp)
            
            if len(timestamps) < 2:
                return 1
            
            min_time = min(timestamps)
            max_time = max(timestamps)
            
            return max(1, int((max_time - min_time) / (1000 * 60 * 60 * 24)))
            
        except Exception as e:
            logger.error(f"Error calculating time span from shards: {str(e)}")
            return 1

    async def _enforce_crystal_caps(self, user_id: str, formation_run_id: str):
        """Enforce crystal caps by archiving oldest/weakest crystals."""
        try:
            # Get current crystals
            existing_crystals = await self._get_existing_crystals(user_id)
            
            if len(existing_crystals) <= self.max_crystals_per_user:
                return
            
            logger.info(f"🧹 [CRYSTAL MGMT] Enforcing caps: {len(existing_crystals)} > {self.max_crystals_per_user}")
            
            # Sort by relevance (usage, confidence, recency)
            sorted_crystals = sorted(existing_crystals, key=self._crystal_relevance_score, reverse=True)
            
            # Archive excess crystals
            to_archive = sorted_crystals[self.max_crystals_per_user:]
            
            for crystal in to_archive:
                await self._archive_crystal(user_id, crystal, formation_run_id)
                
        except Exception as e:
            logger.error(f"Error enforcing crystal caps: {str(e)}")

    def _crystal_relevance_score(self, crystal: Crystal) -> float:
        """Calculate relevance score for crystal prioritization."""
        try:
            # Factors: usage frequency, confidence, recency, evidence strength
            usage_score = crystal.usage_frequency or 0.0
            
            confidence_scores = {"developing": 0.25, "moderate": 0.5, "high": 0.75, "very_high": 1.0}
            confidence_score = confidence_scores.get(crystal.confidence_score, 0.25)
            
            evidence_scores = {"weak": 0.25, "moderate": 0.5, "strong": 0.75, "overwhelming": 1.0}
            evidence_score = evidence_scores.get(crystal.evidence_strength, 0.25)
            
            # Recency (more recent = higher score)
            now = datetime.now().timestamp() * 1000
            days_old = (now - (crystal.last_used or crystal.createdAt or now)) / (1000 * 60 * 60 * 24)
            recency_score = max(0.1, 1.0 - (days_old / 365))  # Decay over a year
            
            return (usage_score * 0.3 + confidence_score * 0.3 + evidence_score * 0.2 + recency_score * 0.2)
            
        except Exception as e:
            logger.error(f"Error calculating relevance score: {str(e)}")
            return 0.0

    async def _update_crystal_relationships(self, user_id: str, crystals: List[Crystal]):
        """Update relationships between crystals (related, conflicting)."""
        try:
            logger.info(f"🔗 [CRYSTAL MGMT] Updating relationships for {len(crystals)} crystals")
            
            # This would analyze crystals for relationships
            # For now, placeholder implementation
            
        except Exception as e:
            logger.error(f"Error updating crystal relationships: {str(e)}")

    async def _update_crystal_in_database(self, user_id: str, crystal_id: str, update_data: Dict):
        """Update crystal in Convex database."""
        try:
            response = await mutate_crystal_data(
                table="crystals",
                operation="update",
                crystalId=crystal_id,
                data={
                    "userId": user_id,
                    "crystal_id": crystal_id,
                    **update_data
                }
            )
            
            if not response.get("success"):
                raise Exception(f"Database update failed: {response.get('error')}")
                
        except Exception as e:
            logger.error(f"Error updating crystal in database: {str(e)}")
            raise

    async def _save_crystal_to_database(self, user_id: str, crystal: Crystal):
        """Save new crystal to Convex database."""
        try:
            crystal_data = crystal.to_convex_payload()
            crystal_data["userId"] = user_id
            
            response = await mutate_crystal_data(
                table="crystals",
                operation="create",
                data=crystal_data
            )
            
            if not response.get("success"):
                raise Exception(f"Database save failed: {response.get('error')}")
                
        except Exception as e:
            logger.error(f"Error saving crystal to database: {str(e)}")
            raise

    async def _archive_crystal(self, user_id: str, crystal: Crystal, formation_run_id: str):
        """Archive a crystal (soft delete or move to archive table)."""
        try:
            # Use the Convex document ID if available, otherwise fall back to crystal_id
            crystal_id_to_use = getattr(crystal, '_convex_document_id', crystal.crystal_id)
            
            # Mark as archived and track in formation
            await self._update_crystal_in_database(
                user_id, 
                crystal_id_to_use, 
                {"archived": True, "archived_at": int(datetime.now().timestamp() * 1000)}
            )
            
            # Track archival in formation system
            await self._track_formation_event(user_id, formation_run_id, "crystal_archived", {
                "crystal_id": crystal.crystal_id,
                "crystal_name": crystal.name,
                "reason": "cap_enforcement"
            })
            
        except Exception as e:
            logger.error(f"Error archiving crystal: {str(e)}")


# Global instance
crystal_management_system = CrystalManagementSystem()


# Convenience functions
async def process_crystals_with_management(
    user_id: str, 
    new_crystals: List[Crystal],
    source_shards: List[CrystalShard],
    formation_run_id: Optional[str]
) -> Tuple[List[Crystal], Dict[str, any]]:
    """Process crystals with proper management using vector search and modular components."""
    return await crystal_management_system.process_crystal_formation_with_management(
        user_id, new_crystals, source_shards, formation_run_id
    )
