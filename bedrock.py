"""
Chanakya AI - Agent 1
B1: Bedrock client wrapper.

Every LLM call in the project goes through here. One place to change
the model, one place to handle errors, one place to parse JSON safely.

Test it standalone:
    python bedrock.py
"""

import json
import re
import boto3
from botocore.exceptions import ClientError

REGION = "ap-south-1"
MODEL_ID = "global.anthropic.claude-sonnet-5"

_client = None


def get_client():
    global _client
    if _client is None:
        _client = boto3.client("bedrock-runtime", region_name=REGION)
    return _client


def ask(prompt, system=None, max_tokens=2000):
    """Send a prompt to Claude on Bedrock. Returns plain text."""
    kwargs = {
        "modelId": MODEL_ID,
        "messages": [{"role": "user", "content": [{"text": prompt}]}],
        "inferenceConfig": {"maxTokens": max_tokens},
    }
    if system:
        kwargs["system"] = [{"text": system}]

    try:
                
                resp = get_client().converse(**kwargs)
                blocks = resp["output"]["message"]["content"]
                parts = [b["text"] for b in blocks if "text" in b]
                if not parts:
                    raise RuntimeError(f"No text in response. Stop reason: {resp.get('stopReason')}")
                return "\n".join(parts)
    except ClientError as e:
        code = e.response.get("Error", {}).get("Code", "Unknown")
        raise RuntimeError(f"Bedrock call failed [{code}]: {e}") from e


def _strip_fences(text):
    """Models sometimes wrap JSON in ```json ... ``` despite instructions."""
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    return text.strip()


def ask_json(prompt, system=None, max_tokens=2000, retries=1):
    """Send a prompt and parse the reply as JSON.

    Returns (parsed_object, raw_text). Raises ValueError if unparseable
    after retries. NEVER let a malformed response crash the pipeline -
    callers should still wrap this in try/except.
    """
    guard = ("Respond with valid JSON only. No markdown, no code fences, "
             "no explanation before or after the JSON.")
    full_system = f"{system}\n\n{guard}" if system else guard

    last_raw = ""
    for attempt in range(retries + 1):
        raw = ask(prompt, system=full_system, max_tokens=max_tokens)
        last_raw = raw
        cleaned = _strip_fences(raw)
        try:
            return json.loads(cleaned), raw
        except json.JSONDecodeError:
            # try to salvage the outermost {...} or [...]
            m = re.search(r"[\{\[].*[\}\]]", cleaned, re.DOTALL)
            if m:
                try:
                    return json.loads(m.group(0)), raw
                except json.JSONDecodeError:
                    pass
            if attempt < retries:
                prompt = prompt + "\n\nYour previous reply was not valid JSON. Return JSON only."

    raise ValueError(f"Could not parse JSON. Raw response:\n{last_raw[:500]}")


if __name__ == "__main__":
    print(f"Model : {MODEL_ID}")
    print(f"Region: {REGION}\n")

    print("--- plain text test ---")
    print(ask("Reply with exactly one short sentence confirming you are working."))

    print("\n--- json test ---")
    obj, _ = ask_json(
        'Return a JSON object with keys "status" and "model_working" '
        '(boolean). Nothing else.'
    )
    print(obj)
    print("\nB1 PASSED - Bedrock is wired up.")