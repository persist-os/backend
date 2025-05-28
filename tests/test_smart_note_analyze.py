import sys
print("Python executable in test:", sys.executable)
print("Python version in test:", sys.version)

import pytest
from fastapi.testclient import TestClient
from fastapi import status, FastAPI
from app.routes import smart_note
import httpx

print("httpx version in test:", httpx.__version__)

# Create a minimal FastAPI app for isolated testing
isolated_app = FastAPI()
isolated_app.include_router(smart_note.router)

# Always override API key dependency for all tests
isolated_app.dependency_overrides[smart_note.verify_api_key] = lambda: {"user_id": "test_user"}

# --- Fixtures and Mocks ---

@pytest.fixture
def valid_api_key():
    return "Bearer heycontent_testapikey"

@pytest.fixture
def mock_convex(monkeypatch):
    # Mock get_note_by_id
    async def mock_get_note_by_id(note_id, user_id=None):
        if note_id == "valid_note":
            return {"success": True, "data": {"content": "Test note content", "type": "idea"}}
        if note_id == "empty_note":
            return {"success": True, "data": {"content": "", "type": "idea"}}
        return {"success": False, "data": None}
    monkeypatch.setattr("app.routes.smart_note.get_note_by_id", mock_get_note_by_id)

    # Mock get_previous_analyses
    async def mock_get_previous_analyses(user_id, platform, limit):
        if platform == "instagram":
            return [
                {"output": {"contentStrategy": {"overview": {"contentType": "video", "coreIdea": "AI tips"}}}, "platform": "instagram"},
                {"output": {"contentStrategy": {"overview": {"contentType": "carousel", "coreIdea": "Motivation"}}}, "platform": "instagram"},
            ]
        return []
    monkeypatch.setattr("app.routes.smart_note.get_previous_analyses", mock_get_previous_analyses)

    # Mock create_analysis and update_note_with_analysis
    async def mock_create_analysis(note_id, platform, output):
        return {"success": True, "data": {"analysisId": "analysis123"}}
    async def mock_update_note_with_analysis(note_id, analysis_id):
        return {"success": True}
    monkeypatch.setattr("app.routes.smart_note.create_analysis", mock_create_analysis)
    monkeypatch.setattr("app.routes.smart_note.update_note_with_analysis", mock_update_note_with_analysis)

    # Mock Gemini agent
    class MockAgent:
        async def analyze_note_content(self, payload):
            return '{"ideas": ["Idea 1", "Idea 2", "Idea 3"]}'
    monkeypatch.setattr("app.routes.smart_note.SmartNoteGemini", lambda: MockAgent())

# --- Tests ---

def test_analyze_success(valid_api_key, mock_convex):
    client = TestClient(isolated_app)
    response = client.post(
        "/smart-note/analyze",
        headers={"Authorization": valid_api_key},
        json={"noteId": "valid_note", "platform": "instagram"}
    )
    assert response.status_code == status.HTTP_200_OK
    data = response.json()
    assert data["success"] is True
    assert "analysisId" in data
    assert "ideas" in data["data"]

def test_analyze_no_previous_analyses(valid_api_key, mock_convex):
    client = TestClient(isolated_app)
    response = client.post(
        "/smart-note/analyze",
        headers={"Authorization": valid_api_key},
        json={"noteId": "valid_note", "platform": "youtube"}
    )
    assert response.status_code == status.HTTP_200_OK
    data = response.json()
    assert data["success"] is True
    assert "analysisId" in data

def test_analyze_invalid_note(valid_api_key, mock_convex):
    client = TestClient(isolated_app)
    response = client.post(
        "/smart-note/analyze",
        headers={"Authorization": valid_api_key},
        json={"noteId": "invalid_note", "platform": "instagram"}
    )
    assert response.status_code == status.HTTP_404_NOT_FOUND

def test_analyze_empty_note_content(valid_api_key, mock_convex):
    client = TestClient(isolated_app)
    response = client.post(
        "/smart-note/analyze",
        headers={"Authorization": valid_api_key},
        json={"noteId": "empty_note", "platform": "instagram"}
    )
    assert response.status_code == status.HTTP_404_NOT_FOUND

def test_analyze_invalid_api_key(mock_convex):
    client = TestClient(isolated_app)
    response = client.post(
        "/smart-note/analyze",
        headers={"Authorization": "Bearer invalid"},
        json={"noteId": "valid_note", "platform": "instagram"}
    )
    assert response.status_code == status.HTTP_401_UNAUTHORIZED 