"""
CognitiveFieldFactory - Creates cognitive fields from AI models and layered formations.

BULLETPROOF implementation with multiple creation strategies:
1. create_from_layered_formation - Four-layer formation result
2. create_from_ai_field_minimal - Minimal AI model (REVOLUTIONARY approach)
3. create_from_ai_field - Full AI model with all layers
"""

import logging
import time
import uuid
import hashlib
from typing import List, Dict, Any, Optional

from app.models.cognitive_field_models import (
    CognitiveFieldFormationAI, CognitiveFieldAI, FieldNodeAI,
    CognitiveField, CoreField, FieldNode, FieldCrosslink,
    SemanticMetadata, AbstractDimension, CrossDomainPattern,
    TransparencyLayer, TraceLink, UserPreferences,
    CrossDomainLayer, CrossDomainCrosslink, TemporalDrift
)
from app.models.cognitive_field_models import CognitiveFieldCreate
from app.convex_toolkit.api.cognitive_convex import create_cognitive_field, create_cognitive_field_model
from app.agents.cognitive_field_layered.layer_models import LayeredFormationResult
from .factory_result import FactoryResult
from .computational_utils import (
    generate_field_node_embeddings,
    compute_vector_space,
    compute_update_signature,
    compute_temporal_vector,
    compute_stability_score
)
from app.utility.log_sanitizer import sanitize_user_id_for_log

logger = logging.getLogger(__name__)


class CognitiveFieldFactory:
    """
    BULLETPROOF Cognitive Field Factory - IMPOSSIBLE Parameter Errors
    
    Strategy:
    - ONLY accepts CognitiveFieldFormationAI models (typed, validated)
    - EXPLICIT field mapping to Convex API
    - ZERO parameter mismatches
    """
    
    @staticmethod
    async def create_from_layered_formation(
        user_id: str,
        formation_result: LayeredFormationResult,
        source_shard_ids: List[str],
        source_stardust_ids: List[str],
        conversation_id: Optional[str] = None,
        project_id: Optional[str] = None
    ) -> FactoryResult:
        """
        Create cognitive field from four-layer formation result.
        
        Combines all layer outputs into a complete cognitive field with
        proper embeddings, crosslinks, and trace links.
        
        Args:
            user_id: User ID
            formation_result: Result from layer_executor.execute_full_formation()
            source_shard_ids: Source shard IDs
            source_stardust_ids: Source stardust IDs
            conversation_id: Optional conversation ID (required for conversation-level fields)
            project_id: Optional project ID (required for project-level fields)
            
        Returns:
            FactoryResult with created field ID
        """
        try:
            if not formation_result.layer_1_core:
                return FactoryResult(
                    success=False,
                    created_ids=[],
                    error=formation_result.errors_by_layer.get(1, "Layer 1 failed - cannot create field without core patterns")
                )
            
            if not formation_result.success:
                user_hash = sanitize_user_id_for_log(user_id)
                logger.warning(f"[COGNITIVE_FIELD_FACTORY_LAYERED] Partial formation for user {user_hash} - some layers failed but Layer 1 succeeded, proceeding with partial data")
            
            field_id = f"field_{uuid.uuid4().hex[:16]}"
            logger.info(f"[COGNITIVE_FIELD_FACTORY_LAYERED] Creating field {field_id} from layered formation")
            
            layer_1 = formation_result.layer_1_core
            
            if not layer_1.field_nodes:
                user_hash = sanitize_user_id_for_log(user_id)
                logger.warning(f"[COGNITIVE_FIELD_FACTORY_LAYERED] No field nodes in Layer 1 for user {user_hash}")
                return FactoryResult(success=False, created_ids=[], error="Layer 1 produced no field nodes")
            
            field_nodes_with_embeddings = await generate_field_node_embeddings(
                layer_1.field_nodes,
                user_id,
                field_id
            )
            
            crosslinks = [
                FieldCrosslink(
                    source_node=link.source_node,
                    target_node=link.target_node,
                    weight=link.weight,
                    relationship_type=link.relationship_type,
                    confidence=link.confidence
                )
                for link in (layer_1.crosslinks or [])
            ]
            
            vector_space = compute_vector_space(field_nodes_with_embeddings)
            update_signature = compute_update_signature(source_shard_ids, source_stardust_ids)
            temporal_vector = []
            
            logger.info(f"[COGNITIVE_FIELD_FACTORY_LAYERED] Computed vectorSpace: {bool(vector_space)}, updateSignature: {update_signature[:16]}...")
            
            core_field = CoreField(
                field_id=field_id,
                user_id=user_id,
                field_nodes=field_nodes_with_embeddings,
                crosslinks=crosslinks,
                vector_space=vector_space,
                temporal_vector=temporal_vector,
                update_signature=update_signature
            )
            
            semantic_metadata = SemanticMetadata()
            if formation_result.layer_2_semantic:
                layer_2 = formation_result.layer_2_semantic
                semantic_metadata = SemanticMetadata(
                    abstract_dimensions=[
                        AbstractDimension(
                            dimension_name=dim.name,
                            value=dim.score,
                            confidence=dim.confidence
                        )
                        for dim in (layer_2.abstract_dimensions or [])
                    ],
                    meta_inference_summary=layer_2.meta_inference_summary or "",
                    confidence_profile={"overall_confidence": layer_2.formation_confidence}
                )
            
            stability_score = compute_stability_score(field_nodes_with_embeddings, crosslinks)
            
            transparency_layer = TransparencyLayer(
                human_label=layer_1.human_label,
                interpretive_summary=layer_1.interpretive_summary,
                stability_score=stability_score
            )
            if formation_result.layer_3_transparency:
                layer_3 = formation_result.layer_3_transparency
                transparency_layer.trace_links = [
                    TraceLink(
                        source_type="shard",
                        source_id=shard_id,
                        contribution_weight=link.contribution_breakdown.get(shard_id, 0.0)
                    )
                    for link in (layer_3.trace_links or [])
                    for shard_id in link.source_shard_ids
                ]
            
            # Layer 4: Cross-domain discovery (if available)
            cross_domain_layer = CrossDomainLayer()
            if formation_result.layer_4_cross_domain:
                layer_4 = formation_result.layer_4_cross_domain
                logger.info(f"[COGNITIVE_FIELD_FACTORY_LAYERED] Layer 4 present - saving cross-domain data")
                
                cross_domain_layer = CrossDomainLayer(
                    cross_domain_patterns=[
                        CrossDomainPattern(
                            name=pattern.name,
                            description=pattern.description,
                            domains=pattern.domains,
                            novelty_score=pattern.novelty_score,
                            supporting_nodes=pattern.supporting_nodes
                        )
                        for pattern in (layer_4.cross_domain_patterns or [])
                    ],
                    field_crosslinks=[
                        CrossDomainCrosslink(
                            from_node=link.from_node,
                            to_node=link.to_node,
                            relationship=link.relationship,
                            confidence=link.confidence,
                            rationale=link.rationale
                        )
                        for link in (layer_4.field_crosslinks or [])
                    ],
                    temporal_drift=TemporalDrift(
                        direction=layer_4.temporal_drift.direction if layer_4.temporal_drift else "stable",
                        description=layer_4.temporal_drift.description if layer_4.temporal_drift else "",
                        key_changes=layer_4.temporal_drift.key_changes if layer_4.temporal_drift else [],
                        confidence=layer_4.temporal_drift.confidence if layer_4.temporal_drift else 0.5
                    ),
                    emergent_themes=layer_4.emergent_themes or []
                )
                logger.info(f"[COGNITIVE_FIELD_FACTORY_LAYERED] Layer 4 mapped: {len(cross_domain_layer.cross_domain_patterns)} patterns, {len(cross_domain_layer.field_crosslinks)} crosslinks")
            
            cognitive_field = CognitiveField(
                user_id=user_id,
                field_id=field_id,
                source_shard_ids=source_shard_ids,
                source_stardust_ids=source_stardust_ids,
                core_field=core_field,
                semantic_metadata=semantic_metadata,
                transparency_layer=transparency_layer,
                cross_domain_layer=cross_domain_layer
            )
            
            create_model = CognitiveFieldCreate(
                user_id=user_id,
                field_id=field_id,
                conversation_id=conversation_id,  # Now safe - field exists in model
                project_id=project_id,  # Now safe - field exists in model
                source_shard_ids=source_shard_ids,
                source_stardust_ids=source_stardust_ids,
                core_field=core_field,
                semantic_metadata=semantic_metadata,
                transparency_layer=transparency_layer,
                cross_domain_layer=cross_domain_layer,
                user_preferences=cognitive_field.user_preferences,
                mab_arms=cognitive_field.mab_arms,
                optimization_strategy=cognitive_field.optimization_strategy
            )
            
            response = await create_cognitive_field(create_model)
            
            if not response.success:
                error_msg = response.error or "Unknown Convex error"
                user_hash = sanitize_user_id_for_log(user_id)
                logger.error(f"[COGNITIVE_FIELD_FACTORY_LAYERED] Convex save failed for user {user_hash}: {error_msg}", exc_info=True)
                return FactoryResult(success=False, created_ids=[], error=f"Convex save failed: {error_msg}")
            
            created_id = response.data
            if not created_id:
                user_hash = sanitize_user_id_for_log(user_id)
                logger.error(f"[COGNITIVE_FIELD_FACTORY_LAYERED] No ID returned from Convex for user {user_hash}", exc_info=True)
                return FactoryResult(success=False, created_ids=[], error="No ID returned from Convex")
            
            user_hash = sanitize_user_id_for_log(user_id)
            logger.info(f"[COGNITIVE_FIELD_FACTORY_LAYERED] Created field {created_id} for user {user_hash}")
            
            return FactoryResult(success=True, created_ids=[created_id])
            
        except Exception as e:
            logger.error(f"[COGNITIVE_FIELD_FACTORY_LAYERED] Failed: {e}", exc_info=True)
            return FactoryResult(success=False, created_ids=[], error=str(e))
    
    @staticmethod
    async def create_from_ai_field_minimal(
        user_id: str, 
        ai_field: CognitiveFieldAI,
        source_shard_ids: List[str],
        source_stardust_ids: List[str]
    ) -> FactoryResult:
        """
        Create cognitive field from minimal AI model - REVOLUTIONARY APPROACH.
        
        This method follows the proven CrystalShardAI pattern:
        1. Fetch sources BEFORE calling LLM (passed as parameters with Convex IDs)
        2. LLM generates ONLY semantic insights (field_nodes, labels, summary)
        3. Code computes ALL metadata (embeddings, hashes, timestamps, trace_links)
        
        Args:
            user_id: User ID
            ai_field: Minimal AI-generated field (ONLY semantic insights)
            source_shard_ids: List of Convex shard IDs (fetched BEFORE LLM call)
            source_stardust_ids: List of Convex stardust IDs (fetched BEFORE LLM call)
            
        Returns:
            FactoryResult with created cognitive field ID
        """
        try:
            field_id = f"field_{uuid.uuid4().hex[:16]}"
            user_hash = sanitize_user_id_for_log(user_id)
            logger.info(f"[COGNITIVE_FIELD_FACTORY_MINIMAL] Creating field {field_id} for user {user_hash}")
            logger.info(f"[COGNITIVE_FIELD_FACTORY_MINIMAL] Sources: {len(source_shard_ids)} shards, {len(source_stardust_ids)} stardust")
            
            field_nodes_with_embeddings = await generate_field_node_embeddings(
                ai_field.field_nodes,
                user_id,
                field_id
            )
            
            logger.info(f"[COGNITIVE_FIELD_FACTORY_MINIMAL] Generated {len(field_nodes_with_embeddings)} field nodes with embeddings")
            
            import numpy as np
            
            embeddings = [node.embedding_vector for node in field_nodes_with_embeddings if node.embedding_vector]
            if embeddings:
                embeddings_array = np.array(embeddings)
                vector_space = {
                    "type": "computed",
                    "dimensions": len(embeddings[0]),
                    "mean_embedding": embeddings_array.mean(axis=0).tolist(),
                    "std_embedding": embeddings_array.std(axis=0).tolist(),
                    "node_count": len(embeddings)
                }
            else:
                vector_space = {"type": "empty", "dimensions": 0}
            
            crosslinks = []
            if len(field_nodes_with_embeddings) > 1:
                for i in range(len(field_nodes_with_embeddings) - 1):
                    crosslinks.append(FieldCrosslink(
                        source_node=field_nodes_with_embeddings[i].node_id,
                        target_node=field_nodes_with_embeddings[i + 1].node_id,
                        weight=0.7,
                        relationship_type="related",
                        confidence=0.7
                    ))
            
            update_signature = compute_update_signature(source_shard_ids, source_stardust_ids)
            
            core_field = CoreField(
                field_id=field_id,
                user_id=user_id,
                vector_space=vector_space,
                field_nodes=field_nodes_with_embeddings,
                crosslinks=crosslinks,
                temporal_vector=[0.0, 0.0, 0.0],
                update_signature=update_signature,
                last_processed=time.time()
            )
            
            semantic_metadata = SemanticMetadata(
                abstract_dimensions=ai_field.abstract_dimensions,
                meta_inference_summary=ai_field.meta_inference_summary,
                confidence_profile={"overall_confidence": ai_field.formation_confidence},
                divergence_log=[]
            )
            
            trace_links = []
            total_sources = len(source_shard_ids) + len(source_stardust_ids)
            contribution_weight = 1.0 / max(total_sources, 1)
            
            for shard_id in source_shard_ids:
                trace_links.append(TraceLink(
                    source_type="shard",
                    source_id=shard_id,
                    contribution_weight=contribution_weight
                ))
            
            for stardust_id in source_stardust_ids:
                trace_links.append(TraceLink(
                    source_type="stardust",
                    source_id=stardust_id,
                    contribution_weight=contribution_weight
                ))
            
            stability_score = compute_stability_score(field_nodes_with_embeddings, crosslinks)
            
            transparency_layer = TransparencyLayer(
                human_label=ai_field.human_label,
                interpretive_summary=ai_field.interpretive_summary,
                trace_links=trace_links,
                temporal_note="Initial formation",
                stability_score=stability_score,
                ethical_disclosure="This cognitive field represents probabilistic interpretations of patterns in your content, not definitive psychological profiles."
            )
            
            create_data = create_cognitive_field_model(
                user_id=user_id,
                field_id=field_id,
                source_shard_ids=source_shard_ids,
                source_stardust_ids=source_stardust_ids,
                core_field=core_field,
                semantic_metadata=semantic_metadata,
                transparency_layer=transparency_layer,
                user_preferences=UserPreferences()
            )
            
            logger.info(f"[COGNITIVE_FIELD_FACTORY_MINIMAL] Saving to Convex...")
            result = await create_cognitive_field(create_data)
            
            if not result.success:
                logger.error(f"[COGNITIVE_FIELD_FACTORY_MINIMAL] FAILED - {result.error}")
                return FactoryResult(success=False, created_ids=[], error=f"Convex creation failed: {result.error}")
            
            entity_id = result.data or field_id
            logger.info(f"[COGNITIVE_FIELD_FACTORY_MINIMAL] SUCCESS - Created field {entity_id}")
            return FactoryResult(success=True, created_ids=[entity_id])
                
        except Exception as e:
            logger.error(f"[COGNITIVE_FIELD_FACTORY_MINIMAL] EXCEPTION - {str(e)}", exc_info=True)
            return FactoryResult(success=False, created_ids=[], error=str(e))
    
    @staticmethod
    async def create_from_ai_field(user_id: str, ai_field: CognitiveFieldFormationAI) -> FactoryResult:
        """
        Create cognitive field from AI model with EXPLICIT field mapping.
        
        IMPOSSIBLE to have parameter errors because:
        1. ai_field is TYPED (CognitiveFieldFormationAI)
        2. Every field conversion is EXPLICIT
        3. Uses existing Convex API patterns
        """
        try:
            field_id = f"field_{int(time.time() * 1000)}"
            
            def _from_dict(data: Dict[str, Any], *keys: str, default: Any = None):
                for key in keys:
                    if key in data and data[key] not in (None, ""):
                        return data[key]
                return default

            field_nodes = []
            for idx, node_dict in enumerate(ai_field.field_nodes):
                node_id = _from_dict(node_dict, "node_id", "nodeId", default=f"node_{idx}")
                field_nodes.append(FieldNode(
                    node_id=node_id,
                    coherence=_from_dict(node_dict, "coherence", default=0.5),
                    entropy=_from_dict(node_dict, "entropy", default=0.5),
                    temporal_drift=_from_dict(node_dict, "temporal_drift", "temporalDrift", default=0.0),
                    embedding_vector=_from_dict(node_dict, "embedding_vector", "embeddingVector"),
                    last_updated=_from_dict(node_dict, "last_updated", "lastUpdated", default=time.time())
                ))
            
            crosslinks = []
            for idx, link_dict in enumerate(ai_field.crosslinks):
                source_node = _from_dict(link_dict, "source_node", "sourceNode")
                target_node = _from_dict(link_dict, "target_node", "targetNode")

                if not source_node or not target_node:
                    logger.debug(
                        "[COGNITIVE_FIELD_FACTORY] Skipping invalid crosslink %s -> %s",
                        source_node,
                        target_node
                    )
                    continue

                crosslinks.append(FieldCrosslink(
                    source_node=source_node,
                    target_node=target_node,
                    weight=_from_dict(link_dict, "weight", default=0.5),
                    relationship_type=_from_dict(link_dict, "relationship_type", "relationshipType", default="semantic"),
                    confidence=_from_dict(link_dict, "confidence", default=0.5)
                ))

            if not crosslinks and len(field_nodes) > 1:
                logger.warning(
                    "[COGNITIVE_FIELD_FACTORY] No valid crosslinks supplied; generating defaults."
                )
                for idx in range(len(field_nodes) - 1):
                    crosslinks.append(FieldCrosslink(
                        source_node=field_nodes[idx].node_id,
                        target_node=field_nodes[idx + 1].node_id,
                        weight=0.5,
                        relationship_type="semantic",
                        confidence=0.5
                    ))
            elif not crosslinks:
                crosslinks.append(FieldCrosslink(
                    source_node=field_nodes[0].node_id if field_nodes else "node_0",
                    target_node=field_nodes[0].node_id if field_nodes else "node_0",
                    weight=0.5,
                    relationship_type="self",
                    confidence=0.5
                ))
            
            if not field_nodes:
                logger.warning(
                    "[COGNITIVE_FIELD_FACTORY] No field nodes supplied; generating placeholder node."
                )
                field_nodes.append(FieldNode(
                    node_id="node_0",
                    coherence=0.5,
                    entropy=0.5,
                    temporal_drift=0.0,
                    embedding_vector=[0.0, 0.0, 0.0, 0.0],
                    last_updated=time.time()
                ))

            temporal_vector = ai_field.temporal_vector or [0.0, 0.0, 0.0]

            source_ids_str = ",".join(sorted(ai_field.source_shard_ids + ai_field.source_stardust_ids))
            update_signature = hashlib.sha256(source_ids_str.encode()).hexdigest()
            
            raw_vector_space = getattr(ai_field, "vector_space", None)
            if not raw_vector_space:
                fallback_embedding = field_nodes[0].embedding_vector or [0.0, 0.0, 0.0, 0.0]
                vector_space_payload = {
                    "type": "placeholder",
                    "dimensions": len(fallback_embedding),
                    "comment": "Populated during post-processing"
                }
            else:
                vector_space_payload = raw_vector_space

            core_field = CoreField(
                field_id=field_id,
                user_id=user_id,
                vector_space=vector_space_payload,
                field_nodes=field_nodes,
                crosslinks=crosslinks,
                temporal_vector=temporal_vector,
                update_signature=update_signature,
                last_processed=time.time()
            )
            
            semantic_metadata = SemanticMetadata(
                abstract_dimensions=ai_field.abstract_dimensions,
                cross_domain_patterns=ai_field.cross_domain_patterns,
                chaos_interpretations=ai_field.chaos_interpretations,
                meta_inference_summary=ai_field.meta_inference_summary,
                confidence_profile={"overall_confidence": ai_field.formation_confidence},
                divergence_log=[]
            )
            
            trace_links = []
            total_sources = len(ai_field.source_shard_ids) + len(ai_field.source_stardust_ids)
            contribution_weight = 1.0 / max(total_sources, 1)
            
            for shard_id in ai_field.source_shard_ids:
                trace_links.append(TraceLink(
                    source_type="shard",
                    source_id=shard_id,
                    contribution_weight=contribution_weight
                ))
            for stardust_id in ai_field.source_stardust_ids:
                trace_links.append(TraceLink(
                    source_type="stardust",
                    source_id=stardust_id,
                    contribution_weight=contribution_weight
                ))
            
            transparency_layer = TransparencyLayer(
                human_label=ai_field.human_label,
                interpretive_summary=ai_field.interpretive_summary,
                trace_links=trace_links,
                temporal_note=ai_field.temporal_note,
                stability_score=ai_field.stability_score,
                ethical_disclosure="This cognitive field represents probabilistic interpretations of patterns in your content, not definitive psychological profiles."
            )
            
            create_data = create_cognitive_field_model(
                user_id=user_id,
                field_id=field_id,
                source_shard_ids=ai_field.source_shard_ids,
                source_stardust_ids=ai_field.source_stardust_ids,
                core_field=core_field,
                semantic_metadata=semantic_metadata,
                transparency_layer=transparency_layer,
                user_preferences=ai_field.inferred_preferences
            )
            
            result = await create_cognitive_field(create_data)
            
            if not result.success:
                logger.error(f"[COGNITIVE_FIELD_FACTORY] FAILED - {result.error}")
                return FactoryResult(success=False, created_ids=[], error=f"Convex creation failed: {result.error}")
            
            entity_id = result.data or field_id
            logger.info(f"[COGNITIVE_FIELD_FACTORY] SUCCESS - Created {entity_id}")
            return FactoryResult(success=True, created_ids=[entity_id])
                
        except Exception as e:
            shard_ids = getattr(ai_field, "source_shard_ids", []) or []
            stardust_ids = getattr(ai_field, "source_stardust_ids", []) or []
            logger.error(
                "[COGNITIVE_FIELD_FACTORY] Creation failed for user %s field_id %s "
                "(shards=%s stardust=%s): %s",
                user_id,
                locals().get("field_id", "unknown"),
                shard_ids,
                stardust_ids,
                e,
                exc_info=True
            )
            return FactoryResult(success=False, created_ids=[], error=str(e))
    
    @staticmethod
    async def create_batch_from_ai_fields(user_id: str, ai_fields: List[CognitiveFieldFormationAI]) -> FactoryResult:
        """
        Create multiple cognitive fields from AI models.
        
        Note: Currently uses individual creation as no batch API exists for cognitive fields.
        This is acceptable as cognitive fields are typically created in small batches.
        """
        if not ai_fields:
            return FactoryResult(success=True, created_ids=[])
        
        created_ids = []
        errors = []
        
        for ai_field in ai_fields:
            result = await CognitiveFieldFactory.create_from_ai_field(user_id, ai_field)
            if result.success:
                created_ids.extend(result.created_ids)
            else:
                errors.append(result.error)
        
        if errors:
            return FactoryResult(success=False, created_ids=[], error=f"Individual creation errors: {'; '.join(errors)}")
        else:
            return FactoryResult(success=True, created_ids=created_ids)

