"""Spans of a turn: one trace per run of the graph, a span for each node, the model calls inside.

`Game.run` opens the turn's span with `turn_span`; every node of the graph is wrapped in `traced`;
the chat model is wrapped in Pydantic AI's instrumentation without any content, and
`LLMClient.embed` opens its own span. The tracer of the turn travels in a context variable, so a
node and the model client find it without being handed it; outside a turn it does nothing.
`TurnAttributes` puts the playthrough and the node on every span, the model's spans included.

A node that pauses the graph (`interrupt`) ends its span with `harrow.paused`; it is no error.
"""

import functools
import inspect
from collections.abc import Callable, Coroutine, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import TYPE_CHECKING

from langgraph.errors import GraphBubbleUp
from opentelemetry.context import Context
from opentelemetry.sdk.trace import ReadableSpan, Span, SpanProcessor, TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor, SimpleSpanProcessor, SpanExporter
from opentelemetry.trace import NoOpTracer, Status, StatusCode, Tracer
from opentelemetry.trace import Span as CurrentSpan

from harrow.telemetry.store import NODE_ATTRIBUTE, THREAD_ATTRIBUTE

if TYPE_CHECKING:
    from pydantic_ai.models import Model

PAUSED_ATTRIBUTE = "harrow.paused"
"""On the span of a node that stopped the graph to ask the player."""

NO_TRACER = NoOpTracer()
TRACER: ContextVar[Tracer | None] = ContextVar("harrow_tracer", default=None)
THREAD: ContextVar[str | None] = ContextVar("harrow_thread", default=None)
NODE: ContextVar[str | None] = ContextVar("harrow_node", default=None)


class TurnAttributes(SpanProcessor):
    """Puts the playthrough and the graph node on every span started inside a turn."""

    # OpenTelemetry passes `parent_context` by name, so it keeps its name though unused.
    def on_start(self, span: Span, parent_context: Context | None = None) -> None:  # noqa: ARG002
        if (thread := THREAD.get()) is not None:
            span.set_attribute(THREAD_ATTRIBUTE, thread)
        if (node := NODE.get()) is not None:
            span.set_attribute(NODE_ATTRIBUTE, node)

    def on_end(self, span: ReadableSpan) -> None:
        """Nothing to add when a span ends."""


def tracer_provider(exporter: SpanExporter, *, batch: bool = True) -> TracerProvider:
    """Spans to `exporter`, from a background thread with `batch`, else as each one ends (for
    tests). Call `shutdown()` before the game exits, or the last spans are lost."""
    provider = TracerProvider()
    provider.add_span_processor(TurnAttributes())
    processor = BatchSpanProcessor(exporter) if batch else SimpleSpanProcessor(exporter)
    provider.add_span_processor(processor)
    return provider


def instrumented(model: Model, provider: TracerProvider) -> Model:
    """The model with a span for each request: model and tokens, never prompts or replies."""
    # Pydantic AI takes seconds to load, so only when there is a model.
    from pydantic_ai.models.instrumented import InstrumentationSettings, InstrumentedModel

    settings = InstrumentationSettings(
        tracer_provider=provider,
        include_content=False,
        include_binary_content=False,
        include_model_request_parameters=False,
        include_message_history=False,
    )
    return InstrumentedModel(model, settings)


@contextmanager
def turn_span(tracer: Tracer, thread_id: str) -> Iterator[CurrentSpan]:
    """The span of one run of the graph; the nodes and model calls inside it nest under it."""
    tracer_token = TRACER.set(tracer)
    thread_token = THREAD.set(thread_id)
    try:
        with tracer.start_as_current_span("turn") as span:
            yield span
    finally:
        THREAD.reset(thread_token)
        TRACER.reset(tracer_token)


@contextmanager
def node_span(name: str) -> Iterator[CurrentSpan]:
    """A span named after the node, current while the node runs; errors are recorded, a pause
    is marked."""
    token = NODE.set(name)
    try:
        with current_tracer().start_as_current_span(
            name, record_exception=False, set_status_on_exception=False
        ) as span:
            try:
                yield span
            except GraphBubbleUp:
                span.set_attribute(PAUSED_ATTRIBUTE, True)
                raise
            except Exception as exc:
                span.record_exception(exc)
                span.set_status(Status(StatusCode.ERROR, str(exc)))
                raise
    finally:
        NODE.reset(token)


def current_tracer() -> Tracer:
    """The tracer of the turn running now; outside a turn, one that records nothing."""
    return TRACER.get() or NO_TRACER


def traced[**P, R](node: Callable[P, R]) -> Callable[P, R]:
    """A sync graph node that runs in its own span. LangGraph reads the node's own signature
    through `functools.wraps`, so it passes the same arguments as before."""

    @functools.wraps(node)
    def run(*args: P.args, **kwargs: P.kwargs) -> R:
        with node_span(node.__name__):
            return node(*args, **kwargs)

    return run


def traced_async[**P, R](
    node: Callable[P, Coroutine[object, object, R]],
) -> Callable[P, Coroutine[object, object, R]]:
    """`traced` for an async graph node."""
    if not inspect.iscoroutinefunction(node):
        raise TypeError(f"{node.__name__} is not async: use traced")

    @functools.wraps(node)
    async def run(*args: P.args, **kwargs: P.kwargs) -> R:
        with node_span(node.__name__):
            return await node(*args, **kwargs)

    return run
