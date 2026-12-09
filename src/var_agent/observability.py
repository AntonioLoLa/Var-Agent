"""OpenTelemetry traces, metrics and logs.

Without `OTEL_EXPORTER_OTLP_ENDPOINT` nothing is exported, but spans still exist, so every log
line keeps its trace_id/span_id. LLM spans follow the GenAI semantic conventions.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from opentelemetry import metrics, trace
from opentelemetry._logs import set_logger_provider
from opentelemetry.exporter.otlp.proto.grpc._log_exporter import OTLPLogExporter
from opentelemetry.exporter.otlp.proto.grpc.metric_exporter import OTLPMetricExporter
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor
from opentelemetry.instrumentation.logging import LoggingInstrumentor
from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor
from opentelemetry.sdk._logs import LoggerProvider
from opentelemetry.sdk._logs.export import BatchLogRecordProcessor
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import MetricReader, PeriodicExportingMetricReader
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor

if TYPE_CHECKING:
    from fastapi import FastAPI
    from sqlalchemy import Engine

    from var_agent.config import Settings

LOG_FORMAT = (
    "%(asctime)s %(levelname)s %(name)s "
    "trace_id=%(otelTraceID)s span_id=%(otelSpanID)s %(message)s"
)

tracer = trace.get_tracer("var_agent")
meter = metrics.get_meter("var_agent")

decisions_counter = meter.create_counter(
    "var_agent.decisions", unit="{decision}", description="Decisions by outcome and category"
)
decision_duration = meter.create_histogram(
    "var_agent.decision.duration", unit="s", description="End-to-end agent run time"
)
critic_issues_counter = meter.create_counter(
    "var_agent.critic.issues", unit="{issue}", description="Critic issues by code"
)
token_usage = meter.create_histogram(
    "gen_ai.client.token.usage", unit="{token}", description="LLM tokens per call"
)
llm_duration = meter.create_histogram(
    "gen_ai.client.operation.duration", unit="s", description="LLM call duration"
)

logger = logging.getLogger(__name__)
_configured = False


def configure_observability(settings: Settings, service_name: str | None = None) -> None:
    """Set the global providers and auto-instrumentation. Idempotent: the first call wins."""
    global _configured
    if _configured:
        return
    _configured = True

    resource = Resource.create({"service.name": service_name or settings.otel_service_name})
    endpoint = settings.otel_exporter_otlp_endpoint
    tracer_provider = TracerProvider(resource=resource)
    logger_provider = LoggerProvider(resource=resource)
    readers: list[MetricReader] = []
    if endpoint:
        tracer_provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint=endpoint)))
        logger_provider.add_log_record_processor(
            BatchLogRecordProcessor(OTLPLogExporter(endpoint=endpoint))
        )
        readers.append(PeriodicExportingMetricReader(OTLPMetricExporter(endpoint=endpoint)))

    trace.set_tracer_provider(tracer_provider)
    metrics.set_meter_provider(MeterProvider(resource=resource, metric_readers=readers))
    set_logger_provider(logger_provider)
    _configure_logging(settings.log_level)

    HTTPXClientInstrumentor().instrument()

    if endpoint:
        logger.info("OpenTelemetry export enabled endpoint=%s", endpoint)
    else:
        logger.info("OpenTelemetry export disabled (OTEL_EXPORTER_OTLP_ENDPOINT is empty)")


def instrument_engine(engine: Engine) -> None:
    SQLAlchemyInstrumentor().instrument(engine=engine)


def instrument_fastapi(app: FastAPI) -> None:
    from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor

    # Healthchecks run every few seconds and would drown the real traces.
    FastAPIInstrumentor.instrument_app(app, excluded_urls="api/health")


def _configure_logging(level_name: str) -> None:
    level = logging.getLevelNamesMapping().get(level_name.upper(), logging.INFO)
    # Adds otelTraceID/otelSpanID to every record and, with an exporter, ships logs over OTLP.
    LoggingInstrumentor().instrument(inject_trace_context=True, set_logging_format=False)
    logging.basicConfig(level=level, format=LOG_FORMAT)
    logging.getLogger().setLevel(level)
