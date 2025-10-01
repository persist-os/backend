"""
Formation simulator for testing crystal formation scenarios.

Provides utilities to simulate formation runs, failures, and edge cases.
"""
import asyncio
import time
import uuid
from typing import List, Dict, Any, Optional
from unittest.mock import AsyncMock, MagicMock, patch

from app.models.crystal_models import CrystalShard, Crystal


class FormationSimulator:
    """Simulates crystal formation scenarios for testing."""
    
    def __init__(self, user_id: str):
        self.user_id = user_id
        self.formation_runs = []
        self.simulated_failures = {}
    
    def generate_run_id(self) -> str:
        """Generate a unique formation run ID."""
        run_id = f"sim_formation_{uuid.uuid4().hex[:12]}"
        self.formation_runs.append({
            "run_id": run_id,
            "started_at": time.time(),
            "status": "pending"
        })
        return run_id
    
    def configure_failure(
        self,
        run_id: str,
        failure_stage: str,
        error_message: str = "Simulated failure"
    ):
        """Configure a formation run to fail at a specific stage."""
        self.simulated_failures[run_id] = {
            "stage": failure_stage,
            "error": error_message
        }
    
    def should_fail_at_stage(self, run_id: str, stage: str) -> Optional[str]:
        """Check if this run should fail at the given stage."""
        if run_id in self.simulated_failures:
            failure = self.simulated_failures[run_id]
            if failure["stage"] == stage:
                return failure["error"]
        return None
    
    async def simulate_clustering_stage(
        self,
        shards: List[CrystalShard],
        run_id: Optional[str] = None
    ) -> Dict[str, List[CrystalShard]]:
        """Simulate the clustering stage of formation."""
        if run_id and (error := self.should_fail_at_stage(run_id, "clustering")):
            raise Exception(error)
        
        # Simple clustering by dimension
        clusters = {}
        for shard in shards:
            dimension = shard.dimension
            if dimension not in clusters:
                clusters[dimension] = []
            clusters[dimension].append(shard)
        
        # Simulate processing time
        await asyncio.sleep(0.1)
        
        return clusters
    
    async def simulate_llm_synthesis(
        self,
        cluster_name: str,
        cluster_shards: List[CrystalShard],
        run_id: Optional[str] = None
    ) -> Crystal:
        """Simulate LLM synthesis of a crystal from a cluster."""
        if run_id and (error := self.should_fail_at_stage(run_id, "llm_synthesis")):
            raise Exception(error)
        
        # Create a mock crystal
        crystal = Crystal(
            crystal_id=f"crystal_{uuid.uuid4().hex[:12]}",
            user_id=self.user_id,
            name=f"Crystal from {cluster_name}",
            description=f"Synthesized from {len(cluster_shards)} shards",
            pattern_type="insight",
            confidence_score=0.85,
            shardIds=[s.convex_id for s in cluster_shards],
            tags=[cluster_name, "simulated"],
            createdAt=int(time.time() * 1000),
            updatedAt=int(time.time() * 1000),
            last_used=int(time.time() * 1000),
            last_evolution=int(time.time() * 1000),
            usage_count=1,
            observation_count=len(cluster_shards),
            evolution_history=[{
                "timestamp": int(time.time() * 1000),
                "change_type": "created",
                "description": "Simulated crystal creation",
                "triggering_shard_id": cluster_shards[0].convex_id if cluster_shards else "unknown"
            }]
        )
        
        # Simulate LLM processing time
        await asyncio.sleep(0.2)
        
        return crystal
    
    async def simulate_shard_consumption(
        self,
        crystals: List[Crystal],
        run_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """Simulate marking shards as consumed."""
        if run_id and (error := self.should_fail_at_stage(run_id, "consumption")):
            raise Exception(error)
        
        total_shards = sum(len(c.shardIds) for c in crystals)
        
        # Simulate API call time
        await asyncio.sleep(0.1)
        
        return {
            "success": True,
            "consumed_count": total_shards,
            "crystals_processed": len(crystals)
        }
    
    async def simulate_complete_formation(
        self,
        shards: List[CrystalShard],
        run_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """Simulate a complete formation pipeline."""
        if not run_id:
            run_id = self.generate_run_id()
        
        start_time = time.time()
        
        try:
            # Stage 1: Clustering
            clusters = await self.simulate_clustering_stage(shards, run_id)
            
            # Stage 2: LLM Synthesis
            crystals = []
            for cluster_name, cluster_shards in clusters.items():
                crystal = await self.simulate_llm_synthesis(cluster_name, cluster_shards, run_id)
                crystals.append(crystal)
            
            # Stage 3: Shard Consumption
            consumption_result = await self.simulate_shard_consumption(crystals, run_id)
            
            duration = time.time() - start_time
            
            return {
                "success": True,
                "run_id": run_id,
                "crystals_created": len(crystals),
                "shards_processed": len(shards),
                "clusters_formed": len(clusters),
                "duration_seconds": duration,
                "crystals": crystals
            }
            
        except Exception as e:
            duration = time.time() - start_time
            
            return {
                "success": False,
                "run_id": run_id,
                "error": str(e),
                "duration_seconds": duration
            }
    
    def create_mock_formation_orchestrator(self) -> MagicMock:
        """Create a mock formation orchestrator for testing."""
        orchestrator = MagicMock()
        orchestrator.user_id = self.user_id
        orchestrator.formation_version = "test_v1"
        
        # Mock the start_formation_run method
        async def mock_start_formation(user_id, shard_count):
            run_id = self.generate_run_id()
            return {
                "success": True,
                "run_id": run_id,
                "started_at": time.time()
            }
        
        orchestrator.start_formation_run = AsyncMock(side_effect=mock_start_formation)
        
        return orchestrator
    
    def get_run_status(self, run_id: str) -> Optional[Dict[str, Any]]:
        """Get the status of a formation run."""
        for run in self.formation_runs:
            if run["run_id"] == run_id:
                return run
        return None
    
    def mark_run_complete(self, run_id: str):
        """Mark a formation run as complete."""
        for run in self.formation_runs:
            if run["run_id"] == run_id:
                run["status"] = "completed"
                run["completed_at"] = time.time()
    
    def mark_run_failed(self, run_id: str, error: str):
        """Mark a formation run as failed."""
        for run in self.formation_runs:
            if run["run_id"] == run_id:
                run["status"] = "failed"
                run["failed_at"] = time.time()
                run["error"] = error

