import os
from contextlib import contextmanager

from introspection_sdk import IntrospectionSpanProcessor
from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider

SERVICE_NAME = os.getenv("INTROSPECTION_SERVICE_NAME", "deepwiki-assistant")


def setup_tracing() -> None:
    provider = trace.get_tracer_provider()
    if isinstance(provider, TracerProvider):
        return

    resource = Resource.create({"service.name": SERVICE_NAME})
    tracer_provider = TracerProvider(resource=resource)
    tracer_provider.add_span_processor(
        IntrospectionSpanProcessor(service_name=SERVICE_NAME)
    )
    trace.set_tracer_provider(tracer_provider)


def get_tracer():
    setup_tracing()
    return trace.get_tracer(SERVICE_NAME)


@contextmanager
def llm_span(provider: str, model: str | None, operation: str = "chat.completion"):
    tracer = get_tracer()
    with tracer.start_as_current_span("ai.chat_completion") as span:
        span.set_attribute("gen_ai.system", provider)
        if model:
            span.set_attribute("gen_ai.request.model", model)
        span.set_attribute("gen_ai.operation", operation)
        yield span
