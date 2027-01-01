import unittest

from calculator import calculate


class CalculatorTests(unittest.TestCase):
    def test_existing_calculator_syntax(self):
        cases = {
            "2+2": "4",
            "2+2=": "4",
            "2+2= ": "4",
            "2^3": "8",
            "2x3": "6",
            "10%": "0.1",
            "(2+3)!": "120",
            "sqrt(9)": "3"
        }

        for expression, expected in cases.items():
            with self.subTest(expression=expression):
                self.assertEqual(calculate(expression), expected)

    def test_implicit_multiplication(self):
        cases = {
            "2pi": "6.28318530718",
            "3(4+1)": "15",
            "(2+3)(4)": "20",
            "2sin(pi/2)": "2",
            "2 x 3": "6"
        }

        for expression, expected in cases.items():
            with self.subTest(expression=expression):
                self.assertEqual(calculate(expression), expected)

    def test_square_root_symbol(self):
        cases = {
            "√9": "3",
            "√(57x43)": "49.5075751779",
            "√pi": "1.77245385091",
            "3√9": "9"
        }

        for expression, expected in cases.items():
            with self.subTest(expression=expression):
                self.assertEqual(calculate(expression), expected)

    def test_scientific_notation(self):
        self.assertEqual(calculate("2.5e-4 * 10000"), "2.5")

    def test_common_functions(self):
        cases = {
            "abs(-3)": "3",
            "floor(2.9)": "2",
            "ceil(2.1)": "3",
            "log(100)": "2",
            "ln(e)": "1",
            "asin(1)": "1.57079632679",
            "acos(1)": "0",
            "atan(1)": "0.785398163397"
        }

        for expression, expected in cases.items():
            with self.subTest(expression=expression):
                self.assertEqual(calculate(expression), expected)

    def test_function_and_expression_errors_are_clear(self):
        cases = {
            "log(0)": "That function is not defined for the given input.",
            "asin(2)": "That function is not defined for the given input.",
            "sqrt(1, 2)": "Each function must have exactly one argument.",
            "unknown(1)": "Unknown function. Check the function name and try again.",
            "1 # comment": "I couldn't parse that expression. Check the operators and parentheses."
        }

        for expression, expected in cases.items():
            with self.subTest(expression=expression):
                with self.assertRaises(ValueError) as error:
                    calculate(expression)
                self.assertEqual(str(error.exception), expected)

    def test_equals_is_only_allowed_at_the_end(self):
        with self.assertRaises(ValueError):
            calculate("2=2")


if __name__ == "__main__":
    unittest.main()
