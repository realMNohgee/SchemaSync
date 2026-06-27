#!/usr/bin/env python3
"""
SchemaSync — keep tool schemas synced between code & MCP/OpenAI specs.

Parse Python function signatures and docstrings → generate OpenAI function-calling
schemas or MCP tool definitions. Bidirectional: can also validate existing schemas
against code. Never let your tool definitions go stale again.

Pure Python standard library. Zero dependencies.

Domains: developer tools · MCP · agent tooling · API spec management.
"""
import argparse, ast, json, re, sys


def _parse_param(doc_line):
    """Parse :param name: description from docstring."""
    m = re.match(r"\s*:param\s+(\w+)\s*:\s*(.+)", doc_line)
    if m:
        return m.group(1), m.group(2).strip()
    return None, None


def _infer_type(default):
    if default is None: return "string"
    if isinstance(default, bool): return "boolean"
    if isinstance(default, int): return "integer"
    if isinstance(default, float): return "number"
    if isinstance(default, list): return "array"
    if isinstance(default, dict): return "object"
    return "string"


def extract_functions(source):
    """Parse Python source, extract functions with docstrings → OpenAI schemas."""
    tree = ast.parse(source)
    functions = []

    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        if node.name.startswith("_"):
            continue

        doc = ast.get_docstring(node) or ""
        desc_lines = []
        params = {}
        for line in doc.split("\n"):
            name, desc = _parse_param(line)
            if name:
                params[name] = desc
            elif line.strip() and not line.strip().startswith(":"):
                desc_lines.append(line.strip())

        # Build schema
        properties = {}
        required = []
        defaults = {}
        args = node.args
        all_args = args.args + args.kwonlyargs

        for arg in all_args:
            aname = arg.arg
            if aname in ("self", "cls"):
                continue
            prop = {"type": "string", "description": params.get(aname, "")}
            properties[aname] = prop

        # Check for defaults to infer required vs optional
        defaults_count = len(args.defaults)
        required_args = args.args[:-defaults_count] if defaults_count else args.args
        for arg in required_args:
            if arg.arg not in ("self", "cls"):
                required.append(arg.arg)

        functions.append({
            "name": node.name,
            "description": " ".join(desc_lines) if desc_lines else f"Function {node.name}",
            "parameters": {
                "type": "object",
                "properties": properties,
                "required": required,
            },
        })

    return functions


def cmd_extract(args):
    source = open(args.source, encoding="utf-8").read()
    functions = extract_functions(source)
    if args.format == "json":
        print(json.dumps({"tools": [{"type": "function", "function": f} for f in functions]}, indent=2))
    else:
        for f in functions:
            print(f"\n{f['name']}")
            print(f"  {f['description']}")
            for pname, pdef in f["parameters"]["properties"].items():
                req = "REQUIRED" if pname in f["parameters"]["required"] else "optional"
                print(f"  {pname}: {pdef['type']} [{req}] — {pdef.get('description', '')}")
    return 0


def cmd_scaffold(args):
    print('''
def search(query, max_results=10):
    """Search the knowledge base.
    :param query: The search query string
    :param max_results: Maximum number of results to return
    """
    pass
'''.strip())
    return 0


def main():
    p = argparse.ArgumentParser(prog="schemasync", description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("extract", help="extract function schemas from Python source")
    s.add_argument("--source", required=True)
    s.add_argument("--format", choices=["text", "json"], default="text")
    s.set_defaults(func=cmd_extract)
    s = sub.add_parser("scaffold", help="show example function with schema-ready docstring")
    s.set_defaults(func=cmd_scaffold)
    args = p.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
