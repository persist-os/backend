"""
Route Configuration Module

This module handles route logic and wraps the simple routes definitions.
"""

from typing import Dict, Any, Optional, List
from dataclasses import dataclass
from enum import Enum
from .routes import ROUTES


class RouteMethod(Enum):
    """HTTP methods for Convex routes"""
    GET = "GET"
    POST = "POST"
    PATCH = "PATCH"
    PUT = "PUT"
    DELETE = "DELETE"


@dataclass
class RouteConfig:
    """Configuration for a single Convex HTTP route"""
    path: str
    method: RouteMethod
    required_params: List[str]
    optional_params: List[str]
    path_params: List[str]
    
    def build_path(self, **kwargs) -> str:
        """Build the complete path with path parameters substituted"""
        path = self.path
        for param in self.path_params:
            if param in kwargs:
                path = path.replace(f"{{{param}}}", str(kwargs[param]))
            else:
                raise ValueError(f"Required path parameter '{param}' not provided")
        return path
    
    def build_args(self, **kwargs) -> Dict[str, Any]:
        """Build the arguments dict for API call, excluding path parameters"""
        args = {}
        
        # Add required parameters
        for param in self.required_params:
            if param not in kwargs:
                raise ValueError(f"Required parameter '{param}' not provided")
            args[param] = kwargs[param]
        
        # Add optional parameters if provided
        for param in self.optional_params:
            if param in kwargs and kwargs[param] is not None:
                args[param] = kwargs[param]
        
        return args


def get_route_config(route_name: str) -> RouteConfig:
    """
    Get a route configuration by name.
    
    Args:
        route_name: Name of the route (e.g., "users.list", "chat.create_conversation")
        
    Returns:
        RouteConfig object for the route
        
    Raises:
        KeyError: If route is not found
    """
    if route_name not in ROUTES:
        raise KeyError(f"Route '{route_name}' not found")
    
    route_data = ROUTES[route_name]
    
    return RouteConfig(
        path=route_data["path"],
        method=RouteMethod(route_data["method"]),
        required_params=route_data["required_params"],
        optional_params=route_data["optional_params"],
        path_params=route_data["path_params"]
    )


def list_all_routes() -> Dict[str, RouteConfig]:
    """
    Get all available routes as a dictionary.
    
    Returns:
        Dictionary mapping route names to RouteConfig objects
    """
    return {name: get_route_config(name) for name in ROUTES.keys()}


def build_convex_call(route_name: str, **kwargs) -> tuple[str, str, Dict[str, Any]]:
    """
    Build the arguments needed for call_convex_api from a route name.
    
    Args:
        route_name: Name of the route
        **kwargs: Parameters for the route
        
    Returns:
        Tuple of (path, method, args) ready for call_convex_api
    """
    route = get_route_config(route_name)
    path = route.build_path(**kwargs)
    args = route.build_args(**kwargs)
    
    return path, route.method.value, args
