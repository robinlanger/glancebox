"""The add-on image stage: starts as root only to hand /config to pwuser, then drops root."""

import os
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "docker/addon-entrypoint.sh"


def stages() -> dict[str, str]:
    """Dockerfile stages by name (the word after ` AS `; `""` for an unnamed stage)."""
    result: dict[str, str] = {}
    current: list[str] | None = None
    for line in (ROOT / "Dockerfile").read_text().splitlines():
        if line.startswith("FROM "):
            name = line.split(" AS ", 1)[1].split()[0] if " AS " in line else ""
            current = result.setdefault(name, [])
        if current is not None:
            current.append(line)
    return {name: "\n".join(lines) for name, lines in result.items()}


def test_default_stage_is_the_unprivileged_runtime():
    s = stages()
    assert list(s)[-1] == "" and s[""].splitlines()[0].strip() == "FROM runtime"
    assert "USER pwuser" in s["runtime"]
    assert "ENTRYPOINT" not in s["runtime"] and "ENTRYPOINT" not in s[""]
    assert "USER root" not in s["runtime"]


def test_addon_stage_starts_through_the_entrypoint():
    a = stages()["addon"]
    assert a.splitlines()[0].strip() == "FROM runtime AS addon"
    assert "USER root" in a
    assert ("COPY --chmod=0755 docker/addon-entrypoint.sh "
            "/usr/local/bin/glancebox-addon-entrypoint") in a
    assert 'ENTRYPOINT ["/usr/local/bin/glancebox-addon-entrypoint"]' in a
    # Docker runs a health check as the image's user: it must go through the entrypoint too.
    health = a[a.index("HEALTHCHECK"):]
    assert "/usr/local/bin/glancebox-addon-entrypoint" in health and "/healthz" in health
    assert "RUN " not in a          # no packages, nothing built as root


def test_addon_stage_keeps_the_server_command():
    # ENTRYPOINT in a stage resets the CMD inherited from its base: without its own CMD the
    # entrypoint gets no command and the add-on does not start.
    runtime_cmd = [line for line in stages()["runtime"].splitlines() if line.startswith("CMD ")]
    assert runtime_cmd == ['CMD ["python", "-m", "glancebox", "serve"]']
    lines = stages()["addon"].splitlines()
    assert [line for line in lines if line.startswith("CMD ")] == runtime_cmd
    assert lines.index(runtime_cmd[0]) > next(
        i for i, line in enumerate(lines) if line.startswith("ENTRYPOINT "))


def test_test_stage_still_builds_on_runtime():
    assert stages()["test"].splitlines()[0].strip() == "FROM runtime AS test"


def code_lines() -> list[str]:
    return [line.strip() for line in SCRIPT.read_text().splitlines()
            if line.strip() and not line.strip().startswith("#")]


def test_script_touches_one_fixed_path_only():
    lines = code_lines()
    assert SCRIPT.read_text().startswith("#!/bin/sh\n") and "set -eu" in lines
    assert "RUN_AS=pwuser" in lines and "CONFIG_DIR=/config" in lines
    chowns = [line for line in lines if "chown" in line]
    assert len(chowns) == 1 and chowns[0].startswith('chown -h "$RUN_AS" "$CONFIG_DIR"')
    text = "\n".join(lines)
    for bad in ("-R", "--recursive", "chmod", "eval", "sudo", "gosu", "su-exec", "mkdir"):
        assert bad not in text, bad
    assert '[ ! -L "$CONFIG_DIR" ]' in text and '[ -d "$CONFIG_DIR" ]' in text
    assert '[ -n "${SUPERVISOR_TOKEN:-}" ]' in text


def test_script_drops_everything_before_the_server():
    drop = [line for line in code_lines() if "setpriv" in line]
    assert drop == [('exec setpriv --reuid="$RUN_AS" --regid="$RUN_AS" --init-groups '
                     '--inh-caps=-all --bounding-set=-all --no-new-privs -- "$@"')]
    assert code_lines()[-1] == drop[0]


def test_script_is_valid_sh_and_executable():
    assert subprocess.run(["sh", "-n", str(SCRIPT)], check=False).returncode == 0
    mode = subprocess.run(["git", "ls-files", "-s", "docker/addon-entrypoint.sh"], cwd=ROOT,
                          capture_output=True, text=True, check=True).stdout.split()[0]
    assert mode == "100755"


@pytest.mark.skipif(os.geteuid() == 0, reason="needs a non-root user")
def test_script_passes_through_when_not_root(tmp_path):
    env = {"PATH": os.environ["PATH"], "SUPERVISOR_TOKEN": "x", "HOME": str(tmp_path)}
    r = subprocess.run(["sh", str(SCRIPT), "sh", "-c", 'echo "ok $HOME"; exit 7'],
                       env=env, capture_output=True, text=True, check=False)
    assert r.returncode == 7 and r.stdout == f"ok {tmp_path}\n" and r.stderr == ""
