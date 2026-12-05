import threading

import pytest

from glancebox.agents import (
    DONE_REPEAT_S,
    DONE_S,
    KNOWN_S,
    MAX_SESSIONS,
    TOOL_AFTER_WAITING_S,
    WAITING_S,
    WORKING_S,
    AgentBoard,
)

T = 1_000_000.0


def board(*events) -> AgentBoard:
    b = AgentBoard()
    for agent, session, state, now in events:
        assert b.update(agent, session, state, now)
    return b


def test_empty_board_sleeps():
    b = AgentBoard()
    for f in ("any", "claude", "codex"):
        assert b.state(f, T) == ("sleeping", None)
        assert b.known(f, T) is False
        assert b.next_change(f, T) is None


@pytest.mark.parametrize("args", [
    ("gemini", "s", "working"),
    ("claude", "s", "idle"),
    ("claude", "", "working"),
    ("claude", "x" * 65, "working"),
    (None, "s", "working"),
    ("claude", 5, "working"),
    ("claude", "s", None),
    ("any", "s", "working"),
])
def test_update_rejects_bad_values(args):
    b = AgentBoard()
    assert b.update(*args, T) is False
    assert b.state("any", T) == ("sleeping", None)
    assert b.known("any", T) is False


def test_session_of_64_chars_is_accepted():
    assert AgentBoard().update("claude", "x" * 64, "working", T)


@pytest.mark.parametrize("state,lasts", [
    ("working", WORKING_S), ("waiting", WAITING_S), ("done", DONE_S)])
def test_state_lasts_its_window(state, lasts):
    b = board(("claude", "s", state, T))
    assert b.state("claude", T) == (state, "claude")
    assert b.state("claude", T + lasts - 0.1) == (state, "claude")
    assert b.state("claude", T + lasts) == ("sleeping", None)


def test_windows_match_the_design():
    assert (WORKING_S, WAITING_S, DONE_S, KNOWN_S) == (600, 1800, 60, 12 * 3600)
    assert MAX_SESSIONS == 64


def test_end_deletes_the_session():
    b = board(("claude", "s", "waiting", T), ("claude", "s", "end", T + 1))
    assert b.state("claude", T + 1) == ("sleeping", None)
    assert b.next_change("claude", T + 1) is None


def test_end_of_unknown_session_is_accepted():
    b = AgentBoard()
    assert b.update("codex", "s", "end", T)
    assert b.state("codex", T) == ("sleeping", None)
    assert b.known("codex", T)


def test_newer_message_replaces_the_state_of_a_session():
    b = board(("claude", "s", "working", T), ("claude", "s", "done", T + 5))
    assert b.state("claude", T + 5) == ("done", "claude")
    assert b.state("claude", T + 5 + DONE_S) == ("sleeping", None)


def test_priority_waiting_working_done():
    b = board(("claude", "a", "done", T), ("claude", "b", "working", T),
              ("codex", "c", "waiting", T))
    assert b.state("any", T) == ("waiting", "codex")
    assert b.state("claude", T) == ("working", "claude")
    b.update("claude", "b", "done", T + 1)
    assert b.state("claude", T + 1) == ("done", "claude")


def test_tie_goes_to_the_session_that_entered_the_state_last():
    b = board(("claude", "a", "working", T), ("codex", "b", "working", T + 1))
    assert b.state("any", T + 1) == ("working", "codex")
    b.update("claude", "a", "working", T + 2)  # a repeated message keeps the older start
    assert b.state("any", T + 2) == ("working", "codex")
    assert b.since("any", T + 2) == T + 1


def test_filters():
    b = board(("codex", "c", "working", T))
    assert b.state("claude", T) == ("sleeping", None)
    assert b.state("codex", T) == ("working", "codex")
    assert b.state("any", T) == ("working", "codex")


def test_unknown_filter_raises():
    with pytest.raises(ValueError):
        AgentBoard().state("gemini", T)


def test_oldest_session_drops_out_beyond_the_limit():
    b = AgentBoard()
    b.update("claude", "old", "waiting", T)
    for i in range(MAX_SESSIONS):
        b.update("codex", f"s{i}", "done", T + 1 + i)
    # 65 sessions sent: the oldest one is gone, the others still count.
    assert b.state("claude", T + MAX_SESSIONS) == ("sleeping", None)
    assert b.state("codex", T + MAX_SESSIONS) == ("done", "codex")


def test_updating_a_session_makes_it_young_again():
    b = AgentBoard()
    b.update("claude", "kept", "waiting", T)
    for i in range(MAX_SESSIONS - 1):
        b.update("codex", f"s{i}", "done", T + 1 + i)
    b.update("claude", "kept", "waiting", T + 100)
    b.update("codex", "one-more", "done", T + 101)
    assert b.state("claude", T + 101) == ("waiting", "claude")


def test_known_for_12_hours_per_agent():
    b = board(("claude", "s", "end", T))
    assert b.known("claude", T + KNOWN_S - 1)
    assert b.known("any", T + KNOWN_S - 1)
    assert not b.known("codex", T)
    assert not b.known("claude", T + KNOWN_S)


def test_next_change_done_to_sleeping():
    b = board(("claude", "s", "done", T))
    assert b.next_change("claude", T) == T + DONE_S
    assert b.next_change("claude", T + DONE_S) is None


def test_next_change_skips_expiries_that_change_nothing():
    # A short "done" under a long "working": its end changes nothing.
    b = board(("claude", "a", "working", T), ("claude", "b", "done", T))
    assert b.next_change("claude", T) == T + WORKING_S


def test_next_change_when_the_lower_state_shows_up():
    b = board(("claude", "a", "waiting", T), ("claude", "b", "working", T + 1))
    assert b.next_change("claude", T + 1) == T + WAITING_S
    assert b.state("claude", T + WAITING_S) == ("sleeping", None)  # working ended before
    b = board(("claude", "a", "working", T), ("claude", "b", "waiting", T - WAITING_S + 10))
    assert b.next_change("claude", T) == T + 10
    assert b.state("claude", T + 10) == ("working", "claude")


def test_next_change_ignores_the_end_of_an_older_session_of_the_same_state():
    b = board(("codex", "a", "working", T), ("claude", "b", "working", T + 1))
    assert b.state("any", T + 1) == ("working", "claude")
    assert b.next_change("any", T + 1) == T + 1 + WORKING_S


def test_board_is_thread_safe():
    b = AgentBoard()

    def spam(n):
        for i in range(500):
            b.update("claude", f"{n}-{i % 80}", "working", T + i)
            b.state("any", T + i)
            b.next_change("any", T + i)

    threads = [threading.Thread(target=spam, args=(n,)) for n in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert b.state("any", T + 500) == ("working", "claude")


def test_since_is_none_while_sleeping():
    assert AgentBoard().since("any", T) is None
    b = board(("claude", "s", "done", T))
    assert b.since("claude", T + DONE_S) is None
    assert b.since("codex", T) is None


def test_since_keeps_the_start_over_repeated_messages_of_the_same_state():
    b = board(("claude", "s", "waiting", T), ("claude", "s", "waiting", T + 100))
    assert b.since("claude", T + 200) == T
    # a new state starts anew
    b.update("claude", "s", "working", T + 300)
    b.update("claude", "s", "waiting", T + 310)
    assert b.since("claude", T + 320) == T + 310


def test_since_starts_anew_after_the_state_ran_out():
    b = board(("claude", "s", "working", T), ("claude", "s", "working", T + WORKING_S))
    assert b.since("claude", T + WORKING_S + 1) == T + WORKING_S
    b = board(("claude", "s", "working", T), ("claude", "s", "working", T + WORKING_S - 1))
    assert b.since("claude", T + WORKING_S) == T


def test_done_after_done_that_ran_out_changes_nothing():
    # Claude Code sends done at Stop and again about 60 s later (idle_prompt).
    b = board(("claude", "s", "done", T))
    assert b.update("claude", "s", "done", T + DONE_S + 2) is False
    assert b.state("claude", T + DONE_S + 2) == ("sleeping", None)
    assert b.since("claude", T + DONE_S + 2) is None
    assert b.next_change("claude", T + DONE_S + 2) is None
    assert b.known("claude", T + DONE_S + 2 + KNOWN_S - 1)  # still counts as a message


def test_done_after_done_still_running_neither_extends_nor_restarts():
    b = board(("claude", "s", "done", T))
    assert b.update("claude", "s", "done", T + 30) is False
    assert b.state("claude", T + 30) == ("done", "claude")
    assert b.since("claude", T + 30) == T
    assert b.next_change("claude", T + 30) == T + DONE_S
    assert b.state("claude", T + DONE_S) == ("sleeping", None)


def test_done_after_done_within_5_minutes_is_ignored():
    assert DONE_REPEAT_S == 300
    b = board(("claude", "s", "done", T))
    assert b.update("claude", "s", "done", T + DONE_REPEAT_S - 1) is False
    assert b.state("claude", T + DONE_REPEAT_S - 1) == ("sleeping", None)


@pytest.mark.parametrize("later", [DONE_REPEAT_S, 3600])
def test_done_long_after_done_starts_a_new_done(later):
    # A new turn whose working messages were lost: its done must still show.
    b = board(("claude", "s", "done", T), ("claude", "s", "done", T + later))
    assert b.state("claude", T + later) == ("done", "claude")
    assert b.since("claude", T + later) == T + later
    assert b.next_change("claude", T + later) == T + later + DONE_S


@pytest.mark.parametrize("before", ["working", "waiting"])
def test_done_after_another_state_starts_a_fresh_done(before):
    b = board(("claude", "s", before, T), ("claude", "s", "done", T + 5))
    assert b.state("claude", T + 5) == ("done", "claude")
    assert b.since("claude", T + 5) == T + 5
    assert b.next_change("claude", T + 5) == T + 5 + DONE_S


def test_done_after_done_then_working_then_done_starts_anew():
    b = board(("claude", "s", "done", T), ("claude", "s", "working", T + 100),
              ("claude", "s", "done", T + 200))
    assert b.state("claude", T + 200) == ("done", "claude")
    assert b.since("claude", T + 200) == T + 200


def test_done_of_an_unknown_session_starts_a_done():
    b = board(("claude", "a", "done", T), ("claude", "b", "done", T + DONE_S + 5))
    assert b.state("claude", T + DONE_S + 5) == ("done", "claude")
    assert b.since("claude", T + DONE_S + 5) == T + DONE_S + 5


def test_sessions_are_forgotten_after_known_s():
    # Run-out entries are kept to recognise a repeated done, but not forever.
    b = board(("claude", "s", "done", T), ("codex", "x", "working", T + KNOWN_S))
    b.update("claude", "s", "done", T + KNOWN_S)
    assert b.state("claude", T + KNOWN_S) == ("done", "claude")


def test_since_and_agent_follow_the_latest_start_among_waiting_sessions():
    # An old session keeps repeating "waiting"; a new one starts waiting later.
    b = board(("claude", "old", "waiting", T), ("codex", "new", "waiting", T + 100),
              ("claude", "old", "waiting", T + 200))
    assert b.state("any", T + 200) == ("waiting", "codex")
    assert b.since("any", T + 200) == T + 100


def test_since_follows_the_deciding_session():
    b = board(("claude", "a", "working", T), ("codex", "b", "waiting", T + 50))
    assert b.since("any", T + 60) == T + 50
    assert b.since("claude", T + 60) == T
    b.update("claude", "c", "waiting", T + 70)  # newest waiting session decides
    assert b.state("any", T + 80) == ("waiting", "claude")
    assert b.since("any", T + 80) == T + 70


def test_tool_counts_as_working():
    b = board(("claude", "s", "tool", T))
    assert b.state("claude", T) == ("working", "claude")
    assert b.since("claude", T) == T
    assert b.next_change("claude", T) == T + WORKING_S


def test_tool_and_working_are_the_same_state():
    b = board(("claude", "s", "working", T), ("claude", "s", "tool", T + 10))
    assert b.since("claude", T + 10) == T
    assert b.next_change("claude", T + 10) == T + 10 + WORKING_S


def test_tool_right_after_waiting_is_ignored():
    # Parallel tools: one finishes (PostToolUse) while another one's dialog is open.
    assert TOOL_AFTER_WAITING_S == 1
    b = board(("claude", "s", "waiting", T))
    assert b.update("claude", "s", "tool", T + TOOL_AFTER_WAITING_S - 0.1) is False
    assert b.state("claude", T + 2.9) == ("waiting", "claude")
    assert b.since("claude", T + 2.9) == T
    assert b.next_change("claude", T + 2.9) == T + WAITING_S


def test_tool_at_the_limit_after_waiting_ends_it():
    at = T + TOOL_AFTER_WAITING_S
    b = board(("claude", "s", "waiting", T), ("claude", "s", "tool", at))
    assert b.state("claude", at) == ("working", "claude")
    assert b.since("claude", at) == at


def test_tool_counts_from_the_start_of_waiting_not_its_repeats():
    b = board(("claude", "s", "waiting", T), ("claude", "s", "waiting", T + 5))
    assert b.update("claude", "s", "tool", T + 6)
    assert b.state("claude", T + 6) == ("working", "claude")


def test_working_right_after_waiting_ends_it():
    b = board(("claude", "s", "waiting", T), ("claude", "s", "working", T + 1))
    assert b.state("claude", T + 1) == ("working", "claude")


def test_tool_after_waiting_that_ran_out_counts():
    b = board(("claude", "s", "waiting", T - WAITING_S), ("claude", "s", "tool", T))
    assert b.state("claude", T) == ("working", "claude")


def test_tool_right_after_waiting_of_another_session_counts():
    b = board(("claude", "a", "waiting", T), ("claude", "b", "tool", T + 1))
    assert b.state("claude", T + 1) == ("waiting", "claude")
    b.update("claude", "a", "end", T + 2)
    assert b.state("claude", T + 2) == ("working", "claude")


def test_ignored_messages_still_count_as_known():
    b = board(("claude", "s", "done", T))
    assert b.update("claude", "s", "done", T + 10) is False
    assert b.known("claude", T + 10 + KNOWN_S - 1)


def test_update_says_whether_the_board_changed():
    b = AgentBoard()
    assert b.update("claude", "s", "working", T) is True
    assert b.update("claude", "s", "working", T + 1) is True  # extends the window
    assert b.update("claude", "s", "end", T + 2) is True
