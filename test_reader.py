import json
import os
import tempfile
import unittest

from read_log import read_session
from shell_files import analyse


def files(cmd):
    return {(t["path"], t["op"]) for t in analyse(cmd, "/p")[0]}


class Shell(unittest.TestCase):
    def check(self, cmd, *want):
        self.assertEqual(files(cmd), set(want), cmd)

    def test_commands(self):
        self.check("cat app/A.php | head -5", ("/p/app/A.php", "read"))
        self.check("cd app && sed -n '1,20p' A.php 2>/dev/null", ("/p/app/A.php", "read"))
        self.check("sed -i 's/a.php/b.php/' app/A.php", ("/p/app/A.php", "edit"))
        self.check("grep -n 'x.y' app/A.php app/B.php", ("/p/app/A.php", "search"), ("/p/app/B.php", "search"))
        self.check("cat > a/B.php <<'EOF'\ncat other/C.php\nEOF\ncat D.php", ("/p/a/B.php", "edit"), ("/p/D.php", "read"))
        self.check("python3 - <<'EOF'\np='docs/x.md'\ns=open(p).read()\nopen(p,'w').write(s)\nEOF", ("/p/docs/x.md", "edit"))
        self.check("D=app; cat $D/A.php", ("/p/app/A.php", "read"))
        self.check("vendor/bin/pest tests/Feature/A.php", ("/p/tests/Feature/A.php", "test"))
        self.check("docker run --rm x vendor/bin/pest 2>&1 | tail -3", (None, "test"))
        self.check("cd api; pnpm --filter @x/api test:http 2>&1 | tail -3", (None, "test"))
        self.check("npx jest --config jest.http.config.json test/a.spec.ts", ("/p/test/a.spec.ts", "test"))
        self.check("python3 - <<'EOF'\nopen('src/a.ts','w').write(\"import './b/b.service'\")\nEOF", ("/p/src/a.ts", "edit"))
        self.assertEqual({t["path"] for t in analyse("cat src/*.ts", "/p", ["/p/src/a.ts", "/p/src/x/b.ts"])[0]}, {"/p/src/a.ts"})
        self.check("ssh host 'cat /etc/x.conf'")
        self.check("cat ~/.ssh/key.pub", ("/~/.ssh/key.pub", "read"))
        self.check("find app -name 'A.php' | sort")
        self.check("echo 'see app/A.php'")
        self.check("git commit -m 'Fix a/B.php'")


class Session(unittest.TestCase):
    def session(self, rows):
        d = tempfile.mkdtemp()
        p = os.path.join(d, "s.jsonl")
        with open(p, "w") as f:
            for r in rows:
                f.write(json.dumps(r) + "\n")
        return read_session(p, ["/p"])[0]

    @staticmethod
    def at(sec, kind, content, mid=None):
        m = {"content": content}
        if mid:
            m.update(id=mid, model="m", usage={"output_tokens": 10})
        return {"type": kind, "timestamp": "2026-01-01T00:%02d:%02d.000Z" % divmod(sec, 60), "cwd": "/p", "message": m}

    def call(self, sec, mid, tid, name, **i):
        return self.at(sec, "assistant", [{"type": "tool_use", "id": tid, "name": name, "input": i}], mid)

    def result(self, sec, tid):
        return self.at(sec, "user", [{"type": "tool_result", "tool_use_id": tid, "content": ""}])

    def test_search_hits_come_from_grep_lines_only(self):
        out = "app/A.php:12: x\nknown_hosts.old\n"
        res = self.result(6, "a")
        res["toolUseResult"] = {"stdout": out}
        r = self.session([self.at(0, "user", "go"), self.call(5, "m1", "a", "Bash", command="grep -rn x app; ls"), res])
        self.assertEqual([(e["file"], e["op"]) for e in r["events"]], [("app/A.php", "search")])

    def test_writing_time_belongs_to_the_file(self):
        w = self.call(65, "m1", "a", "Bash", command="cat > A.ts <<'EOF'\nx\nEOF\nnode run.js")
        w["toolInputStreamMs"] = 60000
        r = self.session([self.at(0, "user", "go"), w, self.result(75, "a"), self.at(80, "assistant", [{"type": "text", "text": "ok"}], "m2")])
        self.assertEqual([(e["file"], e["op"], e["start"], e["dur"]) for e in r["events"]],
                         [("A.ts", "edit", 5, 60), ("(other commands)", "run", 65, 10), ("A.ts", "think", 75, 5)])

    def test_time_waiting_tokens_and_rereads(self):
        r = self.session([
            self.at(0, "user", "go"),
            self.call(5, "m1", "a", "Read", file_path="/p/A.php"), self.call(5, "m1", "b", "Read", file_path="/p/B.php"),
            self.result(6, "a"), self.result(6, "b"),
            self.call(15, "m2", "c", "Read", file_path="/p/A.php"), self.result(16, "c"),
            self.at(20, "assistant", [{"type": "text", "text": "done"}], "m3"),
            self.at(620, "user", "more"),
            self.call(625, "m4", "d", "Edit", file_path="/p/A.php"), self.result(626, "d"),
            self.call(630, "m5", "e", "Read", file_path="/p/A.php"), self.result(631, "e"),
            self.at(635, "assistant", [{"type": "text", "text": "done"}], "m6")])
        s, ev = r["summary"], r["events"]
        self.assertEqual(s["active_seconds"], 35)  # the 10 minute wait is gone
        self.assertEqual([(e["file"], e["start"], e["dur"]) for e in ev],
                         [("A.php", 5, 5), ("B.php", 10, 5), ("A.php", 15, 5), ("A.php", 25, 5), ("A.php", 30, 5)])
        self.assertEqual(s["rereads_unchanged"], 1)  # the read after the edit is not a re-read
        self.assertEqual(s["tokens"]["m"]["output_tokens"], 60)  # m1 has two lines but counts once


if __name__ == "__main__":
    unittest.main()
