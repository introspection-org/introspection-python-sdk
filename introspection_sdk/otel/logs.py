"""OpenTelemetry-backed logs surface for the Introspection SDK.

:class:`IntrospectionLogs` is an independent surface (separate from
:class:`~introspection_sdk.IntrospectionClient`) that emits structured
log records over OTLP for the Introspection backend. It owns a
``LoggerProvider`` and exposes the ergonomic ``log_event`` / ``track`` /
``feedback`` / ``identify`` helpers, plus baggage context managers
(``set_baggage`` / ``set_agent`` / ``set_conversation`` /
``set_user_id`` / ``set_anonymous_id``).

Example::

    from introspection_sdk import IntrospectionLogs

    logs = IntrospectionLogs(token="intro_xxx", service_name="my-app")
    logs.identify("user_42", traits={"plan": "pro"})
    with logs.set_user_id("user_42"):
        logs.track("Button Clicked", {"button_id": "submit"})
        logs.feedback("thumbs_up", conversation_id="conv_456")
    logs.log_event("ark.feed.entry", {"entry_id": "e_1"}, event_id="fe:e_1")
    logs.shutdown()
"""

from __future__ import annotations

import uuid

__all__ = ["IntrospectionLogs"]

import json
import os
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Any

from opentelemetry import baggage, context
from opentelemetry._logs import SeverityNumber
from opentelemetry.exporter.otlp.proto.http._log_exporter import (
    OTLPLogExporter,
)
from opentelemetry.sdk._logs import LoggerProvider, LogRecordLimits
from opentelemetry.sdk._logs.export import BatchLogRecordProcessor
from opentelemetry.sdk.resources import Resource
from opentelemetry.semconv.resource import (
    ResourceAttributes,  # ty: ignore[deprecated]  # OpenTelemetry deprecated ResourceAttributes but new API not available yet
)

from introspection_sdk.otel._endpoint import otlp_endpoint
from introspection_sdk.otel.processors._batch import batch_processor_options
from introspection_sdk.otel.types import (
    DEFAULT_SERVICE_NAME,
    Attr,
    Baggage,
    EventIdentity,
    EventName,
    FeedbackProperties,
    LogEventSeverity,
    reserved_event_name_prefix,
)
from introspection_sdk.utils import logger
from introspection_sdk.version import USER_AGENT, VERSION

if TYPE_CHECKING:
    from opentelemetry.sdk._logs.export import LogRecordExporter


_SEVERITY_NUMBERS: dict[str, SeverityNumber] = {
    "DEBUG": SeverityNumber.DEBUG,
    "INFO": SeverityNumber.INFO,
    "WARN": SeverityNumber.WARN,
    "ERROR": SeverityNumber.ERROR,
}

_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)


@dataclass
class _GenAiContext:
    """Gen AI context extracted from baggage."""

    conversation_id: str | None = None
    previous_response_id: str | None = None
    agent_name: str | None = None
    agent_id: str | None = None


@dataclass
class _IdentityContext:
    """Identity context extracted from baggage."""

    user_id: str | None = None
    anonymous_id: str | None = None


class IntrospectionLogs:
    """OTLP logs surface for ``log_event`` / ``track`` / ``feedback`` /
    ``identify``.

    Independent of :class:`~introspection_sdk.IntrospectionClient` —
    construct one wherever you want to emit Introspection events.

    Example::

        logs = IntrospectionLogs(
            token="intro_xxx",
            service_name="my-app",
        )

        logs.track("Button Clicked", {"button_id": "submit"})
        logs.feedback("thumbs_up", conversation_id="conv_456")
        logs.identify("user_42", traits={"plan": "pro"})
        with logs.set_user_id("user_42"):
            logs.track("Page Viewed", {"path": "/pricing"})

        logs.shutdown()
    """

    def __init__(
        self,
        *,
        token: str | None = None,
        service_name: str | None = None,
        base_otel_url: str | None = None,
        additional_headers: dict[str, str] | None = None,
        flush_interval_ms: int | None = None,
        max_batch_size: int | None = None,
        max_queue_size: int | None = None,
        export_timeout_ms: int | None = None,
        log_exporter: LogRecordExporter | None = None,
    ) -> None:
        """Initialize the logs surface.

        Args:
            token: Authentication token
                (env: ``INTROSPECTION_TOKEN``). The backend resolves
                the project from the API key; there is no per-call
                project override.
            service_name: Service name for telemetry
                (env: ``INTROSPECTION_SERVICE_NAME``,
                default ``"introspection-client"``).
            base_otel_url: OTLP collector base URL
                (env: ``INTROSPECTION_BASE_OTEL_URL``,
                default ``"https://otel.introspection.dev"``).
            additional_headers: Extra HTTP headers added to OTLP
                requests.
            flush_interval_ms: OTLP batch flush interval. ``None`` uses the
                OpenTelemetry default.
            max_batch_size: OTLP max export batch size. ``None`` uses the
                OpenTelemetry default.
            max_queue_size: OTLP max queue size. ``None`` uses the
                OpenTelemetry default.
            export_timeout_ms: OTLP export timeout. ``None`` uses the
                OpenTelemetry default.
            log_exporter: Custom exporter — bypasses OTLP construction.
                Use for tests.
        """
        self._token = token or os.getenv("INTROSPECTION_TOKEN", "")
        self._service_name = service_name or os.getenv(
            "INTROSPECTION_SERVICE_NAME", DEFAULT_SERVICE_NAME
        )
        self._base_otel_url = base_otel_url or os.getenv(
            "INTROSPECTION_BASE_OTEL_URL",
            "https://otel.introspection.dev",
        )
        self._additional_headers = additional_headers
        self._flush_interval_ms = flush_interval_ms
        self._max_batch_size = max_batch_size
        self._max_queue_size = max_queue_size
        self._export_timeout_ms = export_timeout_ms

        if not self._token:
            logger.warning(
                "IntrospectionLogs: No token provided. "
                "Events will not be sent."
            )

        if log_exporter is not None:
            exporter: LogRecordExporter = log_exporter
        else:
            endpoint = otlp_endpoint(self._base_otel_url, "logs")

            logger.info(
                "IntrospectionLogs initialized: "
                f"service={self._service_name}, otlp={endpoint}"
            )

            headers: dict[str, str] = {
                "User-Agent": USER_AGENT,
                "Authorization": f"Bearer {self._token}",
            }
            if self._additional_headers:
                headers.update(self._additional_headers)

            exporter = OTLPLogExporter(
                endpoint=endpoint,
                headers=headers,
            )

        processor = BatchLogRecordProcessor(
            exporter,
            **batch_processor_options(
                max_queue_size=self._max_queue_size,
                max_batch_size=self._max_batch_size,
                flush_interval_ms=self._flush_interval_ms,
                export_timeout_ms=self._export_timeout_ms,
            ),
        )

        resource = Resource.create(
            {
                ResourceAttributes.SERVICE_NAME: self._service_name  # ty: ignore[deprecated]
            }
        )

        self._logger_provider = LoggerProvider(resource=resource)
        limits = LogRecordLimits()
        # ``max_log_record_attributes`` is missing from older OTel releases.
        self._max_attributes: int | None = getattr(
            limits, "max_log_record_attributes", limits.max_attributes
        )
        self._logger_provider.add_log_record_processor(processor)
        # The dist name, per the OTel convention that the scope names the
        # instrumentation library. Deliberately not language-tagged: the SDK
        # language already rides the resource as ``telemetry.sdk.language``
        # ("python" here), which is the semconv-designated place for it.
        self._otel_logger = self._logger_provider.get_logger(
            "introspection-sdk",
            VERSION,
        )

    # ------------------------------------------------------------------
    # Attribute builders
    # ------------------------------------------------------------------

    def _get_timestamp(self) -> int:
        return time.time_ns()

    def _build_attributes(
        self,
        event_name: str,
        *,
        properties: dict[str, Any] | None = None,
        traits: dict[str, Any] | None = None,
        conversation_id: str | None = None,
        previous_response_id: str | None = None,
        event_id: str | None = None,
        identity: EventIdentity | None = None,
    ) -> dict[str, Any]:
        # OTel caps a log record at ``OTEL_ATTRIBUTE_COUNT_LIMIT`` attributes
        # (128 by default). Which ones it drops depends on its version: the
        # oldest before 1.46, the newest from 1.46. Either could take
        # ``event.name`` and ``event.id``, leaving an exported record that
        # names no event, so the caller's values are cut to fit here instead.
        identity_attributes: dict[str, Any] = {}
        attributes: dict[str, Any] = {}

        for prefix, source in (
            (Attr.PROPERTIES_PREFIX, properties),
            (Attr.TRAITS_PREFIX, traits),
        ):
            if not source:
                continue
            for key, value in source.items():
                if value is None:
                    continue
                attributes[f"{prefix}{key}"] = _attribute_value(value)

        identity_ctx = self._get_identity_from_context()
        override = identity or EventIdentity()
        user_id = (
            override.user_id
            if override.user_id is not None
            else identity_ctx.user_id
        )
        anonymous_id = (
            override.anonymous_id
            if override.anonymous_id is not None
            else identity_ctx.anonymous_id
        )

        gen_ai_ctx = self._get_gen_ai_from_context()

        final_conversation_id = conversation_id or gen_ai_ctx.conversation_id
        final_previous_response_id = (
            previous_response_id or gen_ai_ctx.previous_response_id
        )

        if gen_ai_ctx.agent_id:
            identity_attributes[Attr.AGENT_ID] = gen_ai_ctx.agent_id
        if gen_ai_ctx.agent_name:
            identity_attributes[Attr.AGENT_NAME] = gen_ai_ctx.agent_name
        if final_previous_response_id:
            identity_attributes[Attr.PREVIOUS_RESPONSE_ID] = (
                final_previous_response_id
            )
        if final_conversation_id:
            identity_attributes[Attr.CONVERSATION_ID] = final_conversation_id
        if anonymous_id:
            identity_attributes[Attr.ANONYMOUS_ID] = anonymous_id
        if user_id:
            identity_attributes[Attr.USER_ID] = user_id

        identity_attributes[Attr.EVENT_ID] = event_id or _generate_message_id()
        identity_attributes[Attr.EVENT_NAME] = event_name

        if self._max_attributes is not None:
            room = max(self._max_attributes - len(identity_attributes), 0)
            if len(attributes) > room:
                logger.warning(
                    "Event %r has too many attributes: dropping %d of its "
                    "properties to stay within the limit of %d.",
                    event_name,
                    len(attributes) - room,
                    self._max_attributes,
                )
                attributes = dict(list(attributes.items())[:room])

        return {**attributes, **identity_attributes}

    def _get_gen_ai_from_context(self) -> _GenAiContext:
        conversation_id = baggage.get_baggage(Baggage.CONVERSATION_ID)
        previous_response_id = baggage.get_baggage(
            Baggage.PREVIOUS_RESPONSE_ID
        )
        agent_name = baggage.get_baggage(Baggage.AGENT_NAME)
        agent_id = baggage.get_baggage(Baggage.AGENT_ID)
        return _GenAiContext(
            conversation_id=(
                str(conversation_id) if conversation_id else None
            ),
            previous_response_id=(
                str(previous_response_id) if previous_response_id else None
            ),
            agent_name=str(agent_name) if agent_name else None,
            agent_id=str(agent_id) if agent_id else None,
        )

    def _get_identity_from_context(self) -> _IdentityContext:
        user_id = baggage.get_baggage(Baggage.USER_ID)
        anonymous_id = baggage.get_baggage(Baggage.ANONYMOUS_ID)
        return _IdentityContext(
            user_id=str(user_id) if user_id else None,
            anonymous_id=str(anonymous_id) if anonymous_id else None,
        )

    # ------------------------------------------------------------------
    # Baggage context managers
    # ------------------------------------------------------------------

    @contextmanager
    def set_baggage(self, **values: str) -> Iterator[None]:
        current_context = context.get_current()
        for key, value in values.items():
            if not isinstance(value, str):
                value = json.dumps(value) if value is not None else ""
            current_context = baggage.set_baggage(key, value, current_context)
        token = context.attach(current_context)
        try:
            yield
        finally:
            context.detach(token)

    @contextmanager
    def set_agent(
        self, agent_name: str, agent_id: str | None = None
    ) -> Iterator[None]:
        baggage_values: dict[str, str] = {Baggage.AGENT_NAME: agent_name}
        if agent_id:
            baggage_values[Baggage.AGENT_ID] = agent_id
        with self.set_baggage(**baggage_values):
            yield

    @contextmanager
    def set_conversation(
        self,
        conversation_id: str | None = None,
        previous_response_id: str | None = None,
    ) -> Iterator[None]:
        values: dict[str, str] = {}
        if conversation_id:
            values[Baggage.CONVERSATION_ID] = conversation_id
        if previous_response_id:
            values[Baggage.PREVIOUS_RESPONSE_ID] = previous_response_id
        with self.set_baggage(**values):
            yield

    @contextmanager
    def set_user_id(self, user_id: str) -> Iterator[None]:
        with self.set_baggage(**{Baggage.USER_ID: user_id}):
            yield

    @contextmanager
    def set_anonymous_id(self, anonymous_id: str) -> Iterator[None]:
        with self.set_baggage(**{Baggage.ANONYMOUS_ID: anonymous_id}):
            yield

    def get_anonymous_id(self) -> str | None:
        value = baggage.get_baggage(Baggage.ANONYMOUS_ID)
        return str(value) if value else None

    def get_user_id(self) -> str | None:
        value = baggage.get_baggage(Baggage.USER_ID)
        return str(value) if value else None

    # ------------------------------------------------------------------
    # Emit helpers
    # ------------------------------------------------------------------

    def _build_feedback_attributes(
        self,
        props: FeedbackProperties,
        conversation_id: str | None = None,
        previous_response_id: str | None = None,
        event_id: str | None = None,
    ) -> dict[str, Any]:
        return self._build_attributes(
            EventName.FEEDBACK,
            properties=props.to_dict(),
            conversation_id=conversation_id,
            previous_response_id=previous_response_id,
            event_id=event_id,
        )

    def log_event(
        self,
        name: str,
        attributes: dict[str, Any] | None = None,
        *,
        event_id: str | None = None,
        timestamp: datetime | int | float | None = None,
        identity: EventIdentity | None = None,
        severity: LogEventSeverity | None = None,
    ) -> None:
        """Log an app event under any custom name, e.g. ``"ark.feed.entry"``.

        ``attributes`` land under ``properties.*``, which is where the
        platform's ``introspection.track`` read projection finds them; read
        the events back with
        ``client.events.list(event_name="introspection.track")``. Identity
        and gen_ai context are taken from the active baggage unless
        ``identity`` overrides them.

        Args:
            name: The event name. Must be non-empty and outside the
                reserved namespaces
                (:data:`~introspection_sdk.otel.types.RESERVED_EVENT_NAME_PREFIXES`).
            attributes: Event attributes, stored as ``properties.<key>``.
                ``None`` values are dropped.
            event_id: Caller-supplied event id (auto-generated if omitted).
                Consumers dedupe on it, so derive it from something stable
                (e.g. ``f"feed-entry:{entry.id}"``) when delivery may repeat.
            timestamp: When the event happened, as a ``datetime`` or epoch
                milliseconds. A naive ``datetime`` is read as local time.
                Default: now.
            identity: Identity known at the call site. Each field set
                replaces the one scoped on the context; a ``None`` field
                still falls back to it.
            severity: ``"DEBUG"``, ``"INFO"``, ``"WARN"`` or ``"ERROR"``.
                Default: ``"INFO"``.

        Raises:
            ValueError: ``name`` is empty or reserved, or ``severity`` is
                not one of the four levels.
        """
        if not name:
            raise ValueError(
                "log_event: event name must be a non-empty string."
            )
        reserved = reserved_event_name_prefix(name)
        if reserved:
            raise ValueError(
                f'log_event: event name "{name}" is in the reserved '
                f'"{reserved}*" namespace, which belongs to the platform and '
                "OpenTelemetry. Use your own prefix, e.g. "
                f'"myapp.{name[len(reserved) :]}".'
            )
        resolved_severity = severity or "INFO"
        severity_number = _SEVERITY_NUMBERS.get(resolved_severity)
        if severity_number is None:
            raise ValueError(
                f"log_event: severity must be one of "
                f"{', '.join(_SEVERITY_NUMBERS)}; got {severity!r}."
            )
        self._otel_logger.emit(
            timestamp=(
                self._get_timestamp()
                if timestamp is None
                else _timestamp_ns(timestamp)
            ),
            context=context.get_current(),
            severity_number=severity_number,
            severity_text=resolved_severity,
            attributes=self._build_attributes(
                name,
                properties=attributes,
                event_id=event_id,
                identity=identity,
            ),
        )
        logger.debug(f"Logged event: {name}")

    def track(
        self,
        event_name: str,
        properties: dict[str, Any] | None = None,
        *,
        event_id: str | None = None,
    ) -> None:
        """Track an analytics event: a thin alias of :meth:`log_event`."""
        self.log_event(event_name, properties, event_id=event_id)

    def feedback(
        self,
        name: str,
        *,
        comments: str | None = None,
        conversation_id: str | None = None,
        previous_response_id: str | None = None,
        event_id: str | None = None,
        **extra: Any,
    ) -> None:
        props = FeedbackProperties(
            name=name,
            comments=comments,
            extra=extra,
        )
        attributes = self._build_feedback_attributes(
            props,
            conversation_id=conversation_id,
            previous_response_id=previous_response_id,
            event_id=event_id,
        )
        self._otel_logger.emit(
            timestamp=self._get_timestamp(),
            context=context.get_current(),
            severity_number=SeverityNumber.INFO,
            severity_text="INFO",
            attributes=attributes,
        )
        logger.debug(f"Feedback: {props.name}")

    def identify(
        self,
        user_id: str,
        traits: dict[str, Any] | None = None,
        anonymous_id: str | None = None,
        event_id: str | None = None,
    ) -> None:
        """Emit an ``identify`` event associating ``user_id`` with ``traits``.

        The identity lands on this event only. To scope it across several
        events, wrap them in :meth:`set_user_id`.

        This used to be a context manager, which made the bare call
        ``logs.identify("u1")`` -- the form every other Introspection SDK
        takes -- construct a generator and emit nothing at all.
        """
        baggage_values: dict[str, str] = {Baggage.USER_ID: user_id}
        if anonymous_id:
            baggage_values[Baggage.ANONYMOUS_ID] = anonymous_id

        # The identity attributes are read off the context, so the ids this
        # call is about have to be on it while the record is built.
        with self.set_baggage(**baggage_values):
            attributes = self._build_attributes(
                EventName.IDENTIFY, traits=traits, event_id=event_id
            )
            self._otel_logger.emit(
                timestamp=self._get_timestamp(),
                context=context.get_current(),
                severity_number=SeverityNumber.INFO,
                severity_text="INFO",
                attributes=attributes,
            )
        logger.debug(f"Identified: {user_id}")

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def flush(self, timeout_ms: int = 30000) -> bool:
        logger.info("Flushing IntrospectionLogs")
        return self._logger_provider.force_flush(timeout_ms)

    def shutdown(self) -> None:
        logger.info("Shutting down IntrospectionLogs")
        self._logger_provider.shutdown()


def _attribute_value(value: Any) -> Any:
    """Coerce a property/trait value into something OTLP can carry.

    A telemetry call must never abort the operation it is measuring, and a
    bare ``json.dumps`` did exactly that: a ``datetime``, ``set``, or
    ``bytes`` in a property dict raised ``TypeError`` out of ``track()``
    into the caller's business logic. Anything unserialisable falls back to
    ``repr`` -- a lossy attribute beats a crash.

    Encoded with compact separators. ``json.dumps`` pads with ``", "`` and
    ``": "`` by default, so the same list reached the collector as
    ``["a", "b"]`` from here and ``["a","b"]`` from the other SDKs -- one
    logical value, two byte sequences, which anything grouping or hashing on
    a property value sees as two distinct values.
    """
    if isinstance(value, str | int | float | bool):
        return value
    try:
        return json.dumps(value, separators=(",", ":"))
    except (TypeError, ValueError):
        return repr(value)


def _timestamp_ns(value: datetime | int | float) -> int:
    """A ``datetime`` or epoch milliseconds as epoch nanoseconds."""
    if isinstance(value, datetime):
        aware = value if value.tzinfo is not None else value.astimezone()
        return ((aware - _EPOCH) // timedelta(microseconds=1)) * 1000
    return round(value * 1_000_000)


def _generate_message_id() -> str:
    """Generate a unique event ID.

    Format: intro_event_<timestamp>-<random8>
    """
    timestamp = hex(int(time.time() * 1000))[2:]
    random_part = uuid.uuid4().hex[:8]
    return f"intro_event_{timestamp}-{random_part}"
