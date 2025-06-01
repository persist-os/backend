import os
from fastapi import APIRouter, HTTPException, Query
from typing import List

PROMPTS_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "prompts")

router = APIRouter(prefix="/platform-metadata", tags=["Platform Metadata"])

def _list_platforms() -> List[str]:
    # List all directories in PROMPTS_DIR that are not hidden and not special
    return [
        name for name in os.listdir(PROMPTS_DIR)
        if os.path.isdir(os.path.join(PROMPTS_DIR, name)) and not name.startswith(".")
    ]

@router.get("/platforms")
def get_platforms():
    return {"platforms": _list_platforms()}

@router.get("/platforms/{platform}/post-types")
def get_post_types(platform: str):
    # For now, just return a default post type
    platforms = _list_platforms()
    if platform not in platforms:
        raise HTTPException(status_code=404, detail="Platform not found")
    return {"postTypes": ["default"]}

@router.get("/prompts")
def get_prompts(platform: str = Query(...), postType: str = Query("default")):
    # For now, ignore postType and just return instructions.txt and description.txt if they exist
    platforms = _list_platforms()
    if platform not in platforms:
        raise HTTPException(status_code=404, detail="Platform not found")
    platform_dir = os.path.join(PROMPTS_DIR, platform)
    prompt_files = ["instructions.txt", "description.txt"]
    prompts = []
    for fname in prompt_files:
        fpath = os.path.join(platform_dir, fname)
        if os.path.isfile(fpath):
            with open(fpath, "r", encoding="utf-8") as f:
                prompts.append({"file": fname, "content": f.read()})
    if not prompts:
        return {"prompts": []}
    return {"prompts": prompts} 