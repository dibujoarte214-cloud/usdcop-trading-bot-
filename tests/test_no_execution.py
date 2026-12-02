"""Static safety guard: the application is advisory-only and must not execute trades."""
import ast
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
CODE_DIRS = (ROOT / "data", ROOT / "scripts")
APP_FILE = ROOT / "app.py"
FORBIDDEN_HTTP_METHODS = {"post", "put", "patch", "delete"}
FORBIDDEN_BROKER_IMPORTS = {"ccxt", "binance", "coinbase", "littio"}


def iter_application_sources():
    yield APP_FILE
    for directory in CODE_DIRS:
        yield from sorted(directory.rglob("*.py"))


class NoExecutionCapabilityTests(unittest.TestCase):
    def test_application_has_no_http_write_calls_or_broker_sdk_imports(self):
        violations = []
        for path in iter_application_sources():
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            for node in ast.walk(tree):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                    if node.func.attr.lower() in FORBIDDEN_HTTP_METHODS:
                        violations.append(
                            f"{path.relative_to(ROOT)}:{node.lineno}: "
                            f"HTTP/write method {node.func.attr}()"
                        )
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        root_name = alias.name.split(".", 1)[0].lower()
                        if root_name in FORBIDDEN_BROKER_IMPORTS:
                            violations.append(
                                f"{path.relative_to(ROOT)}:{node.lineno}: broker import {alias.name}"
                            )
                elif isinstance(node, ast.ImportFrom) and node.module:
                    root_name = node.module.split(".", 1)[0].lower()
                    if root_name in FORBIDDEN_BROKER_IMPORTS:
                        violations.append(
                            f"{path.relative_to(ROOT)}:{node.lineno}: broker import {node.module}"
                        )

        self.assertEqual(
            violations,
            [],
            "El producto es solo consultivo; no debe incorporar capacidad de ejecución:\\n"
            + "\\n".join(violations),
        )


if __name__ == "__main__":
    unittest.main()
