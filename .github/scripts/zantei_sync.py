#!/usr/bin/env python3
"""稲山敬純 2027年暫定スケジュール：Googleカレンダー(iCal) → 2027zantei/data.json

Googleカレンダー「2027暫定」の「毎週の繰り返し予定」だけを、前期・後期の時間割に変換する。
1回だけの予定は時間割には反映しない。

  タイトルの先頭が「確定」 → 確定
  タイトルの先頭が「仮」   → 仮押さえ
  それ以外                 → 予定あり
  （【確定】(仮) などカッコ付きも可。タイトル本文は公開しない）
  「予定なし（空き時間）」に設定した予定・キャンセル済みの回は無視する。

使い方:
  ZANTEI_ICS_URL=<iCal形式の非公開URL> python3 zantei_sync.py
  python3 zantei_sync.py --ics test.ics          # ローカルのicsで試す
"""
import argparse
import datetime as dt
import json
import os
import re
import sys
import urllib.request
from pathlib import Path
from zoneinfo import ZoneInfo

import icalendar
import recurring_ical_events

JST = ZoneInfo("Asia/Tokyo")
DAY_START = dt.time(9, 0)
SLOT = dt.timedelta(minutes=30)
SLOTS = 19                      # 9:00〜18:30
WEEKDAYS = ["mon", "tue", "wed", "thu", "fri"]

# 期間はこの日付の範囲に入っている繰り返し予定を拾うためのもの（学校ごとの多少のずれは問題ない）
TERMS = [
    {"id": "zenki", "name": "前期", "period": "2027年4月〜9月", "start": "2027-04-01", "end": "2027-09-30"},
    {"id": "kouki", "name": "後期", "period": "2027年10月〜2028年3月", "start": "2027-10-01", "end": "2028-03-31"},
]

# 重なったときは数字の大きい方を表示する
FREE, TENTATIVE, BUSY, CONFIRMED = 0, 1, 2, 3
PREFIX = r"^\s*[【\[\(（〔]?\s*"
CONFIRMED_RE = re.compile(PREFIX + "確定")
TENTATIVE_RE = re.compile(PREFIX + "仮")

OUT = Path(__file__).resolve().parents[2] / "2027zantei" / "data.json"


def load_calendar(path):
    if path:
        data = Path(path).read_bytes()
    else:
        url = os.environ.get("ZANTEI_ICS_URL", "").strip()
        if not url:
            sys.exit("ZANTEI_ICS_URL が設定されていません")
        if not url.startswith("https://"):
            # 値そのものは出さず、形だけ示す
            sys.exit(f"ZANTEI_ICS_URL が https:// で始まっていません（{len(url)}文字・先頭 {url[:4]!r}）。"
                     "Googleカレンダーの「iCal 形式の非公開 URL」を表示してからコピーし直してください")
        req = urllib.request.Request(url, headers={"User-Agent": "zantei-sync"})
        with urllib.request.urlopen(req, timeout=60) as r:
            data = r.read()
    if b"BEGIN:VCALENDAR" not in data[:500]:
        sys.exit("iCal形式のデータではありません（URLを確認してください）")
    return icalendar.Calendar.from_ical(data)


def level_of(ev):
    summary = str(ev.get("SUMMARY", ""))
    if CONFIRMED_RE.match(summary):
        return CONFIRMED
    if TENTATIVE_RE.match(summary) or str(ev.get("STATUS", "")).upper() == "TENTATIVE":
        return TENTATIVE
    return BUSY


def to_jst(v):
    if isinstance(v, dt.datetime):
        return v.replace(tzinfo=JST) if v.tzinfo is None else v.astimezone(JST)
    return dt.datetime.combine(v, dt.time(0), JST)


def span(ev):
    """(開始, 終了, 終日か) をJSTで返す"""
    start = ev["DTSTART"].dt
    all_day = not isinstance(start, dt.datetime)
    if "DTEND" in ev:
        end = ev["DTEND"].dt
    elif "DURATION" in ev:
        end = start + ev["DURATION"].dt
    else:
        end = start + dt.timedelta(days=1) if all_day else start
    return to_jst(start), to_jst(end), all_day


def build(cal):
    # 繰り返し予定のUID（個別に変更された回も同じUIDを持つ）
    recurring = {str(c.get("UID")) for c in cal.walk("VEVENT") if "RRULE" in c}
    terms = []
    for t in TERMS:
        grid = {w: [FREE] * SLOTS for w in WEEKDAYS}
        t0 = dt.date.fromisoformat(t["start"])
        t1 = dt.date.fromisoformat(t["end"]) + dt.timedelta(days=1)
        for ev in recurring_ical_events.of(cal).between(t0, t1):
            if str(ev.get("UID")) not in recurring:
                continue
            if str(ev.get("STATUS", "")).upper() == "CANCELLED":
                continue
            if str(ev.get("TRANSP", "OPAQUE")).upper() == "TRANSPARENT":
                continue
            lv = level_of(ev)
            s, e, all_day = span(ev)
            day = s.date()
            while dt.datetime.combine(day, dt.time(0), JST) < e:
                if t0 <= day < t1 and day.weekday() < 5:
                    row = grid[WEEKDAYS[day.weekday()]]
                    base = dt.datetime.combine(day, DAY_START, JST)
                    for i in range(SLOTS):
                        a, b = base + SLOT * i, base + SLOT * (i + 1)
                        if all_day or (s < b and e > a):
                            row[i] = max(row[i], lv)
                day += dt.timedelta(days=1)
        terms.append({
            "id": t["id"], "name": t["name"], "period": t["period"],
            "slots": {w: "".join(map(str, grid[w])) for w in WEEKDAYS},
        })
    return terms


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ics", help="URLの代わりにローカルのicsファイルを読む")
    ap.add_argument("--out", default=str(OUT))
    a = ap.parse_args()

    terms = build(load_calendar(a.ics))
    out = Path(a.out)
    old = json.loads(out.read_text(encoding="utf-8")) if out.exists() else {}
    now = dt.datetime.now(JST)
    today = now.date()

    data = {
        "title": "稲山敬純 2027年暫定スケジュール",
        "day_start": "09:00", "slot_minutes": 30, "slots": SLOTS,
        "terms": terms,
        "updated": old.get("updated"),
        "checked": old.get("checked"),
    }
    if old.get("terms") != terms or not old.get("updated"):
        data["updated"] = now.isoformat(timespec="minutes")
    # 予定に変化がなくても週1回は日付を更新してコミットする
    # （リポジトリに60日動きがないとGitHubが定期実行を止めるため）
    if not old.get("checked") or (today - dt.date.fromisoformat(old["checked"])).days >= 7:
        data["checked"] = today.isoformat()

    if data == old:
        print("変更なし")
        return
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print("更新しました:", out)


if __name__ == "__main__":
    main()
