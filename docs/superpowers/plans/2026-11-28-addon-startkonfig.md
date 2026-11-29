# Add-on Starter Config on Home Assistant OS Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** On Home Assistant OS the add-on creates its starter `config.yaml` in its config folder on the first start, while the server keeps running as the unprivileged user and the Docker setup stays exactly as it is.

**Architecture:** A new Dockerfile stage `addon` (on top of `runtime`) starts as root with a small entrypoint script: only as root and only inside Home Assistant it hands the one folder `/config` to `pwuser`, then drops to `pwuser` with `setpriv` (no capabilities, empty bounding set, no-new-privs) and execs the unchanged server command. The default stage stays `runtime` (`USER pwuser`, no entrypoint). The release publishes the stage as a second, attested image `ghcr.io/robinlanger/glancebox-addon`, and `ha-addon/config.yaml` points to it. The Python fallback (temporary starter) stays.

**Tech Stack:** Docker (multi-stage, buildx), POSIX sh, `setpriv` (util-linux, already in the Ubuntu noble base image), Python 3.12 (pytest, ruff), GitHub Actions, Markdown docs (MkDocs, en + de).

**Spec:** `docs/superpowers/specs/2026-11-28-addon-startkonfig-design.md` (German). Read it first. Its section "Offene Fragen" lists decisions Robin has not confirmed: if Robin changed one, follow Robin.

## Global Constraints

- Branch `fix/addon-starter-config`, in the worktree you were started in. One commit per task. No push, no merge, no tag, no release, no comment on GitHub unless the task says the coordinator does it.
- Commit with exactly this form (the email is the project's noreply address):
  `git -c user.email=106265325+robinlanger@users.noreply.github.com commit -m "<message>"`, message in English, conventional style, ending with the trailer line `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- No personal data in the repo: no real IPs, host names, names, emails, tokens. Placeholders only: `192.168.1.x`, `homeassistant.local`, `<id>`.
- No claim that is not true or not tested. Anything only read from code or from the Supervisor's source is worded as such; anything not checked is listed as not checked in the CHANGELOG. Never write "tested" or "checked" for something nobody ran.
- Code, comments, `docs/en`, `ha-addon/DOCS.md`, `SECURITY.md`, `docs/RELEASING.md` and the CHANGELOG are English; `docs/de` is German. Line length 100 in Python. Follow the tone of the surrounding files (short sentences, no marketing).
- The default image must not change its behaviour: the last Dockerfile stage stays `FROM runtime`, `runtime` keeps `USER pwuser` and has no `ENTRYPOINT`; `docker-compose.yml` is not touched; the existing CI step `docker run --rm --cap-drop ALL --security-opt no-new-privileges glancebox:ci-test pytest -q -m browser` stays as it is.
- Root may touch exactly one path: `chown -h pwuser /config`. No `-R`, no path from an argument or environment variable, no new packages in the image (`gosu`, `su-exec`, `sudo`).
- The server never runs as root. If dropping privileges fails, the container exits with an error.
- Nothing under `firmware/` changes.
- Environment: if `server/.venv` is missing, create it once (not committed):
  `python3.12 -m venv server/.venv && server/.venv/bin/pip install --require-hashes -r server/requirements.lock -r server/requirements-dev.lock && server/.venv/bin/pip install --no-deps -e server`
- Run from `server/`: tests `.venv/bin/python -m pytest -q -m "not browser"`, lint `.venv/bin/ruff check . ../pages`. From the repo root: `python3 tools/check_docs_parity.py` and `NO_MKDOCS_2_WARNING=1 mkdocs build --strict -d <a directory outside the repo>` (needs `pip install -r requirements-docs.txt`).
- Docker may be missing on the machine you run on (`docker info` fails). Then do not claim a Docker check passed: say in your report that it is open. The coordinator runs it on a Docker host (Task 3, Step 1) and CI runs it after the push.

## Review Focus

1. The add-on image started as root without `CAP_SETUID`/`CAP_SETGID` (`docker run --cap-drop ALL`): the container exits non-zero and the command never runs, so the server is never root. Case 6 of the check script, Task 2.
2. `/config` is a symlink, or is missing: nothing is chowned, the start goes on. Cases 4 and 5 of the check script, Task 2; the guard is pinned in Task 1.
3. The add-on image started outside Home Assistant (no `SUPERVISOR_TOKEN`) with a mounted `/config`: the folder's owner is unchanged. Case 2, Task 2.
4. A hand-made, root-owned `config.yaml` in the folder (created with an editor add-on before or after the update): it is read, never rewritten, and keeps owner and mode. Case 3, Task 2, and point 6 of Task 3.
5. `/config` cannot be chowned (read-only mount): one warning line, the server still starts and the existing fallback (temporary starter, note and starter content in the web UI) applies. Case 7, Task 2; the Python fallback is covered by the existing tests `test_ensure_config_falls_back_when_not_writable` and `test_addon_setup_note_when_config_not_writable`.

---

## File Structure

| File | Responsibility |
| --- | --- |
| `docker/addon-entrypoint.sh` (new) | The only code that runs as root: hand `/config` to `pwuser`, drop privileges, exec. |
| `Dockerfile` | New stage `addon`; default stage unchanged. |
| `server/tests/test_addon_image.py` (new) | Pins the Dockerfile layout and the script's rules without Docker. |
| `tools/check-addon-image.sh` (new) | Runs the built images and checks the real behaviour (CI and any Docker host). |
| `.github/workflows/ci.yml`, `release.yml` | Build, check, publish and attest the add-on image. |
| `server/glancebox/addon.py`, `templates/index.html` | Fallback note and footer wording. |
| `ha-addon/config.yaml` | `image:` and version. |
| `docs/{en,de}/home-assistant.md`, `ha-addon/DOCS.md`, `SECURITY.md`, `docs/RELEASING.md`, `CHANGELOG.md` | New behaviour, second image. |

---

### Task 1: entrypoint script and Dockerfile stage `addon`

**Files:**
- Create: `docker/addon-entrypoint.sh` (mode 755), `server/tests/test_addon_image.py`
- Modify: `Dockerfile`, `CHANGELOG.md`

**Interfaces:**
- Produces: Dockerfile stage `addon`; the script at `/usr/local/bin/glancebox-addon-entrypoint` in that stage. Later tasks build with `--target addon`.

- [ ] **Step 1: Write the failing tests** in `server/tests/test_addon_image.py`. `ROOT = Path(__file__).resolve().parents[2]`, `SCRIPT = ROOT / "docker/addon-entrypoint.sh"`. A helper `stages() -> dict[str, str]` splits the Dockerfile at lines starting with `FROM ` and maps the stage name (the word after ` AS `, or `""` for the unnamed last stage) to the stage's text.

```python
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
    assert drop == ['exec setpriv --reuid="$RUN_AS" --regid="$RUN_AS" --init-groups '
                    '--inh-caps=-all --bounding-set=-all --no-new-privs -- "$@"']
    assert code_lines()[-1] == drop[0]


def test_script_is_valid_sh_and_executable():
    assert subprocess.run(["sh", "-n", str(SCRIPT)]).returncode == 0
    mode = subprocess.run(["git", "ls-files", "-s", "docker/addon-entrypoint.sh"], cwd=ROOT,
                          capture_output=True, text=True, check=True).stdout.split()[0]
    assert mode == "100755"


@pytest.mark.skipif(os.geteuid() == 0, reason="needs a non-root user")
def test_script_passes_through_when_not_root(tmp_path):
    env = {"PATH": os.environ["PATH"], "SUPERVISOR_TOKEN": "x", "HOME": str(tmp_path)}
    r = subprocess.run(["sh", str(SCRIPT), "sh", "-c", 'echo "ok $HOME"; exit 7'],
                       env=env, capture_output=True, text=True)
    assert r.returncode == 7 and r.stdout == f"ok {tmp_path}\n" and r.stderr == ""
```

- [ ] **Step 2: Run them.** From `server/`: `.venv/bin/python -m pytest -q tests/test_addon_image.py`. Expected: all fail (`KeyError: 'addon'`, missing script). `test_script_is_valid_sh_and_executable` needs the file in the git index: `git add` it with mode 755 (`git update-index --chmod=+x` if needed) before the passing run.

- [ ] **Step 3: Write `docker/addon-entrypoint.sh`** with exactly this logic (comments in your words, short):

```sh
#!/bin/sh
# Entrypoint of the Home Assistant add-on image (Dockerfile stage `addon`).
# The Supervisor creates the add-on's config folder as root, and the image's user cannot write
# there. As root, and only inside Home Assistant, hand that one folder to the unprivileged
# user; then give up root for good and start the command. The server never runs as root.
set -eu

RUN_AS=pwuser
CONFIG_DIR=/config

if [ "$(id -u)" != 0 ]; then
    exec "$@"
fi

if [ -n "${SUPERVISOR_TOKEN:-}" ] && [ -d "$CONFIG_DIR" ] && [ ! -L "$CONFIG_DIR" ]; then
    chown -h "$RUN_AS" "$CONFIG_DIR" \
        || echo "glancebox: cannot hand $CONFIG_DIR to $RUN_AS; the starter playlist may not be saved" >&2
fi

export HOME=/home/pwuser USER="$RUN_AS" LOGNAME="$RUN_AS"
exec setpriv --reuid="$RUN_AS" --regid="$RUN_AS" --init-groups --inh-caps=-all --bounding-set=-all --no-new-privs -- "$@"
```

- [ ] **Step 4: Add the stage to `Dockerfile`**, after the `test` stage and before the final `FROM runtime` (keep the comment "Default target" on the last stage):

```dockerfile
# `docker build --target addon`: the image the Home Assistant add-on uses (published as
# ghcr.io/robinlanger/glancebox-addon). It starts as root only so the entrypoint can hand the
# add-on's config folder to pwuser; the entrypoint then drops to pwuser for good.
FROM runtime AS addon
USER root
COPY --chmod=0755 docker/addon-entrypoint.sh /usr/local/bin/glancebox-addon-entrypoint
ENTRYPOINT ["/usr/local/bin/glancebox-addon-entrypoint"]
# Docker runs the health check as the image's user (root here): send it through the entrypoint.
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD ["/usr/local/bin/glancebox-addon-entrypoint", "python", "-c", "import urllib.request as u; u.urlopen('http://127.0.0.1:8080/healthz', timeout=4)"]
```

  `.dockerignore` does not exclude `docker/`; leave it unchanged.

- [ ] **Step 5: Run the tests and lint.** `.venv/bin/python -m pytest -q -m "not browser"` and `.venv/bin/ruff check . ../pages`. Expected: all pass, no finding.

- [ ] **Step 6: If Docker is available**, from the repo root: `docker build --target addon -t glancebox:addon-dev . && docker run --rm glancebox:addon-dev sh -c 'id -un; command -v setpriv'`. Expected: `pwuser` and `/usr/bin/setpriv`. If `setpriv` is missing in the base image, stop and report; do not add a package. Without Docker, report the step as open.

- [ ] **Step 7: CHANGELOG.** Add a section `## [Unreleased]` above `## [0.8.1]` with a `### Fixed` entry: the add-on could not save its starter `config.yaml` on Home Assistant OS (the Supervisor creates the config folder as root, the add-on runs as an unprivileged user); the add-on image now starts through an entrypoint that hands the folder to that user and then drops root. Say what is checked so far (unit tests; image checks only if Step 6 ran) and nothing more.

- [ ] **Step 8: Commit** `fix(addon): image stage that makes the config folder writable, then drops root`.

---

### Task 2: image check script, CI, release workflow, maintainer docs

**Files:**
- Create: `tools/check-addon-image.sh` (mode 755)
- Modify: `.github/workflows/ci.yml` (job `server-image`), `.github/workflows/release.yml`, `server/tests/test_release_workflow.py`, `docs/RELEASING.md`, `SECURITY.md`

**Interfaces:**
- Consumes: Dockerfile stage `addon` (Task 1).
- Produces: `tools/check-addon-image.sh <addon-image> <default-image>`, exit 0 and a last line `PASS`, or `FAIL <case>` and exit 1. Image name `ghcr.io/robinlanger/glancebox-addon` (workflow env `ADDON_IMAGE`).

- [ ] **Step 1: Write the failing workflow tests** in `server/tests/test_release_workflow.py` (add `CI = WORKFLOW.parent / "ci.yml"`):

```python
def test_addon_image_is_built_pushed_and_attested():
    t = text()
    assert "ADDON_IMAGE: ghcr.io/robinlanger/glancebox-addon" in t
    assert "target: addon" in t
    assert "${{ env.ADDON_IMAGE }}:${{ env.VERSION }}" in t
    assert "ADDON_IMAGE }}:latest" not in t and "'{0}:latest', env.ADDON_IMAGE" not in t
    assert "subject-name: ${{ env.ADDON_IMAGE }}" in t
    assert "subject-digest: ${{ steps.build-addon.outputs.digest }}" in t
    # the default image is still built without a target, before the add-on image
    assert t.index("id: build\n") < t.index("id: build-addon\n")
    assert t.count("target:") == 1


def test_ci_checks_the_addon_image():
    c = CI.read_text()
    assert "target: addon" in c and "tags: glancebox:ci-addon" in c
    assert "tools/check-addon-image.sh glancebox:ci-addon glancebox:ci" in c
    # the browser tests keep running as before, in the default image's test stage
    assert ("docker run --rm --cap-drop ALL --security-opt no-new-privileges\n"
            "          glancebox:ci-test pytest -q -m browser") in c
```

- [ ] **Step 2: Run them.** `.venv/bin/python -m pytest -q tests/test_release_workflow.py`. Expected: the two new tests fail.

- [ ] **Step 3: Write `tools/check-addon-image.sh`** (bash, `set -euo pipefail`, every `docker run` with `--rm`; a helper prints `FAIL <case>` plus the captured output and exits 1). `A` is the add-on image, `D` the default image. A root-owned `/config` is `--mount type=tmpfs,destination=/config,tmpfs-mode=0755`. Cases:

  | # | Run | Must hold |
  | --- | --- | --- |
  | 1 | `A`, `-e SUPERVISOR_TOKEN=x`, root-owned `/config`, command `sh -c 'id -un; stat -c %U /config; touch /config/config.yaml && echo writable; echo "$HOME"; grep -E "^(NoNewPrivs\|CapEff\|CapBnd):" /proc/self/status'` | `pwuser`, `pwuser`, `writable`, `/home/pwuser`, `NoNewPrivs:` 1, `CapEff:` and `CapBnd:` all zeros |
  | 2 | as 1 without `SUPERVISOR_TOKEN`, command `sh -c 'id -un; stat -c %U /config'` | `pwuser`, `root` |
  | 3 | a named volume (create it, remove it at the end and in a trap) prepared with `docker run --rm --entrypoint sh -v <vol>:/config A -c 'echo "pages: []" > /config/config.yaml; chmod 644 /config/config.yaml'`; then `A` with the token and the volume, command `sh -c 'stat -c "%U %a" /config/config.yaml; cat /config/config.yaml; stat -c %U /config'` | `root 644`, `pages: []`, `pwuser` |
  | 4 | `--entrypoint sh A -c 'ln -s /etc /config; SUPERVISOR_TOKEN=x exec /usr/local/bin/glancebox-addon-entrypoint sh -c "id -un; stat -c %U /etc"'` | `pwuser`, `root` |
  | 5 | `A` with the token and no `/config` at all, command `id -un` | `pwuser`, exit 0 |
  | 6 | `A` with the token, `--cap-drop ALL`, command `echo started` | exit code not 0, output does not contain `started` |
  | 7 | `A` with the token and `--mount type=tmpfs,destination=/config,tmpfs-mode=0755,readonly`, command `sh -c 'id -un; stat -c %U /config'` | `pwuser`, `root`, stderr contains `cannot hand /config to pwuser`, exit 0 |
  | 8 | `A` with `--user pwuser --cap-drop ALL --security-opt no-new-privileges` and the token, command `id -un` | `pwuser`, exit 0 |
  | 9 | `docker inspect -f '{{.Config.User}}\|{{json .Config.Entrypoint}}' D` | `pwuser\|null` |
  | 10 | `D` with `--cap-drop ALL --security-opt no-new-privileges`, command `id -un` | `pwuser` |
  | 11 | `docker inspect -f '{{json .Config.Healthcheck.Test}}' A` | contains `glancebox-addon-entrypoint` |
  | 12 | `docker inspect -f '{{json .Config.Cmd}}' A` | `["python","-m","glancebox","serve"]` (added in fix round 1: `ENTRYPOINT` resets the inherited `CMD`) |

  If a case cannot be expressed as written on the Docker version at hand (for example the `readonly` tmpfs option), keep the intent, change the mechanics, and say so in the report.

- [ ] **Step 4: CI.** In `ci.yml`, job `server-image`, after the step "Default image ships no test tools": a `docker/build-push-action` step (same pinned commit as the two existing ones) "Build add-on image" with `context: .`, `target: addon`, `load: true`, `push: false`, `tags: glancebox:ci-addon`, `cache-from: type=gha`; then a step "Add-on image: hands /config to pwuser and drops root" running `tools/check-addon-image.sh glancebox:ci-addon glancebox:ci`. Do not change the existing steps.

- [ ] **Step 5: Release workflow.** In `release.yml`: `ADDON_IMAGE: ghcr.io/robinlanger/glancebox-addon` under `env:`; after "Attest the image" a step "Build add-on image (push unless dry run)" with `id: build-addon`, the same action and platforms, `target: addon`, `push: ${{ env.DRY_RUN != 'true' }}`, `build-args: VERSION=${{ env.VERSION }}`, `tags: ${{ env.ADDON_IMAGE }}:${{ env.VERSION }}` (no `:latest`); then "Attest the add-on image" like the existing image attestation with `subject-name: ${{ env.ADDON_IMAGE }}` and `subject-digest: ${{ steps.build-addon.outputs.digest }}`. Update the comment at the top of the file ("build firmware + images").

- [ ] **Step 6: Run** the tests of Step 1 (expected: pass), the whole suite and ruff. `test_workflows_pin_actions_by_commit` must still pass.

- [ ] **Step 7: If Docker is available**, from the repo root: `docker build -t glancebox:ci . && docker build --target addon -t glancebox:ci-addon . && tools/check-addon-image.sh glancebox:ci-addon glancebox:ci`. Expected last line: `PASS`. Without Docker, report the step as open (Task 3, Step 1 runs it).

- [ ] **Step 8: Maintainer docs.**
  - `docs/RELEASING.md`, "What the release workflow does": the workflow also builds the stage `addon` and pushes `ghcr.io/robinlanger/glancebox-addon:<ver>` (no `:latest`) with its own attestation. Checklist step 9: add `gh attestation verify oci://ghcr.io/robinlanger/glancebox-addon:X.Y.Z --repo robinlanger/glancebox`. New checklist step after the tag step: right after the workflow, check that the add-on image can be pulled without a login (`docker logout ghcr.io && docker manifest inspect ghcr.io/robinlanger/glancebox-addon:X.Y.Z`); a new GHCR package may be created private, then set it to public in the package settings on GitHub, otherwise the add-on cannot be installed or updated.
  - `SECURITY.md`, "Checking a release": add the same verify line for the add-on image. Under "Scope and known limits" one bullet: the Home Assistant add-on image starts as root for one step (it makes the add-on's own config folder writable for the server's user) and then runs the server and Chromium as the unprivileged user `pwuser` without Linux capabilities and with no-new-privileges; the Docker image never runs as root.

- [ ] **Step 9: Commit** `ci: build, check, publish and attest the add-on image`.

---

### Task 3: real check on the Home Assistant OS test VM (coordinator)

The coordinator runs this task itself; it needs access to the project's test VM and a Docker host. A subagent without that access does not attempt it and reports the task as open. Nothing personal (addresses, host names) goes into any file.

**Files:**
- Modify: `CHANGELOG.md` (the `## [Unreleased]` entry)

- [ ] **Step 1: Image checks on a Docker host**, if Tasks 1 and 2 could not run them: build both images from the branch and run `tools/check-addon-image.sh` (Task 2, Step 7). Expected: `PASS`. A failure goes back to Task 1 or 2 before anything touches the VM.
- [ ] **Step 2: Prepare a local dev add-on** from the branch, in a copy outside the repo: the repo content with `ha-addon/config.yaml` (plus `ha-addon/translations`, icon, logo, `DOCS.md`) at the top of the copy; in that `config.yaml` remove the `image:` line and set `slug: glancebox_dev`, `name: Glance Box dev`; append one line `FROM addon` to the copy's `Dockerfile` (the Supervisor builds the last stage, which in the repo is the Docker default). None of these edits is committed.
- [ ] **Step 3: On the VM:** note the Home Assistant OS, Supervisor and Core versions. Stop the store add-on (both use host port 8090). Copy the folder to the Supervisor's local add-ons folder as `glancebox_dev`, reload the store, install and start the dev add-on.
- [ ] **Step 4: Record what happened** for each point (seen / not seen / could not be checked):
  1. First start with an empty config folder: the Log tab shows `wrote starter playlist to /config/config.yaml` and no `cannot write` line.
  2. `config.yaml` is in `/app_configs/local_glancebox_dev/` (as seen in Terminal & SSH) with the starter content; note owner and mode of the folder and the file as numbers (`ls -ln`). A file owner other than 0 shows the server did not write it as root.
  3. If the container can be inspected (`docker exec` on the VM's host shell): `id -un` of PID 1's child is `pwuser`, and `/proc/<pid>/status` of the Python process shows `NoNewPrivs: 1` and `CapEff: 0000000000000000`. If there is no such access: "not checked".
  4. Pictures are rendered: `/healthz` and `/api/v1/frame` on the display port answer (a JPEG); note the Chromium sandbox line of the log.
  5. The file can be edited from Terminal & SSH (it runs as root); after a restart the change is in effect and the file was not overwritten.
  6. Hand-made file: stop the add-on, delete `config.yaml`, create it by hand as root (mode 644) with one `clock` page, start: the add-on reads it; owner, mode and content are unchanged.
  7. The web UI's fallback note does not appear (only if the web UI can be opened; otherwise "not checked").
- [ ] **Step 5: Clean up:** uninstall the dev add-on, remove its folder from the local add-ons folder and its config folder, reload the store, start the store add-on again and check its `/healthz`.
- [ ] **Step 6: Decide.** If point 1 or 2 failed, stop: report to Robin with the log lines; Tasks 4 and 5 do not start. Otherwise extend the `## [Unreleased]` CHANGELOG entry with a paragraph "Checked on <date> on the project's Home Assistant OS test VM (Home Assistant OS <version>, Core <version>, <arch>) with this branch built as a local add-on:" followed by exactly the points seen, and a sentence listing what was not checked (at least: the update of the store add-on from 0.8.1 with the new image name, a Raspberry Pi/arm64, File editor and Studio Code Server, a real display).
- [ ] **Step 7: Commit** `docs: changelog notes the add-on check on Home Assistant OS <version>`.

---

### Task 4: web UI texts and the guides

Starts only after Task 3 passed. The CHANGELOG paragraph from Task 3 is the source of truth for what may be stated as seen.

**Files:**
- Modify: `server/glancebox/addon.py` (`addon_setup`, the `note` text), `server/glancebox/templates/index.html` (footer), `server/tests/test_addon.py`, `server/tests/test_app.py`, `docs/en/home-assistant.md`, `docs/de/home-assistant.md`, `ha-addon/DOCS.md`, `CHANGELOG.md`

- [ ] **Step 1: Write the failing tests.**

  In `server/tests/test_addon.py`, extend `test_addon_setup_note_when_config_not_writable`:

```python
    assert "/app_configs/…_glancebox/" in setup.config_note
    assert "File editor" not in setup.config_note
```

  In `server/tests/test_app.py`:

```python
def test_ingress_footer_says_the_addon_creates_the_file():
    assert "The add-on creates the file on its first start." in ingress_client().get("/").text


def test_ingress_footer_does_not_promise_the_file_when_it_could_not_be_saved():
    html = ingress_client(note="could not be saved", starter="pages: []\n").get("/").text
    assert "creates the file on its first start" not in html
    assert "/app_configs/…_glancebox/" in html
```

- [ ] **Step 2: Run them.** `.venv/bin/python -m pytest -q tests/test_addon.py tests/test_app.py`. Expected: the three assertions fail.

- [ ] **Step 3: Implement.**
  - `addon.py`: the note becomes `f"The starter playlist could not be saved to {config_path}, so it runs from a temporary copy. Create config.yaml in the add-on's config folder (/app_configs/…_glancebox/, older versions: /addon_configs/…) with the content below to keep your pages."` Nothing else in `addon.py` changes; `ensure_config` and its log lines stay.
  - `index.html` footer: after "then restart the add-on." add ` The add-on creates the file on its first start.` only when `config_note` is empty (`{% if not config_note %}`). The existing footer text and link stay.

- [ ] **Step 4: Run** the suite and ruff. Expected: all pass (`test_ingress_footer_names_the_config_folder` unchanged).

- [ ] **Step 5: Guides.** Same content in `docs/en/home-assistant.md` and `docs/de/home-assistant.md` (German in the tone of the file), short version in `ha-addon/DOCS.md`:
  - Step 4, item 1 ("Open `/app_configs/<id>_glancebox/` in your editor"): the normal case comes first: **`config.yaml` is there** – from version 0.8.2 the add-on writes it on its first start with the starter pages; the Log tab of that start shows `wrote starter playlist to /config/config.yaml` (seen on Home Assistant OS <version from Task 3>). Then **the folder is empty**: versions up to 0.8.1 could not save the file on Home Assistant OS; update the add-on and restart it. If the Log tab still shows `cannot write /config/config.yaml (...); using a temporary starter playlist`, the web UI shows the starter content under "Start config.yaml with this content": create the file by hand with it. Add one sentence: a `config.yaml` you created yourself is never overwritten or changed by the add-on.
  - Troubleshooting row "`config.yaml` cannot be found": the last sentence becomes "If the folder is empty, see Step 4" (keep the folder names and the File editor sentence).
  - The editor paragraph stays (an editor add-on is still needed to *edit* the file); do not claim File editor or Studio Code Server were tried.
  - `ha-addon/DOCS.md`, step 5: replace the sentence "If the folder is empty (on Home Assistant OS 18.4 the add-on could not save the starter file there) …" with: the add-on creates the file with the starter pages on its first start (from 0.8.2); if the folder is empty anyway, the web UI shows the starter content to create it by hand. In its "Security" section add one bullet with the same content as the `SECURITY.md` bullet of Task 2.
  - Do not state numeric user ids, and do not state anything Task 3 marked "not checked" as fact.

- [ ] **Step 6: Check the docs.** From the repo root: `python3 tools/check_docs_parity.py` (expected: no difference reported), `NO_MKDOCS_2_WARNING=1 mkdocs build --strict -d <dir outside the repo>` (expected: builds without warnings), and from `server/`: `.venv/bin/python -m pytest -q tests/test_addon_docs.py tests/test_docs_parity.py` (expected: pass).

- [ ] **Step 7: CHANGELOG.** Under `## [Unreleased]` add `### Changed`: the web UI footer and the fallback note wording, and the three documents now describing the starter file as created by the add-on.

- [ ] **Step 8: Commit** `docs: add-on creates its starter config.yaml; guides and web UI say so`.

---

### Task 5: release 0.8.2 (prepare, do not publish)

**Files:**
- Modify: `VERSION`, `ha-addon/config.yaml`, `server/tests/test_addon_package.py`, `CHANGELOG.md`

- [ ] **Step 1: Write the failing test.** In `server/tests/test_addon_package.py`, `test_addon_permissions`: `assert c["image"] == "ghcr.io/robinlanger/glancebox-addon"`. Run it: fails.
- [ ] **Step 2: Bump.** `VERSION` → `0.8.2`. `ha-addon/config.yaml`: `version: "0.8.2"`, `image: ghcr.io/robinlanger/glancebox-addon`, and the first comment line becomes: "Home Assistant add-on for the Glance Box server. Uses the Docker setup's image plus an entrypoint (Dockerfile stage `addon`)." Image and version change in this one commit: `main` must never offer an add-on version whose image does not exist.
- [ ] **Step 3: CHANGELOG.** Rename `## [Unreleased]` to `## [0.8.2]`. Its text must contain, in plain words: what was fixed; that the add-on now uses the image `ghcr.io/robinlanger/glancebox-addon` (same content as the Docker image plus the entrypoint) and that the Docker image and `docker-compose.yml` are unchanged; the "Checked on …" paragraph from Task 3; and these honest notes: the firmware is unchanged from 0.8.1 apart from its version number, there was no smoketest on hardware and no 24 h soak for this release; the update of an installed store add-on from 0.8.1 to 0.8.2 (new image name) was not tried before the release; that the Supervisor grants add-on containers the needed capabilities and handles a changed image name was read from the Supervisor's source, and only the first of the two was seen on the test VM. Check: `python3 tools/changelog_section.py "$(cat VERSION)"` prints the section.
- [ ] **Step 4: Full checks.** From `server/`: `.venv/bin/python -m pytest -q -m "not browser"` (all pass; `test_addon_version_matches` included), `.venv/bin/ruff check . ../pages`. From the root: `python3 tools/check_docs_parity.py`, `NO_MKDOCS_2_WARNING=1 mkdocs build --strict -d <dir outside the repo>`, `git diff main --stat -- firmware docker-compose.yml` (expected: empty), and `grep -rnE '\b[0-9]{1,3}(\.[0-9]{1,3}){3}\b' docker tools/check-addon-image.sh` (expected: only `127.0.0.1`, if anything).
- [ ] **Step 5: Commit** `chore(release): 0.8.2`.
- [ ] **Step 6: Report, do not publish.** Summarise for Robin: what changed, what was checked where (unit, image checks on which Docker host or "CI only", VM), what is open. The remaining steps belong to the coordinator and need Robin's go: push and PR; CI green (job `server-image` now includes the add-on image check); merge; tag `v0.8.2` from green `main` as `docs/RELEASING.md` says; right after the workflow the public-pull check of the new package and both `gh attestation verify` lines; then update the store add-on on the test VM from 0.8.1 to 0.8.2 (the image name changes) and note the result in the GitHub release notes together with the line that no hardware smoketest was run.
