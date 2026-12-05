"""In-memory board of AI agent sessions and their last reported state.

Fed by the ``agent`` push channel (see the ``glancebox-agent`` hook). Nothing is written to
disk: after a restart every agent is asleep again.
"""

from __future__ import annotations

import threading

AGENTS = ("claude", "codex")
STATES = ("working", "waiting", "done", "end")
FILTERS = ("any", *AGENTS)
SESSION_MAX_LEN = 64
MAX_SESSIONS = 64  # beyond this, the session with the oldest message drops out
WORKING_S = 600  # a session counts as working for this long after its last message
WAITING_S = 1800
DONE_S = 60
KNOWN_S = 12 * 3600  # an agent that reported within this time counts as set up
_LASTS = {"working": WORKING_S, "waiting": WAITING_S, "done": DONE_S}
_RANK = {"waiting": 3, "working": 2, "done": 1}  # higher wins


class AgentBoard:
    """Latest state per (agent, session). The push endpoint writes on the event loop while page
    ``fetch`` calls read from worker threads, so access is guarded by a lock."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        # (agent, session) -> (state, time of the last message, time the state began);
        # insertion order = order of the last message.
        self._sessions: dict[tuple[str, str], tuple[str, float, float]] = {}
        self._seen: dict[str, float] = {}  # agent -> time of its last message

    def update(self, agent: object, session: object, state: object, now: float) -> bool:
        """Record a message; False (and no effect) when a value is not allowed."""
        if (agent not in AGENTS or state not in STATES or not isinstance(session, str)
                or not 1 <= len(session) <= SESSION_MAX_LEN):
            return False
        key = (agent, session)
        with self._lock:
            self._seen[agent] = now
            # Run-out entries stay (up to MAX_SESSIONS) so a repeated done is recognised,
            # but not beyond KNOWN_S.
            for k in [k for k, v in self._sessions.items() if now - v[1] >= KNOWN_S]:
                del self._sessions[k]
            old = self._sessions.get(key)
            if state == "done" and old is not None and old[0] == "done":
                # Claude Code sends done at Stop and again about a minute later (idle_prompt):
                # the second one must neither extend nor restart the first.
                return True
            self._sessions.pop(key, None)
            if state != "end":
                # A repeated message of a state that has not run out keeps its start.
                same = old is not None and old[0] == state and now - old[1] < _LASTS[state]
                self._sessions[key] = (state, now, old[2] if same else now)
                while len(self._sessions) > MAX_SESSIONS:
                    del self._sessions[next(iter(self._sessions))]
        return True

    def state(self, filter: str, now: float) -> tuple[str, str | None]:
        """(``waiting`` | ``working`` | ``done`` | ``sleeping``, agent that decides or None)."""
        _check_filter(filter)
        with self._lock:
            return self._decide(filter, now)[:2]

    def since(self, filter: str, now: float) -> float | None:
        """When the session that decides ``state(filter)`` entered that state (repeated
        messages of the same state keep it), or None while sleeping."""
        _check_filter(filter)
        with self._lock:
            return self._decide(filter, now)[2]

    def known(self, filter: str, now: float) -> bool:
        """True when this agent (any agent for ``any``) reported within ``KNOWN_S``."""
        _check_filter(filter)
        with self._lock:
            return any(now - at < KNOWN_S for agent, at in self._seen.items()
                       if filter in ("any", agent))

    def next_change(self, filter: str, now: float) -> float | None:
        """When ``state(filter)`` changes without a new message, or None if it never does."""
        _check_filter(filter)
        with self._lock:
            current = self._decide(filter, now)[:2]
            ends = sorted({at + _LASTS[state] for (agent, _), (state, at, _since)
                           in self._sessions.items()
                           if filter in ("any", agent) and at + _LASTS[state] > now})
            for end in ends:
                if self._decide(filter, end)[:2] != current:
                    return end
            return None

    def _decide(self, filter: str, now: float) -> tuple[str, str | None, float | None]:
        """(state, agent, since) of the deciding session; ("sleeping", None, None) if none."""
        best: tuple[int, float, str, str, float] | None = None
        for (agent, _), (state, at, since) in self._sessions.items():
            if filter not in ("any", agent) or now - at >= _LASTS[state]:
                continue
            candidate = (_RANK[state], at, state, agent, since)
            if best is None or candidate[:2] > best[:2]:
                best = candidate
        if best is None:
            return "sleeping", None, None
        return best[2], best[3], best[4]


def _check_filter(filter: str) -> None:
    if filter not in FILTERS:
        raise ValueError(f"agent filter must be one of {', '.join(FILTERS)}, got {filter!r}")
