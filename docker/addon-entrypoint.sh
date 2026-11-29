#!/bin/sh
# Entrypoint of the Home Assistant add-on image (Dockerfile stage `addon`).
# The Supervisor creates the add-on's config folder as root, so pwuser cannot write there.
# As root, and only inside Home Assistant, hand that one folder to pwuser; then drop root for
# good and run the command. The server itself never runs as root.
set -eu

RUN_AS=pwuser
CONFIG_DIR=/config

# Already unprivileged (e.g. started with --user): nothing to hand over, nothing to drop.
if [ "$(id -u)" != 0 ]; then
    exec "$@"
fi

# Only the folder itself, never its contents, and never through a symlink.
if [ -n "${SUPERVISOR_TOKEN:-}" ] && [ -d "$CONFIG_DIR" ] && [ ! -L "$CONFIG_DIR" ]; then
    chown -h "$RUN_AS" "$CONFIG_DIR" \
        || echo "glancebox: cannot hand $CONFIG_DIR to $RUN_AS; the starter playlist may not be saved" >&2
fi

# Become pwuser for good: no capabilities left, no way to regain privileges.
export HOME=/home/pwuser USER="$RUN_AS" LOGNAME="$RUN_AS"
exec setpriv --reuid="$RUN_AS" --regid="$RUN_AS" --init-groups --inh-caps=-all --bounding-set=-all --no-new-privs -- "$@"
