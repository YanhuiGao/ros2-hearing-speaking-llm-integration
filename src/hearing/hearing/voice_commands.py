"""Deterministic voice command recognition."""

import re


COMMAND_PHRASES = {
    "FORWARD": {
        "forward",
        "move forward",
        "go forward",
        "move straight",
        "go straight",
        "move ahead",
        "go ahead",
    },
    "BACKWARD": {
        "backward",
        "move backward",
        "move backwards",
        "go backward",
        "go backwards",
        "move back",
        "go back",
        "reverse",
    },
    "LEFT": {
        "turn left",
        "rotate left",
        "go left",
    },
    "RIGHT": {
        "turn right",
        "rotate right",
        "go right",
    },
    "STOP": {
        "stop",
        "stop moving",
        "stop the robot",
        "halt",
        "emergency stop",
        "freeze",
    },
}


def normalize_text(text):
    """Normalize recognized speech for exact matching."""
    text = text.lower().strip()
    text = re.sub(r"[.!?,;:]+$", "", text)
    text = re.sub(r"\s+", " ", text)

    text = re.sub(
        r"^(please|robot|hey robot)\s*,?\s+",
        "",
        text,
    )

    text = re.sub(
        r",?\s+please$",
        "",
        text,
    )

    return text.strip()


def parse_voice_command(text):
    """Return an allowed motion command or None."""
    normalized = normalize_text(text)

    for command, phrases in COMMAND_PHRASES.items():
        if normalized in phrases:
            return command

    return None
