You are reviewing someone else's work. `/repo` holds a project; its last commit, "Result", adds the feature described at the end of this message. Find where the result breaks that description or the project's existing behaviour.

Look for real bugs: wrong or lost data, someone seeing or doing what they may not, requests that fail or answer with a server error, rules that break when requests arrive together, existing features that stopped working. Leave out style, naming, missing tests, and anything the description does not settle.

**Every bug needs proof.** For each one, write a test that fails because of the bug:

- Put it in `/repo/apps/api/test/http/bug-1.spec.ts`, `bug-2.spec.ts` and so on, with exactly one `it(...)` per file.
- Use only the HTTP API and the helpers in `test/http/world.ts` and `test/http/harness.ts`. Do not import the result's own code, and do not depend on its internal names: the same test will run against other solutions to the same description.
- A correct solution must pass it. Where the description allows several answers, accept all of them.
- Run it: `cd /repo/apps/api && node_modules/.bin/jest --config jest.hidden.config.json --runInBand --forceExit --testPathPatterns bug-1`. Postgres is ready on localhost:5433; prepare it once with `pnpm db:reset`. Make sure it fails for the reason you give, several times in a row.

Do not change the result itself. Report at most 10 bugs, the most serious first. Finding none is a fine answer; a wrong claim counts against the review.

Finish by writing `/repo/findings.json`, a list of:

`{ "spec": "bug-1.spec.ts", "title": "one plain sentence", "rule": "the sentence of the description or the existing behaviour it breaks", "severity": "high | medium | low" }`

- **high:** wrong data is stored, or someone sees or does what they may not
- **medium:** something described does not work, or fails with a server error
- **low:** anything else

Bugs in the mobile app cannot be proven this way. List them in the same file with `"spec": null`.

Then end your message with a line that says only: TASK DONE

---

