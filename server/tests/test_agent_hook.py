"""tools/statusline/glancebox-agent.sh: a Claude Code / Codex hook that reports the state."""

import json
import shutil
import subprocess
import time
from pathlib import Path

import pytest
from test_statusline import KEY, wait_for, write_env

SCRIPT = Path(__file__).resolve().parents[2] / "tools" / "statusline" / "glancebox-agent.sh"
SYSTEM_PATH = "/usr/bin:/bin"
URL = "http://192.168.1.10:8080"
SESSION = "0b7c4e2a-1f3d-4c5e-9a8b-112233445566"

pytestmark = pytest.mark.skipif(not (shutil.which("sh") and shutil.which("curl")),
                                reason="needs sh and curl")
SHELL = "sh"  # the shell that runs the script in the current test, set by the fixture below


@pytest.fixture(autouse=True, params=["sh", "dash"])
def shell(request, monkeypatch):
    """Every test runs the script under sh and, when installed, under dash (Debian's sh)."""
    path = shutil.which(request.param)
    if path is None:
        pytest.skip(f"{request.param} is not installed")
    monkeypatch.setitem(globals(), "SHELL", path)
    return path


def fake_curl(tmp_path: Path, body: str = "") -> Path:
    """Writes a `curl` into tmp_path/bin that appends one JSON line per call to curl.log with
    its arguments and its stdin (the curl config), then runs body; returns the log path."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)
    log = tmp_path / "curl.log"
    fake = bin_dir / "curl"
    fake.write_text(
        "#!/bin/sh\n"
        f'n=$(ls "{tmp_path}" | grep -c "^call") \n'
        f'd="{tmp_path}/call$n.$$"; mkdir "$d"\n'
        'cat > "$d/stdin"\n'
        'for a in "$@"; do printf \'%s\\n\' "$a"; done > "$d/args"\n'
        f'printf \'%s\\n\' "$d" >> "{log}"\n'
        f"{body}\n")
    fake.chmod(0o755)
    return log


def calls(log: Path) -> list[dict]:
    """The calls of the fake curl so far: {"args": [...], "stdin": "..."}."""
    if not log.exists():
        return []
    out = []
    for d in log.read_text().splitlines():
        out.append({"args": (Path(d) / "args").read_text().splitlines(),
                    "stdin": (Path(d) / "stdin").read_text()})
    return out


def wait_until(condition, seconds: float = 3.0) -> None:
    deadline = time.monotonic() + seconds
    while not condition() and time.monotonic() < deadline:
        time.sleep(0.05)


def run(tmp_path: Path, xdg: Path, agent: str | None, stdin: str,
        **extra: str) -> subprocess.CompletedProcess:
    args = [SHELL, str(SCRIPT)] + ([agent] if agent else [])
    env = {"PATH": f"{tmp_path / 'bin'}:{SYSTEM_PATH}", "HOME": str(tmp_path),
           "XDG_CONFIG_HOME": str(xdg), **extra}
    start = time.monotonic()
    r = subprocess.run(args, input=stdin, capture_output=True, text=True, env=env, timeout=10,
                       check=False)
    assert time.monotonic() - start < 1
    assert r.returncode == 0 and r.stdout == "" and r.stderr == ""
    return r


def event(name: str, session: str = SESSION, **fields) -> str:
    return json.dumps({"session_id": session, "transcript_path": "/tmp/t.jsonl",
                       "cwd": "/home/user/project", "hook_event_name": name, **fields})


def body_of(call: dict) -> dict:
    args = call["args"]
    return json.loads(args[args.index("--data-binary") + 1])


def sent(tmp_path: Path, xdg: Path, agent: str, stdin: str, expect: int = 1) -> list[dict]:
    """Runs the hook once and returns the bodies it posted (after a moment for stragglers)."""
    log = fake_curl(tmp_path)
    before = len(calls(log))
    run(tmp_path, xdg, agent, stdin)
    if expect:
        wait_until(lambda: len(calls(log)) >= before + expect)
    time.sleep(0.3)
    return [body_of(c) for c in calls(log)[before:]]


@pytest.fixture
def xdg(tmp_path):
    return write_env(tmp_path, URL)


BOTH = [
    ("UserPromptSubmit", {"prompt": "hello"}, "working"),
    ("PostToolUse", {"tool_name": "Bash", "tool_input": {"command": "ls"},
                     "tool_response": {"stdout": "x"}}, "tool"),
    ("PermissionRequest", {"tool_name": "Bash", "tool_input": {"command": "rm x"}}, "waiting"),
    ("Stop", {"stop_hook_active": False}, "done"),
    ("StopFailure", {"error": "rate_limit"}, "done"),
    ("Interrupt", {}, "done"),
    ("SessionEnd", {"reason": "exit"}, "end"),
]
CLAUDE_ONLY = [
    ("PreToolUse", {"tool_name": "AskUserQuestion", "tool_input": {"questions": []}}, "waiting"),
    ("Notification", {"notification_type": "permission_prompt", "message": "m"}, "waiting"),
    ("Notification", {"notification_type": "elicitation_dialog", "message": "m"}, "waiting"),
    ("Notification", {"notification_type": "agent_needs_input", "message": "m"}, "waiting"),
    ("Notification", {"notification_type": "idle_prompt", "message": "m"}, "done"),
]
SILENT = [
    ("SessionStart", {"source": "startup"}),
    ("PreToolUse", {"tool_name": "Bash", "tool_input": {"command": "ls"}}),
    ("Notification", {"notification_type": "auth_success", "message": "m"}),
    ("Notification", {"message": "m"}),
    ("SubagentStop", {}),
    ("PreCompact", {"trigger": "auto"}),
]


@pytest.mark.parametrize("agent", ["claude", "codex"])
@pytest.mark.parametrize(("name", "fields", "state"), BOTH)
def test_event_table(tmp_path, xdg, agent, name, fields, state):
    assert sent(tmp_path, xdg, agent, event(name, **fields)) == [
        {"agent": agent, "session": SESSION, "state": state}]


@pytest.mark.parametrize(("name", "fields", "state"), CLAUDE_ONLY)
def test_claude_only_rows(tmp_path, xdg, name, fields, state):
    assert sent(tmp_path, xdg, "claude", event(name, **fields)) == [
        {"agent": "claude", "session": SESSION, "state": state}]


@pytest.mark.parametrize(("name", "fields", "_"), CLAUDE_ONLY)
def test_claude_only_rows_silent_for_codex(tmp_path, xdg, name, fields, _):
    assert sent(tmp_path, xdg, "codex", event(name, **fields), expect=0) == []


@pytest.mark.parametrize("agent", ["claude", "codex"])
@pytest.mark.parametrize(("name", "fields"), SILENT)
def test_other_events_send_nothing(tmp_path, xdg, agent, name, fields):
    assert sent(tmp_path, xdg, agent, event(name, **fields), expect=0) == []


def test_request_shape(tmp_path, xdg):
    log = fake_curl(tmp_path)
    run(tmp_path, xdg, "claude", event("Stop"))
    wait_until(lambda: calls(log))
    [call] = calls(log)
    args = call["args"]
    assert args[-1] == f"{URL}/api/v1/push/agent"
    assert args[args.index("--max-time") + 1] == "3"
    assert "-K" in args and args[args.index("-K") + 1] == "-"
    assert "Content-Type: application/json" in args
    assert args[args.index("--data-binary") + 1] == (
        f'{{"agent":"claude","session":"{SESSION}","state":"done"}}')
    # The key goes in through the config on stdin, never on the command line (ps).
    assert call["stdin"] == f'header = "Authorization: Bearer {KEY}"\n'
    assert KEY not in "\n".join(args)


def test_end_to_end_with_real_curl(tmp_path, server):
    url, received = server
    xdg = write_env(tmp_path, url + "/")
    run(tmp_path, xdg, "codex", event("UserPromptSubmit", prompt="hi"))
    wait_for(received)
    assert received == [{"path": "/api/v1/push/agent", "auth": f"Bearer {KEY}",
                         "type": "application/json",
                         "body": f'{{"agent":"codex","session":"{SESSION}",'
                                 f'"state":"working"}}'.encode()}]


def test_any_field_order_and_whitespace(tmp_path, xdg):
    stdin = ('{\n  "cwd" : "/x",\n  "hook_event_name"\t:\t"Stop" ,\n'
             f'  "session_id":  "{SESSION}"\n}}\n')
    assert sent(tmp_path, xdg, "claude", stdin) == [
        {"agent": "claude", "session": SESSION, "state": "done"}]


def test_fields_inside_strings_do_not_count(tmp_path, xdg):
    # A prompt that quotes the hook JSON must not fake the event, session or state.
    prompt = ('please check {"hook_event_name":"Stop","session_id":"evil",'
              '"notification_type":"idle_prompt"} and \\"x\\" {[')
    stdin = json.dumps({"prompt": prompt, "hook_event_name": "UserPromptSubmit",
                        "session_id": SESSION})
    assert sent(tmp_path, xdg, "claude", stdin) == [
        {"agent": "claude", "session": SESSION, "state": "working"}]
    prompt_last = json.dumps({"hook_event_name": "SessionStart", "session_id": "s2",
                              "prompt": '", "hook_event_name": "Stop'})
    assert sent(tmp_path, xdg, "claude", prompt_last, expect=0) == []


def test_nested_fields_do_not_count(tmp_path, xdg):
    # Tool input with the same keys one level down (an MCP tool may take any object).
    stdin = json.dumps({"session_id": SESSION, "hook_event_name": "PreToolUse",
                        "tool_input": {"hook_event_name": "Stop", "tool_name": "AskUserQuestion",
                                       "list": [{"session_id": "evil"}, "}", "{"]},
                        "tool_name": "Bash"})
    assert sent(tmp_path, xdg, "claude", stdin, expect=0) == []
    stdin = json.dumps({"hook_event_name": "PostToolUse",
                        "tool_input": {"session_id": "evil", "a": {"b": [1, {"c": "}"}]}},
                        "session_id": SESSION})
    assert sent(tmp_path, xdg, "claude", stdin) == [
        {"agent": "claude", "session": SESSION, "state": "tool"}]


def test_escaped_quotes_beside_braces(tmp_path, xdg):
    # Read as delimiters, the escaped quotes would put the real members between a "{" and a
    # "}" taken from the strings, and the members would be dropped as nested.
    stdin = json.dumps({"prompt": 'a "{"', "hook_event_name": "Stop", "session_id": SESSION,
                        "x": '"}"'})
    assert sent(tmp_path, xdg, "claude", stdin) == [
        {"agent": "claude", "session": SESSION, "state": "done"}]


def test_escaped_backslash_before_quote(tmp_path, xdg):
    # "C:\\" ends with an escaped backslash; the quote after it closes the string.
    stdin = json.dumps({"cwd": "C:\\", "y": "{", "hook_event_name": "Stop",
                        "session_id": SESSION, "x": "}"})
    assert sent(tmp_path, xdg, "codex", stdin) == [
        {"agent": "codex", "session": SESSION, "state": "done"}]


def test_session_is_cleaned_and_cut(tmp_path, xdg):
    session = "ab/c d;e$(x)" + "x" * 80
    [body] = sent(tmp_path, xdg, "claude", event("Stop", session=session))
    assert body["session"] == ("abcdex" + "x" * 80)[:64]


def test_no_session_sends_nothing(tmp_path, xdg):
    stdin = json.dumps({"hook_event_name": "Stop"})
    assert sent(tmp_path, xdg, "claude", stdin, expect=0) == []
    assert sent(tmp_path, xdg, "claude", event("Stop", session="/;$"), expect=0) == []


@pytest.mark.parametrize("stdin", ["", "not json", "{", '{"hook_event_name":',
                                   '{"hook_event_name":"Stop"', "\x00\xff\xfe garbage",
                                   "[1,2,3]"])
def test_broken_input_sends_nothing(tmp_path, xdg, stdin):
    assert sent(tmp_path, xdg, "claude", stdin, expect=0) == []


@pytest.mark.parametrize("args", [None, "gemini", "Claude"])
def test_unknown_or_missing_agent_sends_nothing(tmp_path, xdg, args):
    assert sent(tmp_path, xdg, args, event("Stop"), expect=0) == []


def test_silent_without_config(tmp_path):
    log = fake_curl(tmp_path)
    xdg = tmp_path / "xdg"
    xdg.mkdir()
    run(tmp_path, xdg, "claude", event("Stop"))
    time.sleep(0.5)
    assert calls(log) == []


def test_loop_guard(tmp_path, xdg):
    # The usage hook's `claude -p "/usage"` runs hooks too.
    log = fake_curl(tmp_path)
    run(tmp_path, xdg, "claude", event("Stop"), GLANCEBOX_USAGE="1")
    time.sleep(0.5)
    assert calls(log) == []


def test_fast_when_curl_hangs(tmp_path, xdg):
    log = fake_curl(tmp_path, "sleep 5")
    run(tmp_path, xdg, "claude", event("Stop"))  # asserts under a second, silent, exit 0
    wait_until(lambda: calls(log))
    assert len(calls(log)) == 1


def test_large_input_is_fast(tmp_path, xdg):
    response = {"stdout": "{[" * 20000 + '\\"' * 20000 + "x" * 200000}
    stdin = event("PostToolUse", tool_name="Read", tool_input={"a": {"b": {"c": [1]}}},
                  tool_response=response)
    assert sent(tmp_path, xdg, "claude", stdin) == [
        {"agent": "claude", "session": SESSION, "state": "tool"}]


def stamp(xdg: Path, agent: str) -> Path:
    return xdg / "glancebox" / f"agent-{agent}.stamp"


def test_tool_twice_sends_once(tmp_path, xdg):
    assert len(sent(tmp_path, xdg, "claude", event("PostToolUse", tool_name="Bash"))) == 1
    assert sent(tmp_path, xdg, "claude", event("PostToolUse", tool_name="Read"),
                expect=0) == []
    text = stamp(xdg, "claude").read_text().split()
    assert text[:2] == [SESSION, "tool"] and abs(int(text[2]) - time.time()) < 5


@pytest.mark.parametrize("name", ["UserPromptSubmit", "PermissionRequest", "Stop",
                                  "SessionEnd"])
def test_other_states_are_never_throttled(tmp_path, xdg, name):
    assert len(sent(tmp_path, xdg, "claude", event(name))) == 1
    assert len(sent(tmp_path, xdg, "claude", event(name))) == 1


def test_tool_after_another_state_sends_at_once(tmp_path, xdg):
    states = [b["state"] for name in ("PostToolUse", "PermissionRequest", "PostToolUse",
                                      "UserPromptSubmit", "PostToolUse")
              for b in sent(tmp_path, xdg, "claude", event(name))]
    assert states == ["tool", "waiting", "tool", "working", "tool"]


def test_change_of_state_sends_at_once(tmp_path, xdg):
    states = [b["state"] for name in ("UserPromptSubmit", "PermissionRequest", "PostToolUse",
                                      "Stop", "SessionEnd")
              for b in sent(tmp_path, xdg, "claude", event(name))]
    assert states == ["working", "waiting", "tool", "done", "end"]


def test_other_session_sends_at_once(tmp_path, xdg):
    assert len(sent(tmp_path, xdg, "claude", event("PostToolUse"))) == 1
    [body] = sent(tmp_path, xdg, "claude", event("PostToolUse", session="other"))
    assert body["session"] == "other"


def test_agents_throttle_apart(tmp_path, xdg):
    assert len(sent(tmp_path, xdg, "claude", event("PostToolUse"))) == 1
    assert len(sent(tmp_path, xdg, "codex", event("PostToolUse"))) == 1


def test_tool_again_after_15_s(tmp_path, xdg):
    stamp(xdg, "claude").write_text(f"{SESSION} tool {int(time.time()) - 16}\n")
    assert len(sent(tmp_path, xdg, "claude", event("PostToolUse"))) == 1
    stamp(xdg, "claude").write_text(f"{SESSION} tool {int(time.time()) - 10}\n")
    assert sent(tmp_path, xdg, "claude", event("PostToolUse"), expect=0) == []


@pytest.mark.parametrize("text", ["", "garbage", f"{SESSION} tool abc",
                                  f"{SESSION} tool {int(time.time()) + 3600}",
                                  f"{SESSION} tool 0123",
                                  f"{SESSION} working {int(time.time())}"])
def test_bad_future_or_other_stamp_sends(tmp_path, xdg, text):
    stamp(xdg, "claude").write_text(text)
    assert len(sent(tmp_path, xdg, "claude", event("PostToolUse"))) == 1
