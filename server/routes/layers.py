from fastapi import APIRouter, Query
from ..db import pool

router = APIRouter()

LAYERS = {
    "flood_zone_3": {"table": "flood.flood_zone_3", "name_col": "zone_type"},
    "flood_zone_2": {"table": "flood.flood_zone_2", "name_col": "zone_type"},
    "flood_defences": {"table": "flood.flood_defences", "name_col": "asset_name"},
    "historic_floods": {"table": "flood.historic_floods", "name_col": "name"},
    "main_rivers": {"table": "flood.main_rivers", "name_col": "status"},
}


@router.get("/layers/{layer_name}")
def get_layer(
    layer_name: str,
    bbox: str = Query(None),
):
    if layer_name not in LAYERS:
        return {"type": "FeatureCollection", "features": []}

    cfg = LAYERS[layer_name]
    table = cfg["table"]
    name_col = cfg["name_col"]

    try:
        with pool.connection() as conn:
            with conn.cursor() as cur:
                if bbox:
                    w, s, e, n = [float(x) for x in bbox.split(",")]
                    cur.execute(
                        f"SELECT id, {name_col}, ST_AsGeoJSON(ST_SimplifyPreserveTopology(geom, 0.0002))::json "
                        f"FROM {table} "
                        f"WHERE ST_Intersects(geom, ST_MakeEnvelope(%s, %s, %s, %s, 4326)) "
                        f"LIMIT 500",
                        (w, s, e, n),
                    )
                else:
                    cur.execute(
                        f"SELECT id, {name_col}, ST_AsGeoJSON(geom)::json FROM {table} LIMIT 200"
                    )
                rows = cur.fetchall()
    except Exception as e:
        print(f"Layer query error: {e}")
        return {"type": "FeatureCollection", "features": [], "_error": str(e)[:200]}

    return {
        "type": "FeatureCollection",
        "features": [
            {"type": "Feature", "properties": {"id": r[0], "name": r[1]}, "geometry": r[2]}
            for r in rows
        ],
    }


@router.get("/risk/point")
def get_point_risk(lat: float = Query(...), lng: float = Query(...)):
    """Quick flood risk check for a clicked point."""
    results = {}
    try:
        with pool.connection() as conn:
            with conn.cursor() as cur:
                # Check flood zones
                for zone, label in [("flood_zone_3", "Zone 3 (High)"), ("flood_zone_2", "Zone 2 (Medium)")]:
                    cur.execute(
                        f"SELECT count(*) FROM flood.{zone} "
                        f"WHERE ST_Intersects(geom, ST_SetSRID(ST_MakePoint(%s, %s), 4326))",
                        (lng, lat),
                    )
                    if cur.fetchone()[0] > 0:
                        results["flood_zone"] = label
                        break
                if "flood_zone" not in results:
                    results["flood_zone"] = "Zone 1 (Low)"

                # Nearest defence
                cur.execute(
                    "SELECT asset_name, ROUND(ST_Distance(geom::geography, ST_SetSRID(ST_MakePoint(%s,%s),4326)::geography)::numeric) "
                    "FROM flood.flood_defences ORDER BY geom <-> ST_SetSRID(ST_MakePoint(%s,%s),4326) LIMIT 1",
                    (lng, lat, lng, lat),
                )
                row = cur.fetchone()
                if row:
                    results["nearest_defence"] = {"name": row[0], "distance_m": float(row[1])}

                # Historic floods nearby
                cur.execute(
                    "SELECT count(*) FROM flood.historic_floods "
                    "WHERE ST_DWithin(geom::geography, ST_SetSRID(ST_MakePoint(%s,%s),4326)::geography, 500)",
                    (lng, lat),
                )
                results["historic_floods_500m"] = cur.fetchone()[0]

    except Exception as e:
        print(f"Risk query error: {e}")
        results["error"] = str(e)[:200]

    # Risk level
    zone = results.get("flood_zone", "Zone 1 (Low)")
    if "Zone 3" in zone:
        results["risk_level"] = "High"
        results["risk_color"] = "#d32f2f"
        results["summary"] = "This location is in Flood Zone 3 (high probability). A Flood Risk Assessment is required for all development."
    elif "Zone 2" in zone:
        results["risk_level"] = "Medium"
        results["risk_color"] = "#f57c00"
        results["summary"] = "This location is in Flood Zone 2 (medium probability). The Sequential Test applies for new development."
    else:
        results["risk_level"] = "Low"
        results["risk_color"] = "#4caf50"
        results["summary"] = "This location is in Flood Zone 1 (low probability). Standard planning rules apply."

    return results
