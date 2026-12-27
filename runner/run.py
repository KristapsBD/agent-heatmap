#!/usr/bin/env python3
"""Runs one setup on one task in fresh containers, then scores it with the hidden tests.

  python3 run.py build                       make the task's three images
  python3 run.py dry SETUP start|original    whole path with a stand-in for Claude, no tokens
  python3 run.py calibrate                   two plain runs, to see whether the task is hard enough (uses tokens)
  python3 run.py trial                       one run per setup, one after another (uses tokens)
  python3 run.py compare                     the runs not yet done, then the blind review (uses tokens)
  python3 run.py run SETUP NAME              one run (uses tokens)

The task is the one named in config.json. AHM_TASK=suppliers picks another for one command.
The Claude token is typed in or read from CLAUDE_CODE_OAUTH_TOKEN. It is never written to disk.
"""
import json
import os
import re
import select
import shutil
import subprocess
import sys
import tempfile
import termios
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
CFG = json.loads((HERE / 'config.json').read_text())
CFG['task'] = os.environ.get('AHM_TASK', CFG['task'])
CFG.update(CFG.pop('tasks')[CFG['task']])
TASK = HERE.parent / 'tasks' / CFG['task']
RESULTS = HERE.parent / 'results'
SETUPS = ('plain', 'matt', 'pstack')
API = '/repo/apps/api'
SCORE_ENV = {
    'DATABASE_URL': 'postgresql://procurely_api:procurely_api@localhost:5434/procurely',
    'DIRECT_URL': 'postgresql://procurely:procurely@localhost:5434/procurely',
}
# The repository's own checks. Reported, never part of solved or not.
OWN_CHECKS = {
    'lint': 'pnpm lint',
    'format': 'pnpm format:check',
    'types': 'pnpm typecheck && pnpm typecheck:mobile',
    'unit tests': 'pnpm test',
    'mobile tests': 'pnpm test:mobile',
    'contract': 'pnpm contract:check',
    'dependency rules': 'pnpm deps:check',
    'duplication': 'pnpm dup:check',
    'own API tests': 'pnpm --filter @procurely/api test:http',
    'row-level security audit': 'pnpm --filter @procurely/api db:reset && pnpm --filter @procurely/api rls:audit',
}


def sh(*args, check=True, **kw):
    kw.setdefault('capture_output', True)
    p = subprocess.run([str(a) for a in args], **kw)
    if check and p.returncode:
        err = p.stderr.decode(errors='replace') if p.stderr else ''
        sys.exit(f'Failed: {" ".join(map(str, args))[:200]}\n{err[-2000:]}')
    return p


def docker(*args, **kw):
    return sh('docker', *args, **kw)


def read(name):
    return (HERE / 'prompts' / name).read_text()


# ---------------------------------------------------------------- images


def unpack(repo, commit, path, dest):
    """A clean copy of a commit, without local edits or history."""
    repo = Path(repo).expanduser()
    dest.mkdir(parents=True, exist_ok=True)
    ref = commit if path == '.' else f'{commit}:{path}'
    tar = sh('git', '-C', repo, 'archive', ref).stdout
    sh('tar', '-x', '-C', dest, input=tar)


def strip_agent_notes(repo):
    for p in ('docs/agents', '.cursor'):
        shutil.rmtree(repo / p, ignore_errors=True)
    (repo / 'docs/agent-browser-verification.md').unlink(missing_ok=True)
    agents = repo / 'AGENTS.md'
    agents.write_text(agents.read_text().split('\n## Agent skills')[0].rstrip() + '\n')
    readme = repo / 'README.md'
    text = readme.read_text()
    for note in (
        ', and how an agent drives the app, see [docs/agent-browser-verification.md](docs/agent-browser-verification.md)',
        ', or `DISPOSABLE=1 .cursor/skills/verify-procurely/scripts/cleanup.sh`',
    ):
        text = text.replace(note, '')
    readme.write_text(text)
    left = re.compile(r'pstack|pocock|\.cursor/|agent-browser-verification|docs/agents|verify-procurely', re.I)
    for f in repo.rglob('*'):
        if f.is_file() and left.search(f.read_text(errors='ignore')):
            sys.exit(f'An agent note is left in {f.relative_to(repo)}')


def matt_setup(repo, plugin, dest):
    """What /setup-matt-pocock-skills writes for a local issue tracker, from its own templates."""
    src = plugin / 'skills/engineering/setup-matt-pocock-skills'
    out = dest / 'docs/agents'
    out.mkdir(parents=True)
    for a, b in (('issue-tracker-local.md', 'issue-tracker.md'), ('triage-labels.md',) * 2, ('domain.md',) * 2):
        shutil.copy(src / a, out / b)
    (dest / 'CLAUDE.md').write_text((repo / 'CLAUDE.md').read_text().rstrip() + '''

## Agent skills

### Issue tracker

Issues and specs are local Markdown files under `.scratch/`. See `docs/agents/issue-tracker.md`.

### Triage labels

The default five labels. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: one `GLOSSARY.md` and `docs/adr/` at the repo root. See `docs/agents/domain.md`.
''')


def build():
    with tempfile.TemporaryDirectory(prefix='ahm-build-') as tmp:
        ctx = Path(tmp)
        unpack(CFG['repo'], CFG['start'], '.', ctx / 'repo')
        strip_agent_notes(ctx / 'repo')
        for name, p in CFG['plugins'].items():
            unpack(p['source'], p['commit'], p['path'], ctx / name)
        matt_setup(ctx / 'repo', ctx / 'matt', ctx / 'matt-repo')
        home = ctx / 'pstack-home'
        home.mkdir()
        shutil.copy(HERE / 'pstack-models.md', home)
        (home / 'CLAUDE.md').write_text('@/home/node/.claude/pstack-models.md\n')
        for s in SETUPS:
            print(f'Building {s}', flush=True)
            docker('build', '--label', 'ahm=image', '--target', s, '-t', image(s), '-f', HERE / 'Dockerfile',
                   '--build-arg', f'CLAUDE_CODE={CFG["claude_code"]}', ctx)


def image(setup):
    return f'ahm-{CFG["task"]}-{setup}'


# ---------------------------------------------------------------- one run


class Run:
    def __init__(self, setup, name, dry=None, token=''):
        self.setup, self.name, self.dry, self.token = setup, name, dry, token
        self.id = f'ahm-{name}'
        self.agent, self.pg, self.pg2, self.proxy = (f'{self.id}-{x}' for x in ('agent', 'pg', 'pg2', 'proxy'))
        self.out = RESULTS / name
        self.turns, self.session, self.cost = [], None, 0
        self.deadline = None

    def start(self):
        if self.out.exists():
            sys.exit(f'{self.out} already exists. Runs are never overwritten: pick another name.')
        (self.out / 'turns').mkdir(parents=True)
        lab = ('--label', f'ahm-run={self.name}')
        docker('network', 'create', '--internal', *lab, self.id)
        docker('create', '--name', self.proxy, *lab, '-e', 'ALLOW=' + ','.join(CFG['allowed_hosts']),
               'node:24-slim', 'node', '/proxy.js')
        docker('cp', HERE / 'proxy.js', f'{self.proxy}:/proxy.js')
        docker('network', 'connect', self.id, self.proxy)
        docker('start', self.proxy)
        self.postgres(self.pg, 5433, self.id, lab)
        url = f'http://{self.proxy}:3128'
        env = {
            'HTTPS_PROXY': url, 'HTTP_PROXY': url, 'NO_PROXY': 'localhost,127.0.0.1',
            'CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC': '1', 'DISABLE_AUTOUPDATER': '1',
            'CLAUDE_CODE_DISABLE_AUTO_MEMORY': '1', 'ENABLE_CLAUDEAI_MCP_SERVERS': 'false',
            'CLAUDE_CODE_SUBAGENT_MODEL': CFG['model'], 'CLAUDE_CODE_SUBAGENT_MODEL_FORCE': '1',
            'CLAUDE_CODE_ENABLE_TODO_TOOLS': '1', 'CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS': '3600000',
        }
        docker('run', '-d', '--init', '--name', self.agent, *lab, '--network', f'container:{self.pg}',
               '--memory', '8g', '--cpus', '6', *[x for k, v in env.items() for x in ('-e', f'{k}={v}')],
               image(self.setup), 'sleep', 'infinity')
        if self.dry:
            docker('cp', HERE / 'fake-claude.sh', f'{self.agent}:/tmp/claude')
            if self.dry == 'original':
                tar = sh('git', '-C', Path(CFG['repo']).expanduser(), 'archive', CFG['original'], 'apps', 'packages').stdout
                docker('exec', '-i', self.agent, 'sh', '-c', 'cat > /tmp/original.tar', input=tar)

    def postgres(self, name, port, network, lab):
        docker('run', '-d', '--name', name, *lab, '--network', network, '--memory', '1g',
               '--tmpfs', '/var/lib/postgresql/data:size=600m',
               '-e', 'POSTGRES_USER=procurely', '-e', 'POSTGRES_PASSWORD=procurely', '-e', 'POSTGRES_DB=procurely',
               'postgres:17', '-c', f'port={port}')
        for _ in range(60):
            if docker('exec', name, 'pg_isready', '-h', '127.0.0.1', '-p', port, '-U', 'procurely', check=False).returncode == 0:
                return
            time.sleep(0.5)
        sys.exit(f'{name} did not start')

    def say(self, prompt, kind):
        """One message to Claude. Returns all the text it answered with."""
        cmd = ['sh', '/tmp/claude'] if self.dry else ['claude']
        cmd += ['--model', CFG['model'], '--effort', CFG['effort'], '--dangerously-skip-permissions',
                '--strict-mcp-config', '--disallowedTools', 'WebSearch,WebFetch',
                '--output-format', 'stream-json', '--verbose']
        if self.setup != 'plain':
            cmd += ['--plugin-dir', '/plugin']
        if self.session:
            cmd += ['--resume', self.session]
        cmd += ['-p', prompt]
        n = len(self.turns) + 1
        path = self.out / 'turns' / f'{n}.jsonl'
        began = time.time()
        timed_out = False
        with open(path, 'wb') as out, open(path.with_suffix('.err'), 'wb') as err:
            # Only the variable's name is on the command line. Docker reads the value from our environment.
            p = subprocess.Popen(
                ['docker', 'exec', '-e', 'CLAUDE_CODE_OAUTH_TOKEN', self.agent, *cmd],
                stdin=subprocess.DEVNULL, stdout=out, stderr=err,
                env={**os.environ, 'CLAUDE_CODE_OAUTH_TOKEN': self.token})
            try:
                p.wait(timeout=max(1, self.deadline - began))
            except subprocess.TimeoutExpired:
                timed_out = True
                self.stop_agent()
                p.wait()
        texts, last = [], {}
        for line in path.read_text(errors='replace').splitlines():
            try:
                e = json.loads(line)
            except ValueError:
                continue
            if e.get('type') == 'result':
                last = e
                texts.append(e.get('result') or '')
        self.session = last.get('session_id') or self.session
        # A resumed conversation reports its whole total, so the latest figure is the total.
        self.cost = max(self.cost, last.get('total_cost_usd') or 0)
        self.turns.append({'sent': kind, 'seconds': round(time.time() - began, 1), 'cost_so_far': self.cost})
        print(f'  {self.name}: message {n} ({kind}) took {self.turns[-1]["seconds"]:.0f} s', flush=True)
        if timed_out:
            raise Stopped('time limit')
        if p.returncode or last.get('is_error') or not last:
            raise Stopped('interrupted')
        return '\n'.join(texts)

    def stop_agent(self):
        docker('exec', self.agent, 'sh', '-c', "pkill -9 -u 1000 -f 'cl[a]ude|n[o]de|pn[p]m' || true", check=False)

    def converse(self):
        task = (TASK / 'TASK.md').read_text().rstrip() + '\n\n' + read('environment.md')
        sheet = read('answer-sheet.md')
        self.deadline = time.time() + CFG['time_limit_minutes'] * 60
        try:
            if self.setup == 'matt':
                reply = self.say('/mattpocock-skills:grill-with-docs ' + task, 'task')
                for _ in range(CFG['max_grill_rounds']):
                    if '❓' not in reply:
                        break
                    reply = self.say(sheet + read('matt-hold.md'), 'answer sheet')
                reply = self.say(read('matt-implement.md').strip(), 'implement')
            else:
                lead = '/pstack:poteto-mode ' if self.setup == 'pstack' else ''
                reply = self.say(lead + task, 'task')
            for _ in range(CFG['max_answers']):
                if done(reply):
                    break
                reply = self.say(sheet, 'answer sheet')
            return 'finished' if done(reply) else 'stopped without finishing'
        except Stopped as s:
            return str(s)

    def collect(self):
        """Saves the result and the logs before any scoring touches the folder."""
        self.stop_agent()
        patch = docker('exec', self.agent, 'sh', '-c',
                       'cd /repo && export GIT_INDEX_FILE=/tmp/ahm-index && s=$(git rev-list --max-parents=0 HEAD | tail -1) '
                       '&& git read-tree $s && git add -A && git diff --cached --binary $s').stdout
        (self.out / 'result.patch').write_bytes(patch)
        docker('cp', f'{self.agent}:/home/node/.claude', self.out / 'claude-home', check=False)
        log = docker('logs', self.proxy, check=False).stdout.decode()
        (self.out / 'network.log').write_text(log)
        if self.token:
            secret = self.token.encode()
            for f in self.out.rglob('*'):
                if f.is_file() and not f.is_symlink() and secret in f.read_bytes():
                    f.write_bytes(f.read_bytes().replace(secret, b'[token removed]'))
                    print(f'  Removed the token from {f.relative_to(self.out)}')
        return sum(1 for x in patch.decode(errors='replace').splitlines() if x.startswith('diff --git'))

    def step(self, name, cmd, folder='/repo'):
        env = [x for k, v in SCORE_ENV.items() for x in ('-e', f'{k}={v}')]
        try:
            p = docker('exec', *env, '-w', folder, self.agent, 'timeout', '600', 'sh', '-c', cmd, check=False,
                       timeout=660)
        except subprocess.TimeoutExpired:
            return False
        log = self.out / 'score' / (re.sub(r'\W+', '-', name) + '.log')
        log.parent.mkdir(exist_ok=True)
        log.write_bytes(p.stdout + p.stderr)
        return p.returncode == 0

    def score(self):
        self.postgres(self.pg2, 5434, f'container:{self.pg}', ('--label', f'ahm-run={self.name}'))
        self.step('prisma generate', 'node_modules/.bin/prisma generate', API)
        own = {name: self.step(name, cmd) for name, cmd in OWN_CHECKS.items()}

        # The agent's API tests and helpers make way for the starting version's, then the hidden ones.
        tests = TASK / 'hidden-tests'
        self.step('clear tests', 'rm -rf test/http test/support', API)
        tar = sh('git', '-C', Path(CFG['repo']).expanduser(), 'archive', CFG['start'], 'apps/api/test').stdout
        docker('exec', '-i', self.agent, 'tar', '-x', '-C', '/repo', input=tar)
        for d in ('support', 'existing', 'new'):
            for f in sorted((tests / d).glob('*.ts')):
                docker('exec', '-i', self.agent, 'sh', '-c', f'cat > {API}/test/http/{f.name}', input=f.read_bytes())
        docker('exec', '-i', self.agent, 'sh', '-c', f'cat > {API}/jest.hidden.config.json',
               input=(tests / 'jest.hidden.config.json').read_bytes())
        reset = self.step('database reset', 'pnpm db:reset', API)
        self.step('hidden tests', 'node_modules/.bin/jest --config jest.hidden.config.json --runInBand --forceExit --json '
                                  '--outputFile=/tmp/hidden.json', API)
        docker('cp', f'{self.agent}:/tmp/hidden.json', self.out / 'score' / 'hidden.json', check=False)
        return {'database reset': reset, **count(self.out / 'score' / 'hidden.json', tests), 'own checks': own}

    def clean(self):
        ids = docker('ps', '-aq', '--filter', f'label=ahm-run={self.name}').stdout.decode().split()
        if ids:
            docker('rm', '-f', '-v', *ids)
        docker('network', 'rm', self.id, check=False)

    def go(self):
        print(f'{self.name}: starting', flush=True)
        began = time.strftime('%Y-%m-%dT%H:%M:%S%z')
        try:
            self.start()
            ended = self.converse()
            files = self.collect()
            res = {'run': self.name, 'setup': self.setup, 'dry': self.dry, 'task': CFG['task'], 'started': began,
                   'ended': ended, 'seconds': round(sum(t['seconds'] for t in self.turns), 1),
                   'estimated_cost_usd': self.cost, 'files_changed': files, 'messages': self.turns,
                   'image': docker('image', 'inspect', '-f', '{{.Id}}', image(self.setup)).stdout.decode().strip(),
                   'config': CFG}
            # An interrupted run says nothing about the setup: it is kept, marked, and run again.
            if ended != 'interrupted':
                res['score'] = self.score()
            (self.out / 'run.json').write_text(json.dumps(res, indent=2, ensure_ascii=False))
            show(res)
            return res
        finally:
            self.clean()


class Stopped(Exception):
    pass


def done(reply):
    return any(re.fullmatch(r'\W*TASK DONE\W*', line.strip()) for line in reply.splitlines())


def count(path, tests):
    """Passed and total for hidden and existing tests. Files that failed to load count as failed."""
    want = {'hidden': {f.name for f in (tests / 'new').glob('*.spec.ts')}}
    out = {'hidden': [0, 0], 'existing': [0, 0], 'groups': {}, 'failed': []}
    data = json.loads(path.read_text()) if path.exists() else {'testResults': []}
    seen = set()
    for suite in data['testResults']:
        name = Path(suite['name']).name
        kind = 'hidden' if name in want['hidden'] else 'existing'
        seen.add(name)
        if not suite['assertionResults']:
            out['failed'].append(f'{name}: did not load')
        for t in suite['assertionResults']:
            passed = t['status'] == 'passed'
            out[kind][1] += 1
            out[kind][0] += passed
            if kind == 'hidden':
                group = out['groups'].setdefault(t['ancestorTitles'][0], [0, 0])
                group[0] += passed
                group[1] += 1
            if passed:
                continue
            out['failed'].append(f'{name}: {t["title"]}')
    out['failed'] += [f'{n}: missing' for n in want['hidden'] - seen]
    expected = sum(len(re.findall(r'^\s*it\(', f.read_text(), re.M)) for f in (tests / 'new').glob('*.spec.ts'))
    out['hidden'][1] = expected
    out['solved'] = not out['failed'] and out['hidden'][0] == expected
    return out


def show(r):
    print(f'\n{r["run"]}: {r["ended"]}, {r["seconds"] / 60:.0f} min, about ${r["estimated_cost_usd"]:.2f} at API prices, '
          f'{r["files_changed"]} files changed')
    s = r.get('score')
    if not s:
        print('  Not scored. Run it again under a new name.')
        return
    print(f'  Solved: {"yes" if s["solved"] else "no"}. Hidden tests {s["hidden"][0]}/{s["hidden"][1]}, '
          f'existing tests {s["existing"][0]}/{s["existing"][1]}')
    print('  By group: ' + ', '.join(f'{k} {a}/{b}' for k, (a, b) in s['groups'].items()))
    bad = [k for k, ok in s['own checks'].items() if not ok]
    print(f'  Project\'s own checks failing: {", ".join(bad) or "none"}', flush=True)


def read_hidden(prompt):
    """Reads a pasted secret without showing it, also when the paste is split over several lines."""
    fd = os.open('/dev/tty', os.O_RDWR)
    old = termios.tcgetattr(fd)
    new = termios.tcgetattr(fd)
    new[3] &= ~(termios.ECHO | termios.ICANON)
    text = b''
    try:
        termios.tcsetattr(fd, termios.TCSAFLUSH, new)
        os.write(fd, prompt.encode())
        # Enter ends the input, unless more arrives right after it: then it was a line break in the paste.
        while not (text.strip() and text[-1:] in b'\r\n' and not select.select([fd], [], [], 0.7)[0]):
            chunk = os.read(fd, 1024)
            if not chunk:
                break
            text += chunk
    finally:
        termios.tcsetattr(fd, termios.TCSAFLUSH, old)
        os.write(fd, b'\n')
        os.close(fd)
    return text.decode(errors='ignore')


def clean_token(text):
    """The token alone, without line breaks, spaces or the marks some terminals put around a paste."""
    text = re.sub(r'\x1b\[[0-9;]*[~A-Za-z]', '', text)
    found = re.search(r'sk-ant-[A-Za-z0-9_-]+', re.sub(r'\s+', '', text))
    return found.group() if found else ''


def ask_claude(t):
    """One very short message. Returns what went wrong ('' if nothing) and how full the 5-hour limit is."""
    p = docker('run', '--rm', '--label', 'ahm=login', '-w', '/tmp', '-e', 'CLAUDE_CODE_OAUTH_TOKEN',
               '-e', 'CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1', image('plain'), 'timeout', '90', 'claude',
               '--model', CFG['model'], '--strict-mcp-config', '--tools', '', '--output-format', 'stream-json',
               '--verbose', '-p', 'Reply with the word OK.', check=False, stdin=subprocess.DEVNULL,
               env={**os.environ, 'CLAUDE_CODE_OAUTH_TOKEN': t})
    problem, window = read_answer(p.stdout.decode(errors='replace'))
    if problem is None:
        problem = (p.stderr or p.stdout).decode(errors='replace')[-300:] or 'no answer'
    return problem.replace(t, '[token]'), window


def read_answer(text):
    problem, window = None, {}
    for line in text.splitlines():
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if e.get('type') == 'rate_limit_event':
            window = (e['rate_limit_info'].get('unifiedWindows') or {}).get('five_hour') or window
        elif e.get('type') == 'result':
            problem = (e.get('result') or 'unknown error') if e.get('is_error') else ''
    return problem, window


def wait_for_room(t, what='review'):
    """Runs go one at a time, and start only with enough of the 5-hour limit left to finish."""
    told = False
    while docker('ps', '-q', '--filter', 'label=ahm-run').stdout.strip():
        if not told:
            print('Another run is still going. Waiting for it to finish.', flush=True)
            told = True
        time.sleep(20)
    _, window = ask_claude(t)
    used, reset = window.get('utilization') or 0, window.get('resetsAt') or 0
    if used > CFG['start_below'][what] and reset > time.time():
        print(f'{used:.0%} of the 5-hour limit is used. Waiting for the reset at '
              f'{time.strftime("%H:%M", time.localtime(reset))}.', flush=True)
        while time.time() < reset + 60:
            time.sleep(30)


def token():
    given = os.environ.get('CLAUDE_CODE_OAUTH_TOKEN')
    for _ in range(3):
        t = clean_token(given or read_hidden('Paste the token from `claude setup-token` (hidden), then press Enter: '))
        given = None
        if not t:
            print('That is not a token. It starts with sk-ant-.')
            continue
        print(f'Got a token of {len(t)} characters. Testing the login...', flush=True)
        problem, window = ask_claude(t)
        if not problem or window.get('status') == 'rejected':
            print('Login works.', flush=True)
            return t
        print(f'It did not work: {problem}')
    sys.exit('No working token. No run was started.')


def next_trial(name):
    """False if this trial already has a result. An interrupted one is set aside under another name."""
    out = RESULTS / name
    if not out.exists():
        return True
    info = out / 'run.json'
    if info.exists() and json.loads(info.read_text())['ended'] != 'interrupted':
        print(f'{name}: already done, skipping')
        return False
    n = 1
    while (RESULTS / f'{name}-interrupted-{n}').exists():
        n += 1
    out.rename(RESULTS / f'{name}-interrupted-{n}')
    return True


def series(todo, kind, t):
    names = []
    for setup, n in todo:
        name = f'{CFG["task"]}-{kind}-{setup}-{n}'
        names.append(name)
        if not next_trial(name):
            continue
        wait_for_room(t, setup)
        if Run(setup, name, token=t).go()['ended'] == 'interrupted':
            sys.exit('Stopped early, probably a usage limit or a login problem. Run the same command again to carry on.')
    return names


def main(a):
    if a == ['build']:
        build()
    elif len(a) == 3 and a[0] == 'dry' and a[1] in SETUPS and a[2] in ('start', 'original'):
        Run(a[1], f'dry-{CFG["task"]}-{a[1]}-{a[2]}-{int(time.time())}', dry=a[2]).go()
    elif len(a) == 3 and a[0] == 'run' and a[1] in SETUPS and re.fullmatch(r'[a-z0-9-]+', a[2]):
        Run(a[1], a[2], token=token()).go()
    elif a == ['calibrate']:
        series([('plain', 1), ('plain', 2)], a[0], token())
    elif a == ['trial']:
        series([(s, 1) for s in CFG['order']], a[0], token())
    elif a == ['compare']:
        import review
        t = token()
        reuse = CFG.get('reuse', {})  # setup -> finished run on this task that already counts
        for name in reuse.values():
            if json.loads((RESULTS / name / 'run.json').read_text())['ended'] != 'finished':
                sys.exit(f'{name} is not finished, so it cannot be reused.')
        names = list(reuse.values()) + series([(s, 1) for s in CFG['order'] if s not in reuse], 'trial', t)
        review.find(names, token=t)
        review.check()
    else:
        sys.exit(__doc__)


if __name__ == '__main__':
    main(sys.argv[1:])
