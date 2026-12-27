# Does a structured workflow beat just prompting Claude Code?

One feature, built three times by Claude Code 2.1.358 with Claude Opus 5.6: plain, with [Matt Pocock's skills](https://github.com/mattpocock/skills), and with [pStack](https://github.com/michael-denyer/pstack-claude).

| | Plain | Matt Pocock's skills | pStack |
| --- | --- | --- | --- |
| Hidden tests | 32/32 | 32/32 | 32/32 |
| Bugs found in a blind review | 3 | 1 | 0 |
| Cost at API prices (estimate) | $6.75 | $8.60 | $13.03 |
| Time | 23 min | 26 min | 29 min |

**This is one run per setup: an example, not proof.** [RESULTS.md](RESULTS.md) describes the bugs and everything that could have tilted the result. Please read it before quoting the table.

![Heat maps of the three runs](video/final.png)

## How it worked

1. The task is a real feature from [Procurely](https://github.com/KristapsBD/procurely): purchase orders and deliveries. Every setup got the same text, [tasks/orders/TASK.md](tasks/orders/TASK.md).
2. Each run started in new containers, with no history, no personal settings and no web access apart from the Claude API and npm.
3. 32 hidden tests scored the results. They fail on the starting code and pass on the feature as it was originally built.
4. Fresh Claude sessions reviewed each result without being told the setup. A bug only counted with a failing test, run three times against every result. The author accepted or rejected each one before seeing which setup it came from.

## What is here

| Folder | Contents |
| --- | --- |
| `runs/` | Each run: cleaned log, heat map data (`events.json`), score (`run.json`) and all code it wrote (`result.patch`) |
| `review/` | Every reported bug, its test, the verdicts and the key |
| `tasks/` | Task texts, hidden tests, and how the tests were checked |
| `runner/` | The scripts, prompts and pinned versions, to repeat it yourself |
| `video/` | The video, its last frame and the settings that draw it |

Six runs are included. The two named `approvals` come from an earlier, easier task: it was dropped because it was too easy, and pStack's run on it was cut off by a usage limit. They are not in the table.

## Draw the heat map again

    python3 compare.py video/spec.json -o heatmap.html

Open `heatmap.html` to see it fill in, or `heatmap.html#final` for the finished picture. Add `--video out.mp4` to record it (needs Chrome and ffmpeg).

To read your own session:

    python3 read_log.py SESSION.jsonl --root /path/to/project -o events.json

Session logs are usually in `~/.claude/projects/`. They can hold private data, so check them before sharing. `clean_log.py` makes a copy with only the needed fields.

## How time is estimated

- Time on a file is an **estimate**: from when the agent starts an action until it starts its next one, including the thinking that follows.
- Calls sent together share their time equally. So do several files in one command.
- Files touched by shell commands are inferred from the command text, so some are missed. In the plain and Matt's skills runs, the count of edited files is within two of the real one. For pStack, two generated files are missed.
- While tests or another program run, the time goes to that row, not to a file.
- pStack and Matt's skills used several agents at once, so their times can add up to more than the clock.

## What was removed from the logs

Thinking text, internal ids, settings and anything not needed for the heat map. Names, email addresses and tokens are replaced, and tool output longer than 3,000 characters is cut. The cleaned logs give exactly the same heat map data as the originals.

The logs quote parts of both skill packs, which are MIT licensed: see [THIRD-PARTY.md](THIRD-PARTY.md).

## Licence

MIT, see [LICENSE](LICENSE). Quoted parts of the skill packs keep their own licences, see [THIRD-PARTY.md](THIRD-PARTY.md).
