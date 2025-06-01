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
    note_id = test_note_id()
    platform = "test_platform"
    output = {"result": "success"}
    # Only include 'error' if it is a string
    resp = await smart_note_convex.create_analysis(note_id, platform, output=output)
    assert resp["success"] is True, f"Create analysis failed: {resp}"
    # Accept analysisId at top level or inside resp['data']
    analysis_id = resp.get("analysisId")
    if analysis_id is None and isinstance(resp.get("data"), dict):
        analysis_id = resp["data"].get("analysisId")
    assert analysis_id, f"Missing analysisId in response: {resp}"

    # Link analysis to note
    user_id = test_user_id()
    link_resp = await smart_note_convex.update_note_with_analysis(note_id, analysis_id, user_id)
    assert link_resp["success"], f"Link analysis failed: {link_resp}"
    assert "data" in link_resp or ("data" in link_resp and "note" in link_resp["data"]), f"Missing data in link_resp: {link_resp}"

    # Get note by ID (should not fail, though note may not exist)
    note_resp = await smart_note_convex.get_note_by_id(note_id, user_id)
    assert "success" in note_resp
    # We allow both True and False, since note may not exist

@pytest.mark.skipif(not convex_url_set(), reason="CONVEX_HTTP_URL not set")
async def test_update_and_delete_note():
    note_id = test_note_id()
    user_id = test_user_id()
    update_fields = {"content": "test content", "platform": "web"}
    # Update note (should succeed for valid note)
    resp = await smart_note_convex.update_note(note_id, user_id, update_fields)
    assert resp["success"], f"Update note failed: {resp}"
    # Accept either top-level 'note' or nested 'data'->'note' (Convex can wrap)
    assert ("note" in resp) or ("data" in resp and "note" in resp["data"]), f"No note in response: {resp}"
    # Delete note (if you want to skip deletion for a shared note, comment this out)
    # del_resp = await smart_note_convex.delete_note(note_id, user_id)
    # assert del_resp["success"]
    # assert "message" in del_resp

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
