# pet

![Preview of the pet page while Claude is working](../../img/templates/pet.png)
![Preview of the pet page while Claude is asleep](../../img/templates/pet-sleeping.png)

## What it shows

A small pixel owl that shows whether Claude Code is working on your computer.

- **Working:** the owl sits at a laptop, flaps its wings while it types, looks left and right and blinks. Below it: `Claude is working`.
- **Asleep:** the owl has its eyes closed, breathes slowly, and a `z` drifts up beside it. Below it: `Claude is asleep`.

On displays that play animations (firmware with animated regions) the owl moves at 6 frames per second; older firmware shows one still picture of it. With [`animations: false`](../configuration.md) it stands still too.

**How `auto` decides:** the owl works while the last report from Claude Code reached the server less than three minutes ago, and sleeps otherwise. It works from the usage hook's reports, so the owl may still type for up to three minutes after Claude stops. During a long answer without any tool call the hook may stay quiet for more than three minutes, and the owl falls asleep early. It needs the Claude usage hook from the `ai` page (or its status-line script, which sends the same reports).

## What you need

- For `state: auto`: [Claude Code](https://code.claude.com/docs) on a computer in the same home network, with the usage hook or the status-line script of the [ai page](ai.md#setup) set up, and a `push_key` on the server. You do not need an `ai` page in your playlist, only the script.
- For `state: working` or `state: sleeping`: nothing. The page then always shows the same owl.

## Example

```yaml
- type: pet
  state: auto
  scale: 4
  lang: en
```

## Options

| Key | Default | Meaning |
| --- | --- | --- |
| `state` | `auto` | `auto` decides from Claude Code's reports (see above). `working` or `sleeping` always show that owl, for example to try the page out. |
| `scale` | `4` | Size of one owl pixel on the screen, a whole number from `3` to `6`. The owl is 32 pixels wide, so `4` makes it 128 px, `6` makes it 192 px. |
| `lang` | top-level `lang` | `de` or `en`. Language of the line below the owl. |
| `duration` | `interval` | How many seconds the page stays on the display. |
| `refresh` | `30` | How often the page looks at Claude Code's reports. A new picture is only made when the state changes. |

`duration` and `refresh` work on every page, see [Server configuration](../configuration.md#options-every-page-has).

## Setup

1. Set up the hook or status-line script as described in [ai: Setup](ai.md#setup), including the `push_key`.
2. Add the example above to the `pages:` list in `config.yaml`.
3. Restart the server: `docker compose restart`.
4. Ask Claude Code something. Within a minute or so, once Claude has answered or used a tool, the owl starts to type.

## Privacy & security

The page makes no network requests. Of each report that Claude Code sends, it uses only the time it arrived; the server keeps the report in memory only, never on disk. The push endpoint is protected by the `push_key` and meant for your home network only.

## When something is wrong

- **The owl always sleeps:** check that the hook or status-line script reaches the server, as described under [ai: When something is wrong](ai.md#when-something-is-wrong). Without `push_key` the server accepts no reports.
- **The owl keeps typing after Claude has finished:** that is expected for up to three minutes, see "How `auto` decides" above.
- **The owl does not move:** your firmware does not play animations yet, or `animations: false` is set.
- **The server refuses to start with `state must be one of: auto, working, sleeping`:** only these three values exist.
- **The server refuses to start with `scale must be a whole number from 3 to 6`:** write the number without quotes, for example `scale: 5`.
- **The server refuses to start with `unknown key ...`:** the page knows only `state`, `scale` and `lang` (plus `duration`, `refresh` and `time_format`, which every page has). Check the spelling, and remove a leftover `fps`.
