import pytest
from fastapi.testclient import TestClient
from fastapi import status, Depends, HTTPException, FastAPI
from fastapi.security import HTTPAuthorizationCredentials

# Patch: Do NOT import app.main or anything that triggers subscription/stripe code
from app.routes.smart_note import router as smart_note_router, verify_api_key as original_verify_api_key, security

# Mock API key data for testing
MOCK_API_KEY = "test_api_key"
MOCK_USER_ID = "test_user_123"

BASE_SMART_NOTE_PATH = "/smart-note"  # No /api/v1 prefix since we mount directly

async def override_verify_api_key(credentials: HTTPAuthorizationCredentials = Depends(security)):
    if credentials and credentials.scheme == "Bearer" and credentials.credentials == MOCK_API_KEY:
        return {"user_id": MOCK_USER_ID, "scopes": ["test:scope"], "key_id": "mock_key_id"}
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or missing mock API key for testing",
        headers={"WWW-Authenticate": "Bearer"},
    )

# Create a minimal FastAPI app for just this router
app = FastAPI()
app.include_router(smart_note_router)
app.dependency_overrides[original_verify_api_key] = override_verify_api_key

client = TestClient(app)

@pytest.fixture(scope="module")
def auth_headers():
    return {"Authorization": f"Bearer {MOCK_API_KEY}"}

def test_smart_note_crud_workflow(auth_headers):
    note_id = None
    created_at_ts = 1678886400000 # Example timestamp

    # 1. Save a new Smart Note
    save_payload = {
        "userId": MOCK_USER_ID,
        "content": "Original test note content",
        "platform": "web",
        "createdAt": created_at_ts,
        "type": "brainstorm"
    }
    response_save = client.post(f"{BASE_SMART_NOTE_PATH}/save", json=save_payload, headers=auth_headers)
    assert response_save.status_code == status.HTTP_200_OK
    save_data = response_save.json()
    assert save_data["success"] is True
    assert "noteId" in save_data
    note_id = save_data["noteId"]
    assert note_id is not None
    print(f"Saved note with ID: {note_id}")

    # 2. Get the Smart Note by ID
    response_get_id = client.get(f"{BASE_SMART_NOTE_PATH}/{note_id}", headers=auth_headers)
    assert response_get_id.status_code == status.HTTP_200_OK
    get_id_data = response_get_id.json()
    assert get_id_data["success"] is True
    assert get_id_data["data"]["_id"] == note_id
    assert get_id_data["data"]["content"] == "Original test note content"
    assert get_id_data["data"]["userId"] == MOCK_USER_ID
    print(f"Fetched note by ID: {get_id_data['data']}")

    # 3. Get Smart Notes by User ID
    response_get_user = client.get(f"{BASE_SMART_NOTE_PATH}/user/{MOCK_USER_ID}", headers=auth_headers)
    assert response_get_user.status_code == status.HTTP_200_OK
    get_user_data = response_get_user.json()
    assert get_user_data["success"] is True
    assert isinstance(get_user_data["data"], list)
    assert any(note["_id"] == note_id for note in get_user_data["data"])
    print(f"Fetched notes for user {MOCK_USER_ID}, found {len(get_user_data['data'])} notes.")

    # 4. Update the Smart Note (PUT)
    update_payload_put = {
        "content": "Updated content via PUT",
        "platform": "mobile",
        "type": "idea"
    }
    response_update_put = client.put(f"{BASE_SMART_NOTE_PATH}/{note_id}", json=update_payload_put, headers=auth_headers)
    assert response_update_put.status_code == status.HTTP_200_OK
    update_put_data = response_update_put.json()
    assert update_put_data["success"] is True
    assert update_put_data["message"] == "Note updated successfully"
    
    # Verify PUT update
    response_get_after_put = client.get(f"{BASE_SMART_NOTE_PATH}/{note_id}", headers=auth_headers)
    assert response_get_after_put.json()["data"]["content"] == "Updated content via PUT"
    assert response_get_after_put.json()["data"]["platform"] == "mobile"
    assert response_get_after_put.json()["data"]["type"] == "idea"
    print("Note updated via PUT successfully.")

    # 5. Update the Smart Note (PATCH)
    update_payload_patch = {
        "content": "Further updated content via PATCH",
        "type": "brainstorm"
    }
    response_update_patch = client.patch(f"{BASE_SMART_NOTE_PATH}/{note_id}", json=update_payload_patch, headers=auth_headers)
    assert response_update_patch.status_code == status.HTTP_200_OK
    update_patch_data = response_update_patch.json()
    assert update_patch_data["success"] is True
    assert update_patch_data["message"] == "Note updated successfully"

    # Verify PATCH update
    response_get_after_patch = client.get(f"{BASE_SMART_NOTE_PATH}/{note_id}", headers=auth_headers)
    assert response_get_after_patch.json()["data"]["content"] == "Further updated content via PATCH"
    assert response_get_after_patch.json()["data"]["type"] == "brainstorm"
    assert response_get_after_patch.json()["data"]["platform"] == "mobile"
    print("Note updated via PATCH successfully.")

    # 6. Delete the Smart Note
    response_delete = client.delete(f"{BASE_SMART_NOTE_PATH}/{note_id}", headers=auth_headers)
    assert response_delete.status_code == status.HTTP_200_OK
    delete_data = response_delete.json()
    assert delete_data["success"] is True
    assert delete_data["message"] == "Note deleted successfully"
    print(f"Deleted note with ID: {note_id}")

    # 7. Verify Deletion (try to get the note again)
    response_get_deleted = client.get(f"{BASE_SMART_NOTE_PATH}/{note_id}", headers=auth_headers)
    assert response_get_deleted.status_code == status.HTTP_404_NOT_FOUND # Assuming 404 for not found
    print("Verified note is deleted (GET returned 404).")

# To run this test:
# 1. Save it as a Python file (e.g., tests/test_smart_note_api.py).
# 2. Make sure you have pytest installed (`pip install pytest`).
# 3. Navigate to your project's root directory in the terminal.
# 4. Run `pytest`.

# Cleanup dependency override after tests if running in a larger suite,
# though TestClient typically isolates app instances.
# For standalone script, this might not be strictly necessary but good practice.
# def teardown_module(module):
#     app.dependency_overrides = {}
#     print("Cleaned up dependency overrides.") 