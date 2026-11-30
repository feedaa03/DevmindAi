"""Rule-based static analysis of Python source.

The code is parsed into a syntax tree and inspected. It is never executed.
To add a rule: write a `check_*` function and add it to RULES.
"""

import ast
from collections.abc import Iterator
from dataclasses import asdict, dataclass
from typing import Any

MAX_FUNCTION_LINES = 50
SEVERITY_ORDER = {"high": 0, "medium": 1, "low": 2}


@dataclass(frozen=True)
class Finding:
    rule_id: str
    severity: str  # "high", "medium" or "low"
    title: str
    line: int
    evidence: str
    recommendation: str


class SourceParseError(Exception):
    """The source could not be turned into a syntax tree."""

    def __init__(self, message: str, line: int | None = None):
        super().__init__(message)
        self.message = message
        self.line = line


def parse_source(source: str) -> ast.Module:
    """Parse source, turning every parser failure into SourceParseError."""
    try:
        return ast.parse(source)
    except SyntaxError as exc:
        raise SourceParseError(exc.msg, exc.lineno) from exc
    except (RecursionError, MemoryError) as exc:
        # Valid but extremely nested code can exhaust the parser's stack.
        raise SourceParseError("The code is nested too deeply to parse.") from exc
    except ValueError as exc:
        # Some Python versions raise ValueError for null bytes.
        raise SourceParseError(str(exc)) from exc


def check_eval_call(tree: ast.Module, source: str) -> Iterator[Finding]:
    """DM001: calls to `eval(...)` or `builtins.eval(...)`.

    Methods that happen to be called eval, like `model.eval()`, are ignored.
    """
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        is_plain_eval = isinstance(func, ast.Name) and func.id == "eval"
        is_builtins_eval = (
            isinstance(func, ast.Attribute)
            and func.attr == "eval"
            and isinstance(func.value, ast.Name)
            and func.value.id == "builtins"
        )
        if is_plain_eval or is_builtins_eval:
            yield Finding(
                rule_id="DM001",
                severity="high",
                title="Use of eval",
                line=node.lineno,
                evidence="eval runs text as Python code, which is a security risk with untrusted input.",
                recommendation="Avoid eval; use explicit parsing, or ast.literal_eval for plain literals.",
            )


def check_bare_except(tree: ast.Module, source: str) -> Iterator[Finding]:
    """DM002: `except:` without an exception type."""
    for node in ast.walk(tree):
        if isinstance(node, ast.ExceptHandler) and node.type is None:
            yield Finding(
                rule_id="DM002",
                severity="medium",
                title="Bare except",
                line=node.lineno,
                evidence="except: catches everything, including KeyboardInterrupt and SystemExit.",
                recommendation="Catch the exception types you expect and log the error with context.",
            )


def check_long_function(tree: ast.Module, source: str) -> Iterator[Finding]:
    """DM003: functions spanning more than MAX_FUNCTION_LINES lines.

    Counts from the `def` line to the last line, including docstrings and blanks.
    """
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        length = node.end_lineno - node.lineno + 1
        if length > MAX_FUNCTION_LINES:
            yield Finding(
                rule_id="DM003",
                severity="low",
                title="Long function",
                line=node.lineno,
                evidence=f"Function {node.name} spans {length} lines (limit: {MAX_FUNCTION_LINES}).",
                recommendation="Consider splitting it into smaller functions with clear responsibilities.",
            )


def _lines_ending_inside_strings(tree: ast.Module) -> set[int]:
    """Line numbers whose end is inside a multi-line string.

    Whitespace there is part of the string's value, so it is not a style issue.
    """
    lines: set[int] = set()
    for node in ast.walk(tree):
        is_string = isinstance(node, ast.JoinedStr) or (
            isinstance(node, ast.Constant) and isinstance(node.value, (str, bytes))
        )
        if is_string:
            # The last line is left out: the string closes before that line ends.
            lines.update(range(node.lineno, node.end_lineno))
    return lines


def check_trailing_whitespace(tree: ast.Module, source: str) -> Iterator[Finding]:
    """DM004: spaces or tabs at the end of a line, except inside multi-line strings.

    Whitespace is not part of the syntax tree, so this rule reads the text and
    uses the tree only to skip strings.
    """
    ignored_lines = _lines_ending_inside_strings(tree)
    for number, line in enumerate(source.split("\n"), start=1):
        if line.rstrip(" \t") != line and number not in ignored_lines:
            yield Finding(
                rule_id="DM004",
                severity="low",
                title="Trailing whitespace",
                line=number,
                evidence="The line ends with spaces or tabs.",
                recommendation="Remove the extra whitespace or run a code formatter.",
            )


def check_missing_final_newline(tree: ast.Module, source: str) -> Iterator[Finding]:
    """DM005: the file does not end with a newline.

    The tree does not record this, so the rule checks the text directly.
    """
    if not source.endswith("\n"):
        yield Finding(
            rule_id="DM005",
            severity="low",
            title="Missing final newline",
            line=source.count("\n") + 1,
            evidence="The file does not end with a newline.",
            recommendation="Add a newline at the end of the file.",
        )


RULES = (
    check_eval_call,
    check_bare_except,
    check_long_function,
    check_trailing_whitespace,
    check_missing_final_newline,
)


def analyze_python(source: str) -> list[dict[str, Any]]:
    """Run every rule and return findings, most severe first.

    Raises SourceParseError if the source is not valid Python.
    """
    # Use one newline style so our line numbers match the ones from ast.
    source = source.replace("\r\n", "\n").replace("\r", "\n")
    tree = parse_source(source)
    findings = [finding for rule in RULES for finding in rule(tree, source)]
    findings.sort(key=lambda f: (SEVERITY_ORDER[f.severity], f.line))
    return [asdict(finding) for finding in findings]
