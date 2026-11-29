#!/usr/bin/env bash
# Checks the Home Assistant add-on image (Dockerfile stage `addon`) against the default image.
#   tools/check-addon-image.sh <addon-image> <default-image>
# The add-on image must hand a root-owned /config to pwuser (only inside Home Assistant, i.e. with
# SUPERVISOR_TOKEN set), never follow a symlink, and then run everything as pwuser without
# capabilities and with no-new-privileges. The default image must stay non-root.
# Last line: PASS (exit 0) or FAIL <case> (exit 1).
# Touches only the two images given and one named volume of its own (removed on exit).
set -euo pipefail

if [ "$#" -ne 2 ]; then
    echo "usage: $0 <addon-image> <default-image>" >&2
    exit 2
fi
A=$1
D=$2

VOL="glancebox-addon-check-$$"
VOL_CREATED=false
TMP=$(mktemp -d)
cleanup() {
    if [ "$VOL_CREATED" = true ]; then
        docker volume rm -f "$VOL" >/dev/null 2>&1 || true
    fi
    rm -rf "$TMP"
}
trap cleanup EXIT

ROOT_OWNED_CONFIG=(--mount "type=tmpfs,destination=/config,tmpfs-mode=0755")
TOKEN=(-e SUPERVISOR_TOKEN=x)

OUT=""
ERR=""
RC=0

# run <docker subcommand and args...>: runs docker, keeps stdout in OUT, stderr in ERR, the exit code in RC.
run() {
    set +e
    OUT=$(docker "$@" 2>"$TMP/stderr")
    RC=$?
    set -e
    ERR=$(cat "$TMP/stderr")
}

fail() {
    echo "--- stdout"
    echo "$OUT"
    echo "--- stderr"
    echo "$ERR"
    echo "--- exit code $RC"
    echo "FAIL $1"
    exit 1
}

# expect <case> <expected stdout>: exit code 0 and exactly this stdout.
expect() {
    [ "$RC" -eq 0 ] || fail "$1"
    [ "$OUT" = "$2" ] || fail "$1"
}

# setpriv: the entrypoint needs it to drop root.
run run --rm --entrypoint sh "$A" -c 'command -v setpriv'
if [ "$RC" -ne 0 ] || [ -z "$OUT" ]; then fail setpriv; fi

# 1: inside Home Assistant, a root-owned /config goes to pwuser; the server runs as pwuser with
# no capabilities and no-new-privileges. ($HOME is expanded inside the container.)
# shellcheck disable=SC2016
run run --rm "${TOKEN[@]}" "${ROOT_OWNED_CONFIG[@]}" "$A" sh -c \
    'id -un; id -gn; stat -c %U /config; touch /config/config.yaml && echo writable; echo "$HOME"; grep -E "^(NoNewPrivs|CapEff|CapBnd):" /proc/self/status'
[ "$RC" -eq 0 ] || fail 1
[ "$(printf '%s\n' "$OUT" | head -n 5)" = "$(printf 'pwuser\npwuser\npwuser\nwritable\n/home/pwuser')" ] || fail 1
printf '%s\n' "$OUT" | grep -Eqx 'NoNewPrivs:[[:space:]]+1' || fail 1
printf '%s\n' "$OUT" | grep -Eqx 'CapEff:[[:space:]]+0+' || fail 1
printf '%s\n' "$OUT" | grep -Eqx 'CapBnd:[[:space:]]+0+' || fail 1

# 2: outside Home Assistant (no SUPERVISOR_TOKEN), /config is left alone.
run run --rm "${ROOT_OWNED_CONFIG[@]}" "$A" sh -c 'id -un; stat -c %U /config'
expect 2 "$(printf 'pwuser\nroot')"

# 3: only the folder changes owner, never the files in it.
docker volume create "$VOL" >/dev/null
VOL_CREATED=true
run run --rm --entrypoint sh -v "$VOL:/config" "$A" -c \
    'echo "pages: []" > /config/config.yaml; chmod 644 /config/config.yaml'
[ "$RC" -eq 0 ] || fail "3 (prepare volume)"
run run --rm "${TOKEN[@]}" -v "$VOL:/config" "$A" sh -c \
    'stat -c "%U %a" /config/config.yaml; cat /config/config.yaml; stat -c %U /config'
expect 3 "$(printf 'root 644\npages: []\npwuser')"

# 4: a symlinked /config is never followed.
run run --rm --entrypoint sh "$A" -c \
    'ln -s /etc /config && test -L /config && SUPERVISOR_TOKEN=x exec /usr/local/bin/glancebox-addon-entrypoint sh -c "id -un; stat -c %U /etc"'
expect 4 "$(printf 'pwuser\nroot')"

# 5: no /config at all: start anyway.
run run --rm "${TOKEN[@]}" "$A" id -un
expect 5 pwuser

# 6: without the capabilities to drop root, refuse to start rather than run as root.
run run --rm "${TOKEN[@]}" --cap-drop ALL "$A" echo started
[ "$RC" -ne 0 ] || fail 6
case "$OUT$ERR" in *started*) fail 6 ;; esac

# 7: a read-only /config: say so on stderr and start anyway.
run run --rm "${TOKEN[@]}" --mount "type=tmpfs,destination=/config,tmpfs-mode=0755,readonly" "$A" \
    sh -c 'id -un; stat -c %U /config'
expect 7 "$(printf 'pwuser\nroot')"
case "$ERR" in *"cannot hand /config to pwuser"*) ;; *) fail 7 ;; esac

# 8: started unprivileged (--user), the entrypoint just runs the command.
run run --rm --user pwuser --cap-drop ALL --security-opt no-new-privileges "${TOKEN[@]}" "$A" id -un
expect 8 pwuser

# 9: the default image runs as pwuser and has no entrypoint.
run image inspect -f '{{.Config.User}}|{{json .Config.Entrypoint}}' "$D"
expect 9 'pwuser|null'

# 10: the default image starts as pwuser under the docker-compose.yml restrictions.
run run --rm --cap-drop ALL --security-opt no-new-privileges "$D" id -un
expect 10 pwuser

# 11: the add-on image's health check goes through the entrypoint (so it does not run as root).
run image inspect -f '{{json .Config.Healthcheck.Test}}' "$A"
[ "$RC" -eq 0 ] || fail 11
case "$OUT" in *glancebox-addon-entrypoint*) ;; *) fail 11 ;; esac

# 12: the add-on image keeps the server as its default command (ENTRYPOINT resets the inherited CMD).
run image inspect -f '{{json .Config.Cmd}}' "$A"
expect 12 '["python","-m","glancebox","serve"]'

echo PASS
