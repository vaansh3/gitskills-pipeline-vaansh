import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _python_files():
    for sub in ("src", "dataset_pipeline", "search_app"):
        yield from (ROOT / sub).rglob("*.py")


def _is_binary_mode(call):
    for a in list(call.args[1:2]) + [k.value for k in call.keywords if k.arg == "mode"]:
        if isinstance(a, ast.Constant) and isinstance(a.value, str) and "b" in a.value:
            return True
    return False


def test_every_text_read_and_write_names_its_encoding():
    bad = []
    for path in _python_files():
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            f = node.func
            name = f.attr if isinstance(f, ast.Attribute) else getattr(f, "id", "")
            owner = f.value.id if isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name) else ""
            is_path_method = isinstance(f, ast.Attribute) and name in ("read_text", "write_text")
            if is_path_method or (name == "open" and owner != "webbrowser"):
                if name == "open" and _is_binary_mode(node):
                    continue
                if not any(k.arg == "encoding" for k in node.keywords):
                    bad.append(f"{path.relative_to(ROOT)}:{node.lineno}: {name}(...) has no encoding=")
    assert not bad, "text file access without encoding=:\n" + "\n".join(bad)


def test_utf8_stdio_helper_does_not_fail():
    import sys
    sys.path.insert(0, str(ROOT / "src"))
    from gitskills.console import utf8_stdio
    utf8_stdio()
    utf8_stdio()
