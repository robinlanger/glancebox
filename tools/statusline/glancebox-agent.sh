#!/bin/sh
# Glance Box agent hook for Claude Code and OpenAI Codex (macOS, Linux). Needs only sh, sed
# and curl.
#
# Reports what the agent is doing (working, waiting for you, done, session ended) to the Glance
# Box push inbox, so the pet page reacts within seconds. Call it as
# `glancebox-agent.sh claude` or `glancebox-agent.sh codex`. It reads the hook JSON on stdin
# and takes only hook_event_name, session_id, notification_type and tool_name from it; only
# the agent, the session ID (letters, digits, _ and -, at most 64) and the state leave the
# computer. It never prints anything (Codex reads the output of a Stop hook as JSON) and
# always exits 0 at once; the request runs in the background with a 3-second limit.
#
#   UserPromptSubmit                                               -> working
#   PostToolUse                                                    -> tool
#   PermissionRequest                                              -> waiting
#   PreToolUse of AskUserQuestion (claude)                         -> waiting
#   Notification permission_prompt, elicitation_dialog,
#     agent_needs_input (claude)                                   -> waiting
#   Notification idle_prompt (claude)                              -> done
#   Stop, StopFailure, Interrupt                                   -> done
#   SessionEnd                                                     -> end
#   anything else                                                  -> nothing sent
#
# "tool" (the server reads it as working, but not right after waiting) is the heartbeat while
# the agent works: for the same session it is sent at most every 15 seconds (stamp file
# agent-<agent>.stamp beside push.env: session, state, time of the last report). Every other
# state is always sent.
#
# Settings: ${XDG_CONFIG_HOME:-$HOME/.config}/glancebox/push.env (chmod 600) with the lines
#   GLANCEBOX_URL=http://192.168.1.10:8080
#   GLANCEBOX_PUSH_KEY=<the push_key of the server>
#
# ~/.claude/settings.json (one entry per event; "matcher": "AskUserQuestion" for PreToolUse):
#   "hooks": {
#     "UserPromptSubmit": [{"hooks": [{"type": "command", "async": true,
#       "command": "/path/to/glancebox-agent.sh claude"}]}],
#     ... the same for PostToolUse, PermissionRequest, Notification, Stop, StopFailure,
#     SessionEnd ...
#     "PreToolUse": [{"matcher": "AskUserQuestion", "hooks": [{"type": "command",
#       "async": true, "command": "/path/to/glancebox-agent.sh claude"}]}]
#   }
# ~/.codex/hooks.json: the same "hooks" block with "/path/to/glancebox-agent.sh codex" for
# UserPromptSubmit, PostToolUse, PermissionRequest, Stop, Interrupt and SessionEnd (no
# PreToolUse, no Notification); approve the hooks once with /hooks in Codex.

# The usage hook's `claude -p "/usage"` runs hooks too.
[ "$GLANCEBOX_USAGE" = 1 ] && exit 0

agent=$1
case "$agent" in claude | codex) ;; *) exit 0 ;; esac

GLANCEBOX_URL=
GLANCEBOX_PUSH_KEY=
env_file="${XDG_CONFIG_HOME:-$HOME/.config}/glancebox/push.env"
if [ -r "$env_file" ]; then
  while IFS= read -r line || [ -n "$line" ]; do
    # Split at the first "=" only; base64 keys may end in "=" (IFS='=' would strip one).
    name=${line%%=*}
    value=$(printf '%s' "${line#*=}" | tr -d '\r')
    case "$name" in
      GLANCEBOX_URL) GLANCEBOX_URL=$value ;;
      GLANCEBOX_PUSH_KEY) GLANCEBOX_PUSH_KEY=$value ;;
    esac
  done < "$env_file"
fi
[ -n "$GLANCEBOX_URL" ] && [ -n "$GLANCEBOX_PUSH_KEY" ] || exit 0

export LC_ALL=C
# Reduce the hook JSON to the members of its top-level object, so that the same key names
# inside strings (a prompt quoting hook JSON) or in nested objects (tool input) do not count:
#  1. raw line breaks and tabs can only be whitespace between tokens: make them spaces;
#  2. drop escaped backslashes, then escaped quotes: every " left delimits a string;
#  3. put each string on a line of its own and blank out braces and brackets in it;
#  4. keep only a complete object, then replace nested objects and arrays by 0, innermost
#     first, until none is left.
# What stays looks like `,"key":"value","key":0,...`.
top=$(tr -d '\000' | tr '\n\r\t' '   ' |
  sed -e 's/\\\\//g' -e 's/\\"//g' -e 's/"[^"]*"/\
&\
/g' |
  sed -e '/^"/y/{}[]/____/' | tr -d '\n' |
  sed -e 's/^[[:space:]]*{\(.*\)}[[:space:]]*$/,\1/' -e 't nest' -e d -e ':nest' \
    -e 's/{[^{}]*}/0/g' -e 's/\[[^][]*\]/0/g' -e 't nest')

# The string value of a top-level member (the last one if a key repeats).
field() {
  printf '%s' "$top" |
    sed -n "s/.*,[[:space:]]*\"$1\"[[:space:]]*:[[:space:]]*\"\([^\"]*\)\".*/\1/p"
}

state=
case "$(field hook_event_name)" in
  UserPromptSubmit) state=working ;;
  PostToolUse) state=tool ;;
  PermissionRequest) state=waiting ;;
  Stop | StopFailure | Interrupt) state=done ;;
  SessionEnd) state=end ;;
  PreToolUse)
    [ "$agent" = claude ] && [ "$(field tool_name)" = AskUserQuestion ] && state=waiting ;;
  Notification)
    if [ "$agent" = claude ]; then
      case "$(field notification_type)" in
        permission_prompt | elicitation_dialog | agent_needs_input) state=waiting ;;
        idle_prompt) state=done ;;
      esac
    fi
    ;;
esac
[ -n "$state" ] || exit 0
session=$(field session_id | tr -cd 'A-Za-z0-9_-' | cut -c 1-64)
[ -n "$session" ] || exit 0

stamp="${env_file%/*}/agent-$agent.stamp"
now=$(date +%s)
if [ "$state" = tool ] && [ -r "$stamp" ] &&
  read -r last_session last_state last_time < "$stamp"; then
  # Only plain epoch seconds count (no leading zero: sh arithmetic would read it as octal).
  case "$last_time" in
    '' | 0* | *[!0-9]*) ;;
    *)
      if [ "$last_session" = "$session" ] && [ "$last_state" = tool ] &&
        [ ${#last_time} -le 12 ]; then
        age=$((now - last_time))
        [ "$age" -ge 0 ] && [ "$age" -lt 15 ] && exit 0
      fi
      ;;
  esac
fi
# Any other state resets the heartbeat, so the first tool after it is sent at once.
{ printf '%s %s %s\n' "$session" "$state" "$now" > "$stamp"; } 2>/dev/null

body=$(printf '{"agent":"%s","session":"%s","state":"%s"}' "$agent" "$session" "$state")
# Detached from stdin, stdout and stderr: a hook runner may wait until those are closed. The
# key goes in through curl's config on stdin (printf is a shell builtin), so it never appears
# on a command line; \ and " are escaped for the quoted config value.
(
  key=$(printf '%s' "$GLANCEBOX_PUSH_KEY" | sed 's/[\\"]/\\&/g')
  printf 'header = "Authorization: Bearer %s"\n' "$key" |
    curl -s --max-time 3 -o /dev/null -X POST -K - -H "Content-Type: application/json" \
      --data-binary "$body" "${GLANCEBOX_URL%/}/api/v1/push/agent"
) < /dev/null > /dev/null 2>&1 &
exit 0
