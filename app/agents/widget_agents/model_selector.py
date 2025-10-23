"""
Model Selector for Widget Execution

Intelligently selects the optimal AI model based on widget characteristics,
project fingerprint data, and performance history. Supports multi-armed bandit
optimization for continuous improvement.
"""

import logging
from enum import Enum, auto
from typing import Dict, Any, List, Optional, TypedDict
from dataclasses import dataclass
import random
import time
from app.agents.agent_factory import ModelProvider

logger = logging.getLogger(__name__)

class ModelType(Enum):
    """Supported model types with their characteristics"""
    GEMINI = {
        'provider': ModelProvider.GOOGLE,
        'strengths': ['speed', 'efficiency', 'cost', 'simpler_tasks'],
        'max_tokens': 8192,
        'base_cost_per_token': 0.000002  # Example cost per token
    }
    
    GPT4 = {
        'provider': ModelProvider.AZURE,
        'strengths': ['complex_reasoning', 'code_generation', 'analysis'],
        'max_tokens': 8192,
        'base_cost_per_token': 0.00003  # Example cost per token
    }
    
    @classmethod
    def get_available_models(cls) -> List['ModelType']:
        """Get all available model types"""
        return list(cls)


@dataclass
class ModelPerformanceMetrics:
    """Tracks performance metrics for model selection"""
    success_count: int = 0
    failure_count: int = 0
    total_tokens_used: int = 0
    total_latency_ms: float = 0.0
    last_used: float = 0.0
    
    @property
    def success_rate(self) -> float:
        total = self.success_count + self.failure_count
        return self.success_count / total if total > 0 else 0.5  # Default to neutral
    
    @property
    def avg_latency_ms(self) -> float:
        if self.success_count > 0:
            return self.total_latency_ms / self.success_count
        return 0.0


class ModelSelector:
    """
    Advanced model selector that uses project fingerprint data and MAB optimization
    to select the best model for each widget execution context.
    """
    
    # Model selection strategies
    class Strategy(Enum):
        SIMPLE = 'simple'  # Basic keyword matching
        FINGERPRINT = 'fingerprint'  # Uses project fingerprint data
        MAB = 'multi_armed_bandit'  # Uses MAB optimization
        
    def __init__(self, strategy: Strategy = Strategy.FINGERPRINT):
        self.strategy = strategy
        self.model_metrics = {model: ModelPerformanceMetrics() 
                            for model in ModelType.get_available_models()}
        self.last_model_used = None
        
        # MAB parameters
        self.exploration_rate = 0.2  # 20% exploration, 80% exploitation
        self.min_samples_for_mab = 10  # Minimum samples before using MAB
    
    def select_model(self, widget_config: Dict[str, Any], 
                    project_fingerprint: Optional[Dict[str, Any]] = None) -> ModelProvider:
        """
        Select the best model for widget execution using the configured strategy.
        
        Args:
            widget_config: Widget configuration including metadata and content
            project_fingerprint: Project fingerprint data for context-aware selection
            
        Returns:
            Selected ModelProvider
        """
        if self.strategy == self.Strategy.SIMPLE:
            return self._select_by_keywords(widget_config)
        elif self.strategy == self.Strategy.FINGERPRINT:
            return self._select_by_fingerprint(widget_config, project_fingerprint)
        else:  # MAB strategy
            return self._select_by_mab(widget_config, project_fingerprint)
    
    def _select_by_keywords(self, widget_config: Dict[str, Any]) -> ModelProvider:
        """Basic model selection using keyword matching"""
        # Simple keyword-based selection as fallback
        text = ' '.join([
            widget_config.get('title', '').lower(),
            widget_config.get('description', '').lower(),
            widget_config.get('widget_type', '').lower()
        ])
        
        # Prefer GPT-4 for complex tasks
        complex_indicators = ['code', 'analyze', 'technical', 'complex', 'algorithm']
        if any(indicator in text for indicator in complex_indicators):
            return ModelType.GPT4.value['provider']
            
        # Default to Gemini for simpler tasks
        return ModelType.GEMINI.value['provider']
    
    def _select_by_fingerprint(self, widget_config: Dict[str, Any], 
                             project_fingerprint: Dict[str, Any]) -> ModelProvider:
        """Select model based on project fingerprint data"""
        if not project_fingerprint:
            return self._select_by_keywords(widget_config)
            
        # Extract relevant fingerprint data
        project_complexity = project_fingerprint.get('complexity_score', 0.5)
        project_tech_focus = project_fingerprint.get('tech_focus_score', 0.5)
        
        # Get widget-specific data
        widget_type = widget_config.get('widget_type', '').lower()
        content_length = len(widget_config.get('content', '') or '')
        
        # Calculate model scores based on fingerprint
        gemini_score = 0
        gpt4_score = 0
        
        # Prefer GPT-4 for complex projects or technical widgets
        if project_complexity > 0.7 or 'code' in widget_type:
            gpt4_score += 2
        
        # Prefer Gemini for simpler tasks or content-heavy widgets
        if content_length > 2000 or 'summary' in widget_type:
            gemini_score += 2
            
        # Consider tech focus of the project
        if project_tech_focus > 0.6:
            gpt4_score += 1
        
        # If scores are tied, prefer the more efficient model (Gemini)
        if gpt4_score > gemini_score:
            return ModelType.GPT4.value['provider']
        return ModelType.GEMINI.value['provider']
    
    def _select_by_mab(self, widget_config: Dict[str, Any], 
                      project_fingerprint: Dict[str, Any]) -> ModelProvider:
        """Select model using multi-armed bandit optimization"""
        # Check if we have enough data for MAB
        total_samples = sum(
            m.success_count + m.failure_count 
            for m in self.model_metrics.values()
        )
        
        # If not enough samples, use fingerprint-based selection
        if total_samples < self.min_samples_for_mab:
            return self._select_by_fingerprint(widget_config, project_fingerprint)
            
        # Exploration phase: try a random model
        if random.random() < self.exploration_rate:
            model = random.choice(list(self.model_metrics.keys()))
        # Exploitation phase: use the best performing model
        else:
            model = max(
                self.model_metrics.items(),
                key=lambda x: x[1].success_rate
            )[0]
            
        self.last_model_used = model
        return model.value['provider']
    
    def update_performance(self, model_type: ModelType, success: bool, 
                         tokens_used: int, latency_ms: float):
        """Update performance metrics for the used model"""
        metrics = self.model_metrics.get(model_type)
        if not metrics:
            return
            
        if success:
            metrics.success_count += 1
            metrics.total_tokens_used += tokens_used
            metrics.total_latency_ms += latency_ms
        else:
            metrics.failure_count += 1
            
        metrics.last_used = time.time()
    
    def get_model_stats(self) -> Dict[str, Dict[str, Any]]:
        """Get current model statistics"""
        return {
            model.name: {
                'success_rate': metrics.success_rate,
                'avg_latency_ms': metrics.avg_latency_ms,
                'total_uses': metrics.success_count + metrics.failure_count,
                'last_used': metrics.last_used
            }
            for model, metrics in self.model_metrics.items()
        }
    
    @classmethod
    def get_selection_reasoning(cls, widget_config: Dict[str, Any], selected_model: ModelProvider) -> str:
        """
        Get human-readable explanation of model selection.
        
        Args:
            widget_config: Widget configuration
            selected_model: Selected model provider
        
        Returns:
            String explaining why this model was selected
        """
        title = widget_config.get("title", "")
        
        if selected_model == ModelProvider.AZURE:
            return f"Using GPT-4 for '{title}' - optimal for technical analysis and structured tasks"
        if selected_model == ModelProvider.GOOGLE:
            return f"Using Gemini for '{title}' - optimized for fast, cost-efficient content generation"
        return f"Using {selected_model.value} for '{title}'"



