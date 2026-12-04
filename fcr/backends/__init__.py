from .base import Backend, Raw
from .cli import ClaudeBackend, CodexBackend
from .local import MLXBackend, MockBackend
from .opencode import OpenCodeBackend, OpenCodeHelperBackend

BACKENDS = {
    "opencode": OpenCodeBackend,
    "codex": CodexBackend,
    "claude": ClaudeBackend,
    "mlx": MLXBackend,
    "mock": MockBackend,
}


def make_backend(kind: str, model: str, timeout_s: float = 300, helper: bool = False,
                 args: list[str] | None = None) -> Backend:
    if helper and kind == "opencode":
        return OpenCodeHelperBackend(model, timeout_s, args)
    try:
        return BACKENDS[kind](model, timeout_s, args)
    except KeyError:
        raise SystemExit(f"unknown backend '{kind}'; choose from {sorted(BACKENDS)}") from None


__all__ = ["Backend", "Raw", "BACKENDS", "make_backend"]
