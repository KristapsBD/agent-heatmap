#!/usr/bin/env python3
"""Make a shareable copy of a Claude Code session log.

  HIDE_NAMES="jane|doe" python3 clean_log.py SESSION.jsonl OUT_FOLDER
HIDE_NAMES is a pattern for your own names. Always read the copy before you share it.
Only fields on a short list are copied, so anything unknown is left out. Ids are replaced by numbers, thinking text is
dropped, long outputs are cut, and names, addresses and tokens are replaced. read_log.py reads the copy like the original.
"""
import glob
import json
import os
import re
import sys

LIMIT = 3000  # characters kept of one tool output or message to the agent. What the agent wrote is kept whole.
KEEP_MAIL = re.compile(r"@(?:[\w-]+\.)*(?:test|example|invalid|localhost)$|@example\.\w+$|^noreply@anthropic\.com$|^git@github\.com$")
RULES = [
    (re.compile(r"sk-ant-[\w-]+|eyJ[\w-]{10,}(?:\.[\w-]+)*|gh[pousr]_\w{10,}|AKIA\w{12,}"), "[token]"),
    (re.compile(r"\b100\.(?:6[4-9]|[7-9]\d|1[01]\d|12[0-7])\.\d+\.\d+\b"), "[address]"),
]
if os.environ.get("HIDE_NAMES"):
    RULES.append((re.compile(os.environ["HIDE_NAMES"], re.I), "OWNER"))
MAIL = re.compile(r"[\w.+-]+@(?:[\w-]+\.)+[A-Za-z]{2,}\b")


def clean(x):
    if isinstance(x, str):
        for rx, new in RULES:
            x = rx.sub(new, x)
        return MAIL.sub(lambda m: m[0] if KEEP_MAIL.search(m[0]) else "someone@example.com", x)
    if isinstance(x, list):
        return [clean(v) for v in x]
    return {k: clean(v) for k, v in x.items()} if isinstance(x, dict) else x


def cut(s):
    return s if len(s) <= LIMIT else s[:LIMIT] + f"\n[{len(s) - LIMIT} more characters left out]"


class Numbers(dict):
    def __call__(self, kind, value):
        return None if value is None else self.setdefault(value, f"{kind}{len(self) + 1}")


def block(b, num):
    kind = b.get("type")
    if kind == "text":
        return {"type": "text", "text": b["text"]}
    if kind == "thinking":
        return {"type": "thinking", "thinking": ""}
    if kind == "tool_use":
        return {"type": "tool_use", "id": num("t", b["id"]), "name": b["name"], "input": b.get("input")}
    if kind == "tool_result":
        c = b.get("content")
        if isinstance(c, list):
            c = "\n".join(p.get("text", f"[{p.get('type')}]") for p in c)
        return {"type": "tool_result", "tool_use_id": num("t", b["tool_use_id"]), "is_error": bool(b.get("is_error")), "content": cut(c or "")}
    return {"type": kind}


def row(d, num, searches):
    m = d["message"]
    c = m.get("content")
    out = {k: d[k] for k in ("type", "timestamp", "cwd", "version", "toolInputStreamMs") if k in d}
    if isinstance(c, str):
        content = cut(c) if d["type"] == "user" else c
    else:
        content = [block(b, num) for b in c or []]
        if d["type"] == "user":
            content = [dict(b, text=cut(b["text"])) if b["type"] == "text" else b for b in content]
    out["message"] = {"content": content}
    if m.get("id"):
        out["message"].update(id=num("m", m["id"]), model=m.get("model"))
    if m.get("usage"):
        out["message"]["usage"] = {k: m["usage"].get(k) for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens")}
    r = d.get("toolUseResult")
    if isinstance(r, dict):
        kept = {}
        if r.get("filenames"):
            kept["filenames"] = r["filenames"]
        if r.get("stdout") and any(b.get("tool_use_id") in searches for b in c or [] if isinstance(b, dict)):
            # The reader looks for file names at the start of search output. Nothing else of it is needed.
            kept["stdout"] = "\n".join(line[:200] for line in r["stdout"].splitlines())
        files = (r.get("bashEditDiff") or {}).get("files") or []
        if files:
            kept["bashEditDiff"] = {"files": [{"filePath": f["filePath"]} for f in files]}
        if kept:
            out["toolUseResult"] = kept
    return clean(out)


def copy(src, dst, num):
    rows = []
    with open(src, encoding="utf-8", errors="replace") as f:
        for line in f:
            try:
                rows.append(json.loads(line))
            except ValueError:
                pass
    rows = [d for d in rows if d.get("type") in ("user", "assistant") and d.get("timestamp")]
    searches = {b["id"] for d in rows for b in (d["message"].get("content") or []) if isinstance(b, dict) and b.get("type") == "tool_use"
                and re.search(r"grep|rg\s", str((b.get("input") or {}).get("command")))}
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    with open(dst, "w", encoding="utf-8") as f:
        for d in rows:
            f.write(json.dumps(row(d, num, searches), ensure_ascii=False) + "\n")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    source, folder = sys.argv[1:]
    number = Numbers()
    copy(source, f"{folder}/session.jsonl", number)
    for n, p in enumerate(sorted(glob.glob(source[:-6] + "/subagents/**/*.jsonl", recursive=True)), 1):
        copy(p, f"{folder}/session/subagents/agent-{n}.jsonl", number)
