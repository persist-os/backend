from typing import Dict, Any, Optional
from .base import call_convex_api
import asyncio

async def list_users() -> Dict[str, Any]:
    """
    List all users from the Convex backend.
    """
    return await call_convex_api("api/users", method="GET")


async def get_user_by_id(user_id: str) -> Dict[str, Any]:
    """
    Get a user by their ID from the Convex backend.
    """
    path = f"api/users/{user_id}"
    print(f"Fetching user data from Convex for user_id: {user_id}")
    return await call_convex_api(path, method="GET")


async def get_user_by_email(email: str) -> Dict[str, Any]:
    """
    Get a user by their email from the Convex backend.
    """
    path = f"api/users/email/{email}"
    return await call_convex_api(path, method="GET")


async def create_user(name: str, email: str, image: Optional[str] = None, user_id: Optional[str] = None) -> Dict[str, Any]:
    """
    Create a new user in the Convex backend.
    """
    args = {"name": name, "email": email}
    if image is not None:
        args["image"] = image
    if user_id is not None:
        args["userId"] = user_id
    return await call_convex_api("api/users", method="POST", args=args)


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
    path = f"api/users/{user_id}"
    return await call_convex_api(path, method="PATCH", args=args)

async def get_persona(user_id: str) -> Dict[str, Any]:
    """
    Get a user's persona from the Convex backend.
    """
    path = f"api/users/{user_id}/personas"
    print(f"Fetching persona data from Convex for user_id: {user_id}")
    return await call_convex_api(path, method="GET")
