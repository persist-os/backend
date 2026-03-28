"""
VN packet routing system - Information highways with traffic signals.

Routes VN packets based on coupling matrix with priority-based routing and
automatic backpressure when bandwidth is exceeded.
"""

import asyncio
import logging
import time
from typing import Dict, List, Optional, Literal
from pydantic import BaseModel, Field, ConfigDict
from collections import deque
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)


@dataclass
class Route:
    """VN packet route definition."""
    source: str
    dest: str
    priority: Literal["HIGH", "MEDIUM", "LOW"] = "MEDIUM"
    transform: Optional[str] = None  # Optional VN schema transformation


class PacketStats:
    """Statistics for packet routing."""
    def __init__(self):
        self.total_packets: int = 0
        self.dropped_packets: int = 0
        self.delayed_packets: int = 0
        self.avg_delay_ms: float = 0.0
        self._delay_history: deque = deque(maxlen=100)
    
    def record_delay(self, delay_ms: float):
        """Record packet delay."""
        self._delay_history.append(delay_ms)
        self.avg_delay_ms = sum(self._delay_history) / len(self._delay_history) if self._delay_history else 0.0


class InformationHighway:
    """
    VN packet routing system with priority-based routing and backpressure.
    
    Routes packets based on coupling matrix, applies priorities, and detects
    congestion to apply backpressure automatically.
    """
    
    def __init__(self):
        """Initialize information highway."""
        self._routes: Dict[str, List[Route]] = {}  # source -> list of routes
        self._packet_queue: Dict[str, deque] = {}  # dest -> queue of packets
        self._congestion_threshold: int = 100  # Max packets per destination before congestion
        self._stats: Dict[str, PacketStats] = {}  # dest -> stats
        self._backpressure_delays: Dict[str, float] = {}  # dest -> delay multiplier
    
    def register_route(self, route: Route) -> None:
        """
        Register a route for packet routing.
        
        Args:
            route: Route definition
        """
        if route.source not in self._routes:
            self._routes[route.source] = []
        self._routes[route.source].append(route)
        logger.debug(f"[HIGHWAY] Registered route: {route.source} -> {route.dest} (priority: {route.priority})")
    
    def route_packet(
        self,
        source: str,
        packet: str,
        coupling_matrix: Dict[str, List[str]],
    ) -> List[str]:
        """
        Route VN packet based on coupling matrix.
        
        Args:
            source: Source agent identifier
            packet: VN-encoded packet string
            coupling_matrix: Coupling matrix (agent -> list of agents it listens to)
            
        Returns:
            List of destination agent identifiers that received the packet
        """
        # Find destinations based on coupling matrix
        destinations = []
        for listener_agent, coupling_targets in coupling_matrix.items():
            if source in coupling_targets:
                destinations.append(listener_agent)
        
        if not destinations:
            logger.debug(f"[HIGHWAY] No destinations found for source '{source}'")
            return []
        
        # Route to each destination with priority handling
        routed_destinations = []
        for dest in destinations:
            # Check congestion
            if self._check_congestion(dest):
                # Apply backpressure
                delay = self._apply_backpressure(dest)
                logger.warning(
                    f"[HIGHWAY] Congestion detected for '{dest}', applying {delay:.2f}s delay"
                )
                # Still route, but with delay
                self._queue_packet(dest, packet, delay)
            else:
                # Route immediately
                self._queue_packet(dest, packet, 0.0)
            
            routed_destinations.append(dest)
        
        # Update stats
        for dest in routed_destinations:
            if dest not in self._stats:
                self._stats[dest] = PacketStats()
            self._stats[dest].total_packets += 1
        
        logger.debug(
            f"[HIGHWAY] Routed packet from '{source}' to {len(routed_destinations)} destinations: {routed_destinations}"
        )
        
        return routed_destinations
    
    def _check_congestion(self, dest: str) -> bool:
        """
        Check if destination is congested.
        
        Args:
            dest: Destination agent identifier
            
        Returns:
            bool: True if congested
        """
        queue = self._packet_queue.get(dest, deque())
        return len(queue) >= self._congestion_threshold
    
    def _apply_backpressure(self, dest: str) -> float:
        """
        Apply backpressure delay for congested destination.
        
        Args:
            dest: Destination agent identifier
            
        Returns:
            float: Delay in seconds
        """
        queue = self._packet_queue.get(dest, deque())
        congestion_level = len(queue) / self._congestion_threshold
        
        # Exponential backpressure: delay increases with congestion
        base_delay = 0.1  # 100ms base delay
        delay_multiplier = 2 ** congestion_level  # Exponential growth
        delay = base_delay * delay_multiplier
        
        self._backpressure_delays[dest] = delay
        
        return delay
    
    def _queue_packet(self, dest: str, packet: str, delay: float) -> None:
        """
        Queue packet for destination with optional delay.
        
        Args:
            dest: Destination agent identifier
            packet: VN-encoded packet
            delay: Delay in seconds before routing
        """
        if dest not in self._packet_queue:
            self._packet_queue[dest] = deque()
        
        self._packet_queue[dest].append((packet, delay, time.time()))
        
        # Update stats
        if dest not in self._stats:
            self._stats[dest] = PacketStats()
        
        if delay > 0:
            self._stats[dest].delayed_packets += 1
            self._stats[dest].record_delay(delay * 1000)  # Convert to ms
    
    def get_packet(self, dest: str) -> Optional[str]:
        """
        Get next packet for destination (if ready).
        
        Args:
            dest: Destination agent identifier
            
        Returns:
            VN packet string if available and ready, None otherwise
        """
        queue = self._packet_queue.get(dest)
        if not queue:
            return None
        
        # Check if first packet is ready (delay elapsed)
        if queue:
            packet, delay, queued_time = queue[0]
            elapsed = time.time() - queued_time
            
            if elapsed >= delay:
                # Packet ready - remove from queue
                queue.popleft()
                return packet
        
        return None
    
    def get_stats(self, dest: Optional[str] = None) -> Dict[str, PacketStats]:
        """
        Get routing statistics.
        
        Args:
            dest: Optional destination to get stats for (None = all)
            
        Returns:
            Dictionary of stats by destination
        """
        if dest:
            return {dest: self._stats.get(dest, PacketStats())}
        return self._stats.copy()


# Singleton instance
_highway: Optional[InformationHighway] = None
_highway_lock = asyncio.Lock()


def get_information_highway() -> InformationHighway:
    """Get singleton information highway instance."""
    global _highway
    
    if _highway is not None:
        return _highway
    
    with _highway_lock:
        if _highway is None:
            _highway = InformationHighway()
        return _highway


