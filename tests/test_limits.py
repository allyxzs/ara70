"""Guardas do ARA 70, sem rede e sem subir a API.

safe_file/walk/analyze_repository são extraídas via AST do
backend/app/main.py para não importar FastAPI/LangGraph nos testes.
"""
import ast
import os
import re
import tempfile
import unittest
import uuid
from pathlib import Path

MAIN = Path(__file__).resolve().parents[1] / "backend" / "app" / "main.py"
SOURCE = MAIN.read_text(encoding="utf-8")


class _HTTPException(Exception):
    def __init__(self, status_code, detail=""):
        super().__init__(detail)
        self.status_code = status_code


def _load():
    tree = ast.parse(SOURCE)
    nodes = []
    for node in tree.body:
        if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "") in {"MAX_FILE", "IGNORE"}:
            nodes.append(node)
        if isinstance(node, ast.FunctionDef) and node.name in {"safe_file", "walk", "analyze_repository", "issue"}:
            nodes.append(node)
    namespace = {"os": os, "re": re, "uuid": uuid, "Path": Path, "HTTPException": _HTTPException}
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(MAIN), "exec"), namespace)
    return namespace


FNS = _load()


class SafeFileTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "src").mkdir()
        (self.root / "src" / "app.py").write_text("x = 1\n")

    def tearDown(self):
        self.tmp.cleanup()

    def test_accepts_file_inside_root(self):
        self.assertEqual(FNS["safe_file"](self.root, "src/app.py").name, "app.py")

    def test_rejects_traversal(self):
        with self.assertRaises(_HTTPException):
            FNS["safe_file"](self.root, "../fora.py")

    def test_rejects_ignored_dirs(self):
        with self.assertRaises(_HTTPException):
            FNS["safe_file"](self.root, "node_modules/pacote/index.js")
        with self.assertRaises(_HTTPException):
            FNS["safe_file"](self.root, ".git/config")


class AnalyzeTests(unittest.TestCase):
    def _analyze(self, files):
        with tempfile.TemporaryDirectory() as tmp:
            for name, content in files.items():
                path = Path(tmp) / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(content)
            return FNS["analyze_repository"](tmp)

    def test_flags_eval_and_bare_except(self):
        result = self._analyze({"a.py": "try:\n    eval('1')\nexcept:\n    pass\n"})
        titles = {i["title"] for i in result["issues"]}
        self.assertIn("Uso de eval", titles)
        self.assertIn("Exceção genérica", titles)

    def test_flags_syntax_error(self):
        result = self._analyze({"a.py": "def quebrado(:\n"})
        self.assertTrue(any(i["title"] == "Erro de sintaxe Python" for i in result["issues"]))

    def test_flags_forgotten_debugger_and_empty_manifest(self):
        result = self._analyze({"a.js": "debugger;\n", "package.json": ""})
        titles = {i["title"] for i in result["issues"]}
        self.assertIn("Debugger esquecido", titles)
        self.assertIn("Manifesto vazio", titles)

    def test_clean_project_has_no_issues(self):
        result = self._analyze({"a.py": "x = 1\n"})
        self.assertEqual(result["issues"], [])
        self.assertEqual(result["files_scanned"], 1)

    def test_ignored_dirs_not_scanned(self):
        result = self._analyze({"node_modules/x.js": "debugger;\n", "a.py": "x = 1\n"})
        self.assertEqual(result["files_scanned"], 1)


class RunnerGuardTests(unittest.TestCase):
    def test_docker_runner_is_isolated(self):
        for flag in ("--network", "none", "--read-only", "--cap-drop", "ALL",
                     "no-new-privileges", "--pids-limit", "--memory"):
            self.assertIn(flag, SOURCE)

    def test_edit_requires_approval_decision(self):
        self.assertIn("class Decision", SOURCE)
        self.assertIn("if body.approve:", SOURCE)

    def test_max_file_limit_declared(self):
        self.assertEqual(FNS["MAX_FILE"], 1_000_000)


if __name__ == "__main__":
    unittest.main()
