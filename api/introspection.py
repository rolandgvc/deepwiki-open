import atexit
import logging
import os
from contextlib import ExitStack, contextmanager
from typing import Iterator
from uuid import uuid4

from introspection_sdk import IntrospectionClient, IntrospectionSpanProcessor
from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider

logger = logging.getLogger(__name__)

SERVICE_NAME = os.getenv("INTROSPECTION_SERVICE_NAME", "deepwiki-api")
AGENT_NAME = "deepwiki-chat"

_client: IntrospectionClient | None = None
_initialized = False
_shutdown_registered = False


def initialize_introspection() -> None:
    global _client, _initialized, _shutdown_registered

    if _initialized:
        return

    _initialized = True
    token = os.getenv("INTROSPECTION_TOKEN")
    if not token:
        logger.info(
            "INTROSPECTION_TOKEN not set; skipping Introspection SDK initialization"
        )
        return

    provider = TracerProvider(
        resource=Resource.create({"service.name": SERVICE_NAME})
    )
    provider.add_span_processor(
        IntrospectionSpanProcessor(token=token, system_name=SERVICE_NAME)
    )
    trace.set_tracer_provider(provider)
    _client = IntrospectionClient(token=token, service_name=SERVICE_NAME)

    if not _shutdown_registered:
        atexit.register(shutdown_introspection)
        _shutdown_registered = True

    logger.info("Initialized Introspection SDK for %s", SERVICE_NAME)


def shutdown_introspection() -> None:
    provider = trace.get_tracer_provider()
    if hasattr(provider, "force_flush"):
        provider.force_flush()
    if hasattr(provider, "shutdown"):
        provider.shutdown()
    if _client is not None:
        _client.shutdown()


def get_tracer(name: str):
    return trace.get_tracer(name)


@contextmanager
def traced_conversation(
    conversation_id: str | None = None,
    agent_name: str = AGENT_NAME,
) -> Iterator[str]:
    current_conversation_id = conversation_id or str(uuid4())

    if _client is None:
        yield current_conversation_id
        return

    with ExitStack() as stack:
        stack.enter_context(_client.set_conversation(current_conversation_id))
        if agent_name:
            stack.enter_context(_client.set_agent(agent_name))
        yield current_conversation_id


def annotate_llm_span(
    span,
    *,
    provider_name: str,
    model_name: str | None,
    input_tokens: int,
    output_tokens: int | None = None,
    conversation_id: str | None = None,
) -> None:
    span.set_attribute("gen_ai.operation.name", "chat")
    span.set_attribute("gen_ai.provider.name", provider_name)
    span.set_attribute("gen_ai.usage.input_tokens", input_tokens)

    if model_name:
        span.set_attribute("gen_ai.request.model", model_name)
    if output_tokens is not None:
        span.set_attribute("gen_ai.usage.output_tokens", output_tokens)
    if conversation_id:
        span.set_attribute("gen_ai.conversation.id", conversation_id)
