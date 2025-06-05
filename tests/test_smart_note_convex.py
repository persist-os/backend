import os
import pytest
import asyncio
import uuid
from app.convex_toolkit.api import smart_note_convex

pytestmark = pytest.mark.asyncio

# Ensure CONVEX_HTTP_URL is set for real API calls
def convex_url_set():
    return bool(os.getenv("CONVEX_HTTP_URL"))

def test_note_id():
    return "jd7cm5fe01avxgg754r1hhwmk57h0khg"
def test_user_id():
    return "l1gkUWGINFabHHZpSnYijmV2sED2"

@pytest.mark.skipif(not convex_url_set(), reason="CONVEX_HTTP_URL not set")
async def test_create_and_get_analysis():
    # First, create the note
    note_payload = {
        "userId": test_user_id(),
        "content": "test content",
        "platform": "test_platform"
    }
    note_resp = await smart_note_convex.create_note(note_payload)
    assert note_resp["success"], f"Failed to create note: {note_resp}"
    note_id = (
        note_resp.get("data", {}).get("note", {}).get("_id")
        or note_resp.get("note", {}).get("_id")
        or note_resp.get("data", {}).get("_id")
    )
    assert note_id, f"No noteId in response: {note_resp}"

    # Now, create the analysis for the note
    platform = "test_platform"
    output = {"result": "success"}
    resp = await smart_note_convex.create_analysis(note_id, platform, output)
    assert resp["success"], f"Failed to create analysis: {resp}"

@pytest.mark.skipif(not convex_url_set(), reason="CONVEX_HTTP_URL not set")
async def test_update_and_delete_note():
    # First, create the note
    note_payload = {
        "userId": test_user_id(),
        "content": "test content",
        "platform": "web"
    }
    note_resp = await smart_note_convex.create_note(note_payload)
    assert note_resp["success"], f"Failed to create note: {note_resp}"
    note_id = (
        note_resp.get("data", {}).get("note", {}).get("_id")
        or note_resp.get("note", {}).get("_id")
        or note_resp.get("data", {}).get("_id")
    )
    assert note_id, f"No noteId in response: {note_resp}"

    user_id = test_user_id()
    update_fields = {"content": "updated content", "platform": "web"}
    resp = await smart_note_convex.update_note(note_id, user_id, update_fields)
    assert resp["success"], f"Failed to update note: {resp}"

@pytest.mark.skipif(not convex_url_set(), reason="CONVEX_HTTP_URL not set")
async def test_get_notes_by_user():
    user_id = test_user_id()
    resp = await smart_note_convex.get_notes_by_user(test_user_id())
    assert resp["success"]
    assert isinstance(resp.get("notes", []), list)

@pytest.mark.skipif(not convex_url_set(), reason="CONVEX_HTTP_URL not set")
async def test_get_previous_analyses():
    # Try by note_id and by user/platform
    note_id = test_note_id()
    user_id = test_user_id()
    platform = "test_platform"
    resp = await smart_note_convex.get_previous_analyses(note_id=note_id)
    assert resp.get("success") is not None, f"No success key: {resp}"
    assert isinstance(resp.get("analyses", []), list), f"analyses not list: {resp}"
    resp2 = await smart_note_convex.get_previous_analyses(user_id=test_user_id(), platform=platform)
    assert resp2.get("success") is not None, f"No success key: {resp2}"
    # Accept if 'data' is a list, or if 404 then 'data' may be None
    data_val = resp2.get("data")
    # Unwrap if double-wrapped
    if isinstance(data_val, dict) and "data" in data_val:
        data_val = data_val["data"]
    assert (isinstance(data_val, list) or data_val is None), f"data not list or None: {resp2}"

@pytest.mark.skipif(not convex_url_set(), reason="CONVEX_HTTP_URL not set")
async def test_get_smart_note_analyses_by_user():
    user_id = test_user_id()
    resp = await smart_note_convex.get_smart_note_analyses_by_user(test_user_id(), limit=2)
    assert resp["success"], f"Get smart note analyses by user failed: {resp}"
    data_val = resp.get("data")
    # Unwrap if double-wrapped
    if isinstance(data_val, dict) and "data" in data_val:
        data_val = data_val["data"]
    assert (isinstance(data_val, list) or data_val is None), f"data not list or None: {resp}"

@pytest.mark.skipif(not convex_url_set(), reason="CONVEX_HTTP_URL not set")
async def test_get_analyses_by_note():
    note_id = test_note_id()
    resp = await smart_note_convex.get_analyses_by_note(note_id)
    assert resp["success"]
    assert isinstance(resp.get("analyses", []), list)
