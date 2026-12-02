"""Lists the texts the service's code marks for translation (tx, later, many), each once and numbered: what the
table `src/stiflyt2/lang/nb.json` is to have. Those the table has already are left out.

    .venv/bin/python tools/lang/keys.py src/stiflyt2/domain/*.py > keys.txt

The numbered list is also written as JSON beside where it is run (keys-server.json), for joining translations to.
"""
import ast
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
table = json.loads((ROOT / "src/stiflyt2/lang/nb.json").read_text())


def marked(source: str) -> list[str]:
    """The texts marked in a module, in the order they stand."""
    found = []
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.Call):
            continue
        name = node.func.id if isinstance(node.func, ast.Name) else node.func.attr if isinstance(node.func, ast.Attribute) else None
        texts = [a.value for a in node.args if isinstance(a, ast.Constant) and isinstance(a.value, str)]
        if name in ("tx", "later") and node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
            found.append((node.lineno, node.col_offset, node.args[0].value))
        elif name == "many" and len(node.args) == 3 and len(texts) == 2:
            found.append((node.lineno, node.col_offset, f"{texts[0]}|{texts[1]}"))
    return [text for _, _, text in sorted(found)]


if __name__ == "__main__":
    keys = []
    for file in sys.argv[1:]:
        new = [k for k in dict.fromkeys(marked(Path(file).read_text())) if k not in table and k not in keys]
        if new:
            print(f"\n### {file}: {len(new)} new")
        for k in new:
            keys.append(k)
            print(f"{len(keys)}\t{k}".replace("\n", "\\n"))
    Path("keys-server.json").write_text(json.dumps(keys, ensure_ascii=False))
