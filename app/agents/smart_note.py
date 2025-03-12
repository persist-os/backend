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
    FinalReport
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
        'monetization_growth_instructions'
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
        debug_mode=True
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
        debug_mode=True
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
        debug_mode=True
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
        debug_mode=True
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
        
        # Print thinking process for each agent if available
        for run_response, agent_name in [
            (categorization_run, "Categorization"),
            (platform_run, "Platform"),
            (production_run, "Production"),
            (monetization_run, "Monetization")
        ]:
            if run_response.thinking:
                print(f"\n{agent_name} Agent Thinking Process:")
                print(run_response.thinking)
        
        # Combine all responses into the final response structure
        try:
            # Validate and process each response
            cat_response_dict = safe_json_dumps(categorization_response.model_dump(), "categorization_response")
            plat_response_dict = safe_json_dumps(platform_response.model_dump(), "platform_response")
            prod_response_dict = safe_json_dumps(production_response.model_dump(), "production_response")
            mon_response_dict = safe_json_dumps(monetization_response.model_dump(), "monetization_response")
            
            # Extract and validate platform strategies
            platform_strategies = getattr(platform_response, "platform_strategies", None)
            if platform_strategies:
                platform_strategies = safe_json_dumps(platform_strategies, "platform_strategies")
            else:
                print("Warning: platform_strategies is missing")
                platform_strategies = "{}"
                
            # Extract and validate workflow
            workflow = getattr(production_response, "workflow", None)
            if workflow:
                workflow = safe_json_dumps(workflow, "workflow")
            else:
                print("Warning: workflow is missing")
                workflow = "{}"
                
            # Extract and validate growth strategy
            growth_strategy = getattr(monetization_response, "growth_strategy", None)
            if growth_strategy:
                growth_strategy = safe_json_dumps(growth_strategy, "growth_strategy")
            else:
                print("Warning: growth_strategy is missing")
                growth_strategy = "{}"
                
            # Extract and validate performance metrics
            performance_metrics = getattr(platform_response, "performance_metrics", None)
            if performance_metrics:
                performance_metrics = safe_json_dumps(performance_metrics, "performance_metrics")
            else:
                print("Warning: performance_metrics is missing")
                performance_metrics = "{}"
            
            final_report = {
                "contentStrategy": {
                    "overview": getattr(categorization_response, "core_idea", ""),
                    "marketAnalysis": getattr(categorization_response, "trend_analysis", "")
                },
                "platformStrategy": json.loads(platform_strategies),
                "productionPlan": json.loads(workflow),
                "growthStrategy": json.loads(growth_strategy),
                "recommendations": [
                    *getattr(categorization_response, "key_themes", []),
                    *safe_get_recommendations(
                        getattr(platform_response, "cross_platform_strategy", None),
                        "cross_platform_strategy"
                    )
                ],
                "metrics": json.loads(performance_metrics)
            }

            response_dict = {
                "status": "success",
                "originalNote": note,
                "categorizationAnalysis": cat_response_dict,
                "platformOptimization": plat_response_dict,
                "productionPlanning": prod_response_dict,
                "monetizationGrowth": mon_response_dict,
                "finalReport": safe_json_dumps(final_report, "final_report")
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
                finalReport="{}"
            )
        
        # Print the response to console in a friendly format
        print_section_header("Analysis Results")
        
        print("📝 Original Note:")
        print(f"{note}\n")
        
        print("🎯 Categorization Analysis:")
        print_json_pretty(categorization_response.model_dump())
        
        print("\n🔄 Platform Optimization:")
        print_json_pretty(platform_response.model_dump())
        
        print("\n⚙️ Production Planning:")
        print_json_pretty(production_response.model_dump())
        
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
        print_json_pretty(production_response.workflow)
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
        
        # Print metrics if available
        if any(run_response.metrics for run_response, _ in [
            (categorization_run, "Categorization"),
            (platform_run, "Platform"),
            (production_run, "Production"),
            (monetization_run, "Monetization")
        ]):
            print_section_header("Agent Performance Metrics")
            
            for run_response, agent_name in [
                (categorization_run, "Categorization"),
                (platform_run, "Platform"),
                (production_run, "Production"),
                (monetization_run, "Monetization")
            ]:
                if run_response.metrics:
                    print(f"\n🔍 {agent_name} Agent Metrics:")
                    print_json_pretty(run_response.metrics)
        
        return full_response
        
    except Exception as e:
        print(f"❌ Error processing note: {str(e)}")
        raise

def main():
    # Load all prompts
    prompts = load_prompts()
    
    # Get user-specific data
    user_info = convex_toolkit.get_creator_by_id("j973xtdbf2b11wd9f0b14hy5dx7bs3v0")

    sample_note = """
    everyone is suddenly obsessed with mobility. is it actually the key to longevity or just another social media trend? 
    test it for a week—strict mobility drills before every lift, daily stretching, maybe even some yoga. 
    does it actually help lifts or nah. why is gen z bringing back raw training? no apps, no trackers, no AI coaches. 
    just lifting, running, eating, sleeping. too much tech making people soft?. tried lifting without music today. 
    just raw plates clanking. feels different. maybe a video on how music affects strength?. 
    gym anxiety is still a thing for a lot of people. what actually helps?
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
