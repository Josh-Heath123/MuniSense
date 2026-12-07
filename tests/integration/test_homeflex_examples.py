"""P4-14: the Homeflex examples bill identically from the database.

The test database is rebuilt from the committed files themselves (`data/`, read only), as
for the README example; Homeflex 4 and the VAT rate are then read back through the
repository as the application role, and every example is billed from those rows and from
the publication file: the two bills must be equal as JSON text, and both equal the hand
calculation (`support/homeflex.py`).
"""

from collections.abc import Iterator
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import pytest
from sqlalchemy import Connection, Engine

from munisense.domain.billing import calculate_bill, calculate_period
from munisense.domain.money import Money, VatTable
from munisense.domain.tariffs import TariffVersion
from munisense.persistence.loader import rebuild
from munisense.persistence.repository import tariff_version, vat_table
from munisense.provenance.publication import TariffPublication, VatRatePublication, load_bytes
from support.database import TestDatabase
from support.homeflex import (
    ACROSS_JUNE,
    ACROSS_JUNE_TOTALS,
    ACROSS_JUNE_USE,
    CASES,
    SUPPLIER,
    TARIFF,
    Case,
    buckets,
)

ROOT = Path(__file__).resolve().parents[2]
PUBLICATION = ROOT / "data" / "tariffs" / SUPPLIER / TARIFF / "2026-04-01.r1.json"
VAT_FILE = ROOT / "data" / "vat" / "south-africa" / "2018-04-01.r1.json"
# After the Homeflex records (published 2026-11-26 07:54Z); before them nothing is recorded.
NOW = datetime(2026, 12, 7, tzinfo=UTC)


@pytest.fixture(scope="module")
def loaded(test_database: TestDatabase) -> TestDatabase:
    rebuild(ROOT / "data", test_database.migration)
    return test_database


@pytest.fixture
def connection(loaded: TestDatabase, app_engine: Engine) -> Iterator[Connection]:
    with app_engine.connect() as c:
        yield c


def _from_file() -> tuple[TariffVersion, VatTable]:
    version = load_bytes(PUBLICATION.read_bytes(), TariffPublication).version
    rate = load_bytes(VAT_FILE.read_bytes(), VatRatePublication).version
    assert version is not None
    assert rate is not None
    return version, VatTable(rates=(rate,))


def _rand(value: str) -> Money:
    return Money(rand=Decimal(value))


@pytest.mark.parametrize("case", CASES, ids=[c.name for c in CASES])
def test_each_example_bills_identically_from_the_database(
    connection: Connection, case: Case
) -> None:
    file_version, file_vat = _from_file()
    recorded = tariff_version(connection, SUPPLIER, TARIFF, case.period.start, NOW)
    assert recorded.version.model_dump_json() == file_version.model_dump_json()
    database_vat = vat_table(connection, "south-africa", NOW)
    from_database = calculate_bill(recorded.version, case.period, case.profile(), database_vat)
    from_file = calculate_bill(file_version, case.period, case.profile(), file_vat)
    assert from_database.model_dump_json() == from_file.model_dump_json()
    assert [line.amount for line in from_database.lines] == [_rand(a) for a in case.lines]
    assert from_database.total == _rand(case.total)


def test_the_period_across_1_june_bills_identically_from_the_database(
    connection: Connection,
) -> None:
    file_version, file_vat = _from_file()
    recorded = tariff_version(connection, SUPPLIER, TARIFF, ACROSS_JUNE.start, NOW).version
    database_vat = vat_table(connection, "south-africa", NOW)
    usage = buckets(ACROSS_JUNE_USE)
    from_database = calculate_period([recorded], ACROSS_JUNE, usage, database_vat)
    from_file = calculate_period([file_version], ACROSS_JUNE, usage, file_vat)
    assert from_database.model_dump_json() == from_file.model_dump_json()
    assert (from_database.subtotal, from_database.vat, from_database.total) == tuple(
        _rand(v) for v in ACROSS_JUNE_TOTALS
    )
