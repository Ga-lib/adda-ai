"""Exact sums. Only numbers, operators and a few functions are understood: no code runs."""

import ast
import math
import operator
from decimal import Context, Decimal
from fractions import Fraction

MAX_BITS = 10_000
SIGNS = str.maketrans({**dict(zip("০১২৩৪৫৬৭৮৯", "0123456789", strict=True)), "×": "*", "÷": "/", "−": "-"})
OPERATORS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
}
NAMES = {"pi": Fraction(math.pi), "e": Fraction(math.e)}


def size(value: Fraction) -> int:
    return value.numerator.bit_length() + value.denominator.bit_length()


def power(base: Fraction, exponent: Fraction) -> Fraction:
    if exponent.denominator == 1:
        if size(base) * abs(exponent) > MAX_BITS:
            raise OverflowError
        return Fraction(base ** int(exponent))
    if base < 0:
        raise ValueError
    return Fraction(float(base) ** float(exponent))


def root(value: Fraction) -> Fraction:
    exact = Fraction(math.isqrt(value.numerator), math.isqrt(value.denominator))
    return exact if exact * exact == value else Fraction(math.sqrt(value))


def nearest(value: Fraction, places: Fraction = Fraction(0)) -> Fraction:
    if places.denominator != 1 or abs(places) > 100:
        raise ValueError
    return Fraction(round(value, int(places)))


FUNCTIONS = {"sqrt": root, "abs": abs, "round": nearest, "min": min, "max": max}


def work_out(node: ast.AST) -> Fraction:
    match node:
        case ast.Constant(value=int() | float() as number) if not isinstance(number, bool):
            value = Fraction(str(number))  # 0.1 means one tenth, not the nearest float
        case ast.Name(id=name):
            value = NAMES[name]
        case ast.UnaryOp(op=ast.USub(), operand=operand):
            value = -work_out(operand)
        case ast.UnaryOp(op=ast.UAdd(), operand=operand):
            value = work_out(operand)
        case ast.BinOp(left=left, op=ast.Pow(), right=right):
            value = power(work_out(left), work_out(right))
        case ast.BinOp(left=left, op=sign, right=right):
            value = Fraction(OPERATORS[type(sign)](work_out(left), work_out(right)))
        case ast.Call(func=ast.Name(id=name), args=args, keywords=[]):
            value = Fraction(FUNCTIONS[name](*map(work_out, args)))
        case _:
            raise ValueError
    if size(value) > MAX_BITS:
        raise OverflowError
    return value


def show(value: Fraction) -> str:
    if value.denominator == 1:
        return str(value.numerator)
    exact = Context(prec=20).divide(Decimal(value.numerator), Decimal(value.denominator))
    if Fraction(exact) == value:
        return format(exact.normalize(), "f")
    return f"about {float(value):.12g}"


def calculate(text: str) -> str:
    text = text.translate(SIGNS).replace("^", "**").strip()
    if len(text) > 300:
        return "Error: the sum is too long."
    try:
        return show(work_out(ast.parse(text, mode="eval").body))
    except ZeroDivisionError:
        return "Error: division by zero."
    except OverflowError:
        return "Error: the number is too large."
    except (ArithmeticError, SyntaxError, ValueError, TypeError, LookupError):
        return "Error: write a sum like (1200 + 350) * 0.15, without units or commas."
    except (RecursionError, MemoryError):
        return "Error: the sum is too long."
