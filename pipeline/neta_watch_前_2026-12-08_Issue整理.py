# ネタ帳の見張り（2026-12-08）：毎日の research（research.yml）の中で、nihongi・okinu・spi の「選べる行」を数え、少なければ Issue で知らせる
#   python -X utf8 pipeline\neta_watch.py [--dry]
# ・数え方は各 pick_neta_*.py の選ぶ条件と同じ関数を使う（条件を写さない）：
#   nihongi＝pick_neta_nihongi.count_free()／okinu＝pick_neta_okinu.free_rows()／spi＝pick_neta_spi.count_free()
# ・目安（LOW）は、各チャンネルの補充が動く線より低くしてある。補充が動いているうちは知らせず、補充が追いつかなくなった時だけ知らせる
#   （nihongi は選ぶ時に claude -p で自分で足す。okinu は research.py が 01:17 に候補から足す。spi は自動の補充が無いので人が足す）
# ・知らせ方：notify.py の issue()。件名は「【ネタが少ない】<ch>」で固定（開いた Issue があれば1行足すだけ）。本文は「ch名・横／短の残り本数・やること」だけ
# ・何も書かない・claude を呼ばない。数えられなかったチャンネルは Issue「【止まりました】ネタ見張り」にして、ほかのチャンネルの数えは続ける
import argparse, os, sys, traceback

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from notify import issue, now  # noqa: E402

# 目安：残りがこの本数を切ったら知らせる。キーは数える種類（short＝短・long＝横）
LOW = {"nihongi": {"short": 3, "long": 2}, "okinu": {"short": 5, "long": 2}, "spi": {"long": 2}}
TODO = {"nihongi": "毎日の制作が選ぶ時に自分で足している。3日続いたら、Claude に「nihongi のネタ補充（ネタ補充.json・ネタ補充_横.json）を見て」と言う",
        "okinu": "毎日 01:17 の research が競合メモの候補から足している。3日続いたら、Claude に「okinu のネタ候補（ネタ候補.json）を見て」と言う",
        "spi": "自動の補充が無い。Claude に「spi のネタ帳（channels/spi/ネタ帳.json）に行を足して」と言う"}
NAME = {"short": "短", "long": "横"}


def counts():
    """{ch: {"short"|"long": 本数}}。数えられなかったチャンネルは {"error": 文}"""
    out = {}
    try:
        import pick_neta_nihongi as N
        c = N.count_free()
        out["nihongi"] = {"short": c["short"], "long": c["long"], "detail": c["detail"]}
    except Exception as e:  # noqa: BLE001
        out["nihongi"] = {"error": f"{type(e).__name__}: {e}"}
    try:
        import pick_neta_okinu as O
        out["okinu"] = {"short": len(O.free_rows("short")[0]), "long": len(O.free_rows("long")[0])}
    except Exception as e:  # noqa: BLE001
        out["okinu"] = {"error": f"{type(e).__name__}: {e}"}
    try:
        import pick_neta_spi as S
        out["spi"] = {"long": S.count_free()}
    except Exception as e:  # noqa: BLE001
        out["spi"] = {"error": f"{type(e).__name__}: {e}"}
    return out


def judge(cs):
    """(知らせる Issue の (件名, 本文) の一覧, 数えられなかったチャンネル)"""
    when = now().strftime("%m/%d %H:%M")
    todo, err = [], []
    for ch, c in cs.items():
        if "error" in c:
            err.append((ch, c["error"]))
            continue
        low = {k: n for k, n in ((k, c.get(k)) for k in LOW[ch]) if n is not None and n < LOW[ch][k]}
        if not low:
            continue
        have = "・".join(f"{NAME[k]}{c[k]}本" for k in LOW[ch])
        line = f"{when} {ch}：残り {have}（目安 {'・'.join(f'{NAME[k]}{LOW[ch][k]}本' for k in LOW[ch])} を切った：{'・'.join(NAME[k] for k in low)}）。やること：{TODO[ch]}"
        todo.append((f"【ネタが少ない】{ch}", line))
    return todo, err


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--dry", action="store_true", help="数えて画面に出すだけ（Issue を立てない）")
    a = a.parse_args()
    cs = counts()
    for ch, c in cs.items():
        print(f"{ch}：" + ("数えられませんでした " + c["error"] if "error" in c else " ・".join(f"{NAME[k]}{c[k]}本" for k in ("short", "long") if k in c)
                          + (f"（内訳 {c['detail']}）" if c.get("detail") else "")))
    todo, err = judge(cs)
    for title, line in todo:
        print("【知らせる】", title, line)
        if not a.dry:
            issue(title, line)
    for ch, e in err:
        print("【数えられない】", ch, e)
        if not a.dry:
            issue("【止まりました】ネタ見張り：数えられませんでした", f"{now():%m/%d %H:%M} {ch}：{e}")
    if not todo and not err:
        print("どのチャンネルも、残りは目安以上です")


if __name__ == "__main__":
    main()
