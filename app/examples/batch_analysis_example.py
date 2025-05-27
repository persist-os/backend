"""
Example usage of the batch video analysis agent.
"""

import json
from app.agents.batch_video_analysis import analyze_batch_videos

def main():
    # Load the example API return data
    with open('app/youtube_toolkit/exampleapireturn.json', 'r') as f:
        example_data = json.load(f)
    
    # Extract the video analyses from the data
    video_analyses = example_data['data']
    
    # Run the batch analysis
    insights = analyze_batch_videos(video_analyses)
    
    # Print the insights in a readable format
    for category, category_insights in insights.items():
        print(f"\n=== {category.replace('_', ' ').title()} Insights ===")
        for insight in category_insights:
            print(f"\nInsight: {insight['insight']}")
            print(f"Explanation: {insight['explanation']}")

if __name__ == "__main__":
    main() 