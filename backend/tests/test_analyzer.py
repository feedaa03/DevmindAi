"""Each rule has a case that triggers it and a case that must not."""

import pytest

from app.analyzer import MAX_FUNCTION_LINES, SourceParseError, analyze_python


def found(source):
    """Return (rule_id, line) for every finding."""
    return [(f["rule_id"], f["line"]) for f in analyze_python(source)]


def function_with_lines(total):
    """Source of a function spanning exactly `total` lines, including `def`."""
    return "def f():\n" + "    x = 1\n" * (total - 1)


# DM001: eval
@pytest.mark.parametrize("source", [
    "eval('1')\n",
    "import builtins\nbuiltins.eval('1')\n",
])
def test_eval_call_is_reported(source):
    assert [rule for rule, _ in found(source)] == ["DM001"]


@pytest.mark.parametrize("source", [
    "# eval('1')\n",
    "x = \"eval('1')\"\n",
    "model.eval()\n",
])
def test_eval_lookalikes_are_not_reported(source):
    assert found(source) == []


# DM002: bare except
def test_bare_except_is_reported():
    assert found("try:\n    x = 1\nexcept:\n    pass\n") == [("DM002", 3)]


def test_typed_except_is_not_reported():
    assert found("try:\n    x = 1\nexcept ValueError:\n    pass\n") == []


# DM003: long function
@pytest.mark.parametrize("prefix", ["", "async "])
def test_function_over_limit_is_reported(prefix):
    assert found(prefix + function_with_lines(MAX_FUNCTION_LINES + 1)) == [("DM003", 1)]


def test_function_at_limit_is_not_reported():
    assert found(function_with_lines(MAX_FUNCTION_LINES)) == []


# DM004: trailing whitespace
@pytest.mark.parametrize("source", ["x = 1  \n", "x = 1\t\n"])
def test_trailing_whitespace_is_reported(source):
    assert found(source) == [("DM004", 1)]


@pytest.mark.parametrize("source", [
    "x = 1\n",
    'x = """a  \nb"""\n',   # whitespace belongs to the string
    'x = f"""a  \n{1}"""\n',
    "x = 1\r\n",            # Windows line ending
])
def test_clean_lines_are_not_reported(source):
    assert found(source) == []


def test_whitespace_after_a_multiline_string_is_reported():
    assert found('x = """a\nb"""  \n') == [("DM004", 2)]


# DM005: missing final newline
def test_missing_final_newline_is_reported():
    assert found("x = 1\ny = 2") == [("DM005", 2)]


def test_final_newline_is_not_reported():
    assert found("x = 1\n") == []


# General behavior
def test_findings_are_sorted_by_severity():
    source = "x = 1  \ntry:\n    eval('1')\nexcept:\n    pass\n"
    assert found(source) == [("DM001", 3), ("DM002", 4), ("DM004", 1)]


def test_line_numbers_ignore_unicode_line_separators():
    assert found("x = 'a b'\ny = 1  \n") == [("DM004", 2)]


def test_syntax_error_reports_the_line():
    with pytest.raises(SourceParseError) as error:
        analyze_python("x = 1\ndef broken(:\n")
    assert error.value.line == 2


def test_parser_stack_exhaustion_is_a_parse_error(monkeypatch):
    # Simulated: the depth that really triggers this differs per Python version.
    def exhausted(_source):
        raise RecursionError

    monkeypatch.setattr("app.analyzer.ast.parse", exhausted)
    with pytest.raises(SourceParseError):
        analyze_python("x = 1\n")
