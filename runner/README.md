# Running the experiment

    python3 run.py build                      # make the task's three images
    python3 run.py dry plain original         # everything except Claude, no tokens: must end in "Solved: yes"
    python3 run.py dry plain start            # the same with no work done: must end in "Solved: no"
    python3 run.py calibrate                  # two plain runs: is the task hard enough? USES TOKENS
    python3 run.py trial                      # one run per setup, one after another. USES TOKENS
    python3 run.py compare                    # the runs not yet done (see `reuse` in config.json), then the blind review. USES TOKENS
    python3 review.py find RUN...             # blind bug review of finished runs. USES TOKENS
    python3 review.py check                   # proves or drops every reported bug, no tokens

The task is the one named in `config.json`. `AHM_TASK=suppliers` in front of a command picks another.

`calibrate`, `trial` and `find` ask for a token. Make one with `claude setup-token` (needs a Claude subscription) and paste it when asked. It
is not shown or written to disk, and it is removed from the saved logs if it ever turns up there.

Runs go one at a time. Each run and each review waits for the reset when too much of the 5-hour limit is used
(`start_below` in config.json, set from what earlier runs needed), so that it is not cut off halfway. Waiting is not counted as run time.

## What is the same for every run

- Claude Code, model, effort, task text, answer sheet, packages and database. The versions are in `config.json`.
- New containers every time, with none of your own settings, memory or connectors.
- One commit of project history. Notes for agents are stripped from the project.
- Network: only the Claude API and the npm registry. Everything else is refused and listed in `network.log`. Claude's
  own web search and page reading are turned off, because search runs on Anthropic's side and would get around this.
- Every subagent is forced onto the main model.
- Four hours at most.

What each setup is told is in `prompts/README.md`.

## What a run leaves in `results/NAME/`

- `run.json`: how it ended, time, estimated cost, score, versions
- `result.patch`: everything it changed
- `claude-home/projects/`: the logs for the heat map, subagents included
- `turns/`, `score/`, `network.log`

`results/` is git-ignored and uncleaned: review it before sharing.

## The blind review

1. Every finished result gets a random letter. Documents and notes that could name the setup are taken out.
2. Two fresh Claude sessions review each result. They know the task, not the setup, and must write a failing test for every bug.
3. `check` runs every reported test three times against every result and the original solution. No failing test, no bug.
4. In `bugs.json`, the author sets `accepted` for each bug and `same_as` for duplicates, seeing letters only. A test that also fails on the original solution needs a careful look first: it may ask for something the task does not say.
5. Only then open `key.json`. Compare the number of accepted bugs per result, by severity.

The reviewer is the same model that wrote the results. That is the same for every setup, but bugs that the model cannot see stay hidden.

## Good to know

- Cost is Claude Code's own estimate at API prices. On a subscription, runs use up your plan's limits instead.
- A run cut off by a usage limit, a login problem or an outage is marked `interrupted`. It is kept, not scored, and has
  to be run again under a new name. It says nothing about the setup.
- Runs are never overwritten.

## Before you start

You need Docker, and local copies of the project and both skill packs at the paths in `config.json`. The packs are https://github.com/mattpocock/skills and https://github.com/michael-denyer/pstack-claude. Remove `reuse` from `config.json` to run all three setups.
