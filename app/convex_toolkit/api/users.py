from typing import Dict, Any, Optional
from .base import call_convex_api
import asyncio

async def list_users() -> Dict[str, Any]:
    """
    List all users from the Convex backend.
    """
    return await call_convex_api("listUsers", method="GET")


async def get_user_by_id(user_id: str) -> Dict[str, Any]:
    """
    Get a user by their ID from the Convex backend.
    """
    return await call_convex_api("getUserById", method="GET", args={"userId": user_id})


async def get_user_by_email(email: str) -> Dict[str, Any]:
    """
    Get a user by their email from the Convex backend.
    """
    return await call_convex_api("getUserByEmail", method="GET", args={"email": email})


async def create_user(name: str, email: str, image: Optional[str] = None, user_id: Optional[str] = None) -> Dict[str, Any]:
    """
    Create a new user in the Convex backend.
    """
    args = {"name": name, "email": email}
    if image is not None:
        args["image"] = image
    if user_id is not None:
        args["userId"] = user_id
    return await call_convex_api("createUser", method="POST", args=args)


async def update_user(user_id: str, name: Optional[str] = None, email: Optional[str] = None, image: Optional[str] = None) -> Dict[str, Any]:
    """
    Update a user's information in the Convex backend.
    """
    args = {"userId": user_id}
    if name is not None:
        args["name"] = name
    if email is not None:
        args["email"] = email
    if image is not None:
        args["image"] = image
    return await call_convex_api("updateUser", method="PATCH", args=args)

async def get_persona(user_id: str) -> Dict[str, Any]:
    """
    Get a user's persona from the Convex backend.
    """
    return await call_convex_api("getUserPersona", method="GET", args={"userId": user_id})

async def save_persona(user_id: str, persona: Dict[str, Any]) -> Dict[str, Any]:
    """
    Save a user's persona in the Convex backend.
    """
    args = {"userId": user_id, "persona": persona}
    return await call_convex_api("createPersona", method="POST", args=args)
    