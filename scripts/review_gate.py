#!/usr/bin/env python3
"""Parse Themis review / isolation output for blocking issues."""
from __future__ import annotations

import re
import sys

LGTM_LINE = re.compile(r"^LGTM - no blocking issues found\.?\s*$", re.I)


def is_lgtm_only(text: str) -> bool:
    trimmed = text.strip()
    return bool(trimmed) and "\n" not in trimmed and bool(LGTM_LINE.match(trimmed))


def ends_with_lgtm(text: str) -> bool:
    """True when the last non-empty line is LGTM (allows ### Seat started preamble)."""
    lines = [ln.strip() for ln in text.strip().splitlines() if ln.strip()]
    return bool(lines) and bool(LGTM_LINE.match(lines[-1]))


def extract_blocking_section(text: str) -> str | None:
    lines = text.split("\n")
    in_section = False
    body: list[str] = []
    for line in lines:
        if re.match(r"^## Blocking issues\s*$", line, re.I):
            in_section = True
            continue
        if in_section and re.match(r"^## ", line):
            break
        if in_section:
            body.append(line)
    if not in_section:
        return None
    return "\n".join(body).strip()


def review_has_blockers(text: str) -> bool:
    trimmed = text.strip()
    if not trimmed:
        return True
    if is_lgtm_only(trimmed):
        return False
    section = extract_blocking_section(text)
    if section is not None:
        # Empty-blocking spellings: None./(none), parenthetical (None.) from isolation, legacy (none).
        if re.match(r"^(?:\(None\.?\)|(?:None|\(none\))\.?)\s*$", section, re.I):
            return False
        # Empty / whitespace Blocking section = incomplete review → fail
        return True
    # No Blocking section: pass if the verdict line is LGTM (banner preamble OK)
    if ends_with_lgtm(trimmed):
        return False
    return True


def main() -> int:
    path = sys.argv[1] if len(sys.argv) > 1 else "review.md"
    text = open(path, encoding="utf-8").read()
    if review_has_blockers(text):
        section = extract_blocking_section(text)
        if section is None:
            print(
                "Review gate FAILED — blocking issues found: "
                "(no ## Blocking issues section and verdict is not LGTM)",
                file=sys.stderr,
            )
        elif not section.strip():
            print(
                "Review gate FAILED — blocking issues found: "
                "incomplete / empty Blocking section",
                file=sys.stderr,
            )
        else:
            print("Review gate FAILED — blocking issues found:", file=sys.stderr)
            print(section, file=sys.stderr)
        return 1
    print("Review gate: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
