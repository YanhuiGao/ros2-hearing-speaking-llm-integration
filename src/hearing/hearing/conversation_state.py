"""Conversation state definitions."""

from enum import Enum


class ConversationState(str, Enum):
    INITIALIZING = "INITIALIZING"
    IDLE = "IDLE"
    LISTENING = "LISTENING"
    TRANSCRIBING = "TRANSCRIBING"
    THINKING = "THINKING"
    MOVING = "MOVING"
    SPEAKING = "SPEAKING"
    COOLDOWN = "COOLDOWN"
    ERROR = "ERROR"
    SHUTDOWN = "SHUTDOWN"
