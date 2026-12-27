#!/usr/bin/env python3
"""Blind bug review of finished runs. A bug counts only if a test proves it.

  python3 review.py find RUN...     two reviews of each run by a fresh Claude that is not told the setup (uses tokens)
  python3 review.py check           runs every reported test against every result and the original, no tokens

Results get letters. key.json says which is which: open it only after the bugs in bugs.json are judged.
"""
import json
import random
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import run
from run import API, CFG, HERE, RESULTS, TASK, Run, docker, sh

OUT = RESULTS / f'review-{CFG["task"]}'
REVIEWS = 2
ROUNDS = 3
# Files that could tell a reviewer how the result was made.
PRIVATE = ('*.md', 'docs/*', '.scratch/*', '.claude/*', '.cursor/*', '.agents/*')
TRACES = re.compile(r'pstack|poteto|pocock|grill|docs/adr|GLOSSARY|\.scratch|CONTEXT\.md|wayfinder', re.I)


def key():
    path = OUT / 'key.json'
    return json.loads(path.read_text()) if path.exists() else {}


def letter_for(names):
    """Gives new runs random free letters and keeps the ones already given."""
    known = key()
    new = [n for n in names if n not in known.values()]
    free = [c for c in 'ABCDEFGHJKLMNPQRSTUVWXYZ' if c not in known]
    random.SystemRandom().shuffle(free)
    known.update(zip(free, new))
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / 'key.json').write_text(json.dumps(known, indent=2))
    return {n: c for c, n in known.items()}


class Box(Run):
    """A fresh container of the plain image with one result in it, and nothing that says whose it is."""

    def __init__(self, name, source, dry=None, token=''):
        super().__init__('plain', name, dry=dry, token=token)
        self.source = source
        self.tmp = tempfile.TemporaryDirectory(prefix='ahm-review-')
        self.out = Path(self.tmp.name) / 'run'

    def open(self):
        self.start()
        if self.source == 'original':
            tar = sh('git', '-C', Path(CFG['repo']).expanduser(), 'archive', CFG['original'], 'apps', 'packages').stdout
            docker('exec', '-i', self.agent, 'tar', '-x', '-C', '/repo', input=tar)
        else:
            patch = (RESULTS / self.source / 'result.patch').read_bytes()
            skip = [f'--exclude={p}' for p in PRIVATE]
            docker('exec', '-i', '-w', '/repo', self.agent, 'git', 'apply', '--binary', *skip, '-', input=patch)
        # A comment that points at a removed note would give the setup away.
        found = docker('exec', '-w', '/repo', self.agent, 'sh', '-c',
                       'git add -A && git diff --cached --name-only').stdout.decode().split()
        for f in found:
            text = docker('exec', '-w', '/repo', self.agent, 'cat', f, check=False).stdout.decode(errors='replace')
            if TRACES.search(text):
                clean = '\n'.join(TRACES.sub('notes', line) for line in text.split('\n'))
                docker('exec', '-i', '-w', '/repo', self.agent, 'sh', '-c', 'cat > "$0"', f, input=clean.encode())
        docker('exec', '-w', '/repo', self.agent, 'sh', '-c', 'git add -A && git commit -qm Result')
        self.step('generate', 'node_modules/.bin/prisma generate', API)
        self.put('support', (TASK / 'hidden-tests' / 'support').glob('*.ts'))
        docker('exec', '-i', self.agent, 'sh', '-c', f'cat > {API}/jest.hidden.config.json',
               input=(TASK / 'hidden-tests' / 'jest.hidden.config.json').read_bytes())

    def put(self, _, files):
        for f in files:
            docker('exec', '-i', self.agent, 'sh', '-c', f'cat > {API}/test/http/{f.name}', input=f.read_bytes())

    def take(self, path):
        p = docker('exec', self.agent, 'cat', path, check=False)
        return p.stdout if p.returncode == 0 else None

    def close(self):
        self.clean()
        self.tmp.cleanup()


def find(names, token='', dry=None):
    letters = letter_for(names)
    todo = [(letters[n], n, i) for n in names for i in range(1, REVIEWS + 1)]
    random.SystemRandom().shuffle(todo)
    prompt = (HERE / 'prompts' / 'review.md').read_text() + (TASK / 'TASK.md').read_text()
    for letter, name, i in todo:
        dest = OUT / 'reviews' / f'{letter}{i}'
        if (dest / 'findings.json').exists():
            print(f'{letter}{i}: already reviewed, skipping')
            continue
        if token:
            run.wait_for_room(token)
        box = Box(f'review-{letter.lower()}{i}', name, dry=dry, token=token)
        try:
            box.open()
            box.deadline = time.time() + 90 * 60
            try:
                box.say(prompt, 'review')
            except run.Stopped as s:
                sys.exit(f'{letter}{i}: {s}. Nothing was kept from it. Run the same command again later.')
            findings = json.loads(box.take('/repo/findings.json') or b'[]')[:10]
            dest.mkdir(parents=True, exist_ok=True)
            for f in findings:
                spec = f.get('spec')
                if spec and re.fullmatch(r'bug-\d+\.spec\.ts', spec):
                    code = box.take(f'{API}/test/http/{spec}')
                    if code:
                        (dest / spec).write_bytes(code)
            (dest / 'cost.json').write_text(json.dumps({'estimated_cost_usd': box.cost, 'messages': box.turns}))
            (dest / 'findings.json').write_text(json.dumps(findings, indent=2, ensure_ascii=False))
            print(f'{letter}{i}: {len(findings)} bugs reported')
        finally:
            box.close()


def outcomes(source, specs):
    """How often each test failed against this result."""
    box = Box(f'check-{abs(hash(source)) % 10**8}', source, dry='start')
    try:
        box.open()
        box.postgres(box.pg2, 5434, f'container:{box.pg}', ('--label', f'ahm-run={box.name}'))
        for name, code in specs.items():
            docker('exec', '-i', box.agent, 'sh', '-c', f'cat > {API}/test/http/{name}', input=code)
        failed = dict.fromkeys(specs, 0)
        for _ in range(ROUNDS):
            box.step('reset', 'pnpm db:reset', API)
            box.step('bugs', 'rm -f /tmp/bugs.json; node_modules/.bin/jest --config jest.hidden.config.json --runInBand --forceExit '
                             '--testPathPatterns proof- --json --outputFile=/tmp/bugs.json', API)
            seen = json.loads(box.take('/tmp/bugs.json') or b'{"testResults": []}')['testResults']
            ran = {}
            for s in seen:
                tests = s['assertionResults']
                ran[Path(s['name']).name] = bool(tests) and all(t['status'] == 'passed' for t in tests)
            for name in specs:
                failed[name] += not ran.get(name, False)
        return failed
    finally:
        box.close()


def check():
    names = {n: c for c, n in key().items()}
    specs, info = {}, {}
    for d in sorted((OUT / 'reviews').glob('*')):
        for f in json.loads((d / 'findings.json').read_text()):
            spec = f.get('spec')
            file = d / spec if spec else None
            name = f'proof-{d.name}-{spec}' if spec else f'{d.name}: {f["title"]}'
            info[name] = {'found_in': d.name[0], **f}
            if file and file.exists():
                specs[name] = file.read_bytes()
    table = {'original': outcomes('original', specs)}
    for run_name, letter in sorted(names.items(), key=lambda x: x[1]):
        table[letter] = outcomes(run_name, specs)
    old = {b['id']: b for b in json.loads((OUT / 'bugs.json').read_text())} if (OUT / 'bugs.json').exists() else {}
    bugs = []
    for name, f in info.items():
        got = {who: t[name] for who, t in table.items() if name in specs}
        if name not in specs:
            state = 'no test, does not count'
        elif not any(n for who, n in got.items() if who != 'original') and not got['original']:
            state = 'not reproduced, does not count'
        elif got['original']:
            state = 'fails on the original too: read the test before accepting'
        else:
            state = 'reproduced'
        kept = {k: old.get(name, {}).get(k) for k in ('accepted', 'same_as')}
        bugs.append({'id': name, 'state': state, 'title': f['title'], 'rule': f.get('rule'),
                     'severity': f.get('severity'), 'failed_of': ROUNDS, 'failed': got, **kept})
    (OUT / 'bugs.json').write_text(json.dumps(bugs, indent=2, ensure_ascii=False))
    for b in bugs:
        print(f'{b["id"]} [{b["severity"]}] {b["state"]}\n  {b["title"]}\n  failed (of {ROUNDS}): {b["failed"]}')
    return bugs


if __name__ == '__main__':
    if len(sys.argv) > 2 and sys.argv[1] == 'find':
        for n in sys.argv[2:]:
            if not (RESULTS / n / 'result.patch').exists() or 'score' not in json.loads((RESULTS / n / 'run.json').read_text()):
                sys.exit(f'{n} is not a finished run')
        find(sys.argv[2:], token=run.token())
    elif sys.argv[1:] == ['check']:
        check()
    else:
        sys.exit(__doc__)
