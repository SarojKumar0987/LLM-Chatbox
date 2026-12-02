"""Times each GraphQL operation (graphql_operation_duration_seconds), labelled by
operation type and its first root field. Field labels are checked against the schema, so
clients can't create new metric series with made-up names or operation names."""

import time
from collections.abc import Iterator

from graphql import FieldNode, OperationDefinitionNode
from strawberry.extensions import SchemaExtension

from app.core.metrics import GRAPHQL_DURATION

_root_fields: dict[str, frozenset[str]] = {}


def _known_fields(schema: object, operation: str) -> frozenset[str]:
    if operation not in _root_fields:
        core = getattr(schema, "_schema", None)
        root = core.get_root_type(_OPERATIONS[operation]) if core is not None else None
        _root_fields[operation] = (
            frozenset(root.fields) if root is not None else frozenset()
        )
    return _root_fields[operation]


def _first_root_field(document: object) -> str | None:
    for definition in getattr(document, "definitions", ()):
        if isinstance(definition, OperationDefinitionNode):
            for selection in definition.selection_set.selections:
                if isinstance(selection, FieldNode):
                    return selection.name.value
            return None
    return None


class OperationMetrics(SchemaExtension):
    def on_execute(self) -> Iterator[None]:
        start = time.perf_counter()
        yield
        context = self.execution_context
        operation = (
            context.operation_type.value if context.operation_type else "unknown"
        )
        field = _first_root_field(context.graphql_document) or "unknown"
        if operation not in _OPERATIONS or field not in _known_fields(
            context.schema, operation
        ):
            field = "unknown"
        GRAPHQL_DURATION.labels(operation, field).observe(time.perf_counter() - start)


def _operation_types() -> dict[str, object]:
    from graphql.language import OperationType

    return {
        "query": OperationType.QUERY,
        "mutation": OperationType.MUTATION,
        "subscription": OperationType.SUBSCRIPTION,
    }


_OPERATIONS = _operation_types()
