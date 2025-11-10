"""
🧬 Natural Selection Engine - Convergence SDK-Powered Evolution

Uses Convergence SDK's proven genetic algorithms to evolve entities through
natural selection instead of manual rule-based evolution.

The beautiful truth: We leverage Convergence's battle-tested evolution engine
instead of reinventing genetic algorithms. This provides:
- Proven mutation, crossover, and selection algorithms
- Natural selection based on fitness scores
- Continuous optimization through generations
"""

import logging
from typing import List, Dict, Any, Optional
from datetime import datetime

logger = logging.getLogger(__name__)


class NaturalSelectionEngine:
    """
    Natural selection engine using Convergence SDK genetic algorithms.
    
    This engine replaces manual evolution with proven genetic algorithms:
    - Uses Convergence SDK's EvolutionEngine for mutation/crossover/selection
    - Calculates fitness from existing context usage logs
    - Applies natural selection to keep only the fittest entities
    - Integrates with unified intelligence system
    """
    
    def __init__(self):
        """Initialize natural selection engine."""
        from .fitness_calculator import FitnessCalculator
        from app.agents.unified_intelligence.intelligence_configs import get_evolution_config
        
        self.fitness_calculator = FitnessCalculator()
        self.get_evolution_config = get_evolution_config
    
    async def evolve_user_entities(
        self, 
        user_id: str, 
        entity_type: str,
        time_window_days: int = 7
    ) -> List[Dict[str, Any]]:
        """
        Evolve user entities using Convergence SDK natural selection.
        
        This method implements the complete natural selection process:
        1. Get entity population from Convex
        2. Calculate fitness using context usage logs
        3. Use Convergence SDK evolution engine
        4. Apply natural selection to keep fittest entities
        5. Return evolved population
        
        Args:
            user_id: User identifier
            entity_type: Type of entities to evolve (crystal, stardust)
            time_window_days: Days to look back for fitness calculation
            
        Returns:
            List of evolved entities (survivors of natural selection)
        """
        try:
            # Get evolution configuration
            config = self.get_evolution_config(entity_type)
            
            # Get current population
            population = await self._get_entity_population(user_id, entity_type)
            if len(population) < config["population_size"]:
                logger.info(f"[NATURAL_SELECTION] Population too small for {entity_type}: {len(population)}")
                return population
            
            logger.info(f"[NATURAL_SELECTION] Starting evolution for {entity_type} - population: {len(population)}")
            
            # Calculate fitness scores using existing data
            entity_ids = [entity["_id"] for entity in population]
            fitness_scores = await self._calculate_fitness_scores(
                user_id, entity_type, entity_ids, time_window_days
            )
            
            # Use Convergence SDK evolution engine
            evolved_population = await self._evolve_with_convergence_sdk(
                population, fitness_scores, config
            )
            
            # Apply natural selection - only fittest survive
            survivors = await self._apply_natural_selection(
                evolved_population, fitness_scores, config
            )
            
            logger.info(f"[NATURAL_SELECTION] Evolution complete - survivors: {len(survivors)}")
            return survivors
            
        except Exception as e:
            logger.error(f"[NATURAL_SELECTION] Evolution failed for {entity_type}: {e}")
            return []
    
    async def _get_entity_population(
        self, 
        user_id: str, 
        entity_type: str
    ) -> List[Dict[str, Any]]:
        """
        Get entity population from Convex storage.
        
        Args:
            user_id: User identifier
            entity_type: Type of entities to get
            
        Returns:
            List of entities from storage
        """
        try:
            if entity_type == "crystal":
                from app.convex_toolkit.api.crystal_convex import get_crystals
                response = await get_crystals(user_id, limit=1000)
            elif entity_type == "shard":
                from app.convex_toolkit.api.shard_convex import get_shards
                response = await get_shards(user_id, limit=1000)
            elif entity_type == "stardust":
                from app.convex_toolkit.api.stardust_convex import list_stardust
                response = await list_stardust(user_id, limit=1000)
            else:
                logger.warning(f"[NATURAL_SELECTION] Unknown entity type: {entity_type}")
                return []
            
            if response.success and response.data:
                return response.data
            else:
                logger.warning(f"[NATURAL_SELECTION] Failed to get {entity_type} population: {response.error}")
                return []
                
        except Exception as e:
            logger.error(f"[NATURAL_SELECTION] Error getting {entity_type} population: {e}")
            return []
    
    async def _calculate_fitness_scores(
        self,
        user_id: str,
        entity_type: str,
        entity_ids: List[str],
        time_window_days: int
    ) -> List[float]:
        """
        Calculate fitness scores for entities.
        
        Args:
            user_id: User identifier
            entity_type: Type of entities
            entity_ids: List of entity IDs
            time_window_days: Time window for fitness calculation
            
        Returns:
            List of fitness scores
        """
        if entity_type == "crystal":
            return await self.fitness_calculator.calculate_crystal_fitness(
                user_id, entity_ids, time_window_days
            )
        elif entity_type == "stardust":
            return await self.fitness_calculator.calculate_stardust_fitness(
                user_id, entity_ids, time_window_days
            )
        else:
            logger.warning(f"[NATURAL_SELECTION] Unknown entity type: {entity_type}")
            return [0.5] * len(entity_ids)
    
    async def _evolve_with_convergence_sdk(
        self,
        population: List[Dict[str, Any]],
        fitness_scores: List[float],
        config: Dict[str, Any]
    ) -> List[Dict[str, Any]]:
        """
        Evolve population using Convergence SDK evolution engine.
        
        Args:
            population: Current entity population
            fitness_scores: Fitness scores for each entity
            config: Evolution configuration
            
        Returns:
            Evolved population
        """
        try:
            from convergence.optimization.evolution import EvolutionEngine
            from convergence.optimization.models import SearchSpaceConfig, SearchSpaceParameter
            
            # Create search space for entity properties
            search_space = self._create_entity_search_space(population[0] if population else {})
            
            if search_space is None:
                logger.warning("[NATURAL_SELECTION] Convergence SDK not available, returning original population")
                return population
            
            # Initialize Convergence evolution engine
            evolution_engine = EvolutionEngine(
                search_space=search_space,
                mutation_rate=config["mutation_rate"],
                crossover_rate=0.7,  # 70% crossover, 30% mutation
                elite_size=2  # Keep top 2 unchanged
            )
            
            # Evolve population using Convergence SDK
            evolved_population = evolution_engine.evolve_population(
                population, fitness_scores
            )
            
            logger.info(f"[NATURAL_SELECTION] Convergence SDK evolution complete")
            return evolved_population
            
        except Exception as e:
            logger.error(f"[NATURAL_SELECTION] Convergence SDK evolution failed: {e}")
            # Return original population on failure
            return population
    
    def _create_entity_search_space(
        self, 
        sample_entity: Dict[str, Any]
    ) -> Optional[Any]:
        """
        Create search space for entity properties.
        
        This defines the parameter space that Convergence SDK can optimize.
        We focus on properties that affect entity usefulness and relevance.
        
        Args:
            sample_entity: Sample entity to determine property types
            
        Returns:
            SearchSpaceConfig for Convergence SDK
        """
        try:
            from convergence.optimization.models import SearchSpaceConfig, SearchSpaceParameter
        except ImportError:
            logger.warning("[NATURAL_SELECTION] Convergence SDK not available, using fallback")
            return None
        
        parameters = {}
        
        # Define searchable parameters based on entity properties
        # These are the properties that can be evolved
        
        # Content properties (if they exist)
        if "content" in sample_entity:
            # Content length optimization
            parameters["content_length"] = SearchSpaceParameter(
                type="continuous",
                min=50,
                max=2000,
                step=50
            )
        
        # Relevance properties (if they exist)
        if "relevanceScore" in sample_entity:
            parameters["relevance_threshold"] = SearchSpaceParameter(
                type="continuous",
                min=0.1,
                max=1.0,
                step=0.05
            )
        
        # Usage properties (if they exist)
        if "usageCount" in sample_entity:
            parameters["usage_threshold"] = SearchSpaceParameter(
                type="discrete",
                values=[1, 2, 3, 5, 10, 20]
            )
        
        # Metadata properties (if they exist)
        if "metadata" in sample_entity:
            parameters["metadata_completeness"] = SearchSpaceParameter(
                type="continuous",
                min=0.0,
                max=1.0,
                step=0.1
            )
        
        # If no specific parameters found, create generic ones
        if not parameters:
            parameters = {
                "evolution_factor": SearchSpaceParameter(
                    type="continuous",
                    min=0.1,
                    max=2.0,
                    step=0.1
                ),
                "selection_pressure": SearchSpaceParameter(
                    type="discrete",
                    values=[0.1, 0.2, 0.3, 0.4, 0.5]
                )
            }
        
        return SearchSpaceConfig(parameters=parameters)
    
    async def _apply_natural_selection(
        self,
        population: List[Dict[str, Any]],
        fitness_scores: List[float],
        config: Dict[str, Any]
    ) -> List[Dict[str, Any]]:
        """
        Apply natural selection to keep only fittest entities.
        
        Args:
            population: Evolved population
            fitness_scores: Fitness scores
            config: Evolution configuration
            
        Returns:
            List of surviving entities
        """
        try:
            from convergence.optimization.evolution import EvolutionEngine
            
            # Create temporary evolution engine for selection
            search_space = self._create_entity_search_space(population[0] if population else {})
            
            if search_space is None:
                logger.warning("[NATURAL_SELECTION] Convergence SDK not available, using simple selection")
                # Simple selection: keep top entities based on survival rate
                survival_count = int(len(population) * config["survival_rate"])
                sorted_population = sorted(zip(population, fitness_scores), key=lambda x: x[1], reverse=True)
                return [entity for entity, _ in sorted_population[:survival_count]]
            
            evolution_engine = EvolutionEngine(search_space)
            
            # Apply natural selection using Convergence SDK
            survivors = evolution_engine.select_survivors(
                population, fitness_scores, config["survival_rate"]
            )
            
            logger.info(f"[NATURAL_SELECTION] Natural selection applied - {len(survivors)} survivors from {len(population)}")
            return survivors
            
        except Exception as e:
            logger.error(f"[NATURAL_SELECTION] Natural selection failed: {e}")
            # Return original population on failure
            return population
    
    async def get_evolution_stats(
        self, 
        user_id: str, 
        entity_type: str
    ) -> Dict[str, Any]:
        """
        Get evolution statistics for user entities.
        
        Args:
            user_id: User identifier
            entity_type: Type of entities
            
        Returns:
            Dictionary with evolution statistics
        """
        try:
            population = await self._get_entity_population(user_id, entity_type)
            if not population:
                return {"total_entities": 0, "avg_fitness": 0.0}
            
            entity_ids = [entity["_id"] for entity in population]
            fitness_scores = await self._calculate_fitness_scores(
                user_id, entity_type, entity_ids, 7
            )
            
            return {
                "total_entities": len(population),
                "avg_fitness": sum(fitness_scores) / len(fitness_scores),
                "max_fitness": max(fitness_scores),
                "min_fitness": min(fitness_scores),
                "fitness_distribution": {
                    "high": len([f for f in fitness_scores if f >= 0.8]),
                    "medium": len([f for f in fitness_scores if 0.5 <= f < 0.8]),
                    "low": len([f for f in fitness_scores if f < 0.5])
                }
            }
            
        except Exception as e:
            logger.error(f"[NATURAL_SELECTION] Failed to get evolution stats: {e}")
            return {"error": str(e)}
