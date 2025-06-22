"""
Models for the Smart Note Agent System

This module contains all the Pydantic models used for structured data handling in the Smart Note Agent System.
All models are designed to be compatible with OpenAI's strict schema validation.
"""

from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field
import json

# Import utility functions

__all__ = [
    # Core Smart Note Models
    'Demographics',
    'EngagementPatterns',
    'ContentPreferences',
    'AudienceInsights',
    'TrendItem',
    'CategorizationAnalysisOutput',
    'PlatformOptimizationOutput',
    'ProductionPlanningOutput',
    'MonetizationGrowthOutput',
    'ReferencesOutput',
    'FinalReport',
    'SmartNotesResponse',
    'SmartNoteRequest',
    
    # Title & Type Analysis Models
    'TitleTypeAnalysisRequest',
    'TitleTypeAnalysisResponse'
]

class JSONDataMixin:
    """Mixin class to provide JSON data handling methods."""
    
    def get_json_data(self, field_name: str) -> Dict[str, Any]:
        """Get JSON data from a field as a Python dictionary."""
        value = getattr(self, field_name)
        if not value:
            return {}
            
        if isinstance(value, dict):
            return value
            
        try:
            if isinstance(value, str):
                return json.loads(value)
            return {}
        except json.JSONDecodeError:
            return {}
    
    def set_json_data(self, field_name: str, data: Dict[str, Any]) -> None:
        """Set JSON data for a field."""
        if not data:
            setattr(self, field_name, "{}")
            return
            
        try:
            if isinstance(data, str):
                # Validate it's proper JSON
                json.loads(data)
                json_str = data
            else:
                json_str = json.dumps(data)
            setattr(self, field_name, json_str)
        except (json.JSONDecodeError, TypeError):
            setattr(self, field_name, "{}")

class Demographics(BaseModel, JSONDataMixin):
    primary_age: str = Field(..., alias="primaryAge")
    interests: List[str]
    behavior: str
    psychographics_data: str = Field(..., alias="psychographicsData")  # JSON string

    model_config = {
        "json_schema_extra": {
            "required": ["primaryAge", "interests", "behavior", "psychographicsData"],
            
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
            
        }
    }

class CategorizationAnalysisOutput(BaseModel, JSONDataMixin):
    category: str
    content_type: str = Field(..., alias="contentType")
    stage: str
    seasonal_relevance: str = Field(..., alias="seasonalRelevance")
    core_idea: str = Field(..., alias="coreIdea")
    key_themes: List[str] = Field(..., alias="keyThemes")
    trend_data: str = Field(..., alias="trendData")  # JSON string
    trend_analysis: str = Field(..., alias="trendAnalysis")  # JSON string
    audience_data: str = Field(..., alias="audienceData")  # JSON string
    platform_optimization: str = Field(..., alias="platformOptimization")  # JSON string

    model_config = {
        "json_schema_extra": {
            "required": [
                "category", "contentType", "stage", "seasonalRelevance",
                "coreIdea", "keyThemes", "trendData", "trendAnalysis",
                "audienceData", "platformOptimization"
            ],
            
        }
    }
    
    @property
    def trends(self) -> Dict[str, Any]:
        return self.get_json_data("trend_data")
    
    @trends.setter
    def trends(self, value: Dict[str, Any]) -> None:
        self.set_json_data("trend_data", value)
    
    @property
    def analysis(self) -> Dict[str, Any]:
        return self.get_json_data("trend_analysis")
    
    @analysis.setter
    def analysis(self, value: Dict[str, Any]) -> None:
        self.set_json_data("trend_analysis", value)
    
    @property
    def audience(self) -> Dict[str, Any]:
        return self.get_json_data("audience_data")
    
    @audience.setter
    def audience(self, value: Dict[str, Any]) -> None:
        self.set_json_data("audience_data", value)

class PlatformOptimizationOutput(BaseModel, JSONDataMixin):
    platform: str
    content_format: str = Field(..., alias="contentFormat")
    ideal_length: str = Field(..., alias="idealLength")
    optimal_posting_time: str = Field(..., alias="optimalPostingTime")
    posting_frequency: str = Field(..., alias="postingFrequency")
    engagement_strategies: List[str] = Field(..., alias="engagementStrategies")
    hashtag_recommendations: List[str] = Field(..., alias="hashtagRecommendations")
    algorithm_trends: str = Field(..., alias="algorithmTrends")
    cross_platform_suggestions: List[str] = Field(..., alias="crossPlatformSuggestions")
    competitor_benchmarking: str = Field(..., alias="competitorBenchmarking")
    platform_strategies: str = Field(..., alias="platformStrategies")  # JSON string
    workflow: str = Field(..., alias="workflow")  # JSON string
    performance_metrics: str = Field(..., alias="performanceMetrics")  # JSON string
    cross_platform_strategy: str = Field(..., alias="crossPlatformStrategy")  # JSON string

    model_config = {
        "json_schema_extra": {
            "required": [
                "platform", "contentFormat", "idealLength", "optimalPostingTime",
                "postingFrequency", "engagementStrategies", "hashtagRecommendations",
                "algorithmTrends", "crossPlatformSuggestions", "competitorBenchmarking",
                "platformStrategies", "workflow", "performanceMetrics", "crossPlatformStrategy"
            ],
            
        }
    }

    @property
    def strategies(self) -> Dict[str, Any]:
        return self.get_json_data("platform_strategies")
    
    @strategies.setter
    def strategies(self, value: Dict[str, Any]) -> None:
        self.set_json_data("platform_strategies", value)

    @property
    def workflow_data(self) -> Dict[str, Any]:
        return self.get_json_data("workflow")
    
    @workflow_data.setter
    def workflow_data(self, value: Dict[str, Any]) -> None:
        self.set_json_data("workflow", value)

    @property
    def metrics(self) -> Dict[str, Any]:
        return self.get_json_data("performance_metrics")
    
    @metrics.setter
    def metrics(self, value: Dict[str, Any]) -> None:
        self.set_json_data("performance_metrics", value)

    @property
    def cross_platform(self) -> Dict[str, Any]:
        return self.get_json_data("cross_platform_strategy")
    
    @cross_platform.setter
    def cross_platform(self, value: Dict[str, Any]) -> None:
        self.set_json_data("cross_platform_strategy", value)

    def display_summary(self) -> str:
        """Generate a nicely formatted summary of the platform optimization data."""
        summary = [
            f"Platform: {self.platform}",
            f"Content Format: {self.content_format}",
            f"Ideal Length: {self.ideal_length}",
            f"Optimal Posting Time: {self.optimal_posting_time}",
            f"Posting Frequency: {self.posting_frequency}",
            "\nEngagement Strategies:",
            *[f"• {strategy}" for strategy in self.engagement_strategies],
            "\nHashtag Recommendations:",
            *[f"• {tag}" for tag in self.hashtag_recommendations],
            f"\nAlgorithm Trends: {self.algorithm_trends}",
            "\nCross-Platform Suggestions:",
            *[f"• {suggestion}" for suggestion in self.cross_platform_suggestions],
            f"\nCompetitor Benchmarking: {self.competitor_benchmarking}"
        ]
        return "\n".join(summary)

class ProductionPlanningOutput(BaseModel, JSONDataMixin):
    content_type: str = Field(..., alias="contentType")
    essential_equipment: List[str] = Field(..., alias="essentialEquipment")
    budget_friendly_alternatives: List[str] = Field(..., alias="budgetFriendlyAlternatives")
    props_and_visuals: List[str] = Field(..., alias="propsAndVisuals")
    location_considerations: List[str] = Field(..., alias="locationConsiderations")
    shooting_schedule_data: str = Field(..., alias="shootingSchedule")  # JSON string
    post_production_notes_data: str = Field(..., alias="postProductionNotes")  # JSON string
    team_roles_data: str = Field(..., alias="teamRoles")  # JSON string
    solo_creator_tips: List[str] = Field(..., alias="soloCreatorTips")
    cost_considerations: str = Field(..., alias="costConsiderations")

    model_config = {
        "json_schema_extra": {
            "required": [
                "contentType", "essentialEquipment", "budgetFriendlyAlternatives",
                "propsAndVisuals", "locationConsiderations", "shootingSchedule",
                "postProductionNotes", "teamRoles", "soloCreatorTips",
                "costConsiderations"
            ],
            
        }
    }
    
    @property
    def shooting_schedule(self) -> Dict[str, Any]:
        return self.get_json_data("shooting_schedule_data")
    
    @shooting_schedule.setter
    def shooting_schedule(self, value: Dict[str, Any]) -> None:
        self.set_json_data("shooting_schedule_data", value)
    
    @property
    def post_production_notes(self) -> Dict[str, Any]:
        return self.get_json_data("post_production_notes_data")
    
    @post_production_notes.setter
    def post_production_notes(self, value: Dict[str, Any]) -> None:
        self.set_json_data("post_production_notes_data", value)
    
    @property
    def team_roles(self) -> List[Dict[str, Any]]:
        return self.get_json_data("team_roles_data")
    
    @team_roles.setter
    def team_roles(self, value: List[Dict[str, Any]]) -> None:
        self.set_json_data("team_roles_data", value)

class MonetizationGrowthOutput(BaseModel, JSONDataMixin):
    monetization_strategies_data: str = Field(..., alias="monetizationStrategies")  # JSON string
    growth_strategy_data: str = Field(..., alias="growthStrategy")  # JSON string
    brand_partnerships_data: str = Field(..., alias="brandPartnerships")  # JSON string
    performance_tracking_data: str = Field(..., alias="performanceTracking")  # JSON string

    model_config = {
        "json_schema_extra": {
            "required": [
                "monetizationStrategies", "growthStrategy",
                "brandPartnerships", "performanceTracking"
            ],
            
        }
    }
    
    @property
    def monetization_strategies(self) -> Dict[str, Any]:
        return self.get_json_data("monetization_strategies_data")
    
    @monetization_strategies.setter
    def monetization_strategies(self, value: Dict[str, Any]) -> None:
        self.set_json_data("monetization_strategies_data", value)
    
    @property
    def growth_strategy(self) -> Dict[str, Any]:
        return self.get_json_data("growth_strategy_data")
    
    @growth_strategy.setter
    def growth_strategy(self, value: Dict[str, Any]) -> None:
        self.set_json_data("growth_strategy_data", value)
    
    @property
    def brand_partnerships(self) -> Dict[str, Any]:
        return self.get_json_data("brand_partnerships_data")
    
    @brand_partnerships.setter
    def brand_partnerships(self, value: Dict[str, Any]) -> None:
        self.set_json_data("brand_partnerships_data", value)
    
    @property
    def performance_tracking(self) -> Dict[str, Any]:
        return self.get_json_data("performance_tracking_data")
    
    @performance_tracking.setter
    def performance_tracking(self, value: Dict[str, Any]) -> None:
        self.set_json_data("performance_tracking_data", value)

class FinalReport(BaseModel, JSONDataMixin):
    content_strategy_data: str = Field(..., alias="contentStrategyData")  # JSON string
    platform_strategy_data: str = Field(..., alias="platformStrategyData")  # JSON string
    production_plan_data: str = Field(..., alias="productionPlanData")  # JSON string
    growth_strategy_data: str = Field(..., alias="growthStrategyData")  # JSON string
    recommendations_data: str = Field(..., alias="recommendationsData")  # JSON string
    metrics_data: str = Field(..., alias="metricsData")  # JSON string

    model_config = {
        "json_schema_extra": {
            "required": [
                "contentStrategyData", "platformStrategyData", "productionPlanData",
                "growthStrategyData", "recommendationsData", "metricsData"
            ],
            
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

class ReferencesOutput(BaseModel, JSONDataMixin):
    references: str = Field(..., description="JSON string containing AI insights and references")  # JSON string

    model_config = {
        "json_schema_extra": {
            "required": ["references"],
            
        }
    }
    
    @property
    def insights(self) -> Dict[str, Any]:
        return self.get_json_data("references")
    
    @insights.setter
    def insights(self, value: Dict[str, Any]) -> None:
        self.set_json_data("references", value)

class SmartNotesResponse(BaseModel, JSONDataMixin):
    status: str
    original_note: str = Field(..., alias="originalNote")
    categorization_analysis_data: str = Field(..., alias="categorizationAnalysis")  # JSON string
    platform_optimization_data: str = Field(..., alias="platformOptimization")  # JSON string
    production_planning_data: str = Field(..., alias="productionPlanning")  # JSON string
    monetization_growth_data: str = Field(..., alias="monetizationGrowth")  # JSON string
    references_data: str = Field(..., alias="references")  # JSON string
    final_report_data: str = Field(..., alias="finalReport")  # JSON string

    model_config = {
        "json_schema_extra": {
            "required": [
                "status", "originalNote", "categorizationAnalysis",
                "platformOptimization", "productionPlanning",
                "monetizationGrowth", "references", "finalReport"
            ],
            
        }
    }
    
    @property
    def categorization_analysis(self) -> Dict[str, Any]:
        return self.get_json_data("categorization_analysis_data")
    
    @categorization_analysis.setter
    def categorization_analysis(self, value: Dict[str, Any]) -> None:
        self.set_json_data("categorization_analysis_data", value)
    
    @property
    def platform_optimization(self) -> Dict[str, Any]:
        return self.get_json_data("platform_optimization_data")
    
    @platform_optimization.setter
    def platform_optimization(self, value: Dict[str, Any]) -> None:
        self.set_json_data("platform_optimization_data", value)
    
    @property
    def production_planning(self) -> Dict[str, Any]:
        return self.get_json_data("production_planning_data")
    
    @production_planning.setter
    def production_planning(self, value: Dict[str, Any]) -> None:
        self.set_json_data("production_planning_data", value)
    
    @property
    def monetization_growth(self) -> Dict[str, Any]:
        return self.get_json_data("monetization_growth_data")
    
    @monetization_growth.setter
    def monetization_growth(self, value: Dict[str, Any]) -> None:
        self.set_json_data("monetization_growth_data", value)
    
    @property
    def references(self) -> Dict[str, Any]:
        return self.get_json_data("references_data")
    
    @references.setter
    def references(self, value: Dict[str, Any]) -> None:
        self.set_json_data("references_data", value)
    
    @property
    def final_report(self) -> Dict[str, Any]:
        return self.get_json_data("final_report_data")
    
    @final_report.setter
    def final_report(self, value: Dict[str, Any]) -> None:
        self.set_json_data("final_report_data", value)

    def display_summary(self) -> str:
        """Generate a nicely formatted summary of the response."""
        print("\n" + "="*80)
        print("Analysis Results")
        print("="*80 + "\n")
        
        print("📝 Original Note:")
        print(f"{self.original_note}\n")
        
        print("🎯 Categorization Analysis:")
        categorization_response = self.categorization_analysis
        print(f"Category: {categorization_response.get('category', '')}")
        print(f"Content Type: {categorization_response.get('contentType', '')}")
        print(f"Stage: {categorization_response.get('stage', '')}")
        print(f"Core Idea: {categorization_response.get('coreIdea', '')}")
        print("\nKey Themes:")
        for theme in categorization_response.get('keyThemes', []):
            print(f"• {theme}")
        print(f"\nTrend Analysis: {categorization_response.get('trendAnalysis', '')}")
        
        print("\n📱 Platform Optimization:")
        platform_response = self.platform_optimization
        print(json.dumps(platform_response, indent=2))
        
        print("\n⚙️ Production Planning:")
        production_response = self.production_planning
        print(f"Content Type: {production_response.get('contentType', '')}")
        print("\nEssential Equipment:")
        for item in production_response.get('essentialEquipment', []):
            print(f"• {item}")
        print("\nBudget-Friendly Alternatives:")
        for alt in production_response.get('budgetFriendlyAlternatives', []):
            print(f"• {alt}")
        print("\nLocation Considerations:")
        for consideration in production_response.get('locationConsiderations', []):
            print(f"• {consideration}")
        print("\nShooting Schedule:")
        print(json.dumps(production_response.get('shootingSchedule', '{}'), indent=2))
        print("\nTeam Roles:")
        print(json.dumps(production_response.get('teamRoles', '{}'), indent=2))
        print("\nSolo Creator Tips:")
        for tip in production_response.get('soloCreatorTips', []):
            print(f"• {tip}")
        print(f"\nCost Considerations: {production_response.get('costConsiderations', '')}")
        
        print("\n💰 Monetization Strategy:")
        monetization_response = self.monetization_growth
        print("Monetization Strategies:")
        print(json.dumps(monetization_response.get('monetizationStrategies', '{}'), indent=2))
        print("\nGrowth Strategy:")
        print(json.dumps(monetization_response.get('growthStrategy', '{}'), indent=2))
        print("\nBrand Partnerships:")
        print(json.dumps(monetization_response.get('brandPartnerships', '{}'), indent=2))
        print("\nPerformance Tracking:")
        print(json.dumps(monetization_response.get('performanceTracking', '{}'), indent=2))
        
        print("\n🔍 AI References and Insights:")
        references = self.references
        if isinstance(references, dict) and 'references' in references:
            for insight in references['references']:
                if isinstance(insight, dict):
                    print(f"• {insight.get('content', '')}")
        
        print("\n" + "="*80)
        print("Final Report Summary")
        print("="*80 + "\n")
        
        print("🔍 Key AI Insights:")
        references = self.references
        if isinstance(references, dict) and 'references' in references:
            for insight in references['references']:
                if isinstance(insight, dict):
                    print(f"• {insight.get('content', '')}")
        print()
        
        print("📊 Content Strategy:")
        final_report = self.final_report
        content_strategy = final_report.get('contentStrategy', {})
        if isinstance(content_strategy, str):
            try:
                content_strategy = json.loads(content_strategy)
            except json.JSONDecodeError:
                content_strategy = {}
        print(f"Overview: {content_strategy.get('overview', '')}")
        print(f"Market Analysis: {content_strategy.get('marketAnalysis', '')}\n")
        
        print("🎯 Key Themes:")
        for theme in final_report.get('recommendations', []):
            print(f"• {theme}")
        print()
        
        print("📱 Platform Strategy:")
        platform_strategy = platform_response.get('platformStrategies', '{}')
        if isinstance(platform_strategy, str):
            try:
                platform_strategy = json.loads(platform_strategy)
            except json.JSONDecodeError:
                platform_strategy = {}
        print(json.dumps(platform_strategy, indent=2))
        print()
        
        print("📋 Production Plan:")
        schedule = production_response.get('shootingSchedule', '{}')
        if isinstance(schedule, str):
            try:
                schedule = json.loads(schedule)
            except json.JSONDecodeError:
                schedule = {}
        print(json.dumps(schedule, indent=2))
        print()
        
        print("📈 Growth Strategy:")
        growth = monetization_response.get('growthStrategy', '{}')
        if isinstance(growth, str):
            try:
                growth = json.loads(growth)
            except json.JSONDecodeError:
                growth = {}
        print(json.dumps(growth, indent=2))
        print()
        
        print("🎯 Cross-Platform Strategy:")
        cross_platform = platform_response.get('crossPlatformStrategy', '{}')
        if isinstance(cross_platform, str):
            try:
                cross_platform = json.loads(cross_platform)
            except json.JSONDecodeError:
                cross_platform = {}
        print(json.dumps(cross_platform, indent=2))
        print()
        
        print("📊 Performance Metrics:")
        metrics = platform_response.get('performanceMetrics', '{}')
        if isinstance(metrics, str):
            try:
                metrics = json.loads(metrics)
            except json.JSONDecodeError:
                metrics = {}
        print(json.dumps(metrics, indent=2))

class SmartNoteRequest(BaseModel):
    # ...existing fields...
    title_generated: Optional[bool] = Field(False, alias="titleGenerated")

    model_config = {
        "json_schema_extra": {
            "required": [
                "status", "originalNote", "categorizationAnalysis",
                "platformOptimization", "productionPlanning",
                "monetizationGrowth", "references", "finalReport",
                "titleGenerated"
            ],
            
        }
    }

# =============================================================================
# TITLE & TYPE ANALYSIS MODELS
# =============================================================================

class TitleTypeAnalysisRequest(BaseModel):
    """Unified request for both title generation and type classification"""
    content: str = Field(..., description="Note content to analyze")
    platform: Optional[str] = Field("general", description="Platform context")
    noteId: Optional[str] = Field(None, description="Note ID to update")

class TitleTypeAnalysisResponse(BaseModel):
    """Unified response with both title and type"""
    success: bool
    title: str = Field(..., description="Generated title")
    type: str = Field(..., description="Classified note type")
    confidence: int = Field(..., description="Confidence score (0-100)")
    reasoning: str = Field(..., description="Explanation for the classification")
    message: str
    titleGenerated: bool = Field(True, description="Whether title was AI-generated")
    typeGenerated: bool = Field(True, description="Whether type was AI-generated") 