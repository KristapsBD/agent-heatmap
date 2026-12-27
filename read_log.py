#!/usr/bin/env python3
"""Turn a Claude Code session log (and its subagent logs) into a list of file touches with estimated time.

  python3 read_log.py SESSION.jsonl --root /path/to/project [--root /path/to/worktree] -o run.json

Time on a file is an ESTIMATE: from when the agent starts an action until it starts its next one, so it includes the
thinking that follows. Time spent waiting for the user is removed. See README.md for the exact rules.
"""
import argparse
import collections
import glob
import json
import os
import posixpath
import re
from datetime import datetime

from shell_files import analyse, looks_like_file

ASKS_USER = {"AskUserQuestion", "ExitPlanMode"}
SUITE = "(tests and checks)"
OTHER = "(other commands)"  # programs that are neither file work nor tests
SKILLS = "(skill instructions)"  # Claude Code's own folder: skills and plugins
SCRATCH = "(scratch files)"  # files outside the project, such as throwaway scripts in /tmp
MAX_HITS = 10  # a search that hits more files than this is counted as "no single file"


def ts(d):
    return datetime.fromisoformat(d["timestamp"].replace("Z", "+00:00")).timestamp()


def load(path):
    rows, bad = [], 0
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            try:
                rows.append(json.loads(line))
            except ValueError:
                bad += 1
    return [d for d in rows if d.get("type") in ("user", "assistant") and d.get("timestamp")], bad


def blocks(d, kind):
    c = d["message"].get("content")
    return [b for b in c if isinstance(b, dict) and b.get("type") == kind] if isinstance(c, list) else []


def hits_in(output, cwd, names_only=False):
    """File names at the start of grep-style output lines (file:line: text). names_only is for grep -l."""
    found = []
    for line in output.splitlines():
        m = re.match(r"^([\w@.+/\-]+)$" if names_only else r"^([\w@.+/\-]+?)(?::\d+)?:", line)
        if m and looks_like_file(m[1]):
            p = posixpath.normpath(posixpath.join(cwd, m[1]))
            if p not in found:
                found.append(p)
    return found


def touches_of(use, result, cwd, known=()):
    """Return (touches, other_program_ran, source) for one tool call."""
    name, i, r = use["name"], use.get("input") or {}, result if isinstance(result, dict) else {}
    if name == "Read":
        off = i.get("offset")
        rng = [int(off or 1), int(off or 1) + int(i["limit"]) - 1] if i.get("limit") else ([int(off), 10**9] if off else None)
        return [{"path": i.get("file_path"), "op": "read", "range": rng}], False, "tool"
    if name in ("Edit", "Write", "MultiEdit", "NotebookEdit"):
        return [{"path": i.get("file_path") or i.get("notebook_path"), "op": "edit", "range": None}], False, "tool"
    if name in ("Grep", "Glob"):
        files = r.get("filenames") or hits_in(str(r.get("content") or ""), cwd)
        files = [posixpath.normpath(posixpath.join(cwd, f)) for f in files]
        if not files and looks_like_file(i.get("path") or ""):
            files = [i["path"]]
        return [{"path": f, "op": "search", "range": None} for f in files] if len(files) <= MAX_HITS else [], False, "tool"
    if name in ("Bash", "PowerShell"):
        found, other = analyse(i.get("command", ""), cwd, known)
        out = r.get("stdout") or ""
        if re.search(r"(^|[\s;|&(])(e?grep|rg)\s", i.get("command", "")) and not any(t["op"] == "search" for t in found):
            base = re.match(r"\s*cd\s+([^\s;&$]+)", i.get("command", ""))
            hits = hits_in(out, posixpath.join(cwd, base[1]) if base else cwd,
                           bool(re.search(r"(grep|rg)\s+(-\w+\s+)*-\w*l", i.get("command", ""))))
            have = {t["path"] for t in found}
            if len(hits) <= MAX_HITS:
                found += [{"path": h, "op": "search", "range": None} for h in hits if h not in have]
        # Claude Code sometimes records exactly which files a command changed. Trust that over the guess.
        for f in (r.get("bashEditDiff") or {}).get("files") or []:
            if not any(t["path"] == f["filePath"] and t["op"] == "edit" for t in found) and not re.search(
                    r"\bgit\s+(merge|checkout|switch|stash|pull|rebase|reset)\b", i.get("command", "")):
                found.append({"path": f["filePath"], "op": "edit", "range": None})
        return found, other, "shell"
    return [], True, "other"


def read_agent(rows, agent, seen_ids, known=()):
    """Return (actions, idle gaps, first and last time) for one agent's log."""
    results = {}
    for d in rows:
        for b in blocks(d, "tool_result"):
            results[b["tool_use_id"]] = (ts(d), d.get("toolUseResult"), bool(b.get("is_error")))
    batches, idle, prev = [], [], None
    for d in rows:
        t = ts(d)
        if d["type"] == "user" and not blocks(d, "tool_result") and prev is not None and t > prev:
            idle.append((prev, t))
        for b in blocks(d, "tool_use"):
            if b["id"] in seen_ids:
                continue
            seen_ids.add(b["id"])
            start = max(t - (d.get("toolInputStreamMs") or 0) / 1000, prev or t)
            done, res, err = results.get(b["id"], (t, None, True))
            if b["name"] in ASKS_USER:
                idle.append((t, done))
            found, other, source = touches_of(b, res, d.get("cwd") or "/", known)
            act = dict(touches=found, other=other, source=source, tool=b["name"], start=start, sent=t, done=max(done, start), error=err,
                       agent=agent, input=b.get("input") or {})
            if batches and batches[-1]["msg"] == d["message"].get("id"):
                batches[-1]["acts"].append(act)
            else:
                batches.append(dict(msg=d["message"].get("id"), acts=[act]))
        prev = t if prev is None else max(prev, t)
    last = prev
    for k, b in enumerate(batches):
        s = b["start"] = b["acts"][0]["start"]
        end = batches[k + 1]["acts"][0]["start"] if k + 1 < len(batches) else last
        gaps = [g[0] for g in idle if s <= g[0] < end]
        b["end"] = max(s, min([end] + gaps))
    return batches, idle, (ts(rows[0]), last)


def merge(spans):
    out = []
    for a, b in sorted(s for s in spans if s[1] > s[0]):
        if out and a <= out[-1][1]:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return out


def minus(span, gaps):
    out, a = [], span[0]
    for g0, g1 in merge(gaps):
        if g0 > a:
            out.append((a, min(g0, span[1])))
        a = max(a, g1)
    if a < span[1]:
        out.append((a, span[1]))
    return out


def relative(path, roots):
    for r in roots:
        if path == r or path.startswith(r + "/"):
            return posixpath.relpath(path, r)
    return None


def usage_of(rows, seen):
    """Token use. The log repeats a message's usage on every content block, so count each message id once."""
    total = collections.defaultdict(collections.Counter)
    last = {}
    for d in rows:
        if d["type"] == "assistant" and d["message"].get("usage"):
            last[d["message"]["id"]] = d["message"]
    for mid, m in last.items():
        if mid in seen:
            continue
        seen.add(mid)
        u = m["usage"]
        for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens"):
            total[m.get("model", "?")][k] += u.get(k) or 0
    return total


def read_session(path, roots, files=()):
    roots = [os.path.abspath(r) for r in roots]
    logs = [("main", path)] + [(os.path.basename(p)[:-6], p) for p in sorted(glob.glob(path[:-6] + "/subagents/**/*.jsonl", recursive=True))]
    known = [posixpath.join(r, f) for r in roots for f in files]
    seen_tools, seen_msgs, batches, active, tokens, bad = set(), set(), [], [], collections.defaultdict(collections.Counter), 0
    versions = set()
    for agent, p in logs:
        rows, b = load(p)
        bad += b
        if not rows:
            continue
        versions |= {d["version"] for d in rows if d.get("version")}
        bs, idle, span = read_agent(rows, agent, seen_tools, known)
        batches += bs
        active += minus(span, idle)
        for model, c in usage_of(rows, seen_msgs).items():
            tokens[model].update(c)
    active = merge(active)

    def clock(t):
        return sum(min(t, b) - a for a, b in active if t > a)

    events, calls, unmatched, outside, no_file = [], collections.Counter(), [], 0, 0.0
    for b in sorted(batches, key=lambda b: b["start"]):
        share = (b["end"] - b["start"]) / len(b["acts"])
        # Writing the command (often a whole new file) is work on the files. Only what comes after it is running time.
        ran = max(0, min(max(a["done"] for a in b["acts"]), b["end"]) - max(a["sent"] for a in b["acts"]))
        wrote = max(0, min(max(a["sent"] for a in b["acts"]), b["end"]) - b["start"]) / len(b["acts"])
        ran_part = ran / (b["end"] - b["start"]) if b["end"] > b["start"] else 0
        for k, a in enumerate(b["acts"]):
            t0 = b["start"] + k * share
            calls[a["tool"]] += 1
            inside = []
            for t in a["touches"]:
                rel = SUITE if t["path"] is None else relative(t["path"], roots)
                if rel is None:
                    outside += 1
                    rel = SKILLS if re.search(r"/\.claude/|^/plugin/", t["path"]) else SCRATCH
                    if any(x["file"] == rel for x in inside):
                        continue
                inside.append(dict(file=rel, op=t["op"], range=t["range"]))
            if a["source"] == "shell" and not a["touches"]:
                unmatched.append(a["input"].get("command", ""))
            made = dict(source=a["source"], agent=a["agent"], error=a["error"])
            if not inside:
                no_file += share
                if a["tool"] == "Skill":
                    events.append(dict(start=t0, dur=share, file=SKILLS, op="read", range=None, **made))
                elif a["tool"] not in ("Agent", "Task"):  # waiting for a subagent: its own work is drawn instead
                    events.append(dict(start=t0, dur=share, file=OTHER, op="run", range=None, **made))
                continue
            # Running time belongs to the program that ran (tests, docker...). Thinking time afterwards belongs to the files.
            run, think = share * ran_part, share * (1 - ran_part)
            tests = [t for t in inside if t["op"] == "test"]
            if not tests and not a["other"]:
                parts = [(t, t["op"], share / len(inside)) for t in inside]
            else:  # first writing the command, then the program runs, then thinking about the result
                work = [t for t in inside if t not in tests] or tests
                runs = tests or [dict(file=OTHER, range=None)]
                parts = [(t, t["op"], wrote / len(work)) for t in work]
                parts += [(t, "test" if tests else "run", run / len(runs)) for t in runs]
                parts += [(t, "think", max(0, think - wrote) / len(work)) for t in work]
                no_file += 0 if tests else run
            for t, op, w in parts:
                events.append(dict(start=t0, dur=w, file=t["file"], op=op, range=t["range"], **made))
                t0 += w

    events.sort(key=lambda e: e["start"])
    known = {}  # (agent, file) -> ranges this agent already saw since the file last changed
    rereads = 0
    for e in events:
        if e["op"] == "edit" and not e["error"]:
            for key in [key for key in known if key[1] == e["file"]]:
                del known[key]
        elif e["op"] == "read" and not e["error"]:
            lo, hi = e["range"] or (1, 10**9)
            old = known.setdefault((e["agent"], e["file"]), [])
            e["reread"] = any(lo <= h and l <= hi for l, h in old)
            rereads += e["reread"]
            old.append((lo, hi))
    for e in events:
        s = clock(e["start"])
        e["start"], e["dur"] = round(s, 2), round(clock(e["start"] + e["dur"]) - s, 2)
        del e["range"]
    ops = collections.Counter(e["op"] for e in events if e["op"] not in ("think", "run"))
    real = [e for e in events if not e["file"].startswith("(")]
    shell = calls["Bash"] + calls["PowerShell"]
    summary = dict(
        claude_code=sorted(versions), fixed=None, active_seconds=round(sum(b - a for a, b in active)),
        wall_seconds=round(max(b for _, b in active) - active[0][0]), agents=len(logs),
        files_touched=len({e["file"] for e in real}),
        files_opened=len({e["file"] for e in real if e["op"] == "read"}),
        files_edited=len({e["file"] for e in real if e["op"] == "edit"}),
        touches=dict(ops), test_and_check_runs=ops["test"], rereads_unchanged=rereads,
        seconds_on_files=round(sum(e["dur"] for e in real)), seconds_no_project_file=round(no_file),
        touches_from=dict(collections.Counter(e["source"] for e in events)), tool_calls=dict(calls),
        shell_calls=shell, shell_calls_without_files=len(unmatched), touches_outside_project=outside,
        tokens={m: dict(c) for m, c in tokens.items()}, unreadable_lines=bad)
    return dict(summary=summary, events=events), unmatched


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("log")
    ap.add_argument("--root", action="append", required=True, help="project folder; repeat for worktrees of the same project")
    ap.add_argument("-o", "--out", required=True)
    ap.add_argument("--files", help="list of the project's files (git ls-files), to resolve patterns such as src/*.ts")
    ap.add_argument("--unmatched", help="write shell commands with no file found here (raw text: may hold secrets)")
    a = ap.parse_args()
    data, unmatched = read_session(a.log, a.root, open(a.files).read().split() if a.files else ())
    with open(a.out, "w") as f:
        json.dump(data, f, indent=1, ensure_ascii=False)
    if a.unmatched:
        with open(a.unmatched, "w") as f:
            f.write("\n=====\n".join(unmatched))
    print(json.dumps(data["summary"], indent=1))
