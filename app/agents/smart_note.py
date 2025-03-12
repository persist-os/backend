"""
Smart Note Agent System

This module implements a multi-agent system for analyzing content creator notes and generating
comprehensive, data-driven insights using specialized agents for different aspects of content creation.
"""

from agno.agent import Agent
from agno.models.openai import OpenAIChat
from agno.models.groq import Groq
from agno.tools.googlesearch import GoogleSearchTools

from app.config import OPENAI_API_KEY, GROQ_API_KEY
from app.utility import load_prompt
from app.youtube_comment_toolkit import YouTubeCommentTools
from app.convex_toolkit import ConvexToolkit
from app.models.smart_note import (
    SmartNotesResponse,
    CategorizationAnalysisOutput,
    PlatformOptimizationOutput,
    ProductionPlanningOutput,
    MonetizationGrowthOutput,
    FinalReport,
    ReferencesOutput
)
import json

# Initialize toolkits
convex_toolkit = ConvexToolkit()
youtube_comment_toolkit = YouTubeCommentTools()

def load_prompts():
    """Load the required prompts for all agents."""
    required_prompts = [
        'instructions',
        'description',
        'categorization_analysis_instructions',
        'platform_optimization_instructions',
        'production_planning_instructions',
        'monetization_growth_instructions',
        'references_instructions'
    ]
    path = "smart_note"
    prompts = {}
    for prompt_name in required_prompts:
        try:
            prompts[prompt_name] = load_prompt(f"{path}/{prompt_name}")
            print(f"Loaded prompt: {prompt_name}")
        except FileNotFoundError as e:
            print(f"Error: Required prompt file '{prompt_name}' not found")
            raise
    return prompts

def create_categorization_agent(prompts):
    """Create the categorization and analysis agent."""
    return Agent(
        name="Categorization Analysis Agent",
        role="Analyze and categorize content",
        model=OpenAIChat(
            id="gpt-4o",
            api_key=OPENAI_API_KEY),
        instructions=prompts['categorization_analysis_instructions'],
        description="You analyze and categorize content, providing detailed insights and trends.",
        response_model=CategorizationAnalysisOutput,
        structured_outputs=True,
        parse_response=True,
        debug_mode=False
    )

def create_platform_optimization_agent(prompts):
    """Create the platform optimization agent."""
    return Agent(
        name="Platform Optimization Agent",
        role="Optimize content for platforms",
        model=OpenAIChat(
            id="gpt-4o",
            api_key=OPENAI_API_KEY),
        instructions=prompts['platform_optimization_instructions'] + "\n\nIMPORTANT: All JSON fields must be valid JSON strings. For example:\n" +
        """platform_strategies_data: '{"strategy1": {"details": "..."}, "strategy2": {"details": "..."}}'
        cross_platform_strategy_data: '{"recommendations": ["rec1", "rec2"], "details": "..."}'
        performance_metrics_data: '{"metric1": value1, "metric2": value2}'""",
        description="You optimize content strategy for different platforms.",
        response_model=PlatformOptimizationOutput,
        structured_outputs=True,
        parse_response=True,
        debug_mode=False
    )

def create_production_planning_agent(prompts):
    """Create the production planning agent."""
    return Agent(
        name="Production Planning Agent",
        role="Plan content production",
        model=OpenAIChat(
            id="gpt-4o",
            api_key=OPENAI_API_KEY),
        instructions=prompts['production_planning_instructions'] + "\n\nIMPORTANT: All JSON fields must be valid JSON strings. For example:\n" +
        """workflow_data: '{"steps": ["step1", "step2"], "timeline": "..."}'
        resources_data: '{"required": ["resource1", "resource2"], "optional": ["resource3"]}'""",
        description="You create detailed production plans and requirements.",
        response_model=ProductionPlanningOutput,
        structured_outputs=True,
        parse_response=True,
        debug_mode=False
    )

def create_monetization_agent(prompts):
    """Create the monetization and growth agent."""
    return Agent(
        name="Monetization Growth Agent",
        role="Optimize revenue and growth",
        model=OpenAIChat(
            id="gpt-4o",
            api_key=OPENAI_API_KEY),
        instructions=prompts['monetization_growth_instructions'] + "\n\nIMPORTANT: All JSON fields must be valid JSON strings. For example:\n" +
        """growth_strategy_data: '{"strategies": ["strategy1", "strategy2"], "timeline": "..."}'
        direct_revenue_data: '{"sources": ["source1", "source2"], "projections": {...}}'""",
        description="You develop monetization strategies and growth plans.",
        response_model=MonetizationGrowthOutput,
        structured_outputs=True,
        parse_response=True,
        debug_mode=False
    )

def create_references_agent(prompts):
    """Create the references agent that generates AI insights based on other agents' outputs."""
    return Agent(
        name="References Agent",
        role="Generate AI insights and references",
        model=OpenAIChat(
            id="gpt-4o",
            api_key=OPENAI_API_KEY),
        instructions=prompts['references_instructions'] + "\n\nIMPORTANT: All JSON fields must be valid JSON strings. For example:\n" +
        """references: '{"references": [{"type": "ai_insight", "content": "Based on your engagement patterns..."}]}'""",
        description="You analyze outputs from other agents to generate valuable AI insights and references.",
        response_model=ReferencesOutput,
        structured_outputs=True,
        parse_response=True,
        debug_mode=False
    )

def print_json_pretty(data, indent=2):
    """Print JSON data in a pretty, readable format."""
    if isinstance(data, str):
        try:
            data = json.loads(data)
        except json.JSONDecodeError:
            pass
    if isinstance(data, dict):
        print(json.dumps(data, indent=indent, ensure_ascii=False))
    else:
        print(data)

def print_section_header(title):
    """Print a section header with decorative formatting."""
    print(f"\n{'='*80}")
    print(f"  {title}")
    print(f"{'='*80}\n")

def safe_json_dumps(obj, field_name="unknown"):
    """
    Safely convert an object to a JSON string with detailed error reporting.
    
    Args:
        obj: Object to convert to JSON
        field_name: Name of the field for error reporting
    
    Returns:
        JSON string or empty JSON object string on error
    """
    try:
        if obj is None:
            print(f"Warning: {field_name} is None")
            return "{}"
            
        if isinstance(obj, str):
            # Handle potential nested JSON strings
            try:
                # First try to parse it as JSON
                parsed = json.loads(obj)
                # If it's already a valid JSON string, return it
                if isinstance(parsed, dict):
                    return obj
                elif isinstance(parsed, str):
                    # It might be a nested JSON string
                    try:
                        nested = json.loads(parsed)
                        if isinstance(nested, dict):
                            return parsed
                    except json.JSONDecodeError:
                        pass
                print(f"Warning: {field_name} JSON string does not decode to dict, got {type(parsed)}")
                return "{}"
            except json.JSONDecodeError as e:
                print(f"Warning: Invalid JSON string in {field_name}: {str(e)}")
                return "{}"
        
        if isinstance(obj, dict):
            try:
                # Ensure all values are JSON serializable
                return json.dumps(obj, default=str)
            except TypeError as e:
                print(f"Warning: Dict in {field_name} contains non-serializable values: {str(e)}")
                return "{}"
            
        if hasattr(obj, "model_dump"):
            try:
                dump = obj.model_dump()
                # Ensure the dumped data is a dict
                if not isinstance(dump, dict):
                    print(f"Warning: model_dump() for {field_name} did not return a dict, got {type(dump)}")
                    return "{}"
                return json.dumps(dump, default=str)
            except Exception as e:
                print(f"Warning: Error in model_dump() for {field_name}: {str(e)}")
                return "{}"
            
        print(f"Warning: Unexpected type for {field_name}: {type(obj)}")
        return "{}"
    except Exception as e:
        print(f"Warning: Error processing {field_name}: {str(e)}")
        return "{}"

def safe_get_recommendations(strategy_dict, field_name="unknown"):
    """
    Safely get recommendations from a strategy dictionary with error reporting.
    
    Args:
        strategy_dict: Dictionary or JSON string containing recommendations
        field_name: Name of the field for error reporting
    
    Returns:
        List of recommendations or empty list on error
    """
    try:
        if strategy_dict is None:
            print(f"Warning: {field_name} is None")
            return []
            
        if isinstance(strategy_dict, str):
            try:
                strategy_dict = json.loads(strategy_dict)
            except json.JSONDecodeError as e:
                print(f"Warning: Invalid JSON in {field_name}: {str(e)}")
                return []
                
        if not isinstance(strategy_dict, dict):
            print(f"Warning: Expected dict for {field_name}, got {type(strategy_dict)}")
            return []
            
        recommendations = strategy_dict.get("recommendations", [])
        if not isinstance(recommendations, list):
            print(f"Warning: Recommendations in {field_name} is not a list, got {type(recommendations)}")
            return []
            
        return recommendations
    except Exception as e:
        print(f"Warning: Error processing recommendations in {field_name}: {str(e)}")
        return []

def process_note(note: str, user_data: str, prompts: dict):
    """
    Process a content creator's note by running each specialized agent independently.
    
    Args:
        note: The content creator's note to analyze
        user_data: User-specific context information (only used for first agent)
        prompts: Dictionary containing all agent prompts
    
    Returns:
        SmartNotesResponse: Comprehensive analysis from all agents
    """
    try:
        # Create all agents
        categorization_agent = create_categorization_agent(prompts)
        platform_agent = create_platform_optimization_agent(prompts)
        production_agent = create_production_planning_agent(prompts)
        monetization_agent = create_monetization_agent(prompts)
        references_agent = create_references_agent(prompts)
        
        # First agent gets note + user context
        print("\nRunning Categorization Analysis...")
        categorization_message = note + "\n\nPlease output in JSON. User Context:\n" + user_data
        categorization_run = categorization_agent.run(message=categorization_message)
        categorization_response = categorization_run.content
        print(f"✓ Categorization Analysis Complete (model: {categorization_run.model})")
        
        # Other agents get just the note
        print("\nRunning Platform Optimization...")
        platform_run = platform_agent.run(message=note)
        platform_response = platform_run.content
        print(f"✓ Platform Optimization Complete (model: {platform_run.model})")
        
        print("\nRunning Production Planning...")
        production_message ="\n\nNote:" + note + "\n\nUser Context:\n" + user_data
        production_run = production_agent.run(message=production_message)
        production_response = production_run.content
        print(f"✓ Production Planning Complete (model: {production_run.model})")
        
        print("\nRunning Monetization Analysis...")
        monetization_run = monetization_agent.run(message=note)
        monetization_response = monetization_run.content
        print(f"✓ Monetization Analysis Complete (model: {monetization_run.model})")
        
        # References agent gets all previous outputs
        print("\nGenerating AI References and Insights...")
        references_message = f"""Analyze the following agent outputs to generate data-driven insights:

Original Note:
{note}

Categorization Analysis:
{json.dumps(categorization_response.model_dump(), indent=2)}

Platform Optimization:
{json.dumps(platform_response.model_dump(), indent=2)}

Production Planning:
{json.dumps(production_response.model_dump(), indent=2)}

Monetization Analysis:
{json.dumps(monetization_response.model_dump(), indent=2)}

Focus on extracting specific metrics and patterns:
1. Search trends and seasonal patterns from trend_analysis
2. Platform-specific performance metrics (engagement rates, save rates, etc.)
3. Optimal posting times and content format preferences
4. Production timeline opportunities based on trends
5. Revenue potential based on engagement patterns

Generate AI insights and references that combine these data points into actionable recommendations.
Each insight should include specific numbers, timing recommendations, or platform-specific details.
Format your response exactly as specified in the instructions.
"""
        references_run = references_agent.run(message=references_message)
        references_response = references_run.content
        print(f"✓ References Generation Complete (model: {references_run.model})")
        
        # Print thinking process for each agent if available
        for run_response, agent_name in [
            (categorization_run, "Categorization"),
            (platform_run, "Platform"),
            (production_run, "Production"),
            (monetization_run, "Monetization"),
            (references_run, "References")
        ]:
            if run_response.thinking:
                print(f"\n{agent_name} Agent Thinking Process:")
                print(run_response.thinking)
        
        # Combine all responses into the final response structure
        try:
            # Process each response - handle both string and model responses
            def process_agent_response(response, field_name):
                if isinstance(response, str):
                    try:
                        return json.loads(response)
                    except json.JSONDecodeError:
                        print(f"Warning: Invalid JSON in {field_name}")
                        return {}
                elif hasattr(response, "model_dump"):
                    return response.model_dump()
                else:
                    print(f"Warning: Unexpected response type for {field_name}: {type(response)}")
                    return {}

            cat_response_dict = process_agent_response(categorization_response, "categorization_response")
            plat_response_dict = process_agent_response(platform_response, "platform_response")
            prod_response_dict = process_agent_response(production_response, "production_response")
            mon_response_dict = process_agent_response(monetization_response, "monetization_response")
            
            # Extract values safely with defaults
            def safe_get_value(data, key, default=""):
                if isinstance(data, dict):
                    return data.get(key, default)
                return default

            # Extract and validate platform strategies
            platform_strategies = safe_get_value(plat_response_dict, "platform_strategies", "{}")
            if isinstance(platform_strategies, str):
                try:
                    platform_strategies = json.loads(platform_strategies)
                except json.JSONDecodeError:
                    platform_strategies = {}
            
            # Extract and validate growth strategy
            growth_strategy = safe_get_value(mon_response_dict, "growth_strategy", "{}")
            if isinstance(growth_strategy, str):
                try:
                    growth_strategy = json.loads(growth_strategy)
                except json.JSONDecodeError:
                    growth_strategy = {}
            
            # Extract and validate performance metrics
            performance_metrics = safe_get_value(plat_response_dict, "performance_metrics", "{}")
            if isinstance(performance_metrics, str):
                try:
                    performance_metrics = json.loads(performance_metrics)
                except json.JSONDecodeError:
                    performance_metrics = {}
            
            final_report = {
                "contentStrategy": {
                    "overview": safe_get_value(cat_response_dict, "core_idea"),
                    "marketAnalysis": safe_get_value(cat_response_dict, "trend_analysis")
                },
                "platformStrategy": platform_strategies,
                "productionPlan": {
                    "contentType": safe_get_value(prod_response_dict, "content_type"),
                    "equipment": safe_get_value(prod_response_dict, "essential_equipment", []),
                    "schedule": safe_get_value(prod_response_dict, "shooting_schedule", "{}"),
                    "teamRoles": safe_get_value(prod_response_dict, "team_roles", "{}"),
                    "costConsiderations": safe_get_value(prod_response_dict, "cost_considerations", "")
                },
                "growthStrategy": growth_strategy,
                "recommendations": [
                    *safe_get_value(cat_response_dict, "key_themes", []),
                    *safe_get_recommendations(
                        safe_get_value(plat_response_dict, "cross_platform_strategy", {}),
                        "cross_platform_strategy"
                    )
                ],
                "metrics": performance_metrics
            }

            response_dict = {
                "status": "success",
                "originalNote": note,
                "categorizationAnalysis": json.dumps(cat_response_dict),
                "platformOptimization": json.dumps(plat_response_dict),
                "productionPlanning": json.dumps(prod_response_dict),
                "monetizationGrowth": json.dumps(mon_response_dict),
                "references": json.dumps(references_response.model_dump()),
                "finalReport": json.dumps(final_report)
            }
        except Exception as e:
            print(f"Error constructing response dict: {str(e)}")
            print("Traceback:")
            import traceback
            traceback.print_exc()
            response_dict = {
                "status": "error",
                "originalNote": note,
                "categorizationAnalysis": "{}",
                "platformOptimization": "{}",
                "productionPlanning": "{}",
                "monetizationGrowth": "{}",
                "references": "{}",
                "finalReport": "{}"
            }
        
        # Convert to SmartNotesResponse model
        try:
            full_response = SmartNotesResponse(**response_dict)
        except Exception as e:
            print(f"Warning: Error creating SmartNotesResponse: {str(e)}")
            full_response = SmartNotesResponse(
                status="error",
                originalNote=note,
                categorizationAnalysis="{}",
                platformOptimization="{}",
                productionPlanning="{}",
                monetizationGrowth="{}",
                references="{}",
                finalReport="{}"
            )
        
        # Print the response to console in a friendly format
        print_section_header("Analysis Results")
        
        print("📝 Original Note:")
        print(f"{note}\n")

        print("\n🔍 AI References and Insights:")
        print_json_pretty(references_response.references)
        
        print("🎯 Categorization Analysis:")
        print_json_pretty(categorization_response.model_dump())
        
        print("\n🔄 Platform Optimization:")
        print_json_pretty(platform_response.model_dump())
        
        print("\n💰 Monetization Strategy:")
        print_json_pretty(monetization_response.model_dump())
        
        print_section_header("Final Report Summary")
        
        print("📊 Content Strategy:")
        print(f"Overview: {categorization_response.core_idea}")
        print(f"Market Analysis: {categorization_response.trend_analysis}\n")
        
        print("🎯 Key Themes:")
        for theme in categorization_response.key_themes:
            print(f"• {theme}")
        print()
        
        print("📱 Platform Strategy:")
        print_json_pretty(platform_response.platform_strategies)
        print()
        
        print("📋 Production Plan:")
        print(f"Content Type: {production_response.content_type}")
        print("\nEssential Equipment:")
        for item in production_response.essential_equipment:
            print(f"• {item}")
        print("\nBudget-Friendly Alternatives:")
        for alt in production_response.budget_friendly_alternatives:
            print(f"• {alt}")
        print("\nLocation Considerations:")
        for consideration in production_response.location_considerations:
            print(f"• {consideration}")
        print("\nShooting Schedule:")
        print_json_pretty(production_response.shooting_schedule)
        print("\nTeam Roles:")
        print_json_pretty(production_response.team_roles)
        print("\nSolo Creator Tips:")
        for tip in production_response.solo_creator_tips:
            print(f"• {tip}")
        print(f"\nCost Considerations: {production_response.cost_considerations}")
        print()
        
        print("📈 Growth Strategy:")
        print_json_pretty(monetization_response.growth_strategy)
        print()
        
        print("🎯 Recommendations:")
        recommendations = safe_get_recommendations(platform_response.cross_platform_strategy)
        for rec in recommendations:
            print(f"• {rec}")
        print()
        
        print("📊 Performance Metrics:")
        print_json_pretty(platform_response.performance_metrics)

        return full_response
        
    except Exception as e:
        print(f"❌ Error processing note: {str(e)}")
        raise

def main():
    # Load all prompts
    prompts = load_prompts()
    
    # Get user-specific data
    user_info = convex_toolkit.get_creator_by_id("j97ccja7xdmwnjjktj5k1rnwah7bsz4e")

    sample_note = """

   title: "Summer Capsule Wardrobe Series",
  content: `Series Idea: 10 Pieces, 30 Outfits

Quick thoughts:
- Focus on sustainable brands
- Mix high-low pieces
- Show styling for different occasions
  * Work from home
  * Casual outings
  * Weekend brunch
  * Date night

Need to film:
- Try-on session
- Styling tips
- Packing demo

#fashion #sustainable #capsulewardrobe`,
  type: "idea",
  tags: ["fashion", "sustainable", "series"]

    """

    try:
        response = process_note(
            note=sample_note,
            user_data=user_info,
            prompts=prompts
        )
        print("\nProcessing complete!")

    except Exception as e:
        print(f"Error analyzing note: {str(e)}")

if __name__ == "__main__":
    main()
