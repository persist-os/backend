"""
Models for the Smart Note Agent System

This module contains all the Pydantic models used for structured data handling in the Smart Note Agent System.
All models are designed to be compatible with OpenAI's strict schema validation.
"""

from typing import List, Dict, Any
from pydantic import BaseModel, Field
import json

__all__ = [
    'Demographics',
    'EngagementPatterns',
    'ContentPreferences',
    'AudienceInsights',
    'TrendItem',
    'CategorizationAnalysisOutput',
    'PlatformOptimizationOutput',
    'ProductionPlanningOutput',
    'MonetizationGrowthOutput',
    'FinalReport',
    'SmartNotesResponse'
]

class JSONDataMixin:
    """Mixin class to provide JSON data handling methods."""
    
    def get_json_data(self, field_name: str) -> Dict[str, Any]:
        """
        Get JSON data from a field as a Python dictionary.
        
        Args:
            field_name: Name of the field containing JSON data
            
        Returns:
            Dict containing the parsed JSON data
        """
        value = getattr(self, field_name)
        if not value:
            return {}
            
        if isinstance(value, dict):
            return value
            
        try:
            if isinstance(value, str):
                parsed_data = json.loads(value)
                if not isinstance(parsed_data, dict):
                    print(f"Warning: JSON in {field_name} is not a dictionary, got {type(parsed_data)}")
                    return {}
                return parsed_data
            else:
                print(f"Warning: Expected string or dict for {field_name}, got {type(value)}")
                return {}
        except json.JSONDecodeError as e:
            print(f"Warning: Invalid JSON in {field_name}: {str(e)}")
            return {}
        except Exception as e:
            print(f"Warning: Unexpected error parsing JSON in {field_name}: {str(e)}")
            return {}
    
    def set_json_data(self, field_name: str, data: Dict[str, Any]) -> None:
        """
        Set JSON data for a field.
        
        Args:
            field_name: Name of the field to store JSON data in
            data: Dictionary to store as JSON
        """
        if data is None:
            setattr(self, field_name, "{}")
            return
            
        try:
            if isinstance(data, str):
                # Validate it's proper JSON first
                parsed = json.loads(data)
                if not isinstance(parsed, dict):
                    print(f"Warning: JSON string in {field_name} does not decode to dict")
                    setattr(self, field_name, "{}")
                    return
                json_str = data
            else:
                if not isinstance(data, dict):
                    print(f"Warning: Expected dict for {field_name}, got {type(data)}")
                    setattr(self, field_name, "{}")
                    return
                json_str = json.dumps(data)
            setattr(self, field_name, json_str)
        except (json.JSONDecodeError, TypeError) as e:
            print(f"Warning: Could not encode JSON for {field_name}: {str(e)}")
            setattr(self, field_name, "{}")

class Demographics(BaseModel, JSONDataMixin):
    primary_age: str = Field(..., alias="primaryAge")
    interests: List[str]
    behavior: str
    psychographics_data: str = Field(..., alias="psychographicsData")  # JSON string

    model_config = {
        "json_schema_extra": {
            "required": ["primaryAge", "interests", "behavior", "psychographicsData"],
            "additionalProperties": False
        }
    }
    
    @property
    def psychographics(self) -> Dict[str, Any]:
        return self.get_json_data("psychographics_data")
    
    @psychographics.setter
    def psychographics(self, value: Dict[str, Any]) -> None:
        self.set_json_data("psychographics_data", value)

class EngagementPatterns(BaseModel, JSONDataMixin):
    peak_times: List[str]
    frequency: str
    platform_preferences_data: str = Field(..., alias="platformPreferencesData")  # JSON string
    interaction_types_data: str = Field(..., alias="interactionTypesData")  # JSON string

    model_config = {
        "json_schema_extra": {
            "required": ["peak_times", "frequency", "platformPreferencesData", "interactionTypesData"],
            "additionalProperties": False
        }
    }
    
    @property
    def platform_preferences(self) -> Dict[str, Any]:
        return self.get_json_data("platform_preferences_data")
    
    @platform_preferences.setter
    def platform_preferences(self, value: Dict[str, Any]) -> None:
        self.set_json_data("platform_preferences_data", value)
    
    @property
    def interaction_types(self) -> Dict[str, Any]:
        return self.get_json_data("interaction_types_data")
    
    @interaction_types.setter
    def interaction_types(self, value: Dict[str, Any]) -> None:
        self.set_json_data("interaction_types_data", value)

class ContentPreferences(BaseModel, JSONDataMixin):
    formats: List[str]
    topics: List[str]
    style_data: str = Field(..., alias="styleData")  # JSON string
    length_data: str = Field(..., alias="lengthData")  # JSON string

    model_config = {
        "json_schema_extra": {
            "required": ["formats", "topics", "styleData", "lengthData"],
            "additionalProperties": False
        }
    }
    
    @property
    def style(self) -> Dict[str, Any]:
        return self.get_json_data("style_data")
    
    @style.setter
    def style(self, value: Dict[str, Any]) -> None:
        self.set_json_data("style_data", value)
    
    @property
    def length(self) -> Dict[str, Any]:
        return self.get_json_data("length_data")
    
    @length.setter
    def length(self, value: Dict[str, Any]) -> None:
        self.set_json_data("length_data", value)

class AudienceInsights(BaseModel, JSONDataMixin):
    demographics_data: str = Field(..., alias="demographicsData")  # JSON string
    engagement_patterns_data: str = Field(..., alias="engagementPatternsData")  # JSON string
    content_preferences_data: str = Field(..., alias="contentPreferencesData")  # JSON string

    model_config = {
        "json_schema_extra": {
            "required": ["demographicsData", "engagementPatternsData", "contentPreferencesData"],
            "additionalProperties": False
        }
    }
    
    @property
    def demographics(self) -> Dict[str, Any]:
        return self.get_json_data("demographics_data")
    
    @demographics.setter
    def demographics(self, value: Dict[str, Any]) -> None:
        self.set_json_data("demographics_data", value)
    
    @property
    def engagement_patterns(self) -> Dict[str, Any]:
        return self.get_json_data("engagement_patterns_data")
    
    @engagement_patterns.setter
    def engagement_patterns(self, value: Dict[str, Any]) -> None:
        self.set_json_data("engagement_patterns_data", value)
    
    @property
    def content_preferences(self) -> Dict[str, Any]:
        return self.get_json_data("content_preferences_data")
    
    @content_preferences.setter
    def content_preferences(self, value: Dict[str, Any]) -> None:
        self.set_json_data("content_preferences_data", value)

class TrendItem(BaseModel):
    name: str
    value: str
    score: float

    model_config = {
        "json_schema_extra": {
            "required": ["name", "value", "score"],
            "additionalProperties": False
        }
    }

class CategorizationAnalysisOutput(BaseModel, JSONDataMixin):
    category: str
    content_type: str = Field(..., alias="contentType")
    stage: str
    core_idea: str = Field(..., alias="coreIdea")
    key_themes: List[str] = Field(..., alias="keyThemes")
    trend_data: str = Field(..., alias="trendData")  # JSON string
    trend_analysis: str = Field(..., alias="trendAnalysis")  # JSON string
    audience_data: str = Field(..., alias="audienceData")  # JSON string
    competitor_data: str = Field(..., alias="competitorData")  # JSON string
    confidence: float

    model_config = {
        "json_schema_extra": {
            "required": ["category", "contentType", "stage", "coreIdea", "keyThemes", "trendData", "trendAnalysis", "audienceData", "competitorData", "confidence"],
            "additionalProperties": False
        }
    }
    
    @property
    def trends(self) -> Dict[str, Any]:
        return self.get_json_data("trend_data")
    
    @trends.setter
    def trends(self, value: Dict[str, Any]) -> None:
        self.set_json_data("trend_data", value)
    
    @property
    def audience(self) -> Dict[str, Any]:
        return self.get_json_data("audience_data")
    
    @audience.setter
    def audience(self, value: Dict[str, Any]) -> None:
        self.set_json_data("audience_data", value)
    
    @property
    def competitors(self) -> Dict[str, Any]:
        return self.get_json_data("competitor_data")
    
    @competitors.setter
    def competitors(self, value: Dict[str, Any]) -> None:
        self.set_json_data("competitor_data", value)

class PlatformOptimizationOutput(BaseModel, JSONDataMixin):
    platform_strategies_data: str = Field(..., alias="platformStrategiesData")  # JSON string
    cross_platform_strategy_data: str = Field(..., alias="crossPlatformStrategyData")  # JSON string
    performance_metrics_data: str = Field(..., alias="performanceMetricsData")  # JSON string

    model_config = {
        "json_schema_extra": {
            "required": ["platformStrategiesData", "crossPlatformStrategyData", "performanceMetricsData"],
            "additionalProperties": False
        }
    }
    
    @property
    def platform_strategies(self) -> Dict[str, Any]:
        return self.get_json_data("platform_strategies_data")
    
    @platform_strategies.setter
    def platform_strategies(self, value: Dict[str, Any]) -> None:
        self.set_json_data("platform_strategies_data", value)
    
    @property
    def cross_platform_strategy(self) -> Dict[str, Any]:
        return self.get_json_data("cross_platform_strategy_data")
    
    @cross_platform_strategy.setter
    def cross_platform_strategy(self, value: Dict[str, Any]) -> None:
        self.set_json_data("cross_platform_strategy_data", value)
    
    @property
    def performance_metrics(self) -> Dict[str, Any]:
        return self.get_json_data("performance_metrics_data")
    
    @performance_metrics.setter
    def performance_metrics(self, value: Dict[str, Any]) -> None:
        self.set_json_data("performance_metrics_data", value)

class ProductionPlanningOutput(BaseModel, JSONDataMixin):
    resources_data: str = Field(..., alias="resourcesData")  # JSON string
    workflow_data: str = Field(..., alias="workflowData")  # JSON string
    quality_control_data: str = Field(..., alias="qualityControlData")  # JSON string
    team_data: str = Field(..., alias="teamData")  # JSON string
    risk_assessment_data: str = Field(..., alias="riskAssessmentData")  # JSON string

    model_config = {
        "json_schema_extra": {
            "required": ["resourcesData", "workflowData", "qualityControlData", "teamData", "riskAssessmentData"],
            "additionalProperties": False
        }
    }
    
    @property
    def resources(self) -> Dict[str, Any]:
        return self.get_json_data("resources_data")
    
    @resources.setter
    def resources(self, value: Dict[str, Any]) -> None:
        self.set_json_data("resources_data", value)
    
    @property
    def workflow(self) -> Dict[str, Any]:
        return self.get_json_data("workflow_data")
    
    @workflow.setter
    def workflow(self, value: Dict[str, Any]) -> None:
        self.set_json_data("workflow_data", value)
    
    @property
    def quality_control(self) -> Dict[str, Any]:
        return self.get_json_data("quality_control_data")
    
    @quality_control.setter
    def quality_control(self, value: Dict[str, Any]) -> None:
        self.set_json_data("quality_control_data", value)
    
    @property
    def team(self) -> Dict[str, Any]:
        return self.get_json_data("team_data")
    
    @team.setter
    def team(self, value: Dict[str, Any]) -> None:
        self.set_json_data("team_data", value)
    
    @property
    def risk_assessment(self) -> Dict[str, Any]:
        return self.get_json_data("risk_assessment_data")
    
    @risk_assessment.setter
    def risk_assessment(self, value: Dict[str, Any]) -> None:
        self.set_json_data("risk_assessment_data", value)

class MonetizationGrowthOutput(BaseModel, JSONDataMixin):
    direct_revenue_data: str = Field(..., alias="directRevenueData")  # JSON string
    indirect_revenue_data: str = Field(..., alias="indirectRevenueData")  # JSON string
    growth_strategy_data: str = Field(..., alias="growthStrategyData")  # JSON string
    brand_strategy_data: str = Field(..., alias="brandStrategyData")  # JSON string
    projections_data: str = Field(..., alias="projectionsData")  # JSON string

    model_config = {
        "json_schema_extra": {
            "required": ["directRevenueData", "indirectRevenueData", "growthStrategyData", "brandStrategyData", "projectionsData"],
            "additionalProperties": False
        }
    }
    
    @property
    def direct_revenue(self) -> Dict[str, Any]:
        return self.get_json_data("direct_revenue_data")
    
    @direct_revenue.setter
    def direct_revenue(self, value: Dict[str, Any]) -> None:
        self.set_json_data("direct_revenue_data", value)
    
    @property
    def indirect_revenue(self) -> Dict[str, Any]:
        return self.get_json_data("indirect_revenue_data")
    
    @indirect_revenue.setter
    def indirect_revenue(self, value: Dict[str, Any]) -> None:
        self.set_json_data("indirect_revenue_data", value)
    
    @property
    def growth_strategy(self) -> Dict[str, Any]:
        return self.get_json_data("growth_strategy_data")
    
    @growth_strategy.setter
    def growth_strategy(self, value: Dict[str, Any]) -> None:
        self.set_json_data("growth_strategy_data", value)
    
    @property
    def brand_strategy(self) -> Dict[str, Any]:
        return self.get_json_data("brand_strategy_data")
    
    @brand_strategy.setter
    def brand_strategy(self, value: Dict[str, Any]) -> None:
        self.set_json_data("brand_strategy_data", value)
    
    @property
    def projections(self) -> Dict[str, Any]:
        return self.get_json_data("projections_data")
    
    @projections.setter
    def projections(self, value: Dict[str, Any]) -> None:
        self.set_json_data("projections_data", value)

class FinalReport(BaseModel, JSONDataMixin):
    content_strategy_data: str = Field(..., alias="contentStrategyData")  # JSON string
    platform_strategy_data: str = Field(..., alias="platformStrategyData")  # JSON string
    production_plan_data: str = Field(..., alias="productionPlanData")  # JSON string
    growth_strategy_data: str = Field(..., alias="growthStrategyData")  # JSON string
    recommendations_data: str = Field(..., alias="recommendationsData")  # JSON string
    metrics_data: str = Field(..., alias="metricsData")  # JSON string

    model_config = {
        "json_schema_extra": {
            "required": ["contentStrategyData", "platformStrategyData", "productionPlanData", "growthStrategyData", "recommendationsData", "metricsData"],
            "additionalProperties": False
        }
    }
    
    @property
    def content_strategy(self) -> Dict[str, Any]:
        return self.get_json_data("content_strategy_data")
    
    @content_strategy.setter
    def content_strategy(self, value: Dict[str, Any]) -> None:
        self.set_json_data("content_strategy_data", value)
    
    @property
    def platform_strategy(self) -> Dict[str, Any]:
        return self.get_json_data("platform_strategy_data")
    
    @platform_strategy.setter
    def platform_strategy(self, value: Dict[str, Any]) -> None:
        self.set_json_data("platform_strategy_data", value)
    
    @property
    def production_plan(self) -> Dict[str, Any]:
        return self.get_json_data("production_plan_data")
    
    @production_plan.setter
    def production_plan(self, value: Dict[str, Any]) -> None:
        self.set_json_data("production_plan_data", value)
    
    @property
    def growth_strategy(self) -> Dict[str, Any]:
        return self.get_json_data("growth_strategy_data")
    
    @growth_strategy.setter
    def growth_strategy(self, value: Dict[str, Any]) -> None:
        self.set_json_data("growth_strategy_data", value)
    
    @property
    def recommendations(self) -> Dict[str, Any]:
        return self.get_json_data("recommendations_data")
    
    @recommendations.setter
    def recommendations(self, value: Dict[str, Any]) -> None:
        self.set_json_data("recommendations_data", value)
    
    @property
    def metrics(self) -> Dict[str, Any]:
        return self.get_json_data("metrics_data")
    
    @metrics.setter
    def metrics(self, value: Dict[str, Any]) -> None:
        self.set_json_data("metrics_data", value)

class SmartNotesResponse(BaseModel, JSONDataMixin):
    status: str
    original_note: str = Field(..., alias="originalNote")
    categorization_analysis: str = Field(..., alias="categorizationAnalysis")  # JSON string
    platform_optimization: str = Field(..., alias="platformOptimization")  # JSON string
    production_planning: str = Field(..., alias="productionPlanning")  # JSON string
    monetization_growth: str = Field(..., alias="monetizationGrowth")  # JSON string
    final_report: str = Field(..., alias="finalReport")  # JSON string

    model_config = {
        "json_schema_extra": {
            "required": ["status", "originalNote", "categorizationAnalysis", "platformOptimization", "productionPlanning", "monetizationGrowth", "finalReport"],
            "additionalProperties": False
        }
    } 