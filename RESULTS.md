# Results (2026-12-27)

One run per setup on the same task (purchase orders and deliveries in Procurely), with Claude Code 2.1.358, Claude Opus 5.6 and high effort.

| | Plain | Matt Pocock's skills | pStack |
| --- | --- | --- | --- |
| Time | 23 min | 26 min | 29 min |
| Cost at API prices (estimate) | $6.75 | $8.60 | $13.03 |
| Files changed | 46 | 46 | 51 |
| Hidden tests | 32/32 | 32/32 | 32/32 |
| Existing tests | 183/183 | 183/183 | 183/183 |
| **Bugs found in the blind review** | **3** | **1** | **0** |

The version already in the repository has 1 of these bugs (number 3).

## The bugs

1. **Medium, plain and Matt's skills:** an order read while a delivery is being saved can show a status that contradicts its own quantities. Nothing wrong is stored.
2. **Low, plain:** the error for another company's requisition changes once that company has ordered it, which reveals that it exists. The caller needs its random id.
3. **Low, plain and the original:** a delivery note that ends in half an emoji is answered with a 500.

## How bugs were counted

Two fresh Claude sessions reviewed each result without being told the setup. Every report needed a failing test. Each test then ran three times on every result and on the original. All seven reports held up and came down to these three bugs. The author accepted all three by letter, before the key was opened. The six reviews cost about $10.34.

## What to say with it

- One run per setup is an example, not proof. "0" means none were found, not that there are none.
- The task did not separate the setups by tests: plain passed all of them.
- Plain ran twice, first to check the difficulty (20 min, $6.66, 32/32 for the second run). The first run is the one compared, and that was decided after its result was known.
- The second plain run was not reviewed. After the key was opened, the three bug tests were run on it: it has bugs 1 and 3, not 2.
- Reviewers and builders were the same model, so they may share blind spots.
- Reviewers saw the code, so its style could have hinted at a setup.
- Matt's skills got one short standard answer to its question. The others asked nothing.
- The original feature was built with pStack, by the same person who chose the task.
- Earlier runs on an easier task (approvals) are kept in `runs/` and not counted: Matt's skills finished, pStack was cut off by a usage limit, plain never ran.
