import pytest
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import configure_mappers
from sqlalchemy.schema import CreateIndex, CreateTable

from app.models import Base, Message
from app.models.enums import MessageRole

POSTGRES = postgresql.dialect()


def test_all_relationships_resolve():
    configure_mappers()


def test_expected_tables_exist():
    assert len(Base.metadata.tables) == 33
    assert "conversation_documents" in Base.metadata.tables
    assert "user_identities" in Base.metadata.tables
    assert {
        "usage_reservations",
        "payment_attempts",
        "refunds",
        "billing_profiles",
    } <= set(Base.metadata.tables)


@pytest.mark.parametrize("table", Base.metadata.sorted_tables, ids=lambda t: t.name)
def test_table_compiles_for_postgres(table):
    str(CreateTable(table).compile(dialect=POSTGRES))
    for index in table.indexes:
        str(CreateIndex(index).compile(dialect=POSTGRES))


def test_constraint_names_fit_postgres_limit():
    names = [
        str(item.name)
        for table in Base.metadata.tables.values()
        for item in [*table.constraints, *table.indexes]
        if item.name is not None
    ]
    too_long = [n for n in names if len(n) > 63]
    assert not too_long, f"Postgres truncates names over 63 chars: {too_long}"


def test_enum_columns_store_plain_strings():
    column_type = Message.__table__.c.role.type
    assert column_type.native_enum is False
    assert column_type.enums == [role.value for role in MessageRole]
