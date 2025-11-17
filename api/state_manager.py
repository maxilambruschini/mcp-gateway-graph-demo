"""
In-memory state manager for workflow sessions.

This is a simple demo implementation using a Python dict.
In production, replace with Redis or similar persistent storage.
"""

import asyncio
import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional


class SessionState:
    """In-memory session state manager."""

    def __init__(self):
        """Initialize the state manager with an empty dict and lock."""
        self._sessions: Dict[str, Dict[str, Any]] = {}
        self._lock = asyncio.Lock()

    async def create_session(
        self,
        session_type: str = "discovery",
    ) -> str:
        """
        Create a new session.

        Args:
            session_type: Type of session ("discovery" or "generation")

        Returns:
            session_id: Unique session identifier (UUID)
        """
        session_id = str(uuid.uuid4())
        thread_id = f"{session_type}_{session_id}"

        async with self._lock:
            self._sessions[session_id] = {
                "session_id": session_id,
                "thread_id": thread_id,
                "type": session_type,
                "status": "pending",
                "created_at": datetime.utcnow().isoformat(),
                "updated_at": datetime.utcnow().isoformat(),
                "discovery_data": None,
                "generation_data": None,
                "error": None,
            }

        return session_id

    async def get_session(self, session_id: str) -> Optional[Dict[str, Any]]:
        """
        Retrieve a session by ID.

        Args:
            session_id: The session identifier

        Returns:
            Session data dict or None if not found
        """
        async with self._lock:
            return self._sessions.get(session_id)

    async def update_session(
        self,
        session_id: str,
        status: Optional[str] = None,
        discovery_data: Optional[Dict[str, Any]] = None,
        generation_data: Optional[Dict[str, Any]] = None,
        error: Optional[str] = None,
    ) -> bool:
        """
        Update an existing session.

        Args:
            session_id: The session identifier
            status: New status value
            discovery_data: Discovery workflow results
            generation_data: Generation workflow results
            error: Error message if any

        Returns:
            True if session was updated, False if not found
        """
        async with self._lock:
            if session_id not in self._sessions:
                return False

            session = self._sessions[session_id]
            session["updated_at"] = datetime.utcnow().isoformat()

            if status is not None:
                session["status"] = status
            if discovery_data is not None:
                session["discovery_data"] = discovery_data
            if generation_data is not None:
                session["generation_data"] = generation_data
            if error is not None:
                session["error"] = error

            return True

    async def delete_session(self, session_id: str) -> bool:
        """
        Delete a session.

        Args:
            session_id: The session identifier

        Returns:
            True if session was deleted, False if not found
        """
        async with self._lock:
            if session_id in self._sessions:
                del self._sessions[session_id]
                return True
            return False

    async def list_sessions(self) -> List[Dict[str, Any]]:
        """
        List all sessions.

        Returns:
            List of session data dicts
        """
        async with self._lock:
            return list(self._sessions.values())

    async def get_discovery_data(self, session_id: str) -> Optional[Dict[str, Any]]:
        """
        Get discovery data from a session.

        Args:
            session_id: The session identifier

        Returns:
            Discovery data or None
        """
        session = await self.get_session(session_id)
        if session:
            return session.get("discovery_data")
        return None

    async def get_generation_data(self, session_id: str) -> Optional[Dict[str, Any]]:
        """
        Get generation data from a session.

        Args:
            session_id: The session identifier

        Returns:
            Generation data or None
        """
        session = await self.get_session(session_id)
        if session:
            return session.get("generation_data")
        return None


# Global singleton instance
session_state = SessionState()
