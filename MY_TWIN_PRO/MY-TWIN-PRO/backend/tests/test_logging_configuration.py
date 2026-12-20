import ast
from pathlib import Path


def test_main_logging_routes_normal_levels_to_stdout():
    source = Path(__file__).parents[1] / "main.py"
    tree = ast.parse(source.read_text(encoding="utf-8"))
    calls = [
        node for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and isinstance(node.func.value, ast.Name)
        and node.func.value.id == "logging"
        and node.func.attr == "basicConfig"
    ]
    assert calls, "main.py must configure application logging"
    assert any(
        any(
            keyword.arg == "stream"
            and isinstance(keyword.value, ast.Attribute)
            and keyword.value.attr == "stdout"
            and isinstance(keyword.value.value, ast.Name)
            and keyword.value.value.id == "sys"
            for keyword in call.keywords
        )
        for call in calls
    ), "INFO/WARNING logs must be written to stdout, not stderr"
