# -*- coding: utf-8 -*-
"""从 macaumarksix API 拉取最新开奖，合并进 Mark_Six.csv（保持官方格式，倒序，新的在前）。"""
import csv
import io
import sys
import urllib.request

API = "https://history.macaumarksix.com/history/hkjc/y/{year}"
CSV_PATH = "Mark_Six.csv"

WAVE = {
    "red": 0, "blue": 0, "green": 0,
}


def fetch_year(year):
    url = API.format(year=year)
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        import json
        return json.loads(r.read().decode("utf-8"))["data"]


def main():
    # 读现有 CSV，拿到表头和已有期号集合
    with io.open(CSV_PATH, "r", encoding="utf-8-sig", newline="") as f:
        reader = list(csv.reader(f))
    header = reader[0]
    existing = {}
    for row in reader[1:]:
        if row and row[0].strip():
            existing[row[0].strip()] = row

    # 抓 2026 全年（API 一年一抓）
    raw = fetch_year(2026)
    new_rows = []
    for d in raw:
        expect = d["expect"]              # 2026136
        year = expect[:4]                 # 2026
        issue = str(int(expect[4:]))      # 136
        issue_fmt = f"{year[2:]}/{issue.zfill(3)}"   # 26/136
        nums = d["openCode"].split(",")   # 08,24,...,39
        main6 = nums[:6]
        special = nums[6]
        date = d["openTime"].split(" ")[0]

        # 只补现有 CSV 里没有的期
        if issue_fmt in existing:
            continue

        # 34 列对齐官方格式；后面奖金列留空
        row = [""] * len(header)
        row[0] = issue_fmt
        row[1] = date
        for i in range(6):
            row[2 + i] = str(int(main6[i]))
        row[8] = str(int(special))
        # [9] 上期出现号码、[10..18] 大小单双分区 —— 留空，算法不依赖
        new_rows.append(row)

    if not new_rows:
        print("没有需要新增的期号，CSV 已是最新。")
        print("现有最新期:", max(existing.keys()))
        return

    # 合并：新行（按期号倒序）+ 旧行
    all_rows = [header]
    new_rows.sort(key=lambda r: r[0], reverse=True)
    all_rows.extend(new_rows)
    all_rows.extend(reader[1:])

    with io.open(CSV_PATH, "w", encoding="utf-8-sig", newline="") as f:
        csv.writer(f).writerows(all_rows)

    print(f"新增 {len(new_rows)} 期：")
    for r in new_rows[:5]:
        print("  ", r[0], r[1], "正码", r[2:8], "特别", r[8])
    if len(new_rows) > 5:
        print("   ... 共", len(new_rows), "期")
    print("合并后最新期:", all_rows[1][0], "总行数:", len(all_rows) - 1)


if __name__ == "__main__":
    main()
