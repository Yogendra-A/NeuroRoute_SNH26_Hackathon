"""Safe AST-based calculator tool without arbitrary code execution."""

from __future__ import annotations

import ast
import math
import operator
import re
import time
from typing import Callable

from neuroroute.schemas import ToolResult

_MAX_EXPRESSION_LENGTH = 256
_MAX_AST_NODES = 64
_MAX_EXPONENT = 1000

_BINARY_OPS: dict[type[ast.operator], Callable[[float, float], float]] = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}

_UNARY_OPS: dict[type[ast.unaryop], Callable[[float], float]] = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}

_SAFE_FUNCTIONS: dict[str, Callable[..., float]] = {
    "abs": abs,
    "round": round,
    "min": min,
    "max": max,
    "sqrt": math.sqrt,
    "log": math.log,
    "log10": math.log10,
    "sin": math.sin,
    "cos": math.cos,
    "pow": pow,
}

_SAFE_CONSTANTS: dict[str, float] = {
    "pi": math.pi,
    "e": math.e,
}

_FUNC_CALL = r"(?:sqrt|abs|round|min|max|log10|log|sin|cos|pow)\s*\([^()]+\)"
_NUM_TERM = r"(?:\(\s*[\d\.\s\+\-\*/%\^]+\s*\)|\d+(?:\.\d+)?)"
_TERM = rf"(?:{_FUNC_CALL}|{_NUM_TERM})"
_EXPR_PATTERN = re.compile(
    rf"{_TERM}(?:\s*(?:\*\*|\+|\-|\*|/|%|\^)\s*{_TERM})*"
)


class SafeCalculator:
    """Evaluates arithmetic expressions via a strictly whitelisted AST walker."""

    @staticmethod
    def extract_expression(query: str) -> str | None:
        """Extract a candidate arithmetic expression from natural language text."""
        # Strip hyphenated alphanumeric identifiers (e.g. SNH-AI-02, KB-001) before matching math
        cleaned = re.sub(r"\b[A-Za-z]+-\d+\b", " ", query.strip())
        cleaned = re.sub(r"\b[A-Za-z]+-[A-Za-z]+-\d+\b", " ", cleaned)
        matches = [m.group(0).strip() for m in _EXPR_PATTERN.finditer(cleaned)]
        best: str | None = None
        for cand in matches:
            has_digit = any(ch.isdigit() for ch in cand)
            has_op = any(op in cand for op in ("+", "-", "*", "/", "%", "**", "^")) or any(
                fn in cand for fn in _SAFE_FUNCTIONS
            )
            if has_digit and has_op:
                if best is None or len(cand) > len(best):
                    best = cand
        if best is None:
            return None
        return best.replace("^", "**")

    def evaluate(self, expression: str) -> ToolResult:
        """Safely evaluate an arithmetic expression without eval() or exec()."""
        start = time.perf_counter()
        expr = expression.strip()

        if not expr:
            return ToolResult(
                tool_name="calculator",
                expression=expr,
                success=False,
                latency_ms=round((time.perf_counter() - start) * 1000.0, 3),
                error="Empty expression.",
            )

        if len(expr) > _MAX_EXPRESSION_LENGTH:
            return ToolResult(
                tool_name="calculator",
                expression=expr[:64] + "...",
                success=False,
                latency_ms=round((time.perf_counter() - start) * 1000.0, 3),
                error=f"Expression exceeds maximum length ({_MAX_EXPRESSION_LENGTH} chars).",
            )

        try:
            tree = ast.parse(expr, mode="eval")
        except SyntaxError as exc:
            return ToolResult(
                tool_name="calculator",
                expression=expr,
                success=False,
                latency_ms=round((time.perf_counter() - start) * 1000.0, 3),
                error=f"Invalid expression syntax: {exc.msg}",
            )

        node_count = sum(1 for _ in ast.walk(tree))
        if node_count > _MAX_AST_NODES:
            return ToolResult(
                tool_name="calculator",
                expression=expr,
                success=False,
                latency_ms=round((time.perf_counter() - start) * 1000.0, 3),
                error=f"Expression exceeds AST complexity limit ({_MAX_AST_NODES} nodes).",
            )

        try:
            value = self._eval_node(tree.body)
            if isinstance(value, float) and value.is_integer():
                formatted = str(int(value))
            elif isinstance(value, float):
                formatted = f"{value:.6g}"
            else:
                formatted = str(value)

            return ToolResult(
                tool_name="calculator",
                expression=expr,
                success=True,
                output=formatted,
                numeric_value=float(value),
                latency_ms=round((time.perf_counter() - start) * 1000.0, 3),
            )
        except Exception as exc:  # noqa: BLE001
            return ToolResult(
                tool_name="calculator",
                expression=expr,
                success=False,
                latency_ms=round((time.perf_counter() - start) * 1000.0, 3),
                error=str(exc),
            )

    def _eval_node(self, node: ast.AST) -> int | float:
        if isinstance(node, ast.Constant):
            if isinstance(node.value, bool) or not isinstance(node.value, (int, float)):
                raise ValueError(f"Unsupported constant type: {type(node.value).__name__}")
            return node.value

        if isinstance(node, ast.Name):
            if node.id in _SAFE_CONSTANTS:
                return _SAFE_CONSTANTS[node.id]
            raise ValueError(f"Unknown or disallowed identifier: '{node.id}'")

        if isinstance(node, ast.UnaryOp):
            op_fn = _UNARY_OPS.get(type(node.op))
            if op_fn is None:
                raise ValueError(f"Disallowed unary operator: {type(node.op).__name__}")
            return op_fn(self._eval_node(node.operand))

        if isinstance(node, ast.BinOp):
            op_fn = _BINARY_OPS.get(type(node.op))
            if op_fn is None:
                raise ValueError(f"Disallowed binary operator: {type(node.op).__name__}")
            left = self._eval_node(node.left)
            right = self._eval_node(node.right)
            if isinstance(node.op, ast.Pow) and abs(right) > _MAX_EXPONENT:
                raise ValueError(f"Exponent {right} exceeds safety limit ({_MAX_EXPONENT}).")
            if isinstance(node.op, (ast.Div, ast.FloorDiv, ast.Mod)) and right == 0:
                raise ValueError("Division by zero.")
            return op_fn(left, right)

        if isinstance(node, ast.Call):
            if not isinstance(node.func, ast.Name):
                raise ValueError("Disallowed function call target.")
            fn = _SAFE_FUNCTIONS.get(node.func.id)
            if fn is None:
                raise ValueError(f"Disallowed function: '{node.func.id}'")
            if node.keywords:
                raise ValueError("Keyword arguments are not permitted.")
            args = [self._eval_node(arg) for arg in node.args]
            return float(fn(*args))

        raise ValueError(f"Disallowed syntax element: {type(node).__name__}")
