import pytest
from fastapi.testclient import TestClient
from unittest.mock import patch, AsyncMock

from fastapi import FastAPI
from app.routes import smart_note_ideas

# Create a minimal FastAPI app for testing just this router
test_app = FastAPI()
test_app.include_router(smart_note_ideas.router)

client = TestClient(test_app)

@pytest.fixture
def mock_analyses():
    return [
        {
            "mainTopics": ["AI", "Productivity"],
            "recommendations": {"immediate": ["Try spaced repetition", "Summarize daily"]}
        }
    ]

def test_generate_smartnote_ideas_success(mock_analyses):
    with patch("app.routes.smart_note_ideas.get_smart_note_analyses_by_user", new=AsyncMock(return_value=mock_analyses)), \
         patch("app.routes.smart_note_ideas.SmartNoteGemini") as mock_agent:
        mock_agent.return_value.run.return_value = "Idea 1\nIdea 2\nIdea 3"
        response = client.post("/smart-note/ideas", params={"userId": "user123"})
        assert response.status_code == 200
        data = response.json()
        assert "ideas" in data
        assert len(data["ideas"]) == 3

def test_generate_smartnote_ideas_no_analyses():
    with patch("app.routes.smart_note_ideas.get_smart_note_analyses_by_user", new=AsyncMock(return_value=[])):
        response = client.post("/smart-note/ideas", params={"userId": "user123"})
        assert response.status_code == 404

def test_generate_smartnote_ideas_missing_userid():
    response = client.post("/smart-note/ideas")
    assert response.status_code == 422  # FastAPI validation error

def test_execute_smartnote_idea_success():
    with patch("app.routes.smart_note_ideas.SmartNoteGemini") as mock_agent:
        mock_agent.return_value.run.return_value = "Generated content"
        payload = {"userId": "user123", "idea": "A new idea", "note": "Some note", "context": {"foo": "bar"}}
        response = client.post("/smart-note/ideas/execute", json=payload)
        assert response.status_code == 200
        data = response.json()
        assert data["result"] == "Generated content"

def test_execute_smartnote_idea_missing_fields():
    # Missing userId
    payload = {"idea": "A new idea"}
    response = client.post("/smart-note/ideas/execute", json=payload)
    assert response.status_code == 422

    # Missing idea
    payload = {"userId": "user123"}
    response = client.post("/smart-note/ideas/execute", json=payload)
    assert response.status_code == 422 