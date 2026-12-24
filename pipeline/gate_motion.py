# 完成動画の動き（カクつき）の関所。okinu 以外のチャンネル用（2026-12-24・指摘ナレッジ S118）
#   python -X utf8 pipeline/gate_motion.py <完成動画>
# ・測り方と線は gate_video_okinu.py と同じ（jerky を借りる）：5秒以上続けてカクつく所が2か所以上で NG（終了コード1）・1か所は注意
#   2026-12-24 に各 ch の完成動画17本で測った：nihongi・spi・shinshiten・urashiten・cutaway の14本と kakure 013・015 は 0 か所。
#   kakure 014 の11か所は全部、元のコマ数が少ない実写の動画素材（作り手が直せない）。kakure だけは check_konseki_v2.py が動画素材の所を外して数える
# ・結果は動画の隣の <動画名>_gate_motion.json。動画の大きさ・更新時刻と線が同じなら測り直さない（1080p で30〜80秒、1440p で1〜4分かかる）
# ・予約の道具は require(動画) を呼ぶ。結果が無ければその場で測り、NG なら止まる。抜け道のフラグは作らない
import json, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gate_video_okinu import jerky, probe, JERK_SEC, JERK_MIN  # noqa: E402


def measure(video):
    """5秒以上続けてカクつく所の [始まりの秒, 続く秒] の一覧。測れなかった時は None"""
    st = os.stat(video)
    key = [st.st_size, int(st.st_mtime), JERK_SEC, JERK_MIN]
    jp = os.path.splitext(video)[0] + "_gate_motion.json"
    try:
        j = json.load(open(jp, encoding="utf-8"))
        if j["key"] == key:
            return j["runs"]
    except (OSError, ValueError, KeyError, TypeError):
        pass
    runs = jerky(video, *probe(video))
    if runs is not None:
        json.dump({"動画": os.path.basename(video), "key": key, "runs": runs}, open(jp, "w", encoding="utf-8"), ensure_ascii=False)
    return runs


def words(runs):
    return "、".join(f"{a // 60}:{a % 60:02d} から{n}秒" for a, n in runs)


def judge(runs):
    """(NG の文, 注意の文)。無い方は None"""
    if runs is None:
        return "動きを測れませんでした（ffmpeg で動画を読めない）", None
    if len(runs) >= 2:
        return f"動きのカクつき：{JERK_SEC}秒以上続く所が {len(runs)} か所（{words(runs)}）。2か所以上は予約しない（指摘ナレッジ S118）", None
    return None, f"動きのカクつきが1か所（{words(runs)}）" if runs else None


def require(video):
    """予約の道具から呼ぶ。NG なら止まる"""
    ng, note = judge(measure(video))
    if ng:
        sys.exit("【止まりました】" + ng)
    if note:
        print("注意：" + note)


if __name__ == "__main__":
    ng, note = judge(measure(sys.argv[1]))
    print(ng or note or "動きのカクつき：0 か所（合格）")
    sys.exit(1 if ng else 0)
