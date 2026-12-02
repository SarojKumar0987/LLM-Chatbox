from collections.abc import Iterable
from enum import Enum
from typing import Any, Generic, TypeVar

import strawberry
from pydantic import BaseModel

from app.responses.exceptions import ValidationException

T = TypeVar("T")
MAX_PAGE_SIZE = 100


@strawberry.type
class Page(Generic[T]):  # noqa: UP046 - Strawberry generic type
    items: list[T]
    total: int
    offset: int
    limit: int

    @strawberry.field
    def has_more(self) -> bool:
        return self.offset + len(self.items) < self.total


@strawberry.type
class OperationResult:
    success: bool
    message: str


@strawberry.enum
class SortDirection(Enum):
    ASC = "asc"
    DESC = "desc"


def check_page(offset: int, limit: int, max_limit: int = MAX_PAGE_SIZE) -> None:
    if offset < 0 or not 1 <= limit <= max_limit:
        raise ValidationException(
            "Invalid pagination",
            [
                {
                    "field": "limit",
                    "message": f"Must be between 1 and {max_limit}",
                    "type": "value_error",
                },
                {
                    "field": "offset",
                    "message": "Must be 0 or more",
                    "type": "value_error",
                },
            ],
        )


def convert(gql_type: Any, obj: Any) -> Any:
    model: type[BaseModel] = gql_type._pydantic_type
    instance = obj if isinstance(obj, model) else model.model_validate(obj)
    return gql_type.from_pydantic(instance)


def convert_all(gql_type: Any, objs: Iterable[Any]) -> list[Any]:
    return [convert(gql_type, obj) for obj in objs]


def page(
    gql_type: Any, items: Iterable[Any], total: int, offset: int, limit: int
) -> Page[Any]:
    return Page(
        items=convert_all(gql_type, items), total=total, offset=offset, limit=limit
    )
