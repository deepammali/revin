"""
RSC (React Server Components) wire-format parser for LinkedIn.

LinkedIn's detail pages serialize their data as RSC payloads. The
format is line-numbered, where each line is a JSX-like node, a
component reference, a model-state row, or a string. Most data is
reachable only by resolving `$L<n>` lazy references that point to
other lines.

The parser works in three passes:
  1. Tokenize: split into `lines_by_idx[index_str] = body_text`
  2. Index model state: parse line 0 to build `model_state[id] = value`
  3. Resolve tree: starting from a root line, follow `$L<n>` references
     until we have a fully-expanded JSX tree, then walk it for text.

The output of `parse_rsc_body()` is a flat dict of `<p>` text strings
plus a "by_section" grouping. Field-specific parsers in `parsers.py`
walk this output to produce typed values.
"""

from __future__ import annotations

import json
import re
from typing import Any, Optional


# A line is `hex-or-dec:body`. We strip the prefix and index by it.
_LINE_RE = re.compile(r"^([0-9a-fA-F]+):(.*)$", re.DOTALL)

# Lazy reference: $Ln where n is decimal.
_LAZY_REF_RE = re.compile(r"\$L(\d+)\b")

# JSX array node: `["$","tag",null,props]` or `["$","tag",children]`.
# We match the whole thing with a balanced-brace approach: the array
# starts with `["$","...` and has the structure
#   ["$","$Ln",null,{...props...}]
# or
#   ["$","tag",null,{...props...}]
# or
#   ["$","$Ln",null,{...props...},[...children...]]
#   ["$","tag",null,{...props...},[...children...]]
# Children can be nested.
_JSX_ARRAY_RE = re.compile(r'\["\$","[^"]+",null,\{')


def _line_index(idx_str: str) -> int:
    """Parse a line-number prefix as decimal-first, then hex."""
    try:
        return int(idx_str, 10)
    except ValueError:
        return int(idx_str, 16)


def parse_rsc_body(body: str) -> dict:
    """
    Parse a LinkedIn RSC payload.

    Returns a dict with:
        - "lines": {index_str: parsed_value}
        - "model_state": {id: value}  (extracted from line 0)
        - "p_blocks": [string, ...]   (all `<p>` text content, in document order)
        - "by_section": {section_name: [p_text, ...]}  (rough grouping)

    The parse extracts `<p>` text from all reachable JSX nodes (after
    following `$L<n>` references).
    """
    lines_by_idx: dict[str, str] = {}
    for line in body.splitlines():
        m = _LINE_RE.match(line.strip())
        if m:
            lines_by_idx[m.group(1)] = m.group(2)

    # Extract model state from line 0.
    model_state = _extract_model_state(lines_by_idx.get("0", ""))

    # Walk the entire reachable text content. We do this by:
    # 1. Resolving all $L references from the root (line 0) recursively
    # 2. Scanning the resolved text for `<p>` and `<span>` text content
    # The actual root of an RSC document is line 0, which contains the
    # main layout array with $L references to all the component lines.
    resolved_text = _resolve_lazy_refs("0", lines_by_idx, max_depth=8)

    # Extract all <p> text content
    p_blocks: list[tuple[int, str]] = []
    for line_idx, body_text in resolved_text.items():
        idx_int = _line_index(line_idx) if line_idx.isdigit() or all(c in "0123456789abcdef" for c in line_idx) else 999
        # Find p-nodes: ["$","p",null,{...,"children":["TEXT"]}]
        for m in re.finditer(
            r'\["\$","p",null,\{[^}]*?"children":\["([^"\\]*(?:\\.[^"\\]*)*)"\]',
            body_text,
        ):
            text = m.group(1)
            text = text.replace('\\"', '"').replace("\\\\", "\\")
            p_blocks.append((idx_int, text))

    # Detect section headings from the resolved text
    section_markers: list[tuple[int, str]] = []
    seen_sections: set[str] = set()
    for line_idx in sorted(resolved_text.keys(),
                            key=lambda x: _line_index(x) if x.isdigit() or all(c in "0123456789abcdef" for c in x) else 999):
        body_text = resolved_text[line_idx]
        if '["$Sreact.fragment"]' in body_text:
            continue
        for section in ("Education", "Experience", "Skills", "Projects",
                         "Honors", "Recommendations", "Featured", "Languages",
                         "About", "Activity", "Certifications"):
            if section in seen_sections:
                continue
            for pat in (
                f'"children":["{section}"]',
                f'"{section}"]',
            ):
                if pat in body_text:
                    idx_int = _line_index(line_idx) if line_idx.isdigit() or all(c in "0123456789abcdef" for c in line_idx) else 999
                    section_markers.append((idx_int, section))
                    seen_sections.add(section)
                    break

    # Sort p_blocks and group by section
    p_blocks.sort(key=lambda x: x[0])
    by_section: dict[str, list[str]] = {}
    sorted_markers = sorted(section_markers, key=lambda x: x[0])
    current_section = "unknown"
    for idx_int, text in p_blocks:
        while sorted_markers and sorted_markers[0][0] < idx_int:
            current_section = sorted_markers[0][1]
            sorted_markers = sorted_markers[1:]
        by_section.setdefault(current_section, []).append(text)

    return {
        "lines": lines_by_idx,
        "model_state": model_state,
        "p_blocks": [text for _, text in p_blocks],
        "by_section": by_section,
    }


def _resolve_lazy_refs(root_idx: str, lines_by_idx: dict[str, str],
                       max_depth: int = 5) -> dict[str, str]:
    """
    Walk the JSX tree starting at `root_idx`, following $L<n> references
    recursively. Returns a dict of {line_idx: body_text_with_Ls_inlined}
    for every line that was reachable from the root.

    For simplicity (and to avoid reimplementing React's resolver), we
    do a *textual* inlining: any `$Ln` reference in any reachable line
    is replaced by the line's body. We repeat this up to `max_depth` times
    to handle transitive references.

    The output is a *partial* JSX tree: enough to extract `<p>` text content,
    but not enough to walk the actual component graph.
    """
    visited: set[str] = set()
    queue: list[tuple[str, int]] = [(root_idx, 0)]  # (line_idx, depth)
    resolved: dict[str, str] = {}

    while queue:
        idx, depth = queue.pop(0)
        if idx in visited or idx not in lines_by_idx:
            continue
        visited.add(idx)
        body = lines_by_idx[idx]
        resolved[idx] = body
        if depth >= max_depth:
            continue
        # Find all $L<n> references and queue them
        for m in _LAZY_REF_RE.finditer(body):
            ref_idx = m.group(1)
            queue.append((ref_idx, depth + 1))

    return resolved


def _extract_model_state(line0: str) -> dict[str, Any]:
    """
    Parse the `0:` model-state line. The line is a single huge array of
    `{"key":{"key":{"value":{"$case":"id","id":"<id>"}}},"value":{"$case":"...","<type>":<v>}}`
    objects, indexed by their `id` string.
    """
    m = re.search(r'"modelStates":\[(.*)\]', line0, re.DOTALL)
    if not m:
        return {}
    inner = m.group(1)
    state: dict[str, Any] = {}
    for entry_m in re.finditer(
        r'"key":\{"key":\{"value":\{"\$case":"id","id":"([^"]+)"\}\}\},'
        r'"value":\{([^}]+)\}',
        inner,
    ):
        state_id = entry_m.group(1)
        value_obj = entry_m.group(2)
        v: Any = None
        for part_m in re.finditer(
            r'"([^"]+)":((?:"[^"]*"|true|false|null|-?\d+(?:\.\d+)?))',
            value_obj,
        ):
            key = part_m.group(1)
            if key == "$case":
                continue
            raw = part_m.group(2)
            if raw == "true":
                v = True
            elif raw == "false":
                v = False
            elif raw == "null":
                v = None
            elif raw.startswith('"') and raw.endswith('"'):
                v = raw[1:-1]
            else:
                try:
                    v = float(raw) if "." in raw else int(raw)
                except ValueError:
                    v = raw
            break
        state[state_id] = v
    return state


def get_section_text(parsed: dict, section_name: str) -> list[str]:
    return parsed.get("by_section", {}).get(section_name, [])


def find_model_state(parsed: dict, state_id: str) -> Any:
    return parsed.get("model_state", {}).get(state_id)


if __name__ == "__main__":
    import sys
    from pathlib import Path

    if len(sys.argv) < 2:
        print("Usage: python -m revapi.api.rsc_decoder <capture.json>")
        sys.exit(1)

    cap = json.loads(Path(sys.argv[1]).read_text())
    entries = cap.get("all_entries", [])
    rsc_entries = [
        e for e in entries
        if e.get("body_text", "").startswith(("0:", "1:", "2:"))
        and len(e.get("body_text", "")) > 1000
        and len(e.get("body_text", "")) < 200000  # exclude huge HTML pages
    ]
    if not rsc_entries:
        print("No RSC payloads found.")
        sys.exit(0)

    rsc_entries.sort(key=lambda e: len(e.get("body_text", "")), reverse=True)
    body = rsc_entries[0]["body_text"]
    parsed = parse_rsc_body(body)
    print(f"Lines: {len(parsed['lines'])}")
    print(f"P blocks: {len(parsed['p_blocks'])}")
    print(f"Sections: {list(parsed['by_section'].keys())}")
    print()
    for section, ps in parsed["by_section"].items():
        print(f"=== {section} ({len(ps)} <p> blocks) ===")
        for p in ps[:20]:
            print(f"  {p[:100]!r}")
        print()
