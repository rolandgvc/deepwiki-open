import logging
import os
from typing import Optional

from introspection_sdk import IntrospectionClient, IntrospectionSpanProcessor
from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.semconv.resource import ResourceAttributes

logger = logging.getLogger(__name__)

SERVICE_NAME = os.getenv("INTROSPECTION_SERVICE_NAME", "deepwiki-open")


def configure_tracing() -> trace.Tracer:
    token = os.getenv("INTROSPECTION_TOKEN")
    if not token:
        logger.info(
            "INTROSPECTION_TOKEN not set. Skipping Introspection span processor setup."
        )
        return trace.get_tracer("deepwiki.observability")

    resource = Resource.create({ResourceAttributes.SERVICE_NAME: SERVICE_NAME})
    provider = TracerProvider(resource=resource)
    provider.add_span_processor(IntrospectionSpanProcessor(token=token))
    trace.set_tracer_provider(provider)
    return trace.get_tracer("deepwiki.observability")


TRACER = configure_tracing()
CLIENT = IntrospectionClient(service_name=SERVICE_NAME)


def get_conversation_id(repo_url: str, repo_type: str, provider: str) -> str:
    return f"{repo_type}:{provider}:{repo_url}"


def apply_request_metadata(
    span: trace.Span,
    request: object,
    model_name: Optional[str] = None,
) -> None:
    repo_url = getattr(request, "repo_url", "unknown")
    repo_type = getattr(request, "type", "unknown")
    provider = getattr(request, "provider", "unknown")
    conversation_id = get_conversation_id(repo_url, repo_type, provider)

    span.set_attribute("gen_ai.conversation.id", conversation_id)
    span.set_attribute("gen_ai.system", provider)
    span.set_attribute("deepwiki.repo_url", repo_url)

    file_path = getattr(request, "filePath", None)
    if file_path:
        span.set_attribute("deepwiki.file_path", file_path)

    language = getattr(request, "language", None)
    if language:
        span.set_attribute("deepwiki.language", language)

    if model_name:
        span.set_attribute("gen_ai.request.model", model_name)
