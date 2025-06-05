import pytest
from fastapi.testclient import TestClient
from fastapi import status, FastAPI
from app.routes import youtube_ideas

# Create a minimal FastAPI app for isolated testing
isolated_app = FastAPI()
isolated_app.include_router(youtube_ideas.router)

# Always override API key dependency if needed (not required for these endpoints)

@pytest.fixture
def mock_convex_and_agent(monkeypatch):
    # Mock get_youtube_analyses_by_user
    async def mock_get_youtube_analyses_by_user(user_id, limit=5):
        if user_id == "no_analyses":
            return []
        # Return fake analyses with the expected flat structure
        return [
            {
                "mainTopics": ["AI", "Productivity"],
                "contentType": "Tutorial",
                "engagementTriggers": ["Question", "Call to Action"],
                "performanceScore": 8,
                "performanceScoreExplanation": "Good engagement",
                "potentialTitles": ["How to Automate Your Workflow"],
                "recommendedTopics": ["Automation"],
                "comment_keyTakeaways": ["Great tips!", "Very helpful."],
                "narrativeScore": 9,
                "narrativeScoreExplanation": "Strong narrative",
                "emotionalJourney": "Inspiring",
                "narrative_storytellingTechniques": ["Personal story"],
                "narrative_psychologicalHooks": ["Curiosity"],
                "pacingAndFlow": "Well-paced",
                "narrativeImprovements": "Add more examples",
                "engagementEnhancements": "Ask more questions",
                "cognitiveFlowOptimizations": "Shorter intro",
                "uniqueStrengths": ["Clear explanations"],
                "growthVectors": ["Expand to new topics"],
                "audienceConnection": "Relatable",
                "contentStyleEnhancements": "Use more visuals",
                "audienceTargeting": "Target beginners",
                "innovationOpportunities": "Try live Q&A"
            }
        ]
    monkeypatch.setattr("app.convex_toolkit.api.youtube_analysis.get_youtube_analyses_by_user", mock_get_youtube_analyses_by_user)

    # Mock youtube_agent.run
    class DummyAgent:
        def run(self, prompt):
            if "potentialTitles" in prompt:
                return [
                    "Video Idea 1: Automate Your Workflow",
                    "Video Idea 2: AI for Creators",
                    "Video Idea 3: Productivity Hacks"
                ]
            return "Generated content for: " + prompt
    monkeypatch.setattr("app.agents.youtube.agent", "youtube_agent", DummyAgent())

# --- Tests ---
def test_generate_youtube_ideas_success(mock_convex_and_agent):
    client = TestClient(isolated_app)
    response = client.post(
        "/smart-note/ideas/youtube",
        json={"userId": "user123", "limit": 3}
    )
    assert response.status_code == status.HTTP_200_OK
    data = response.json()
    assert "ideas" in data
    assert len(data["ideas"]) == 3
    assert any("Automate" in idea for idea in data["ideas"])

def test_generate_youtube_ideas_no_analyses(mock_convex_and_agent):
    client = TestClient(isolated_app)
    response = client.post(
        "/smart-note/ideas/youtube",
        json={"userId": "no_analyses", "limit": 3}
    )
    assert response.status_code == status.HTTP_404_NOT_FOUND

def test_execute_youtube_idea_success(mock_convex_and_agent):
    client = TestClient(isolated_app)
    response = client.post(
        "/smart-note/ideas/youtube/execute",
        json={
            "userId": "user123",
            "idea": "Video Idea 1: Automate Your Workflow",
            "note": "My note about automation",
            "context": {"extra": "context info"}
        }
    )
    assert response.status_code == status.HTTP_200_OK
    data = response.json()
    assert "result" in data
    assert "Generated content for" in data["result"] 