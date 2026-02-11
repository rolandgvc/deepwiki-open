import logging
import os
from contextlib import ExitStack, contextmanager
from typing import Mapping, Optional

from introspection_sdk import IntrospectionClient, IntrospectionSpanProcessor
from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.semconv.resource import ResourceAttributes

logger = logging.getLogger(__name__)

SERVICE_NAME = os.getenv("INTROSPECTION_SERVICE_NAME", "deepwiki-open")
_INTROSPECTION_TOKEN = os.getenv("INTROSPECTION_TOKEN")

_span_processor: Optional[IntrospectionSpanProcessor] = None

if _INTROSPECTION_TOKEN:
    resource = Resource.create({ResourceAttributes.SERVICE_NAME: SERVICE_NAME})
    tracer_provider = TracerProvider(resource=resource)
    _span_processor = IntrospectionSpanProcessor()
    tracer_provider.add_span_processor(_span_processor)
    trace.set_tracer_provider(tracer_provider)
else:
    logger.warning(
        "INTROSPECTION_TOKEN is not set; skipping Introspection trace export."
    )

tracer = trace.get_tracer("deepwiki-open")
introspection_client = IntrospectionClient(service_name=SERVICE_NAME)


@contextmanager
def introspection_context(headers: Mapping[str, str]):
    user_id = headers.get("x-user-id")
    conversation_id = headers.get("x-conversation-id")
    previous_response_id = headers.get("x-previous-response-id")

    with ExitStack() as stack:
        if user_id:
            stack.enter_context(introspection_client.set_user_id(user_id))
        if conversation_id:
            if previous_response_id:
                stack.enter_context(
                    introspection_client.set_conversation(
                        conversation_id, previous_response_id
                    )
                )
            else:
                stack.enter_context(
                    introspection_client.set_conversation(conversation_id)
                )
        yield


def set_span_attributes(span, provider: Optional[str], model: Optional[str]):
    if provider:
        span.set_attribute("gen_ai.system", provider)
    if model:
        span.set_attribute("gen_ai.request.model", model)


def shutdown_observability() -> None:
    if _span_processor:
        _span_processor.force_flush()
        _span_processor.shutdown()
    introspection_client.shutdown()

    logger.info("Introspection observability shutdown complete.")
