#!/usr/bin/env python3
"""Write usage.json from a cursor-agent stream-json log.

A missing meter is provenance unknown and usage null. This script never writes
a zero-dollar cost for a missing meter.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path


def append_streaming(buf: str, delta: str) -> str:
    if not delta:
        return buf
    if not buf or delta == buf:
        return delta if not buf else buf
    if delta.startswith(buf):
        return delta
    return buf + delta


def message_text(message: object) -> str:
    if isinstance(message, str):
        return message
    if not isinstance(message, dict):
        return ""
    content = message.get("content")
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for part in content:
            if isinstance(part, dict) and part.get("type") == "text" and isinstance(part.get("text"), str):
                parts.append(part["text"])
        return "".join(parts)
    return ""


def token_count(usage: dict, *keys: str) -> int:
    for key in keys:
        if key in usage and usage[key] is not None:
            try:
                value = int(usage[key])
            except (TypeError, ValueError):
                return 0
            return value if value > 0 else 0
    return 0


def usage_from_result(obj: dict) -> dict | None:
    raw = obj.get("usage")
    if not isinstance(raw, dict):
        return None
    tokens = {
        "inputTokens": token_count(raw, "inputTokens", "input_tokens", "input"),
        "outputTokens": token_count(raw, "outputTokens", "output_tokens", "output"),
        "cacheReadTokens": token_count(raw, "cacheReadTokens", "cache_read_tokens", "cacheRead"),
        "cacheWriteTokens": token_count(raw, "cacheWriteTokens", "cache_write_tokens", "cacheWrite"),
    }
    reasoning = token_count(raw, "reasoningTokens", "reasoning_tokens")
    if reasoning:
        tokens["reasoningTokens"] = reasoning
    if not any(tokens.values()):
        return None
    return tokens


def parse_stream(path: Path) -> tuple[str, dict | None, str | None]:
    assistant = ""
    result_text = ""
    usage = None
    model = None
    if not path.is_file():
        return "", None, None
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        trimmed = line.strip()
        if not trimmed.startswith("{"):
            continue
        try:
            obj = json.loads(trimmed)
        except json.JSONDecodeError:
            continue
        if not isinstance(obj, dict):
            continue
        if isinstance(obj.get("model"), str) and obj["model"].strip() and model is None:
            model = obj["model"].strip()
        kind = obj.get("type")
        if kind == "assistant":
            assistant = append_streaming(assistant, message_text(obj.get("message", obj)))
        elif kind == "result":
            usage = usage_from_result(obj)
            raw_result = obj.get("result")
            if isinstance(raw_result, str):
                result_text = raw_result
    text = assistant.strip() or result_text.strip()
    return text, usage, model


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--seat", required=True)
    parser.add_argument("--agent", required=True)
    parser.add_argument("--slug", default="")
    parser.add_argument("--ticket", default="")
    parser.add_argument("--model", default="")
    parser.add_argument("--stream", default="")
    parser.add_argument("--out", required=True)
    parser.add_argument("--text-out", default="")
    parser.add_argument("--reason", default="no stream-json meter")
    args = parser.parse_args()

    text = ""
    usage = None
    model = args.model or None
    if args.stream:
        text, usage, stream_model = parse_stream(Path(args.stream))
        if stream_model and not model:
            model = stream_model

    record = {
        "seat": args.seat,
        "agent": args.agent,
        "slug": args.slug or None,
        "ticket": args.ticket or None,
        "model": model,
        "recordedAt": datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
    }
    if usage is None:
        record["usage"] = None
        record["usd"] = None
        record["provenance"] = "unknown"
        record["reason"] = args.reason if not args.stream else "stream-json had no result.usage"
    else:
        record["usage"] = usage
        record["provenance"] = "reported"

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    if args.text_out:
        Path(args.text_out).write_text((text + "\n") if text else "", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
