from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from opentelemetry import trace
from opentelemetry.trace import Span, Tracer

_TRACER_NAME = "aegis-voice.runtime"


def get_tracer() -> Tracer:
    return trace.get_tracer(_TRACER_NAME)


@contextmanager
def span_context(
    name: str,
    attributes: dict[str, str | int | float | bool] | None = None,
) -> Iterator[Span]:
    with get_tracer().start_as_current_span(name) as span:
        if attributes:
            for key, value in attributes.items():
                span.set_attribute(key, value)
        yield span


def safe_set_attr(span: Span, key: str, value: Any) -> None:
    if isinstance(value, (str, int, float, bool)):
        span.set_attribute(key, value)
