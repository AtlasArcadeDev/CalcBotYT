import ast
import io
import math
import re
import tokenize


MAX_INPUT_LENGTH = 200
MAX_AST_NODES = 50
MAX_ABS_VALUE = 1e100
MAX_EXPONENT = 100
MAX_FACTORIAL = 69

OPERATORS = {
    ast.Add: lambda a, b: a + b,
    ast.Sub: lambda a, b: a - b,
    ast.Mult: lambda a, b: a * b,
    ast.Div: lambda a, b: a / b,
    ast.Pow: lambda a, b: a ** b
}

CONSTANTS = {
    "pi": math.pi,
    "e": math.e
}

FUNCTIONS = {
    "sqrt": math.sqrt,
    "sin": math.sin,
    "cos": math.cos,
    "tan": math.tan,
    "asin": math.asin,
    "acos": math.acos,
    "atan": math.atan,
    "abs": abs,
    "floor": math.floor,
    "ceil": math.ceil,
    "log": math.log10,
    "ln": math.log
}

ERROR_MESSAGES = {
    "empty": "Please enter a mathematical expression.",
    "too_long": "Your expression is too long.",
    "too_complex": "Your expression is too complicated.",
    "invalid": "I couldn't parse that expression. Check the operators and parentheses.",
    "unknown_name": "Unknown constant or variable. Use pi or e for constants.",
    "unsupported_operator": "That mathematical operator is not supported.",
    "unsupported_function": "Unknown function. Check the function name and try again.",
    "function_arguments": "Each function must have exactly one argument.",
    "function_domain": "That function is not defined for the given input.",
    "division_by_zero": "Cannot divide by zero.",
    "negative_sqrt": "Cannot calculate the square root of a negative number.",
    "large_number": "The number is too large to calculate.",
    "large_exponent": "The exponent is too large.",
    "invalid_result": "The calculation produced an invalid result.",
    "invalid_factorial": "Factorial is only defined for non-negative integers.",
    "large_factorial": f"Factorials are limited to {MAX_FACTORIAL}."
}


def replace_factorials(expression):
    while "!" in expression:
        position = expression.find("!")

        if position == 0 or (position + 1 < len(expression) and expression[position + 1] == "="):
            raise ValueError(ERROR_MESSAGES["invalid"])

        end = position - 1

        while end >= 0 and expression[end].isspace():
            end -= 1

        if end < 0:
            raise ValueError(ERROR_MESSAGES["invalid"])

        if expression[end] == ")":
            depth = 1
            start = end - 1

            while start >= 0 and depth:
                if expression[start] == ")":
                    depth += 1
                elif expression[start] == "(":
                    depth -= 1
                start -= 1

            if depth:
                raise ValueError(ERROR_MESSAGES["invalid"])

            start += 1
        else:
            start = end
            while start >= 0 and (expression[start].isdigit() or expression[start] == "."):
                start -= 1
            start += 1

        operand = expression[start:position].strip()

        if not operand:
            raise ValueError(ERROR_MESSAGES["invalid"])

        expression = (expression[:start] + f"factorial({operand})" + expression[position + 1:])

    return expression


def preprocess_expression(expression):
    expression = expression.rstrip()
    if expression.endswith("="):
        expression = expression[:-1].rstrip()

    expression = re.sub(
        r"√\s*(\d+(?:\.\d*)?(?:[eE][+-]?\d+)?|\.\d+(?:[eE][+-]?\d+)?|pi\b|e\b)",
        r"sqrt(\1)",
        expression
    )
    expression = expression.replace("√", "sqrt")
    expression = expression.replace("^", "**")
    expression = expression.replace("×", "*")
    expression = expression.replace("÷", "/")
    expression = re.sub(
        r"(?<=[\d.)])\s*[xX]\s*(?=[\d.(A-Za-z])",
        "*",
        expression
    )
    expression = re.sub(r"(\d+(?:\.\d*)?|\.\d+)%", r"(\1 / 100)", expression)
    expression = replace_factorials(expression)

    return insert_implicit_multiplication(expression)


def insert_implicit_multiplication(expression):
    try:
        tokens = list(tokenize.generate_tokens(io.StringIO(expression).readline))
    except tokenize.TokenError:
        raise ValueError(ERROR_MESSAGES["invalid"])

    meaningful_tokens = []
    ignored_types = {
        tokenize.ENCODING,
        tokenize.ENDMARKER,
        tokenize.NL,
        tokenize.NEWLINE,
        tokenize.INDENT,
        tokenize.DEDENT
    }

    for token in tokens:
        if token.type == tokenize.COMMENT or token.type == tokenize.ERRORTOKEN:
            raise ValueError(ERROR_MESSAGES["invalid"])
        if token.type in ignored_types:
            continue
        meaningful_tokens.append(token)

    parts = []
    for index, token in enumerate(meaningful_tokens):
        if index:
            previous = meaningful_tokens[index - 1]
            left_is_value = (
                previous.type in (tokenize.NUMBER, tokenize.NAME)
                or (previous.type == tokenize.OP and previous.string == ")")
            )
            right_starts_value = (
                token.type in (tokenize.NUMBER, tokenize.NAME)
                or (token.type == tokenize.OP and token.string == "(")
            )
            is_function_call = (
                previous.type == tokenize.NAME
                and token.type == tokenize.OP
                and token.string == "("
            )
            if left_is_value and right_starts_value and not is_function_call:
                parts.append("*")

        parts.append(token.string)

    return " ".join(parts)


def evaluate_node(node):
    if isinstance(node, ast.Constant):
        value = node.value

        if type(value) not in (int, float):
            raise ValueError(ERROR_MESSAGES["invalid"])

        if abs(value) > MAX_ABS_VALUE:
            raise ValueError(ERROR_MESSAGES["large_number"])

        return value

    elif isinstance(node, ast.Name):
        if node.id in CONSTANTS:
            return CONSTANTS[node.id]

        raise ValueError(ERROR_MESSAGES["unknown_name"])

    elif isinstance(node, ast.BinOp):
        operator_type = type(node.op)

        if operator_type not in OPERATORS:
            raise ValueError(ERROR_MESSAGES["unsupported_operator"])

        left = evaluate_node(node.left)
        right = evaluate_node(node.right)

        if operator_type is ast.Div and right == 0:
            raise ValueError(ERROR_MESSAGES["division_by_zero"])

        if operator_type is ast.Pow and abs(right) > MAX_EXPONENT:
            raise ValueError(ERROR_MESSAGES["large_exponent"])

        result = OPERATORS[operator_type](left, right)
        return validate_result(result)

    elif isinstance(node, ast.UnaryOp):
        value = evaluate_node(node.operand)

        if isinstance(node.op, ast.UAdd):
            return value

        if isinstance(node.op, ast.USub):
            return validate_result(-value)

        raise ValueError(ERROR_MESSAGES["unsupported_operator"])

    elif isinstance(node, ast.Call):
        if not isinstance(node.func, ast.Name):
            raise ValueError(ERROR_MESSAGES["unsupported_function"])

        function_name = node.func.id

        if len(node.args) != 1 or node.keywords:
            raise ValueError(ERROR_MESSAGES["function_arguments"])

        value = evaluate_node(node.args[0])

        if function_name == "factorial":
            if isinstance(value, float) and (
                not math.isfinite(value) or not value.is_integer()
            ):
                raise ValueError(ERROR_MESSAGES["invalid_factorial"])

            if value < 0:
                raise ValueError(ERROR_MESSAGES["invalid_factorial"])

            if value > MAX_FACTORIAL:
                raise ValueError(ERROR_MESSAGES["large_factorial"])

            return validate_result(math.factorial(int(value)))

        if function_name not in FUNCTIONS:
            raise ValueError(ERROR_MESSAGES["unsupported_function"])

        if function_name == "sqrt" and value < 0:
            raise ValueError(ERROR_MESSAGES["negative_sqrt"])

        if function_name in ("log", "ln") and value <= 0:
            raise ValueError(ERROR_MESSAGES["function_domain"])
        if function_name in ("asin", "acos") and not -1 <= value <= 1:
            raise ValueError(ERROR_MESSAGES["function_domain"])

        try:
            result = FUNCTIONS[function_name](value)
        except ValueError:
            raise ValueError(ERROR_MESSAGES["function_domain"])
        return validate_result(result)

    raise ValueError(ERROR_MESSAGES["invalid"])


def validate_result(result):
    if isinstance(result, bool):
        raise ValueError(ERROR_MESSAGES["invalid_result"])

    if not isinstance(result, (int, float)):
        raise ValueError(ERROR_MESSAGES["invalid_result"])

    if not math.isfinite(result):
        raise ValueError(ERROR_MESSAGES["invalid_result"])

    if abs(result) > MAX_ABS_VALUE:
        raise ValueError(ERROR_MESSAGES["large_number"])

    return result


def format_result(result):
    validate_result(result)

    if isinstance(result, int):
        return str(result)

    if result.is_integer():
        return str(int(result))

    return format(result, ".12g")


def calculate(expression):
    if not isinstance(expression, str):
        raise ValueError(ERROR_MESSAGES["invalid"])

    expression = expression.strip()

    if not expression:
        raise ValueError(ERROR_MESSAGES["empty"])

    if len(expression) > MAX_INPUT_LENGTH:
        raise ValueError(ERROR_MESSAGES["too_long"])

    try:
        expression = preprocess_expression(expression)
        tree = ast.parse(expression, mode="eval")

        if sum(1 for _ in ast.walk(tree)) > MAX_AST_NODES:
            raise ValueError(ERROR_MESSAGES["too_complex"])

        return format_result(evaluate_node(tree.body))

    except ZeroDivisionError:
        raise ValueError(ERROR_MESSAGES["division_by_zero"])

    except OverflowError:
        raise ValueError(ERROR_MESSAGES["large_number"])

    except SyntaxError:
        raise ValueError(ERROR_MESSAGES["invalid"])

    except RecursionError:
        raise ValueError(ERROR_MESSAGES["too_complex"])


if __name__ == "__main__":
    while True:
        expression = input("\nExpression: ").strip()

        if expression.lower() == "exit":
            print("Calculator closed.")
            break

        try:
            answer = calculate(expression)
            print("Answer:", answer)

        except ValueError as error:
            print("Error:", error)
