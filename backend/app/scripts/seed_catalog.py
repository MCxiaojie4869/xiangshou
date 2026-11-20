import argparse

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.database import SessionLocal, init_db
from app.models.drug_catalog import DrugCatalog
from app.scripts.catalog_data import CATALOG_ITEMS


def seed_catalog_data(db: Session | None = None, reset: bool = False) -> dict[str, int]:
    """Seed the 150-entry household OTC reference catalog into drug_catalog."""
    init_db()
    owns_session = db is None
    session = db or SessionLocal()

    inserted = 0
    skipped = 0

    try:
        if reset:
            session.execute(delete(DrugCatalog).where(DrugCatalog.source == "SEED"))
            session.flush()

        existing_names = set(session.scalars(select(DrugCatalog.name)).all())
        existing_barcodes = set(
            b for b in session.scalars(select(DrugCatalog.barcode)).all() if b is not None
        )

        for item in CATALOG_ITEMS:
            if item["name"] in existing_names or item["barcode"] in existing_barcodes:
                skipped += 1
                continue

            row = DrugCatalog(
                barcode=item["barcode"],
                approval_number=item["approval_number"],
                name=item["name"],
                aliases=item["aliases"],
                category=item["category"],
                target_group=item["target_group"],
                default_unit=item["default_unit"],
                default_open_shelf_days=item["default_open_shelf_days"],
                source="SEED",
            )
            session.add(row)
            existing_names.add(item["name"])
            existing_barcodes.add(item["barcode"])
            inserted += 1

        session.commit()
        total = len(session.scalars(select(DrugCatalog.id)).all())
        return {"inserted": inserted, "skipped": skipped, "total": total}
    finally:
        if owns_session:
            session.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed XiangShou Phase 3 drug_catalog data.")
    parser.add_argument(
        "--reset",
        action="store_true",
        help="Delete SEED entries and re-seed the standard 150-entry catalog.",
    )
    args = parser.parse_args()
    stats = seed_catalog_data(reset=args.reset)
    print(
        "=== 标准药品库（drug_catalog）初始化完成 ==="
        f" 新增={stats['inserted']} 条, 跳过={stats['skipped']} 条, 库内总计={stats['total']} 条"
    )


if __name__ == "__main__":
    main()
