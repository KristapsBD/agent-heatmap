# Tasks and hidden tests

The hidden tests have been proven on the starting and original versions (see "Proof"). `orders`, further down, is the task that the results are about. `suppliers` was never run.

| | Approvals | Suppliers and catalog |
| --- | --- | --- |
| Agent gets | `approvals/TASK.md` | `suppliers/TASK.md` |
| Agent never sees | `approvals/HIDDEN-TESTS.md` | `suppliers/HIDDEN-TESTS.md` |
| Starting version | `29c9d2a` | `f137b6e` |
| Original solution | `cd387fe`, KristapsBD/procurely#39 | `7753cfe`, KristapsBD/procurely#27 |
| New hidden tests | 18 | 31 |

## Rules for both

- All setups get the same `TASK.md`, word for word. How each setup is started goes in the run script, not in the task.
- The hidden tests replace the agent's API test files and test helpers after the run. The agent's own tests are not scored.
- To score a run, build `apps/api/test/http/` in this order, on a fresh copy of the agent's result: empty it, add the starting version's files, then add the task's `hidden-tests/support/`, `existing/` and `new/`. Put `jest.hidden.config.json` in `apps/api/`, reset the database, and run `jest --config jest.hidden.config.json --runInBand`. The specs in `new/` are the hidden tests, everything else is existing behaviour.
- Reset the database before every run. The tests create records with fixed names.
- Hidden tests run without TypeScript type checks. Otherwise a type with a different name would fail a whole file. Type errors are reported separately.
- The existing API tests run too. A failure there is reported as "broke something that worked".
- **Headline result:** solved or not, where solved means every hidden test and every existing test passes. The share of hidden tests passed is shown next to it.
- Mobile screens are not in the pass/fail result, because the original tests depend on exact wording and file names. Screenshots and the blind review cover them.
- The repository's own checks are reported separately, not as pass/fail.

## Proof (2026-12-26)

Run in Docker, each version with its own fresh Postgres 17 database, using the final test files.

| Version | Hidden tests passed | Existing tests passed |
| --- | --- | --- |
| Approvals, starting version | 0 of 18 | 148 of 149 |
| Approvals, original solution | 18 of 18 | 149 of 149 |
| Suppliers, starting version | 0 of 31 | 60 of 60 |
| Suppliers, original solution | 31 of 31 | 60 of 60 |

- The one existing test that fails on the approvals start expects the two new fields, as planned.
- Both original solutions passed every time: approvals in 4 runs, suppliers in 4 runs. Small edits were made to the tests between some of those runs.
- The two rewritten database tests were also run on copies of the original with its database rules deliberately weakened. Each test failed there, as it should.

For the run script: use the finished folder at its original path. Moving it makes pnpm reinstall everything and lose the generated Prisma client.

## The harder task: orders (2026-12-27)

The approvals trials showed that task is too easy: Matt Pocock's skills scored 18/18, and so did pStack's unfinished code. `orders` replaces it. Approvals stays as a pilot, and its three runs are reported as such.

- **Feature:** purchase orders (#42) and goods receipts (#45) as one task. Start `12c8c1c`, original `9710a82`.
- **Why it is harder:** about twice the code, and the task states each rule once without listing the edge cases. Every hidden test follows from a sentence in the task or a convention in the code.
- **Hidden tests:** 32 in six groups: flow, refusals, people, at the same moment, past the API, effects on the rest. They use the API and the database role only, and accept every error code that the task leaves open.
- **Report** the score per group, not just solved or not.

Proof: the start scores 0/32 and the original 32/32, five times. Existing tests 183/183 on both. Ten deliberately broken copies of the original each failed the tests meant for that break.

**Choosing the task.** Two plain runs come first (`run.py calibrate`). The plan said to swap a task that plain Claude Code always or never solves. If both pass everything, the tests cannot separate the setups on this task either. Calibration runs are reported but do not count in the comparison, and the task and tests are frozen before any skill setup runs it.

## What the experiment compares (decided 2026-12-27)

The first plain run on `orders` passed all 32 hidden tests. So the tests are now a bar that every setup should clear, not the measure. the author chose to keep the task and the model and compare **time, cost, the heat maps, and proven bugs from the blind review**. One run per setup first (`run.py compare`). Plain is not run again: its first calibration run counts, because it used the same version, model, settings and images. The second one is reported too. This was decided before any other setup ran on `orders`, but after both plain results were known, and it means plain came first instead of in the drawn order. This departs from the rule to swap a task that plain always solves.

## Before the first run

1. Done, see "Proof": the original solutions pass all hidden tests and the starting versions fail all of them.
2. Done in `../runner/`: no git history, network limited to the Claude API and npm, one new container per run, agent notes stripped, and the project's own checks still pass.
3. Never share a container or folder between tasks: the approvals starting version contains the finished suppliers feature.
4. Written, with the author's approval: the answer sheet, `../runner/prompts/answer-sheet.md`. It may only repeat or clarify what `TASK.md` says.

## How the original features were built

Both skill setups have already been used on Procurely. Sources: the author's own instructions to the agents, pull request texts and session logs.

| Feature | Built with | Evidence |
| --- | --- | --- |
| Suppliers and catalog (#27) | **Matt Pocock's skills** | The brief orders `/implement` and `/code-review` |
| Requisitions (#36) | **pStack**, in Cursor | The building agent read and followed `poteto-mode` |
| Approvals (#39) | **pStack**, in Cursor | The session that planned it and wrote the agent's instructions ran `poteto-mode`. The cloud agent's own log is not available locally |
| Purchase orders (#42) | **pStack** | The brief and pull request both say so |
| Goods receipts (#45) | **pStack** | The brief and pull request both say so |

The pair in this folder is therefore balanced: approvals comes from pStack and suppliers from Matt Pocock's skills. None of these five features is neutral.

The base of the app (foundation, company isolation, roles, mobile shell) was also built with Matt Pocock's skills, so every starting version contains some of that work.

Why it matters: hidden tests come from the original solution, so they can favour the choices of the setup that made it. What limits this: every setup starts from the same code, the task text states what the tests check, tests that depend on one solution's internals are rewritten or dropped, and the original solutions are not scored.

Also worth knowing: the author owns the project, Claude wrote these drafts, and the code dates from October 2026, at the edge of the model's training data.
