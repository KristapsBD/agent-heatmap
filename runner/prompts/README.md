# What each setup is told

Every setup gets the same task text with the same `environment.md` under it, word for word. Only the way in differs:

| Setup | First message | Later messages |
| --- | --- | --- |
| `plain` | the task | the answer sheet, only if it stops before finishing |
| `matt` | `/mattpocock-skills:grill-with-docs` + the task | the answer sheet after each round of questions (3 rounds at most), then `/mattpocock-skills:implement` |
| `pstack` | `/pstack:poteto-mode` + the task | the answer sheet, only if it stops before finishing |

- **Matt Pocock's skills:** this is the route his `ask-matt` skill gives for work that fits one session: grill, then implement in the same conversation. `implement` calls `tdd` and `code-review` itself. His one-time setup is done beforehand with his own templates and the local Markdown issue tracker, because GitHub is blocked.
- **pStack:** `poteto-mode` picks the playbook and the other skills itself. Its model sheet runs every role on the main session's model.
- The answer sheet is sent word for word every time. After 5 answers in the building phase, the run ends as it is.
