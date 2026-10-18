import ast
from pathlib import Path

import pytest

from pathfromhttp.normalize import normalize

FIXTURES = Path(__file__).parent


def test_same_function_different_whitespace_equal():
    source1 = """
def foo(x):
    if x:
        return 1
    else:
        return 2
"""
    source2 = """
def foo(x):
        if x:
                return 1
        else:
                return 2
"""
    tree1 = ast.parse(source1)
    tree2 = ast.parse(source2)
    func1 = tree1.body[0]
    func2 = tree2.body[0]
    assert normalize(source1, func1) == normalize(source2, func2)


def test_same_function_different_quote_style_equal():
    source1 = 'def foo():\n    return "hello"'
    source2 = "def foo():\n    return 'hello'"
    tree1 = ast.parse(source1)
    tree2 = ast.parse(source2)
    func1 = tree1.body[0]
    func2 = tree2.body[0]
    assert normalize(source1, func1) == normalize(source2, func2)


def test_with_without_comment_equal():
    source1 = """
def foo(x):
    # This is a comment
    return x + 1
"""
    source2 = """
def foo(x):
    return x + 1
"""
    tree1 = ast.parse(source1)
    tree2 = ast.parse(source2)
    func1 = tree1.body[0]
    func2 = tree2.body[0]
    assert normalize(source1, func1) == normalize(source2, func2)


def test_with_without_docstring_equal():
    source1 = """
def foo(x):
    '''This is a docstring.'''
    return x + 1
"""
    source2 = """
def foo(x):
    return x + 1
"""
    tree1 = ast.parse(source1)
    tree2 = ast.parse(source2)
    func1 = tree1.body[0]
    func2 = tree2.body[0]
    assert normalize(source1, func1) == normalize(source2, func2)


def test_trailing_comma_present_absent_equal():
    source1 = """
def foo(x, y):
    return (x, y,)
"""
    source2 = """
def foo(x, y):
    return (x, y)
"""
    tree1 = ast.parse(source1)
    tree2 = ast.parse(source2)
    func1 = tree1.body[0]
    func2 = tree2.body[0]
    assert normalize(source1, func1) == normalize(source2, func2)


def test_different_variable_names_not_equal():
    source1 = """
def foo(x):
    return x + 1
"""
    source2 = """
def foo(y):
    return y + 1
"""
    tree1 = ast.parse(source1)
    tree2 = ast.parse(source2)
    func1 = tree1.body[0]
    func2 = tree2.body[0]
    assert normalize(source1, func1) != normalize(source2, func2)


def test_different_logic_not_equal():
    source1 = """
def foo(x):
    if x == 1:
        return True
    return False
"""
    source2 = """
def foo(x):
    if x != 1:
        return True
    return False
"""
    tree1 = ast.parse(source1)
    tree2 = ast.parse(source2)
    func1 = tree1.body[0]
    func2 = tree2.body[0]
    assert normalize(source1, func1) != normalize(source2, func2)


def test_different_default_argument_not_equal():
    source1 = """
def foo(x=1):
    return x + 1
"""
    source2 = """
def foo(x=2):
    return x + 1
"""
    tree1 = ast.parse(source1)
    tree2 = ast.parse(source2)
    func1 = tree1.body[0]
    func2 = tree2.body[0]
    assert normalize(source1, func1) != normalize(source2, func2)


def test_async_vs_def_not_equal():
    source1 = """
def foo(x):
    return x + 1
"""
    source2 = """
async def foo(x):
    return x + 1
"""
    tree1 = ast.parse(source1)
    tree2 = ast.parse(source2)
    func1 = tree1.body[0]
    func2 = tree2.body[0]
    assert normalize(source1, func1) != normalize(source2, func2)


def test_decorator_added_removed_not_equal():
    source1 = """
def foo(x):
    return x + 1
"""
    source2 = """
@decorator
def foo(x):
    return x + 1
"""
    tree1 = ast.parse(source1)
    tree2 = ast.parse(source2)
    func1 = tree1.body[0]
    func2 = tree2.body[0]
    assert normalize(source1, func1) != normalize(source2, func2)
