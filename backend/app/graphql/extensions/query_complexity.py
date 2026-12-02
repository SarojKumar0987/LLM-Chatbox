"""Query limits, checked before execution: depth (GRAPHQL_MAX_DEPTH), aliases
(GRAPHQL_MAX_ALIASES), tokens (GRAPHQL_MAX_TOKENS) and an estimated cost
(GRAPHQL_MAX_COST). Batched requests (a JSON array of operations) are not accepted by the
router at all, so a client can't multiply these limits by batching.

Cost: each field costs 1; a field with a `limit`/`first` argument multiplies its subtree
by that limit (DEFAULT_LIST_SIZE when it's a variable), so wide nested list queries are
rejected up front.
"""

from collections.abc import Callable
from typing import Any

from graphql import GraphQLError, ValidationRule
from graphql.language import (
    FieldNode,
    FragmentDefinitionNode,
    FragmentSpreadNode,
    InlineFragmentNode,
    IntValueNode,
    OperationDefinitionNode,
)
from strawberry.extensions import (
    AddValidationRules,
    MaxAliasesLimiter,
    MaxTokensLimiter,
    QueryDepthLimiter,
    SchemaExtension,
)

from app.core.config import settings
from app.exceptions import messages as msg

DEFAULT_LIST_SIZE = 20
LIST_ARGUMENTS = ("limit", "first")


def query_cost_rule(max_cost: int) -> type[ValidationRule]:
    class QueryCostLimit(ValidationRule):
        def enter_operation_definition(
            self, node: OperationDefinitionNode, *_: Any
        ) -> None:
            fragments = {
                f.name.value: f
                for f in self.context.document.definitions
                if isinstance(f, FragmentDefinitionNode)
            }
            cost = selection_cost(node.selection_set, fragments, depth=0)
            if cost > max_cost:
                self.report_error(
                    GraphQLError(
                        f"{msg.QUERY_TOO_COMPLEX} (cost {cost}, maximum {max_cost})",
                        node,
                    )
                )

    return QueryCostLimit


def selection_cost(selection_set: Any, fragments: dict[str, Any], depth: int) -> int:
    if selection_set is None or depth > 50:
        return 0
    total = 0
    for selection in selection_set.selections:
        if isinstance(selection, FieldNode):
            multiplier = 1
            for argument in selection.arguments or ():
                if argument.name.value not in LIST_ARGUMENTS:
                    continue
                if isinstance(argument.value, IntValueNode):
                    multiplier = max(int(argument.value.value), 1)
                else:
                    multiplier = DEFAULT_LIST_SIZE
            children = selection_cost(selection.selection_set, fragments, depth + 1)
            total += 1 + multiplier * children
        elif isinstance(selection, InlineFragmentNode):
            total += selection_cost(selection.selection_set, fragments, depth + 1)
        elif isinstance(selection, FragmentSpreadNode):
            fragment = fragments.get(selection.name.value)
            if fragment is not None:
                total += selection_cost(fragment.selection_set, fragments, depth + 1)
    return total


def query_limit_extensions() -> list[Callable[[], SchemaExtension]]:
    cost_rule = query_cost_rule(settings.GRAPHQL_MAX_COST)
    return [
        lambda: QueryDepthLimiter(max_depth=settings.GRAPHQL_MAX_DEPTH),
        lambda: MaxAliasesLimiter(max_alias_count=settings.GRAPHQL_MAX_ALIASES),
        lambda: MaxTokensLimiter(max_token_count=settings.GRAPHQL_MAX_TOKENS),
        lambda: AddValidationRules([cost_rule]),
    ]
