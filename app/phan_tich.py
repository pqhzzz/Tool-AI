"""F5 usage aggregates for the lab staff dashboard."""
from collections import Counter
from datetime import date, datetime, time, timedelta, timezone

from fastapi import APIRouter, Depends

from . import db
from .auth import current_staff
from .db_ops import DataError

router = APIRouter(tags=["Báo cáo sử dụng"], dependencies=[Depends(current_staff)])
VIETNAM = timezone(timedelta(hours=7))


@router.get("/api/reports/usage")
def usage(day: date):
    return usage_report(day)


def usage_report(day, destination=None):
    if day < date(1, 2, 1):
        raise DataError(422, "Ngày không đủ cho kỳ báo cáo 30 ngày.")
    first = day - timedelta(days=29)
    opening = datetime.combine(day, time(8), VIETNAM).astimezone(timezone.utc)
    closing = opening + timedelta(hours=10)
    with db.connection() as conn:
        conn.execute("BEGIN")
        minutes = {row["id"]: 0 for row in conn.execute("SELECT id FROM rooms ORDER BY id")}
        for row in conn.execute(
            "SELECT room, start, end FROM bookings WHERE start < ? AND end > ?",
            (closing.isoformat(timespec="microseconds"), opening.isoformat(timespec="microseconds")),
        ):
            start = max(opening, datetime.fromisoformat(row["start"]))
            end = min(closing, datetime.fromisoformat(row["end"]))
            minutes[row["room"]] += (end - start).total_seconds() / 60
        devices = conn.execute("""
            SELECT a.id AS code, a.room, a.category, a.status,
                   COUNT(CASE WHEN l.borrowed BETWEEN ? AND ? THEN 1 END) AS loans,
                   COUNT(CASE WHEN l.id IS NOT NULL AND l.returned IS NULL THEN 1 END) AS active
            FROM assets a LEFT JOIN loans l ON l.asset = a.id
            GROUP BY a.id ORDER BY loans DESC, a.id
        """, (first.isoformat(), day.isoformat())).fetchall()

    # Compare demand per unit so larger rooms do not automatically rank higher.
    counts = Counter()
    demand = Counter()
    for asset in devices:
        if asset["status"] != "maintenance":
            key = (asset["category"], asset["room"])
            counts[key] += 1
            demand[key] += asset["loans"]
    best = {}
    for key in sorted(counts):
        category, room = key
        if destination and room != destination:
            continue
        rate = demand[key] / counts[key]
        if category not in best or rate > best[category][0]:
            best[category] = (rate, room)
    transfers = []
    for asset in sorted(devices, key=lambda item: (item["loans"], item["code"])):
        if asset["active"] or asset["status"] != "available" or asset["loans"] > 1:
            continue
        key = (asset["category"], asset["room"])
        if asset["category"] not in best:
            continue
        rate, target = best[asset["category"]]
        local = demand[key] / counts[key]
        if counts[key] > 1 and rate > local:
            transfers.append({"code": asset["code"], "category": asset["category"],
                              "room": asset["room"], "loans": asset["loans"], "target": target,
                              "local_rate": round(local, 3), "target_rate": round(rate, 3)})
    return {
        "day": day, "first": first, "asset_count": len(devices),
        "rooms": [{"code": code, "minutes": round(value, 2), "percent": round(value / 6, 1)}
                  for code, value in minutes.items()],
        "total_loans": sum(asset["loans"] for asset in devices),
        "borrowed_count": sum(asset["loans"] > 0 for asset in devices),
        "top": [{"code": a["code"], "name": a["category"], "loans": a["loans"]}
                for a in devices[:10] if a["loans"]],
        "transfer_count": len(transfers), "transfers": transfers[:10],
    }
