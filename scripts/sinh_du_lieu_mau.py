"""Sinh dữ liệu CK10 mô phỏng; không chứa PII thật."""
import argparse
import csv
import random
from datetime import date, datetime, timedelta
from pathlib import Path
SEED = 2026
OUT = Path(__file__).resolve().parents[1] / 'out'

def save(data_dir, name, rows):
    with (data_dir / name).open('w', encoding='utf-8', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)

def write_runtime_snapshot(data_dir, tables):
    """Xuất riêng các cột nghiệp vụ được phép nạp vào hệ thống."""
    fields = {
        "rooms": "room_id capacity",
        "assets": "asset_id category room_id status owner_id",
        "bookings": "booking_id room_id start end user_id",
        "loans": "loan_id asset_id user_id borrowed due returned",
        "inventory_scans": "asset_id scanned_room",
    }
    data_dir.mkdir(parents=True, exist_ok=True)
    for table, columns in fields.items():
        rows = [{key: row[key] for key in columns.split()} for row in tables[table]]
        save(data_dir, f"{table}.csv", rows)


def main(data_dir=None, seed=SEED):
    data_dir = data_dir if data_dir is not None else OUT / f"seed-{seed}"
    r = random.Random(seed)
    data_dir.mkdir(parents=True, exist_ok=True)
    rooms = [dict(room_id=f'LAB{i:02}', capacity=30+i*5) for i in range(1,9)]
    assets = [dict(asset_id=f'TS{i:04}', category=r.choice(['Laptop','May do','Kinh hien vi','May chieu']), room_id=r.choice(rooms)['room_id'], status=r.choice(['available','available','maintenance']), owner_id=f'QL{(i-1)%8+1:02}') for i in range(1,1501)]
    bookings = []
    for day in range(112):
        d = date(2026,9,1)+timedelta(days=day)
        if d.weekday() >= 5: continue
        for room in rooms:
            for hour in (8,10,14,16):
                if r.random() < .35:
                    start = datetime.combine(d, datetime.min.time()).replace(hour=hour)
                    bookings.append(dict(booking_id=len(bookings)+1, room_id=room['room_id'], start=start.isoformat()+'+07:00', end=(start+timedelta(hours=2)).isoformat()+'+07:00', user_id=f'USER{r.randrange(1,101):03}'))
    loans=[]
    for i,a in enumerate(r.sample([a for a in assets if a['status']=='available'],300)):
        borrowed = date(2026,11,1)+timedelta(days=r.randrange(20))
        due = borrowed+timedelta(days=7)
        returned = '' if i < 20 else (borrowed+timedelta(days=r.randrange(1,8))).isoformat()
        loans.append(dict(loan_id=i+1, asset_id=a['asset_id'], user_id=f'USER{r.randrange(1,101):03}', borrowed=borrowed.isoformat(), due=due.isoformat(), returned=returned, planted_overdue=int(i<20)))
    scans=[]
    expected=[a for a in assets if a['room_id']=='LAB01']
    for a in expected[5:]: scans.append(dict(asset_id=a['asset_id'], scanned_room='LAB01', planted_error='none'))
    for a in [a for a in assets if a['room_id']!='LAB01'][:5]: scans.append(dict(asset_id=a['asset_id'], scanned_room='LAB01', planted_error='wrong_room'))
    truth=[dict(asset_id=a['asset_id'], discrepancy='missing') for a in expected[:5]]+[dict(asset_id=a['asset_id'], discrepancy='wrong_room') for a in scans if a['planted_error']=='wrong_room']
    for name,rows in [('rooms.csv',rooms),('assets.csv',assets),('bookings.csv',bookings),('loans.csv',loans),('inventory_scans.csv',scans),('inventory_truth.csv',truth)]: save(data_dir,name,rows)
    print(f'SEED={seed}: {len(assets)} assets; {len(rooms)} rooms; {len(bookings)} bookings; {len(loans)} loans; {len(truth)} planted inventory discrepancies')

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data-dir', type=Path)
    parser.add_argument('--seed', type=int, default=SEED)
    args = parser.parse_args()
    main(args.data_dir, args.seed)
