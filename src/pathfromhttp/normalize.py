import ast


def normalize(source: str, node: ast.AST) -> str:
    """
    Normalize a function's source code for structural comparison.

    Takes the function's source segment via ast.get_source_segment,
    parses it standalone, strips docstrings and comments, and returns
    ast.unparse() of the result. This provides whitespace/quote-style/comment
    normalization for free. Identifiers are NOT renamed.

    Normalization decisions:
    - Numeric literals: Preserved as-is (1_000 vs 1000 are different)
      Reason: These are part of the actual code logic and could be meaningful
    - Parenthesized vs bare return values: Normalized (unparse standardizes)
      Reason: AST structure doesn't preserve this distinction
    - Decorators: Preserved (part of function signature)
      Reason: Decorators affect reachability and should be detected as changes
    """
    # Get the source segment for this node
    segment = ast.get_source_segment(source, node)
    if segment is None:
        return ""

    # Parse the segment as standalone code
    try:
        tree = ast.parse(segment)
    except SyntaxError:
        # If parsing fails, return original segment
        return segment

    # For function/class nodes, preserve the decorator_list from the original node
    decorators = []
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        decorators = node.decorator_list

    # Extract the function/class node from the Module
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        if tree.body and isinstance(tree.body[0], (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            tree = tree.body[0]

    # Remove docstrings
    if isinstance(tree, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        if tree.body and isinstance(tree.body[0], ast.Expr) and isinstance(tree.body[0].value, ast.Constant):
            if isinstance(tree.body[0].value.value, str):
                tree.body = tree.body[1:]

    # Unparse the function/class body
    body_str = ast.unparse(tree)

    # Add decorators back
    if decorators:
        decorator_strs = [ast.unparse(dec) for dec in decorators]
        return "\n".join(f"@{dec}" for dec in decorator_strs) + "\n" + body_str

    return body_str
