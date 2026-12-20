"""Pull road miles per county from Caltrans road classification data.

There are about 780K road segments in the dataset. We don't need all
of them — just the totals per county broken out by road type. We download
the CSV and total them per county + road type (~350 rows).

Road types use the FHWA system: 1=Interstate, 2=Freeway/Expressway,
3=Principal Arterial, 4=Minor Arterial, 5=Major Collector,
6=Minor Collector, 7=Local.

The segment lengths are in meters (Web Mercator projection) so we
convert to miles. There's some distortion from the projection —
maybe 2-5% at California's latitude — but for comparing counties
it doesn't matter.

Source: https://data.ca.gov/dataset/public-road-functional-classification

Usage:
    python -m etl.load_road_miles
"""

import logging

from sqlalchemy import select

from app.database import EtlSessionLocal as SessionLocal  # write/DDL role
from app.models import County, RoadMile
from etl._utils import fetch_resource_csv, require_rows, track_etl_run

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)-8s %(name)s — %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger(__name__)

RESOURCE_ID = "5180390d-e323-4751-8ce9-939e62918233"

# The road segment lengths in the dataset are in meters because they use
# Web Mercator projection (EPSG:3857). We divide by this to get miles.
# There's some distortion from the projection — maybe 2-5% at California's
# latitude — but for comparing counties it's fine.
METERS_PER_MILE = 1609.344

def fetch_aggregated() -> list[dict]:
    """Download every road segment and total them per county + road type.

    CKAN's SQL endpoint used to do this GROUP BY for us, but the resource
    went CSV-only in late 2026 (datastore_search_sql now 409s), so we read
    the ~50 MB CSV and aggregate here. Same output shape as before.
    """
    totals: dict[tuple[str, str], list[float]] = {}
    for rec in fetch_resource_csv(RESOURCE_ID):
        county = (rec.get("County_label") or "").strip()
        f_system = (rec.get("F_System") or "").strip()
        if not county or not f_system:
            continue
        try:
            length = float(rec.get("Shape_Length") or 0)
        except ValueError:
            continue
        t = totals.setdefault((county, f_system), [0, 0.0])
        t[0] += 1
        t[1] += length
    return [
        {"County_label": c, "F_System": f, "segment_count": n, "total_miles": m / METERS_PER_MILE}
        for (c, f), (n, m) in sorted(totals.items())
    ]


@track_etl_run("road_miles")
def run():
    """Main ETL entry point."""
    db = SessionLocal()
    try:
        counties = db.execute(select(County.code, County.name)).all()
        name_to_code = {c.name.upper(): c.code for c in counties}
        logger.info("Loaded %d counties", len(name_to_code))

        records = fetch_aggregated()
        logger.info("Aggregated %d county/road-type rows", len(records))
        require_rows(records, "road_miles", "aggregated road-mile rows")

        inserted = 0
        updated = 0
        for rec in records:
            county_name = str(rec.get("County_label", "")).strip().upper()
            county_code = name_to_code.get(county_name)
            if county_code is None:
                continue

            try:
                f_system = int(rec["F_System"])
                segment_count = int(rec["segment_count"])
                total_miles = round(float(rec["total_miles"]), 2)
            except (ValueError, TypeError, KeyError):
                continue

            existing = db.query(RoadMile).filter_by(
                county_code=county_code,
                f_system=f_system,
            ).first()

            if existing:
                existing.segment_count = segment_count
                existing.total_miles = total_miles
                updated += 1
            else:
                db.add(RoadMile(
                    county_code=county_code,
                    f_system=f_system,
                    segment_count=segment_count,
                    total_miles=total_miles,
                ))
                inserted += 1

        db.commit()
        logger.info("Done. %d inserted, %d updated", inserted, updated)
    finally:
        db.close()


if __name__ == "__main__":
    run()
