#!/usr/bin/env python3
"""
Test script for the improved context grader
"""

import asyncio
import sys
import os

# Add the app directory to the Python path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'app'))

from agents.chat_engine.context_grader import context_grader

async def test_context_grader():
    """Test the context grader with sample data"""
    
    # Test query
    query = "What is machine learning?"
    
    # Sample vector search results
    vector_results = [
        {
            "_id": "test1",
            "title": "Machine Learning Basics",
            "contentType": "article",
            "content": "Machine learning is a subset of artificial intelligence that focuses on developing algorithms and statistical models that enable computers to learn and make decisions without being explicitly programmed. It involves training models on data to recognize patterns and make predictions.",
            "score": 0.85
        },
        {
            "_id": "test2", 
            "title": "Email about lunch meeting",
            "contentType": "email",
            "content": "Hi team, let's meet for lunch tomorrow at 12 PM to discuss the quarterly reports. We'll be meeting at the Italian restaurant downtown. Please confirm your attendance.",
            "score": 0.12
        },
        {
            "_id": "test3",
            "title": "AI and Deep Learning",
            "contentType": "article", 
            "content": "Deep learning is a specialized subset of machine learning that uses neural networks with multiple layers to analyze data. It's particularly effective for image recognition, natural language processing, and speech recognition tasks.",
            "score": 0.78
        }
    ]
    
    print(f"Testing context grader with query: '{query}'")
    print(f"Vector results count: {len(vector_results)}")
    print("="*60)
    
    # Run the grader
    result = await context_grader.grade_context_relevance(query, vector_results)
    
    print(f"\nGrading Results:")
    print(f"Total items processed: {result['grading_summary']['total_items']}")
    print(f"Relevant items found: {result['grading_summary']['relevant_items']}")
    print(f"Confidence score: {result['grading_summary']['confidence_score']:.2f}")
    print(f"Success rate: {result['grading_summary']['relevant_items']}/{result['grading_summary']['total_items']}")
    
    print(f"\nRelevant items:")
    for item in result['relevant_context']:
        print(f"- {item['title']} (score: {item['relevance_score']:.2f})")
        print(f"  Reason: {item['relevance_reason']}")
    
    print(f"\nCheck 'grader_log.txt' for detailed logging!")

if __name__ == "__main__":
    asyncio.run(test_context_grader()) 