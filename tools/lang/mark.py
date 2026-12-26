"""Marks what the service says in words for translation: "text" becomes tx("text"), and f"text {x}" becomes
tx("text {0}", x) (see docs/reference/development.md, "The language of the pages"; `stiflyt2/say.py`).

    .venv/bin/python tools/lang/mark.py report src/stiflyt2/domain/routes/facts.py
    .venv/bin/python tools/lang/mark.py apply  src/stiflyt2/domain/routes/facts.py

It reads a module by its syntax tree (Python 3.12 or later: an f-string's parts have their places from then on).
What a refusal is raised with is marked (W). A text that is set where the module is read, not where somebody
asks, cannot be translated there: it is marked with later("…") (L) and is to be given to tx() where it is said,
by hand. Everything else that reads like a sentence is listed (?) with where it stands, to be gone through by
hand: one that is to be marked is named in WORDS as file:line, with | between them (what reads like text on that
line; with ! after the line, every text on it, a single word too), and one that is marked wrongly is named the
same way in SKIP.
"""
import ast
import json
import os
import re
import sys
from pathlib import Path

MODE, FILES = sys.argv[1], sys.argv[2:]
WORDS = set(filter(None, os.environ.get("WORDS", "").split("|")))
SKIP = set(filter(None, os.environ.get("SKIP", "").split("|")))
# Raised for a person to read. The others say what went wrong in the program, to whoever looks after it.
QUIET = {"KeyError", "AssertionError", "NotImplementedError", "RuntimeError", "TypeError", "AttributeError", "SystemExit"}
# Calls whose words are not said to the one who asked: questions to the database, patterns, the log, the command line.
NOT_SAID = {"execute", "executemany", "_rows", "_row", "_one", "fetch", "compile", "match", "search", "sub", "fullmatch", "findall",
            "split", "getLogger", "debug", "info", "warning", "error", "exception", "echo", "Option", "Argument", "Typer", "command",
            "Query", "Field", "Path", "Header", "Body", "get", "post", "put", "patch", "delete", "strftime", "strptime", "startswith",
            "endswith", "join", "format", "encode", "decode", "getattr", "setattr", "hasattr", "SQL", "Identifier", "feature", "tool",
            "tx", "later", "many", "environ", "getenv", "print", "open", "replace", "strip", "lstrip", "rstrip", "removeprefix",
            "removesuffix", "isinstance", "ContextVar", "set_config", "Literal", "TypeVar", "APIRouter", "FastAPI", "mount"}
SQL = re.compile(r"\b(SELECT|FROM|WHERE|UPDATE|INSERT INTO|DELETE FROM|JOIN|ORDER BY|GROUP BY|SET ROLE|CREATE|ALTER|RETURNING|VALUES)\b")


def reads_like_text(s: str) -> bool:
    plain = re.sub(r"\{[^{}]*\}", " ", s).strip()
    if SQL.search(plain) or not re.search(r"[A-Za-zÆØÅæøå]{2}", plain):
        return False
    if re.match(r"^(https?:|/|\./|#|@|%|<)", plain) or "\n    " in s:
        return False
    return bool(re.search(r"[A-Za-zÆØÅæøå,.:;]\s+[A-Za-zÆØÅæøå(]", plain))


class Module:
    def __init__(self, path: str) -> None:
        self.path, self.name = Path(path), Path(path).name
        self.source = self.path.read_bytes()
        self.starts = [0]
        for line in self.source.split(b"\n"):
            self.starts.append(self.starts[-1] + len(line) + 1)
        self.tree = ast.parse(self.source)
        self.parents = {}
        for node in ast.walk(self.tree):
            for child in ast.iter_child_nodes(node):
                self.parents[child] = node
        self.found = []         # (node, what, why): what is "tx", "later" or "?"

    def span(self, node) -> tuple[int, int]:
        return self.starts[node.lineno - 1] + node.col_offset, self.starts[node.end_lineno - 1] + node.end_col_offset

    def key(self, node) -> str:
        if isinstance(node, ast.Constant):
            return node.value
        return "".join(v.value if isinstance(v, ast.Constant) else "{}" for v in node.values)

    def within(self, node, kinds) -> bool:
        while node in self.parents:
            node = self.parents[node]
            if isinstance(node, kinds):
                return True
        return False

    def decide(self, node) -> tuple[str, str]:
        """Whether this string is said to a person, and how it is to be marked."""
        here = f"{self.name}:{node.lineno}"
        child, parent = node, self.parents.get(node)
        if isinstance(parent, ast.JoinedStr) or isinstance(parent, ast.FormattedValue) and parent.format_spec is child:
            return "no", "a part of a text"
        if isinstance(parent, ast.Expr):
            return "no", "a note in the code"
        if isinstance(parent, (ast.Compare, ast.Subscript, ast.Attribute)) or isinstance(parent, ast.Dict) and child in parent.keys:
            return "no", "compared, or a key"
        if here in SKIP:
            return "no", "named in SKIP"
        if not reads_like_text(self.key(node)) and here + "!" not in WORDS:
            return "no", "not text"
        while isinstance(parent, (ast.IfExp, ast.BoolOp, ast.BinOp, ast.Tuple, ast.List, ast.Starred, ast.FormattedValue, ast.JoinedStr)):
            if isinstance(parent, ast.IfExp) and parent.test is child or isinstance(parent, ast.BinOp) and not isinstance(parent.op, ast.Add):
                break
            child, parent = parent, self.parents.get(parent)
        call = parent if isinstance(parent, ast.Call) else self.parents.get(parent) if isinstance(parent, ast.keyword) else None
        name = None
        if call is not None:
            name = call.func.id if isinstance(call.func, ast.Name) else call.func.attr if isinstance(call.func, ast.Attribute) else None
        if name in ("tx", "later", "many"):
            return "no", "marked already"
        at_reading = not self.within(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda))
        if call is not None and isinstance(self.parents.get(call), ast.Raise):
            return ("no", f"raised as {name}") if name in QUIET else ("tx", f"raised as {name}")
        if here in WORDS or here + "!" in WORDS:
            return ("later" if at_reading else "tx"), "named in WORDS"
        if name in NOT_SAID:
            return "no", f"given to {name}()"
        where = f"given to {name}()" if name else type(parent).__name__
        return "?", where + (", where the module is read" if at_reading else "")

    def read(self) -> None:
        for node in ast.walk(self.tree):
            if isinstance(node, ast.JoinedStr) or isinstance(node, ast.Constant) and isinstance(node.value, str):
                what, why = self.decide(node)
                if what != "no" or why.startswith("raised as"):
                    self.found.append((node, what, why))

    def text_of(self, node, marked) -> bytes:
        """The code of this node as it stands, with every marked text within it put as it is to be."""
        a, b = self.span(node)
        inner = sorted((m for m in marked if m is not node and a <= self.span(m)[0] and self.span(m)[1] <= b), key=lambda m: self.span(m)[0])
        out, at = b"", a
        for m in inner:
            start, end = self.span(m)
            if start < at:
                continue        # within one already put
            out, at = out + self.source[at:start] + self.put(m, marked), end
        return out + self.source[at:b]

    def put(self, node, marked) -> bytes:
        how = marked[node]
        if isinstance(node, ast.Constant):
            return f"{how}(".encode() + self.literal(node.value, node) + b")"
        template, args = "", []
        for v in node.values:
            if isinstance(v, ast.Constant):
                template += v.value.replace("{", "{{").replace("}", "}}")
                continue
            code = self.text_of(v.value, marked).decode()
            if v.conversion in (114, 115):
                code = f"{'repr' if v.conversion == 114 else 'str'}({code})"
            if v.format_spec is not None:
                spec = "".join(p.value for p in v.format_spec.values if isinstance(p, ast.Constant))
                if len(v.format_spec.values) != 1 or not isinstance(v.format_spec.values[0], ast.Constant):
                    raise SystemExit(f"{self.name}:{node.lineno}: a format that is worked out, mark this one by hand")
                code = f"format({code}, {spec!r})"
            template += f"{{{len(args)}}}"
            args.append(code)
        return f"{how}(".encode() + self.literal(template, node) + "".join(f", {a}" for a in args).encode() + b")"

    def literal(self, text: str, node) -> bytes:
        """The text as a string in the code, over several lines where it is long."""
        if len(text) < 96:
            return json.dumps(text, ensure_ascii=False).encode()
        pieces, line = [], ""
        for word in re.split(r"(?<= )", text):
            if len(line) + len(word) > 92 and line:
                pieces.append(line)
                line = ""
            line += word
        pieces.append(line)
        indent = "\n" + " " * (node.col_offset + 2)
        return indent.join(json.dumps(p, ensure_ascii=False) for p in pieces).encode()

    def apply(self) -> int:
        marked = {node: what for node, what, _ in self.found if what in ("tx", "later")}
        if not marked:
            return 0
        tops = sorted(marked, key=lambda m: self.span(m)[0])
        out, at = b"", 0
        for m in tops:
            start, end = self.span(m)
            if start < at:
                continue
            out, at = out + self.source[at:start] + self.put(m, marked), end
        out += self.source[at:]
        text = out.decode()
        needs = sorted({what for what in marked.values()})
        have = re.search(r"^from stiflyt2\.say import (.+)$", text, flags=re.MULTILINE)
        if have:
            names = sorted(set(have.group(1).split(", ")) | set(needs))
            text = text.replace(have.group(0), "from stiflyt2.say import " + ", ".join(names), 1)
        else:
            last = max((n for n in self.tree.body if isinstance(n, (ast.Import, ast.ImportFrom))), key=lambda n: n.end_lineno, default=None)
            lines = text.split("\n")
            lines.insert(last.end_lineno if last else 0, "from stiflyt2.say import " + ", ".join(needs))
            text = "\n".join(lines)
        ast.parse(text)                 # it still reads as a module
        self.path.write_text(text)
        return len(marked)


total = 0
for file in FILES:
    m = Module(file)
    m.read()
    count = {what: sum(1 for _, w, _ in m.found if w == what) for what in ("tx", "later", "?")}
    if MODE == "report":
        print(f"\n##### {file}: {count['tx']} to mark, {count['later']} for later, {count['?']} to go through by hand")
        for node, what, why in sorted(m.found, key=lambda f: f[0].lineno):
            sign = {"tx": "W", "later": "L", "?": "?", "no": "-"}[what]
            print(f"{sign} {node.lineno}\t{why}\t{json.dumps(m.key(node), ensure_ascii=False)[:230]}")
    elif MODE == "apply":
        print(f"{file}: {m.apply()} texts marked")
    total += count["tx"] + count["later"]
if MODE == "report":
    print(f"\nIN ALL: {total} to mark")
