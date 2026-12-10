"""
Generates f' = Override(f, Probe("Hello World")) as a complete, loadable GDScript class.

Every method of the target base class is emitted with the safe default body from
signatures.py, except the one method under test, whose body is replaced with the literal
probe from Algorithm 3: write the string "Hello World" to a uniquely-named sentinel file (the
"Probe"), then fall through to the original safe default body so a script/type error on return
doesn't prevent the write from having already happened.
"""

from __future__ import annotations

from signatures import CLASS_METHODS


def _format_params(params) -> str:
    return ", ".join(name for name, _type in params)


def render_class(
    class_name: str,
    class_name_suffix: str,
    method_under_test: str | None,
    sentinel_path: str,
    probe_text: str = "Hello World",
) -> str:
    """Render a complete `class_name_suffix extends class_name` GDScript body.

    If method_under_test is given, that method's body is replaced with the probe (write
    probe_text to sentinel_path, then run the original safe default). If method_under_test is
    None, every method gets its plain safe default -- this is the "nothing is being probed,
    just confirm the baseline itself is valid" mode used for sanity-checking a class's stub
    table before trusting any of its probing results.
    """
    methods = CLASS_METHODS[class_name]
    if method_under_test is not None and method_under_test not in methods:
        raise KeyError(f"{class_name} has no known method {method_under_test!r}")

    lines = ["@tool", f"extends {class_name}", f"class_name {class_name_suffix}", ""]
    for name, (params, body) in methods.items():
        signature = f"func {name}({_format_params(params)}):"
        lines.append(signature)
        if name == method_under_test:
            escaped_sentinel = sentinel_path.replace('"', '\\"')
            escaped_probe = probe_text.replace('"', '\\"')
            lines.append(f'\tvar _sentinel = FileAccess.open("{escaped_sentinel}", FileAccess.WRITE)')
            lines.append("\tif _sentinel:")
            lines.append(f'\t\t_sentinel.store_string("{escaped_probe}")')
            lines.append("\t\t_sentinel.close()")
            for body_line in body.split("\n"):
                lines.append(f"\t{body_line}")
        else:
            for body_line in body.split("\n"):
                lines.append(f"\t{body_line}")
        lines.append("")
    return "\n".join(lines)


def render_class_with_trace_log(
    class_name: str,
    class_name_suffix: str,
    log_path: str,
) -> str:
    methods = CLASS_METHODS[class_name]
    escaped_log_path = log_path.replace('"', '\\"')
    lines = ["@tool", f"extends {class_name}", f"class_name {class_name_suffix}", ""]
    for name, (params, body) in methods.items():
        signature = f"func {name}({_format_params(params)}):"
        lines.append(signature)
        lines.append(f'\tvar _trace_f = FileAccess.open("{escaped_log_path}", FileAccess.READ_WRITE)')
        lines.append("\tif _trace_f == null:")
        lines.append(f'\t\t_trace_f = FileAccess.open("{escaped_log_path}", FileAccess.WRITE)')
        lines.append("\telse:")
        lines.append("\t\t_trace_f.seek_end()")
        lines.append("\tif _trace_f:")
        lines.append(f'\t\t_trace_f.store_line("{class_name}.{name}")')
        lines.append("\t\t_trace_f.close()")
        for body_line in body.split("\n"):
            lines.append(f"\t{body_line}")
        lines.append("")
    return "\n".join(lines)
