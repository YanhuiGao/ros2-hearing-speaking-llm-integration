"""Semantic intent classification and validation."""

import json
import re
from dataclasses import dataclass


VALID_INTENTS = frozenset({
    "SAFETY_STOP",
    "MOTION",
    "CONVERSATION",
    "CLARIFICATION",
})

MOTION_COMMANDS = frozenset({
    "FORWARD",
    "BACKWARD",
    "LEFT",
    "RIGHT",
    "STOP",
})

VALID_COMMANDS = MOTION_COMMANDS | {"NONE"}

MAX_REASON_LENGTH = 500
MAX_RESPONSE_LENGTH = 500
MAX_JSON_LENGTH = 4096


@dataclass(frozen=True)
class SemanticIntent:
    """Validated semantic intent returned by the router."""

    intent: str
    command: str
    reason: str
    response: str


SAFETY_PATTERNS = (
    r"\bwatch out\b",
    r"\blook out\b",
    r"\bemergency stop\b",
    r"\bstop immediately\b",
    r"\b(?:do not|don't|dont|never)\s+"
    r"(?:move|go|turn|drive|continue|reverse)\b",
    r"\b(?:there is|there's|there are|i see)\s+"
    r"[^.!?]{0,80}\b"
    r"(?:rock|stone|obstacle|person|people|"
    r"child|wall|car|vehicle|animal|object|"
    r"stairs|cliff|hole)\b"
    r"[^.!?]{0,40}\b"
    r"(?:ahead|in front|in the way|"
    r"in your path)\b",
    r"\b(?:rock|stone|obstacle|person|people|"
    r"child|wall|car|vehicle|animal|object|"
    r"stairs|cliff|hole)\s+"
    r"(?:ahead|in front|in the way|"
    r"in your path)\b",
    r"\b(?:you are|you're)\s+"
    r"(?:going to|about to)\s+"
    r"(?:hit|crash|collide|fall)\b",
)


def detect_safety_stop(text: str):
    """Detect explicit safety-related speech."""

    normalized = " ".join(
        text.lower().replace("\u2019", "'").split()
    )

    for pattern in SAFETY_PATTERNS:
        if re.search(pattern, normalized):
            return SemanticIntent(
                intent="SAFETY_STOP",
                command="STOP",
                reason="Safety concern reported by user.",
                response="Stop! Safety concern reported.",
            )

    return None


def clarification_intent() -> SemanticIntent:
    """Return a safe fallback without requesting motion."""

    return SemanticIntent(
        intent="CLARIFICATION",
        command="NONE",
        reason="Intent could not be reliably determined.",
        response=(
            "I am not sure what you mean. "
            "Could you please clarify?"
        ),
    )


def parse_intent(raw: str) -> SemanticIntent:
    """Validate a structured LLM response."""

    if not isinstance(raw, str):
        raise ValueError("Invalid semantic response type")

    raw = raw.strip()

    if not raw or len(raw) > MAX_JSON_LENGTH:
        raise ValueError("Invalid semantic response length")

    data = json.loads(raw)

    if not isinstance(data, dict):
        raise ValueError("Expected a JSON object")

    required = {
        "intent",
        "command",
        "reason",
        "response",
    }

    if set(data) != required:
        raise ValueError("Invalid semantic response fields")

    if not all(
        isinstance(data[key], str)
        for key in required
    ):
        raise ValueError("Invalid semantic field types")

    intent = data["intent"].strip().upper()
    command = data["command"].strip().upper()
    reason = data["reason"].strip()
    response = data["response"].strip()

    if intent not in VALID_INTENTS:
        raise ValueError("Unsupported intent")

    if command not in VALID_COMMANDS:
        raise ValueError("Unsupported motion command")

    if not reason or len(reason) > MAX_REASON_LENGTH:
        raise ValueError("Invalid intent reason")

    if not response or len(response) > MAX_RESPONSE_LENGTH:
        raise ValueError("Invalid intent response")

    if intent == "SAFETY_STOP":
        if command != "STOP":
            raise ValueError("Safety intent requires STOP")

    elif intent == "MOTION":
        if command not in MOTION_COMMANDS:
            raise ValueError("Motion intent requires a command")

    elif command != "NONE":
        raise ValueError("Non-motion intent requires NONE")

    return SemanticIntent(
        intent=intent,
        command=command,
        reason=reason,
        response=response,
    )
