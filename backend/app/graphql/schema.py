"""The GraphQL schema: root types assembled from queries/, mutations/ and subscriptions/, plus
security limits (graphql/extensions/query_complexity.py), optional introspection restriction and error
formatting.

Root types are discovered: every class named *Query, *Mutation or *Subscription in those
packages is merged, so adding a feature means adding a module.
"""

import importlib
import pkgutil
from types import ModuleType
from typing import Any

import strawberry
from graphql import GraphQLError
from strawberry.extensions import DisableIntrospection
from strawberry.schema.schema import StrawberryGraphQLCoreExecutionContext
from strawberry.tools import merge_types

from app.core.config import settings
from app.graphql import mutations, queries, subscriptions
from app.graphql.error_formatter import ErrorFormatter, log_errors
from app.graphql.extensions.operation_metrics import OperationMetrics
from app.graphql.extensions.query_complexity import query_limit_extensions


class SerialExecutionContext(StrawberryGraphQLCoreExecutionContext):
    """Resolves the fields of each selection one after another (as GraphQL already does for
    mutations), so a request's database session is never used concurrently. List items still
    resolve concurrently, and nested fields of list items use DataLoaders (own sessions)."""

    def execute_fields(self, *args: Any, **kwargs: Any) -> Any:
        return self.execute_fields_serially(*args, **kwargs)


def _discover(package: ModuleType, suffix: str) -> tuple[type, ...]:
    found: list[type] = []
    for module_info in sorted(
        pkgutil.iter_modules(package.__path__), key=lambda m: m.name
    ):
        module = importlib.import_module(f"{package.__name__}.{module_info.name}")
        for name, value in vars(module).items():
            if (
                name.endswith(suffix)
                and isinstance(value, type)
                and value.__module__ == module.__name__
                and hasattr(value, "__strawberry_definition__")
            ):
                found.append(value)
    return tuple(found)


class AppSchema(strawberry.Schema):
    def process_errors(
        self, errors: list[GraphQLError], execution_context: Any = None
    ) -> None:
        log_errors(errors)


def build_schema() -> AppSchema:
    query_types = _discover(queries, "Query")
    mutation_types = _discover(mutations, "Mutation")
    subscription_types = _discover(subscriptions, "Subscription")
    extensions: list[Any] = [
        *query_limit_extensions(),
        ErrorFormatter,
        OperationMetrics,
    ]
    if not settings.GRAPHQL_INTROSPECTION:
        extensions.append(DisableIntrospection)
    return AppSchema(
        query=merge_types("Query", query_types),
        mutation=merge_types("Mutation", mutation_types) if mutation_types else None,
        subscription=merge_types("Subscription", subscription_types)
        if subscription_types
        else None,
        extensions=extensions,
        execution_context_class=SerialExecutionContext,
    )


schema = build_schema()
