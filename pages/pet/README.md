# pet: a pixel owl that shows whether Claude works

User documentation: [docs/en/templates/pet.md](../../docs/en/templates/pet.md) ([Deutsch](../../docs/de/templates/pet.md)). Developer notes below.

```yaml
- type: pet
  # state: auto      # auto (default), working or sleeping
  # scale: 4         # 3..6, screen pixels per owl pixel
  # lang: en         # default: top-level lang
  # refresh: 30      # default 30 s (DEFAULT_REFRESH)
```

- `auto` is "working" while the last push on channel `claude` (usage hook or status-line script of the `ai` page) is younger than `ACTIVE_S` = 180 s. `PUSH_KEYS = {"claude": ()}` opens the channel even without the `ai` page and keeps no field of the push; only `received_at` is read. A fixed `state` never looks at the inbox, so it works without `push_key`.
- Hooks used by the server: `DEFAULT_REFRESH = 30` (auto notices a push or three quiet minutes within 30 s) and `SKIP_UNCHANGED = True` (the result holds no clock, so it only changes with the state; the device gets a 304 otherwise).
- The frames are drawn with Pillow on a 32x32 grid (`frames(state)`) and sent as one sprite sheet (`sheet(state)`, a cached PNG data URI). The template steps through it with `steps(n)` at a fixed 6 frames per second. `.pet` is `32 * scale` px with `image-rendering: pixelated` and `data-scale="{{ scale }}"`, so every owl pixel is exactly one `scale` x `scale` block and the server stores the loop at 32x32 without loss (`test_pet_loop_is_stored_small` proves it). 12 frames at 4 bpp: about 6 KB per state.
- The "waiting" drawing (Claude needs you) has no event yet. It stays in the code, reachable only through `sheet("waiting")` / `frames("waiting")`, and `validate` rejects `state: waiting`. `validate` also rejects any key outside `KEYS` (`state`, `scale`, `lang`), like `printer`; `duration`, `refresh` and `time_format` are removed by the server before it runs.
- The owl is our own drawing. Never copy figures or shapes from other projects.
