# core/tools/calculator.py

import ast
import operator


_OPERATORS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
    ast.USub: operator.neg,
    ast.UAdd: operator.pos,
}


def _evaluate(node):
    if isinstance(node, ast.Expression):
        return _evaluate(node.body)

    if isinstance(node, ast.Constant):
        if isinstance(node.value, (int, float)):
            return node.value

        raise ValueError("Разрешены только числа.")

    if isinstance(node, ast.UnaryOp):
        operation = _OPERATORS.get(type(node.op))

        if operation is None:
            raise ValueError("Недопустимая операция.")

        return operation(_evaluate(node.operand))

    if isinstance(node, ast.BinOp):
        operation = _OPERATORS.get(type(node.op))

        if operation is None:
            raise ValueError("Недопустимая операция.")

        left = _evaluate(node.left)
        right = _evaluate(node.right)

        return operation(left, right)

    raise ValueError("Недопустимое математическое выражение.")


def calculate(expression: str):
    """
    Безопасно вычисляет математическое выражение.

    Принимает, например:
        25 * 17
        (100 + 50) / 3
        2 ** 10

    Возвращает число или строку ошибки.
    """

    if not isinstance(expression, str):
        raise ValueError("expression должен быть строкой.")

    expression = expression.strip()

    if not expression:
        raise ValueError("Пустое выражение.")

    try:
        tree = ast.parse(expression, mode="eval")
        result = _evaluate(tree)

    except (SyntaxError, ValueError, TypeError, ZeroDivisionError, OverflowError) as e:
        raise ValueError(f"Не удалось вычислить выражение: {e}") from e

    return result