"""Work out which files a shell command touched. Everything returned here is INFERRED from the command text."""
import posixpath
import re

READ = {"cat", "head", "tail", "less", "more", "nl", "bat", "wc", "diff", "file", "stat", "od", "xxd", "strings", "jq", "cut", "sort", "uniq", "awk"}
SEARCH = {"grep", "egrep", "fgrep", "rg", "find", "ls", "tree", "fd"}
QUIET = {"cd", "echo", "printf", "set", "true", "false", "export", "test", "[", "[[", "exit", "pwd", "which", "mkdir", "source", ".",
         "for", "done", "fi", "esac", "case", "tr", "read", "pushd", "popd", "tee", "xargs", "umask", "sleep_"}
KEYWORDS = {"do", "then", "else", "elif", "if", "while", "until", "!", "{", "}", "time", "sudo", "command", "nohup", "env"}
TEST = re.compile(r"(^|[\s/'\"])(pest|phpunit|paratest)(\s|$|['\"])|artisan\s+test|composer\s+(run\s+)?test"
                  # JavaScript projects: tests plus the project's own checks (types, lint, format, audits).
                  r"|(^|\s)(jest|vitest|tsc|eslint|stryker|depcruise|jscpd)(\s|$)|prettier\s.*--check"
                  r"|(pnpm|npm|yarn)\s+((--filter|-F|-C)\s+\S+\s+)?(run\s+)?(test|lint|typecheck|format:check|deps:check|dup:check|rls:audit|contract:check)\b")
CODE_FILE = re.compile(r"\.(tsx?|jsx?|mjs|cjs|json|md|sql|prisma|php|css|html|ya?ml|env|sh|py|txt|vue|xml|toml)$|(^|/)(Makefile|Dockerfile)$")
PATHISH = re.compile(r"^[\w@.+~/\-\[\]À-ž]+$")
ASSIGN = re.compile(r"^[A-Za-z_]\w*=")
HEREDOC = re.compile(r"(?<!<)<<(-?)\s*(['\"]?)([A-Za-z_]\w*)\2")
VAR = re.compile(r"\$(\w+)|\$\{(\w+)\}")


def looks_like_file(p):
    base = posixpath.basename(p)
    return bool(PATHISH.match(p)) and not p.endswith("/") and (
        bool(re.search(r"\.[A-Za-z][\w]{0,9}$", base)) or base in {"Dockerfile", "Caddyfile", "Makefile", "artisan"} or
        (base.startswith(".") and len(base) > 2 and base != ".."))


def cut_heredocs(cmd):
    """Return the command without heredoc bodies, plus the bodies in order."""
    out, bodies, lines, i = [], [], cmd.split("\n"), 0
    while i < len(lines):
        line = lines[i]
        i += 1
        out.append(line)
        for dash, _, tag in HEREDOC.findall(line):
            body = []
            while i < len(lines) and (lines[i].strip() if dash else lines[i]) != tag:
                body.append(lines[i])
                i += 1
            i += 1
            bodies.append("\n".join(body))
    return "\n".join(out), bodies


def tokens(cmd):
    """Yield ('w', word) and ('o', operator). Quotes are removed; newlines count as ';'."""
    word, has, i, n = "", False, 0, len(cmd)
    while i < n:
        c = cmd[i]
        if c == "\\" and i + 1 < n:
            if cmd[i + 1] != "\n":
                word, has = word + cmd[i + 1], True
            i += 2
            continue
        if c in "'\"":
            j = i + 1
            while j < n and cmd[j] != c:
                if c == '"' and cmd[j] == "\\" and j + 1 < n and cmd[j + 1] in '"\\$`':
                    word += cmd[j + 1]
                    j += 2
                    continue
                word += cmd[j]
                j += 1
            has, i = True, j + 1
            continue
        if c == "#" and not has:
            while i < n and cmd[i] != "\n":
                i += 1
            continue
        if c in " \t\n;|&<>()":
            if c in "<>" and word.isdigit():
                word, has = "", False
            if has:
                yield "w", word
            word, has = "", False
            if c in " \t":
                i += 1
                continue
            m = re.match(r"&&|\|\||;;|<<<|<<-?|>>|>&|<&|&>|[;|&<>()\n]", cmd[i:])
            yield "o", ";" if m[0] == "\n" else m[0]
            i += len(m[0])
            continue
        word, has = word + c, True
        i += 1
    if has:
        yield "w", word


def line_range(args):
    """The line range a sed -n / head call shows, or None for the whole file."""
    for a in args:
        m = re.match(r"^(\d+)(?:,(\d+))?p$", a)
        if m:
            return [int(m[1]), int(m[2] or m[1])]
    return None


def analyse(cmd, cwd="/", known=()):
    """Return (touches, other). touches: list of dicts path/op/range. other: True if a program ran that is not file work.
    known: full paths of the project's files, used to resolve patterns such as src/*.ts."""
    text, bodies = cut_heredocs(cmd)
    segs, words, redirs, pending, here = [], [], [], None, 0

    def flush(end):
        nonlocal words, redirs, here
        if words or redirs:
            segs.append((words, redirs, here, end))
        words, redirs, here = [], [], 0

    for kind, t in tokens(text):
        if kind == "o":
            if t in (">", ">>", "&>", "<", ">&", "<&"):
                pending = t
            elif t.startswith("<<"):
                pending = "tag" if t != "<<<" else "str"
                here += t != "<<<"
            else:
                pending = None
                flush(t)
        elif pending:
            if pending in (">", ">>", "&>", "<"):
                redirs.append((pending, t))
            pending = None
        else:
            words.append(t)
    flush("")

    touches, other, env, body_i = [], False, {}, 0

    def expand(w):
        return VAR.sub(lambda m: env.get(m[1] or m[2], m[0]), w)

    def add(p, op, rng=None):
        p = expand(p)
        if p.startswith("~"):  # the home folder, never inside the project path we were given
            p = "/~" + p[1:]
        if "*" in p and "$" not in p:
            full = posixpath.normpath(posixpath.join(cwd, p))
            rx = re.compile("".join("[^/]*" if c == "*" else re.escape(c) for c in full))
            hits = [k for k in known if rx.fullmatch(k)]
            touches.extend({"path": k, "op": op, "range": rng} for k in hits)
            return bool(hits)
        if looks_like_file(p) and "$" not in p:
            touches.append({"path": posixpath.normpath(posixpath.join(cwd, p)), "op": op, "range": rng})
            return True
        return False

    for words, redirs, here, _ in segs:
        body = "\n".join(bodies[body_i:body_i + here])
        body_i += here
        while words and (words[0] in KEYWORDS or ASSIGN.match(words[0])):
            if ASSIGN.match(words[0]):
                k, v = words[0].split("=", 1)
                env[k] = expand(v)
            words = words[1:]
        if words and words[0] == "timeout":
            words = words[2:]
        prog = posixpath.basename(words[0]) if words else ""
        args, line = words[1:], " ".join(words)
        plain = [a for a in args if not a.startswith("-")]
        if prog in ("ssh", "scp", "rsync"):
            other = True
            continue
        for kind, target in redirs:
            if not target.startswith("/dev/"):
                add(target, "read" if kind == "<" else "edit")
        if prog in ("cd", "pushd"):
            if plain and "$" not in expand(plain[0]):
                cwd = posixpath.normpath(posixpath.join(cwd, expand(plain[0])))
        elif TEST.search(line) and prog not in SEARCH | READ | QUIET | {"git", "sed"}:
            named = [a for a in args if re.search(r"tests?/.*\.php$|\.(spec|test)\.[jt]sx?$", a)]
            for a in named:
                add(a, "test")
            if not named:
                touches.append({"path": None, "op": "test", "range": None})
        elif prog == "sed":
            inplace = any(re.match(r"^(-[a-zA-Z]*i|--in-place)", a) for a in args)
            for a in plain:
                # A sed script can contain slashes and dots; real paths have no sed syntax in them.
                if not re.match(r"^(s|y)(\W).*\2.*\2", a):
                    add(a, "edit" if inplace else "read", None if inplace else line_range(args))
        elif prog in ("python", "python3", "php", "node", "perl"):
            code = body or (" ".join(args) if any(a in ("-c", "-r", "-e") for a in args) else "")
            writes = bool(re.search(r"open\([^)]*,\s*['\"][wa]|write_text|file_put_contents|writeFile|\.write\(", code))
            found = {m for m in re.findall(r"['\"]([^'\"\s]+)['\"]", code) if CODE_FILE.search(m) and looks_like_file(m) and "/" in m}
            # Bare file names only count when they are clearly opened.
            found |= {m for m in re.findall(r"(?:open\(|Path\(|\bp\s*=\s*)['\"]([^'\"\s]+)['\"]", code) if looks_like_file(m)}
            hit = [add(f, "edit" if writes else "read") for f in sorted(found)]
            other = other or not any(hit)
        elif prog == "tee":
            for a in plain:
                add(a, "edit")
        elif prog in ("rm", "cp", "mv", "touch", "ln"):
            for k, a in enumerate(plain):
                add(a, "read" if prog == "cp" and k < len(plain) - 1 else "edit")
        elif prog == "git":
            sub = next((a for a in plain), "")
            if sub in ("diff", "show", "blame", "log"):
                for a in plain[1:]:
                    if ".." not in a.strip("./"):  # a..b names two commits, not a file
                        add(a, "read")
        elif prog == "find":
            pass  # its arguments are folders and name patterns, not files it opened
        elif prog in SEARCH:
            skip = 0 if prog in ("ls", "tree") or any(a in ("-e", "-f") for a in args) else 1
            for a in plain[skip:]:
                add(a, "search")
        elif prog in READ:
            for a in plain:
                add(a, "read", line_range(args))
        elif prog and prog not in QUIET:
            other = True
    seen, unique = set(), []
    for t in touches:
        k = (t["path"], t["op"], str(t["range"]))
        if k not in seen:
            seen.add(k)
            unique.append(t)
    return unique, other
