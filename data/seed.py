"""Import only the reviewed competition archive. One transaction, no raw files in Git."""

import argparse
import asyncio
import json
import os
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection

from backend.app.config import Settings
from backend.app.tables import dishes, restaurants
from data.audit import SHA256, inspect


def archive_path() -> Path:
    return Path(
        os.getenv("TWIGGY_ARCHIVE", Path.home() / "Downloads" / "1797832421911-twiggy_genie_v1.zip")
    )


async def seed(db: AsyncConnection, tables: dict) -> dict:
    for table in (restaurants, dishes):
        records = tables[table.name]
        if table is dishes:
            records = [dict(row, price=row["price"] * 100) for row in records]
        statement = insert(table)
        # Leave the local availability switch alone on repeat imports.
        changes = {k: statement.excluded[k] for k in records[0] if k != "id"}
        upsert = statement.on_conflict_do_update(index_elements=["id"], set_=changes)
        for start in range(0, len(records), 500):
            await db.execute(upsert, records[start : start + 500])
    counts = {
        t.name: await db.scalar(select(func.count()).select_from(t)) for t in (restaurants, dishes)
    }
    counts["cities"] = await db.scalar(select(func.count(restaurants.c.city.distinct())))
    if counts != {"restaurants": 120, "dishes": 3000, "cities": 6}:
        raise ValueError(
            f"Unexpected database totals {counts}. Rolling back without deleting records."
        )
    attributes = [col for col in dishes.c if col.name not in {"id", "available"}]
    duplicates = (
        select(func.count())
        .select_from(dishes)
        .group_by(*attributes)
        .having(func.count() > 1)
        .subquery()
    )
    # Schema, field and ID validation are fail-fast in audit.inspect, before any writes.
    return {
        **counts,
        "source_sha256": SHA256,
        "invalid_rows": 0,
        "missing_fields": 0,
        "duplicate_ids": 0,
        "duplicate_attribute_groups_retained": await db.scalar(
            select(func.count()).select_from(duplicates)
        ),
        "spice_zero_retained": await db.scalar(
            select(func.count()).select_from(dishes).where(dishes.c.spice_level == 0)
        ),
        "transformations": [
            "whole rupees to paise",
            "preserved identifiers, canonical labels and arrays",
        ],
    }


async def main(path: Path):
    catalog = inspect(path)
    engine = Settings().engine()
    try:
        async with engine.begin() as db:
            result = await seed(db, catalog)
        print(json.dumps(result, indent=2))
    finally:
        await engine.dispose()


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("archive", type=Path, nargs="?", default=archive_path())
    asyncio.run(main(args.parse_args().archive))
