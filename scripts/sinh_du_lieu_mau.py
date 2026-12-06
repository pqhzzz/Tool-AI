"""Mẫu sinh dữ liệu mô phỏng TÁI LẬP ĐƯỢC. Sửa cho chủ đề của nhóm; ghi mô tả vào docs/data_card.md.

Nguyên tắc: cố định SEED; không dùng dữ liệu cá nhân thật; cài sẵn lỗi/ca bất thường có nhãn để kiểm thử.
"""
import csv
import random
from pathlib import Path

SEED = 2026
GOC = Path(__file__).resolve().parent.parent / "data"


def main():
    r = random.Random(SEED)
    GOC.mkdir(exist_ok=True)
    dong = []
    for i in range(1, 201):
        dong.append({"ma": f"BG{i:04d}", "nhom": r.choice(["A", "B", "C"]), "gia_tri": round(r.gauss(50, 10), 2),
                     "bat_thuong": 0})
    for i in r.sample(range(200), 10):           # cài 10 ca bất thường có nhãn
        dong[i]["gia_tri"] = round(dong[i]["gia_tri"] * 3, 2); dong[i]["bat_thuong"] = 1
    with open(GOC / "mau.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(dong[0])); w.writeheader(); w.writerows(dong)
    print(f"Đã sinh {len(dong)} dòng · {sum(d['bat_thuong'] for d in dong)} ca bất thường · SEED={SEED}")


if __name__ == "__main__":
    main()
