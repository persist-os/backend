"""
Smart Note Agent System

This module implements a multi-agent system for analyzing content creator notes and generating
comprehensive, data-driven insights using specialized agents for different aspects of content creation.
"""

from agno.agent import Agent
from agno.tools.googlesearch import GoogleSearchTools

from app.config import OPENAI_API_KEY, OPENAI_API_BASE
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
from agno.models.azure import AzureOpenAI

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
        except FileNotFoundError as e:
            print(f"Error: Required prompt file '{prompt_name}' not found")
            raise
    return prompts

def create_categorization_agent(prompts, user_info: dict):
    """Create the categorization and analysis agent."""
    context = {
        "user_info": user_info
    }
    return Agent(
        name="Categorization Analysis Agent",
        role="Analyze and categorize content",
        model=AzureOpenAI(
            id="gpt-4o",
            api_key=OPENAI_API_KEY,
            azure_endpoint=OPENAI_API_BASE
        ),
        instructions=prompts['categorization_analysis_instructions'],
        description="You analyze and categorize content, providing detailed insights and trends.",
        response_model=CategorizationAnalysisOutput,
        structured_outputs=True,
        parse_response=True,
        debug_mode=True,
        context=context,
        add_context=True
    )

def create_platform_optimization_agent(prompts, user_info: dict):
    """Create the platform optimization agent."""
    context = {
        "user_info": user_info
    }
    return Agent(
        name="Platform Optimization Agent",
        role="Optimize content for platforms",
        model=AzureOpenAI(
            id="gpt-4o",
            api_key=OPENAI_API_KEY,
            azure_endpoint=OPENAI_API_BASE
        ),
        instructions=prompts['platform_optimization_instructions'] + "\n\nIMPORTANT: All JSON fields must be valid JSON strings. For example:\n" +
        """platform_strategies_data: '{"strategy1": {"details": "..."}, "strategy2": {"details": "..."}}'
        cross_platform_strategy_data: '{"recommendations": ["rec1", "rec2"], "details": "..."}'
        performance_metrics_data: '{"metric1": value1, "metric2": value2}'""",
        description="You optimize content strategy for different platforms.",
        response_model=PlatformOptimizationOutput,
        structured_outputs=True,
        parse_response=True,
         debug_mode=True,
        context=context,
        add_context=True
    )

def create_production_planning_agent(prompts, user_info: dict):
    """Create the production planning agent."""
    context = {
        "user_info": user_info
    }
    return Agent(
        name="Production Planning Agent",
        role="Plan content production",
        model=AzureOpenAI(
            id="gpt-4o",
            api_key=OPENAI_API_KEY,
            azure_endpoint=OPENAI_API_BASE
        ),
        instructions=prompts['production_planning_instructions'] + "\n\nIMPORTANT: All JSON fields must be valid JSON strings. For example:\n" +
        """workflow_data: '{"steps": ["step1", "step2"], "timeline": "..."}'
        resources_data: '{"required": ["resource1", "resource2"], "optional": ["resource3"]}'""",
        description="You create detailed production plans and requirements.",
        response_model=ProductionPlanningOutput,
        structured_outputs=True,
        parse_response=True,
        debug_mode=True,
        context=context,
        add_context=True
    )

def create_monetization_agent(prompts, user_info: dict):
    """Create the monetization and growth agent."""
    context = {
        "user_info": user_info
    }
    return Agent(
        name="Monetization Growth Agent",
        role="Optimize revenue and growth",
        model=AzureOpenAI(
            id="gpt-4o",
            api_key=OPENAI_API_KEY,
            azure_endpoint=OPENAI_API_BASE
        ),
        instructions=prompts['monetization_growth_instructions'] + "\n\nIMPORTANT: All JSON fields must be valid JSON strings. For example:\n" +
        """growth_strategy_data: '{"strategies": ["strategy1", "strategy2"], "timeline": "..."}'
        direct_revenue_data: '{"sources": ["source1", "source2"], "projections": {...}}'""",
        description="You develop monetization strategies and growth plans.",
        response_model=MonetizationGrowthOutput,
        structured_outputs=True,
        parse_response=True,
        debug_mode=True,
        context=context,
        add_context=True
    )

def create_references_agent(prompts, user_info: dict):
    """Create the references agent that generates AI insights based on other agents' outputs."""
    context = {
        "user_info": user_info
    }
    return Agent(
        name="References Agent",
        role="Generate AI insights and references",
        model=AzureOpenAI(
            id="gpt-4o",
            api_key=OPENAI_API_KEY,
            azure_endpoint=OPENAI_API_BASE
        ),
        instructions=prompts['references_instructions'] + "\n\nIMPORTANT: All JSON fields must be valid JSON strings. For example:\n" +
        """references: '{"references": [{"type": "ai_insight", "content": "Based on your engagement patterns..."}]}'""",
        description="You analyze outputs from other agents to generate valuable AI insights and references.",
        response_model=ReferencesOutput,
        structured_outputs=True,
        parse_response=True,
        debug_mode=True,
        context=context,
        add_context=True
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

def create_smart_note_agent(note: str, user_info: dict, prompts: dict) -> Agent:
    """
    Create the main smart note agent that orchestrates all specialized agents.

    Args:
        note: The note text to analyze
        user_info: User information from Convex
        prompts: Dictionary of loaded prompts

    Returns:
        Agent: The main smart note agent
    """
    # Create context from user data
    context = {
        "user_info": user_info,
        "note": note
    }

    return Agent(
        name="Smart Note Agent",
        role="Orchestrate content analysis",
        model=AzureOpenAI(
            id="gpt-4o",
            api_key=OPENAI_API_KEY,
            azure_endpoint=OPENAI_API_BASE
        ),
        instructions=prompts['instructions'],
        description=prompts['description'],
        response_model=SmartNotesResponse,
        structured_outputs=True,
        parse_response=True,
        debug_mode=False,
        context=context,
        add_context=True
    )

def process_note(note: str, user_id: str) -> SmartNotesResponse:
    """
    Process a note and generate insights using the smart note system.

    Args:
        note: The note text to analyze
        user_id: The ID of the creator

    Returns:
        SmartNotesResponse containing the analysis results
    """
    try:
        # Get user info from Convex
        user_info = convex_toolkit.get_creator_by_id(user_id)
        
        # Load all required prompts
        prompts = load_prompts()
        
        # Create all specialized agents with user info context
        categorization_agent = create_categorization_agent(prompts, user_info)
        platform_agent = create_platform_optimization_agent(prompts, user_info)
        production_agent = create_production_planning_agent(prompts, user_info)
        monetization_agent = create_monetization_agent(prompts, user_info)
        references_agent = create_references_agent(prompts, user_info)
        
        # Run each agent in sequence
        print("\nRunning Categorization Analysis...")
        categorization_message = f"Note: {note}"
        categorization_result = categorization_agent.run(message=categorization_message).content
        print(f"✓ Categorization Analysis Complete")
        
        print("\nRunning Platform Optimization...")
        platform_result = platform_agent.run(message=note).content
        print(f"✓ Platform Optimization Complete")
        
        print("\nRunning Production Planning...")
        production_message = f"Note: {note}"
        production_result = production_agent.run(message=production_message).content
        print(f"✓ Production Planning Complete")
        
        print("\nRunning Monetization Analysis...")
        monetization_result = monetization_agent.run(message=note).content
        print(f"✓ Monetization Analysis Complete")
        
        # Generate references using all previous results
        print("\nGenerating AI References and Insights...")
        references_message = f"""Analyze the following agent outputs to generate data-driven insights:

Original Note:
{note}

Categorization Analysis:
{categorization_result}

Platform Optimization:
{platform_result}

Production Planning:
{production_result}

Monetization Analysis:
{monetization_result}

Focus on extracting specific metrics and patterns:
1. Search trends and seasonal patterns from trend_analysis
2. Platform-specific performance metrics (engagement rates, save rates, etc.)
3. Optimal posting times and content format preferences
4. Production timeline opportunities based on trends
5. Revenue potential based on engagement patterns

Generate AI insights and references that combine these data points into actionable recommendations.
Each insight should include specific numbers, timing recommendations, or platform-specific details.
"""
        references_result = references_agent.run(message=references_message).content
        print(f"✓ References Generation Complete")
        
        # Convert Pydantic model outputs to dictionaries
        categorization_dict = categorization_result.model_dump() if hasattr(categorization_result, 'model_dump') else {}
        platform_dict = platform_result.model_dump() if hasattr(platform_result, 'model_dump') else {}
        production_dict = production_result.model_dump() if hasattr(production_result, 'model_dump') else {}
        monetization_dict = monetization_result.model_dump() if hasattr(monetization_result, 'model_dump') else {}
        references_dict = references_result.model_dump() if hasattr(references_result, 'model_dump') else {}
        
        # Create final report combining all results
        final_report = {
            "contentStrategy": categorization_dict,
            "platformStrategy": platform_dict,
            "productionPlan": production_dict,
            "growthStrategy": monetization_dict,
            "recommendations": references_dict
        }
        
        # Convert all results to JSON strings
        return SmartNotesResponse(
            status="success",
            originalNote=note,
            categorizationAnalysis=json.dumps(categorization_dict),
            platformOptimization=json.dumps(platform_dict),
            productionPlanning=json.dumps(production_dict),
            monetizationGrowth=json.dumps(monetization_dict),
            references=json.dumps(references_dict),
            finalReport=json.dumps(final_report)
        )
        
    except Exception as e:
        print(f"Error processing note: {str(e)}")
        # Return error response with empty JSON objects
        return SmartNotesResponse(
            status="error",
            originalNote=note,
            categorizationAnalysis="{}",
            platformOptimization="{}",
            productionPlanning="{}",
            monetizationGrowth="{}",
            references="{}",
            finalReport="{}"
        )

def main():
    # Example usage
    note = "Example note content"
    user_id = "j973xtdbf2b11wd9f0b14hy5dx7bs3v0"
    
    try:
        result = process_note(note, user_id)
        print(result)
    except Exception as e:
        print(f"Error processing note: {str(e)}")

if __name__ == "__main__":
    main()
