# 横動画（長尺）は、同じチャンネルで同じ日に2本以上出さない（2026-10-29 本人「横動画は同じ日に2本以上は載せない」）
#   予約を入れる道具（upload_nihongi.py --long・reschedule_nihongi.py・upload_okinu.py・reschedule_okinu.py など）が、
#   予約の前に check(ch, at) を呼ぶ。同じ日（日本時間）に公開済みか予約中の横動画が既にあれば止まる
# ・2026-12-02：判定は day_slots.py に寄せた。記録だけを読んでいたので、もう片方の機械（クラウドか PC）が入れた予約が見えず、
#   nihongi の 12/03 20:00 に横が2本入った。今は記録・YouTube の実際の公開と予約・この実行で入れた予約の全部を数える
#   （YouTube のログインがあるのに読めない時は止まる）
# ・横かショートか（is_long。agent_run.py が使う）：記録の format → ファイル名（long_uploaded.json は横・shorts の付く物はショート）
#   → 作業フォルダの名前（S001_… はショート）
# ・job・psy は見張り（watch.py）が「明日の予約が無い日だけ1本」入れるので、もともと1日1本まで
import os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import day_slots

JST = day_slots.JST  # 外の道具（ClaudeBackup\tools\youtube\auto_long_pick_v*.py）が g.JST と g.is_long を使う


def is_long(path, h):
    if h.get("format"):
        return h["format"] == "long"
    base = os.path.basename(path)
    if base.startswith("long_"):
        return True
    if "shorts" in base:
        return False
    return not re.match(r"S\d", h.get("work") or "")


def check_vid(ch, vid, at):
    """予約を動かす時（reschedule_*.py）：動かす動画が横動画の時だけ、行き先の日を確かめる"""
    rows = day_slots.booked(ch)
    if any(v == vid and lg for _, lg, v, _ in rows):
        check(ch, at, skip_vid=vid, rows=rows)
    elif not any(v == vid for _, _, v, _ in rows):
        print(f"【メモ】{vid} が記録にも YouTube の公開・予約にも無いので、横動画の同じ日の確かめはしていません")


def check(ch, at, skip_vid=None, rows=None):
    day_slots.check_long_day(ch, at, skip_vid=skip_vid, rows=rows)
