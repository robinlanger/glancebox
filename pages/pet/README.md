# pet: a pixel owl that shows what Claude Code or Codex is doing

User documentation: [docs/en/templates/pet.md](../../docs/en/templates/pet.md) ([Deutsch](../../docs/de/templates/pet.md)). Developer notes below.

```yaml
- type: pet
  # state: auto      # auto (default), working, waiting, done or sleeping
  # agent: any       # any (default), claude or codex
  # takeover: true   # server key: show this page while it asks for attention
  # scale: 4         # 3..6, screen pixels per owl pixel
  # lang: en         # default: top-level lang
  # refresh: 30      # default 30 s (DEFAULT_REFRESH)
```

- `auto` reads the server's agent board (`ctx.agents`, fed by the `glancebox-agent` hook on push channel `agent`) once `ctx.agents.known(agent)` is true: `waiting` before `working` before `done` before `sleeping`, with the name of the deciding agent in the text. Before that (no agent hook within 12 h) the old rule holds for `any`/`claude`: "working" while the last push on channel `claude` (usage hook or status-line script of the `ai` page) is younger than `ACTIVE_S` = 180 s; `codex` sleeps. `PUSH_KEYS = {"claude": (), "agent": ("agent", "session", "state")}` opens both channels and makes a push on either wake the page. A fixed `state` never looks at the inbox, so it works without `push_key`; its text says "Codex" for `agent: codex`, else "Claude".
- Attention (`_attention`, used by the server for `takeover`): in `auto` only, while `waiting` for at most `ATTENTION_S["waiting"]` = 300 s and during the first `ATTENTION_S["done"]` = 20 s of `done`, both counted from `AgentBoard.since()` (when the deciding session entered its state; repeated messages of the same state keep it). `_next_change` is the earliest future moment of: the board's `next_change`, the end of attention, and in the fallback the end of `ACTIVE_S`; it is left out when there is none.
- Hooks used by the server: `DEFAULT_REFRESH = 30`, `LIVE_POLL = 3` (the device asks every 3 s while the page is shown) and `SKIP_UNCHANGED = True` (the result holds no clock, so it only changes with the state; the device gets a 304 otherwise).
- The frames are drawn with Pillow on a 32x32 grid (`frames(state)`) and sent as one sprite sheet (`sheet(state)`, a cached PNG data URI). The template steps through it with `steps(n)` at a fixed 6 frames per second. `.pet` is `32 * scale` px with `image-rendering: pixelated` and `data-scale="{{ scale }}"`, so every owl pixel is exactly one `scale` x `scale` block and the server stores the loop at 32x32 without loss (`test_pet_loop_is_stored_small` proves it). 12 frames at 4 bpp: about 6 KB per state.
- Drawings: `working` (types on a laptop), `sleeping` (breathes, a "z" drifts up), `waiting` (waves a wing, red "!" on three of every four frames), `done` (happy eyes, one slow breath, a green check mark that is drawn anew in the last four frames; frame 0 shows the whole mark for the still picture). Nothing flashes faster than twice per second. Each state stays under 16 colours, since the loop is stored at 4 bpp.
- `validate` rejects any key outside `KEYS` (`state`, `agent`, `scale`, `lang`), like `printer`; `duration`, `refresh`, `time_format` and `takeover` are removed by the server before it runs.
- The owl is our own drawing. Never copy figures or shapes from other projects.
