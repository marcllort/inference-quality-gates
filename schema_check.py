"""Positive control for the schema path. Do not mix these observations into accuracy."""

from pathlib import Path
import argparse
import json
from evaluate import ask


def probe(port):
    body = dict(
        model="qwen4",
        messages=[
            dict(role="user", content="Write only the word SKIP. No punctuation.")
        ],
        temperature=0,
        seed=7,
        max_tokens=36,
    )
    responses = {}
    for mode in ("prompt", "schema"):
        if mode == "schema":
            body["response_format"] = dict(
                type="json_schema",
                json_schema={
                    "name": "check",
                    "strict": True,
                    "schema": {
                        "type": "object",
                        "properties": {"state": {"type": "string", "enum": ["ready"]}},
                        "required": ["state"],
                        "additionalProperties": False,
                    },
                },
            )
        responses[mode] = ask(body, port)
    if responses["prompt"]["raw"].strip() != "SKIP" or json.loads(
        responses["schema"]["raw"]
    ) != {"state": "ready"}:
        raise ValueError("schema check inconclusive")
    return responses


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--port", default=18641, type=int)
    args = p.parse_args()
    values = probe(args.port)
    with args.out.open("x") as f:
        print(json.dumps(values, indent=2), file=f)
