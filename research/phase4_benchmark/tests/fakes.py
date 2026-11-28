"""Shared fakes for offline benchmark tests (no model inference, no ffmpeg)."""
from research.phase4_benchmark.orchestrator import ModelClient


class FakeModel(ModelClient):
    """Returns scripted responses in order; records call count (for no-retry checks)."""

    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = 0
        self.last_messages = None

    def chat(self, messages, max_tokens):
        self.calls += 1
        self.last_messages = messages
        if not self.responses:
            return {"content": "", "finish_reason": "stop", "usage": {}}
        r = self.responses.pop(0)
        return r if isinstance(r, dict) else {"content": r, "finish_reason": "stop", "usage": {}}


class FakeInspect:
    """Records model-driven interval inspections; returns preset evidence ids."""

    def __init__(self, ids=(1, 2, 3)):
        self.calls = []
        self.ids = list(ids)

    def __call__(self, start, end, focus):
        self.calls.append((start, end, focus))
        return self.ids


class FakeControl:
    def __init__(self, destination="."):
        self.destination = destination

    def status(self, msg, frac=None):
        pass

    def gate(self, proc):
        pass