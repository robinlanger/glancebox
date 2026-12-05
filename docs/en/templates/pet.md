# pet

![Preview of the pet page while Claude is working](../../img/loops/pet.gif)
![Preview of the pet page while Claude needs you](../../img/loops/pet-waiting.gif)
![Preview of the pet page when Claude is done](../../img/loops/pet-done.gif)
![Preview of the pet page while Claude is asleep](../../img/loops/pet-sleeping.gif)

## What it shows

A small pixel owl that shows what Claude Code or OpenAI Codex is doing on your computer.

- **Working:** the owl sits at a laptop, flaps its wings while it types, looks left and right and blinks. Below it: `Claude is working`.
- **Needs you:** the owl waves a wing and a red `!` blinks beside it. Below it: `Claude needs you`. The agent waits for your permission or has asked you a question.
- **Done:** the owl has happy eyes and takes a slow breath, and a green check mark is drawn anew every two seconds. Below it: `Claude is done`. This lasts one minute after the agent has finished; then the owl falls asleep.
- **Asleep:** the owl has its eyes closed, breathes slowly, and a `z` drifts up beside it. Below it: `Claude is asleep`.

When Codex decides the state, the text says `Codex` instead of `Claude`.

On displays that play animations (firmware with animated regions) the owl moves at 6 frames per second; older firmware shows one still picture of it. With [`animations: false`](../configuration.md) it stands still too.

**How `auto` decides:** there are two ways, depending on which script sends reports from your computer.

- **With the agent hook** (`glancebox-agent`, new in 0.11.0, see [Setup](#setup)): Claude Code or Codex reports each change right away: a new prompt, a tool step, a question for you, the end of an answer. Every session counts on its own, and the owl shows the most urgent state of all of them: needs you before working before done before asleep. The name below the owl is the agent of the session that decides. A session counts as working for 10 minutes after its last report, as needing you for 30 minutes and as done for 1 minute; after that it no longer counts. A session that ends is dropped at once. The owl changes within a few seconds: the server draws the page again as soon as a report arrives, and while the page is on the display, the display asks for a new picture every 3 seconds. As long as nothing changes, the answer is a short "not modified".
- **Without the agent hook:** the old rule from 0.10.0 holds. The owl works while the last report of the Claude usage hook or status-line script of the [ai page](ai.md#setup) reached the server less than three minutes ago, and sleeps otherwise. It knows only working and asleep. It may still type for up to three minutes after Claude stops, and during a long answer without any tool call it may fall asleep early.

Once the agent hook has reported within the last 12 hours, only the agent hook counts. With `agent: codex` the old rule does not apply: without the agent hook the owl always sleeps there. The server keeps the reports in memory only. After a restart the owl sleeps until the next report arrives.

## What you need

- For `state: auto`: Claude Code or Codex on a computer in the same home network, and a `push_key` on the server. On that computer either the agent hook (recommended, see [Setup](#setup)) or the usage hook or status-line script of the [ai page](ai.md#setup). You do not need an `ai` page in your playlist, only the script.
- `curl` on that computer (macOS and Linux have it). On Windows, PowerShell is enough.
- For a fixed `state` (`working`, `waiting`, `done`, `sleeping`): nothing. The page then always shows the same owl.

## Example

```yaml
- type: pet
  state: auto
  agent: any
  scale: 4
  lang: en
```

**In a mixed playlist** the owl is only on the display when its turn comes. With `takeover: true` it comes to the front by itself while the agent needs you (for at most 5 minutes in a row) and for the first 20 seconds after the agent is done:

```yaml
pages:
  - type: clock
  - type: weather
    location: Berlin
  - type: pet
    takeover: true
```

`takeover` only works with `state: auto`. As long as one page has `takeover: true`, the display asks for a new picture at least every 5 seconds on every page, so the switch arrives quickly. Most of these answers are a short "not modified". More on `takeover` in [Server configuration](../configuration.md#options-every-page-has).

## Options

| Key | Default | Meaning |
| --- | --- | --- |
| `state` | `auto` | `auto` decides from the reports of Claude Code or Codex (see above). `working`, `waiting`, `done` or `sleeping` always show that owl, for example to try the page out. |
| `agent` | `any` | Whose reports count: `any` (Claude Code and Codex), `claude` or `codex`. With a fixed `state` it only changes the name: `codex` says `Codex`, the others `Claude`. |
| `scale` | `4` | Size of one owl pixel on the screen, a whole number from `3` to `6`. The owl is 32 pixels wide, so `4` makes it 128 px, `6` makes it 192 px. |
| `lang` | top-level `lang` | `de` or `en`. Language of the line below the owl. |
| `takeover` | `false` | `true` shows the page in front of the others while the agent needs you and right after it is done (see [Example](#example)). |
| `duration` | `interval` | How many seconds the page stays on the display. |
| `refresh` | `30` | How often the page looks at the reports when none arrives. A report draws the page again at once anyway. A new picture is only made when the state changes. |

`duration`, `refresh` and `takeover` work on every page, see [Server configuration](../configuration.md#options-every-page-has).

## Setup

First the server and your computer need the same key. This part is the same as for the `ai` page:

1. Set `push_key` on the server and create `push.env` on your computer, as in steps 1 and 3 of [ai: Setup](ai.md#claude). If you already use the usage hook or the status line, you have both already.
2. Add the example above to the `pages:` list in `config.yaml` and run `docker compose up -d`.

Then set up the agent hook for Claude Code, for Codex or for both. Both use the same script, `tools/statusline/glancebox-agent.sh` (on Windows `glancebox-agent.ps1`), with the agent as its argument.

### Claude Code

1. **The script.** On Windows, follow [Windows](#windows) instead. Copy `tools/statusline/glancebox-agent.sh` to a place of your choice, for example `~/.claude/glancebox-agent.sh`, and make it executable:

   ```sh
   chmod +x ~/.claude/glancebox-agent.sh
   ```

2. **The hooks.** Add to `~/.claude/settings.json`:

   ```json
   {
     "hooks": {
       "UserPromptSubmit": [
         { "hooks": [{ "type": "command", "async": true, "command": "~/.claude/glancebox-agent.sh claude" }] }
       ],
       "PostToolUse": [
         { "hooks": [{ "type": "command", "async": true, "command": "~/.claude/glancebox-agent.sh claude" }] }
       ],
       "PermissionRequest": [
         { "hooks": [{ "type": "command", "async": true, "command": "~/.claude/glancebox-agent.sh claude" }] }
       ],
       "PreToolUse": [
         { "matcher": "AskUserQuestion", "hooks": [{ "type": "command", "async": true, "command": "~/.claude/glancebox-agent.sh claude" }] }
       ],
       "Notification": [
         { "hooks": [{ "type": "command", "async": true, "command": "~/.claude/glancebox-agent.sh claude" }] }
       ],
       "Stop": [
         { "hooks": [{ "type": "command", "async": true, "command": "~/.claude/glancebox-agent.sh claude" }] }
       ],
       "StopFailure": [
         { "hooks": [{ "type": "command", "async": true, "command": "~/.claude/glancebox-agent.sh claude" }] }
       ],
       "SessionEnd": [
         { "hooks": [{ "type": "command", "async": true, "command": "~/.claude/glancebox-agent.sh claude" }] }
       ]
     }
   }
   ```

   `hooks` sits at the top level of the file, next to your other settings. `"async": true` lets Claude Code go on without waiting for the script. The script prints nothing and returns at once anyway. The matcher `AskUserQuestion` limits `PreToolUse` to the moment Claude asks you a question.

3. **New session.** Claude Code reads hooks when a session starts. Open a new session or thread; one that was already open does not run the script. The hooks work wherever Claude Code runs hooks: in the terminal, in IDE extensions, in the desktop app and in apps such as T3 Code.

4. **Check.** Ask Claude Code something. Within a few seconds the owl starts to type, and a few seconds after the answer it shows the check mark.

**You already have the usage hook:** the `ai` page's usage hook (see [ai: Claude Code in other apps](ai.md#claude-code-in-other-apps)) also sits on `Stop` and `PostToolUse`. Put both commands into the same entry; the other six events stay as above:

```json
{
  "hooks": {
    "Stop": [
      {
        "hooks": [
          { "type": "command", "command": "~/.claude/glancebox-usage.sh" },
          { "type": "command", "async": true, "command": "~/.claude/glancebox-agent.sh claude" }
        ]
      }
    ],
    "PostToolUse": [
      {
        "hooks": [
          { "type": "command", "command": "~/.claude/glancebox-usage.sh" },
          { "type": "command", "async": true, "command": "~/.claude/glancebox-agent.sh claude" }
        ]
      }
    ]
  }
}
```

The usage hook's own short Claude Code sessions run your hooks too. The agent hook notices them (`GLANCEBOX_USAGE=1`) and sends nothing for them.

### OpenAI Codex

1. **The script.** Copy `tools/statusline/glancebox-agent.sh` to a place of your choice, for example `~/.codex/glancebox-agent.sh`, and make it executable with `chmod +x`. If you already copied it for Claude Code, you can use that copy.

2. **The hooks.** Create `~/.codex/hooks.json` (or add to it). Write the full path to the script, here `/path/to/glancebox-agent.sh`:

   ```json
   {
     "hooks": {
       "UserPromptSubmit": [
         { "hooks": [{ "type": "command", "command": "/path/to/glancebox-agent.sh codex" }] }
       ],
       "PostToolUse": [
         { "hooks": [{ "type": "command", "command": "/path/to/glancebox-agent.sh codex" }] }
       ],
       "PermissionRequest": [
         { "hooks": [{ "type": "command", "command": "/path/to/glancebox-agent.sh codex" }] }
       ],
       "Stop": [
         { "hooks": [{ "type": "command", "command": "/path/to/glancebox-agent.sh codex" }] }
       ],
       "Interrupt": [
         { "hooks": [{ "type": "command", "command": "/path/to/glancebox-agent.sh codex" }] }
       ],
       "SessionEnd": [
         { "hooks": [{ "type": "command", "command": "/path/to/glancebox-agent.sh codex" }] }
       ]
     }
   }
   ```

3. **Trust the hooks.** Hooks are on by default in current Codex versions, but Codex asks you once to review and trust new hooks. Run `/hooks` in the Codex CLI and approve them. Until then Codex does not run the script.

4. **Check.** Start a new Codex session and ask something. The owl should type within a few seconds and show `Codex is done` after the answer.

Codex has no question tool and no notifications here, so "needs you" comes only from a permission request. When you stop Codex, it reports `Interrupt`, and the owl shows done.

**What was tested:** this project has checked the Codex hook only with simulated hook data, not with a real Codex yet. If your Codex version rejects an event name in this block, remove `Interrupt` or `SessionEnd` from it. The owl then relies on `Stop` and the time limits: done after each answer, asleep after 10 minutes without a report. If you try it, tell us in an issue whether it works.

### Windows

1. Create `%APPDATA%\glancebox\push.env` with the same two lines as in [ai: Setup](ai.md#claude), step 3.
2. Copy `tools\statusline\glancebox-agent.ps1`, for example to `%USERPROFILE%\.claude\`.
3. Use the JSON blocks above in `%USERPROFILE%\.claude\settings.json` or `%USERPROFILE%\.codex\hooks.json`, with this command in every entry instead of the `.sh` script:

   ```
   powershell -NoProfile -ExecutionPolicy Bypass -File C:/Users/<you>/.claude/glancebox-agent.ps1 claude
   ```

   For Codex write `codex` at the end instead of `claude`. Write the path with forward slashes `/`: Claude Code may run the command through Git Bash, which swallows backslashes. With Git Bash installed you can also use the `.sh` script as on macOS.

The PowerShell script has not been run on Windows yet. If you try it, tell us in an issue whether the owl follows.

## Limits

- After you grant a permission, the owl keeps showing "needs you" until the tool has finished. There is no event for "permission granted".
- If you stop Claude Code with Esc, no event comes. The owl keeps working until Claude Code reports that it is idle, or until 10 minutes have passed. Codex reports `Interrupt`.
- When several tools run at once, one of them finishing can end "needs you" while another one's dialog is still open.
- A single tool step that runs longer than 10 minutes without any report, such as a long build, lets the owl fall asleep early.
- If `pet` is not on the display and `takeover` is off, you see a change only when the page's turn comes again.
- Asking every 3 seconds can delay a running animation by one frame.
- The display shows one owl for all sessions. It does not tell you which session needs you.
- The reports only arrive while your computer is in your home network. Away from home the sending fails silently.

## Privacy & security

The page makes no network requests. The agent hook reads the hook data of Claude Code or Codex on your computer and sends only three things: the agent name (`claude` or `codex`), the session ID (only letters, digits, `_` and `-`, at most 64 characters) and the state. No prompt, path or tool name leaves your computer. It uses the same `push.env` as the usage hook and hands the key to `curl` so that it never shows up in the process list. Of the usage hook's reports the page uses only the time they arrived.

The server keeps the states in memory only, for at most 64 sessions, never on disk. The push endpoint is protected by the `push_key` and meant for your home network only.

## When something is wrong

- **The owl always sleeps:** test the way from your computer to the server: `curl -i -X POST -H "Authorization: Bearer <the key>" -H "Content-Type: application/json" -d '{"agent":"claude","session":"test","state":"waiting"}' http://<server>:8080/api/v1/push/agent`. `204` is right, and within a few seconds the owl shows `Claude needs you` (send the same with `"state":"end"` to clear it). `401` means the key differs, `404` means the server has no `push_key` or runs a version older than 0.11.0. If `curl` works, check `push.env` (both lines, no spaces around `=`), the path in the hook command, and open a new session.
- **The owl only reacts after a minute or more:** the agent hook is not running, and the page uses the old rule with the usage hook. Set up the agent hook as in [Setup](#setup).
- **Codex does not move the owl:** run `/hooks` in Codex and check that the hooks are trusted. Check also that the path in `hooks.json` is complete.
- **The owl keeps typing after Claude has finished:** with the agent hook this happens after Esc (see [Limits](#limits)). Without it, it is expected for up to three minutes.
- **"Needs you" stays after you answered:** it stays until the tool has finished, see [Limits](#limits).
- **The owl does not move:** your firmware does not play animations yet, or `animations: false` is set.
- **The server refuses to start with `state must be one of: auto, working, waiting, done, sleeping`:** only these five values exist.
- **The server refuses to start with `agent must be one of: any, claude, codex`:** check the spelling.
- **The server refuses to start with `takeover must be true or false`:** write `true` or `false` without quotes.
- **The server refuses to start with `scale must be a whole number from 3 to 6`:** write the number without quotes, for example `scale: 5`.
- **The server refuses to start with `unknown key ...`:** the page knows only `state`, `agent`, `scale` and `lang` (plus `duration`, `refresh`, `time_format` and `takeover`, which every page has). Check the spelling, and remove a leftover `fps`.
