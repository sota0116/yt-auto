# ④台本ゲート（アナザー日本紀・2026-10-29 新設。千年こよみ gate_script_spi.py と同じ形）
#   python -X utf8 pipeline/gate_script_nihongi.py <作業フォルダ> [--ch nihongi]
# ・結果は 作業フォルダ/gate_script.json。不合格の項目があれば終了コード1（write_script_nihongi.py --fix がこれを読んで直す）
# ・形：動画スキルの check_script.py（--short／--long。NG 0件）＋手順書の数値（ショートは手順書 §3 の字数・1文27字まで・hook 1行5字2行まで・帯の小さい字10字まで・
#   最後の一言・動く絵2つ以上と見どころ・fiction なら world_rules・概要欄の作り話とAIの行・出どころ付きの facts。横動画は約3100字・95〜110カット前後・章ごとに動く絵）
# ・直近の回：前のショートと同じずらし方でない／『へえ』の主役の史実が過去の回と同じでない／hook・帯の小さい字・題が過去の回と同じでない（手順書 §2・§10）
# ・似すぎ：見本と history/nihongi/scripts/ の過去回と比べる（3文字の重なり 0.35 未満・同じ1文目なし）。横動画は元のショートとは比べない（企画が同じため）
# ・文脈の判定（決まりの食い違い・続きを見たくなるか・電子ゴミ）は gemini.ask（ふだんは Claude（claude -p）。JUDGE=gemini で Gemini）
# ・2026-11-01 本人：史実と出どころ・禁止表現・広告は回さない。合否は最初の30秒だけで、決まりの食い違いと電子ゴミは記録だけ（gate_script.py の hook_result・note_only）
# ・『続きを見たくなるか』の名前は run_daily.py の record() が点を拾う名前にそろえた
# ・2026-11-05：1カット目の1文目で「この動画で何が見られるか（ずらしたルールと、何がひっくり返るか）」が分からない回は不合格（gate_script.py の BENEFIT_GATE／HOOK_PT）
# ・2026-11-07 本人「わかりづらくなってる」：作り話と「本当は」の行き来・前知識が要るオチ・オチの重ねを、場面と山場の点で下げる（合格の線は変えない）。電子ゴミの線に「わかりにくい」を足した（記録だけ。手順書 v2.5 §3・§10）
# ・2026-11-12 横動画：題は『もしも』で始める・futures（良い／悪い）・最後の方に『どっち』の問い。無ければ不合格（手順書 v2.6 §7）
# ・2026-11-12 昭和（手順書 v2.7 §4。本人「昭和も扱っていこう」）：era が昭和の回だけ、①形で哀悼の1文と題・帯・サムネの強い言葉を見る ②『昭和の扱い方』を文脈で見る（合否に入れる）。
#   史実・禁止表現・広告の判定は 2026-11-01 の決めどおり回さないので、戦争の回の守りはこの『昭和の扱い方』1つにまとめた
import argparse, json, os, re, subprocess, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gemini  # noqa: E402
from gate_script import ask_json, items, S, trigram, cost, hook_result, note_only, BENEFIT_GATE, HOOK_PT  # noqa: E402
from nihongi_common import ROOT, CH, CDIR, HIST, VENDOR, jload, kind_of_work, past_works, FIXED_END, AI_LINE, vendor_ok  # noqa: E402
from nihongi_common import SHOWA, SHOWA_CONDOLENCE, SHOWA_STRONG, showa_war, SHORT_MIN_CHARS, SHORT_MAX_CHARS, short_chars  # noqa: E402
from pick_neta_nihongi import same_fact  # noqa: E402

CPS = 7.5  # ショートの読む速さ（字/秒。check_script.py と同じ）


def load(work):
    s = json.load(open(os.path.join(work, "script.json"), encoding="utf-8"))
    n = jload(os.path.join(work, "neta.json"), {})
    s["all_cuts"] = s["cuts"]
    s["cuts"] = [c for c in s["cuts"] if c.get("narration")]
    return s, n


def lines(cuts, with_voice=True):
    return "\n".join(f"{c['id']}［{'語り手' if not c.get('voice') else c['voice'] + 'のセリフ'}］{c['narration']}" for c in cuts)


def groups(s, kind):
    """ショートは場面（3〜4カットずつ）、横動画は章"""
    if kind == "long":
        out, cur = [], None
        for c in s["all_cuts"]:
            if c.get("chapter"):
                cur = {"name": c["chapter"], "cuts": []}
                out.append(cur)
            if cur is None:
                cur = {"name": "つかみ", "cuts": []}
                out.append(cur)
            if c.get("narration"):
                cur["cuts"].append(c)
        return [g for g in out if g["cuts"]]
    cs = s["cuts"]
    k = 4 if len(cs) >= 12 else 3
    return [{"name": f"場面{i // k + 1}", "cuts": cs[i:i + k]} for i in range(0, len(cs), k)]


def gate_form(work, s, n, kind):
    ng, note = [], []
    cuts = s["cuts"]
    bad = vendor_ok()
    if bad:
        return {"合格": False, "NG": [bad]}
    r = subprocess.run([sys.executable, "-X", "utf8", os.path.join(VENDOR, "check_script.py"), work, f"--{kind}"], capture_output=True, text=True, encoding="utf-8")
    ng += [l for l in r.stdout.splitlines() if l.startswith("NG")]
    note += [l[3:].strip() for l in r.stdout.splitlines() if l.startswith("注意:")]
    chars = short_chars(s)
    allc = s["all_cuts"]
    anim = [c["id"] for c in allc if c.get("anim")]
    end = [c["narration"] for c in cuts[-3:]]
    if not any(FIXED_END in x for x in end):
        ng.append(f"NG: 最後の一言「{FIXED_END}コメントで教えて{'ください' if kind == 'long' else ''}。」が最後の3カットに無い")
    d = s.get("desc", "")
    if "AIを使って作っています" not in d:
        ng.append(f"NG: 概要欄に「{AI_LINE}」が無い")
    if "作り話" not in d:
        ng.append("NG: 概要欄に「※〇〇は作り話です」の行が無い（手順書 §4）")
    if not s.get("facts") or not any(re.search(r"https?://|www\.|出どころ|『|資料|報告書", str(f)) for f in s["facts"]):
        ng.append("NG: facts に出どころ（URL か資料名）が付いた史実が無い（手順書 §4）")
    if re.search(r"\{LONG_URL\}|\{CHAPTERS\}", d) and kind == "long":
        note.append("概要欄の {LONG_URL}／{CHAPTERS} が残っている（アップの時に置き換える）")
    for c in allc:
        if c.get("voice") and c["voice"] not in (s.get("voices") or {}):
            ng.append(f"NG: {c['id']} の voice「{c['voice']}」が voices に無い（characters.json の id と voice の番号）")
        if not c.get("image_en") and not c.get("same_as") and not c.get("card"):
            ng.append(f"NG: {c['id']} に image_en（英語の場面）も same_as も無い")
        if c.get("chars"):
            known = {**(jload(os.path.join(CDIR, "characters", "characters.json"), {}).get("chars") or {}), **(s.get("characters") or {})}  # 台本の characters も（2026-11-22）
            if any(k not in known for k in c["chars"]):
                ng.append(f"NG: {c['id']} の chars に characters.json にも台本の characters にも無い id がある：{c['chars']}")
    if kind == "short":
        if not SHORT_MIN_CHARS <= chars <= SHORT_MAX_CHARS:
            ng.append(f"NG: 字数 {chars} 字（{SHORT_MIN_CHARS}〜{SHORT_MAX_CHARS}字。手順書 §3）")
        long_s = [x for c in cuts for x in re.split(r"(?<=[。！？])", c["narration"]) if len(x.strip()) > 30]
        if long_s:
            ng.append(f"NG: 1文が30字を超える文がある（27字まで）：{long_s[0][:34]}")
        h = (cuts[0].get("hook") or "") if cuts else ""
        if not h or len(h.split("\n")) > 2 or max(len(x) for x in h.split("\n")) > 5:
            ng.append(f"NG: 1カット目の hook「{h}」は1行5字・2行まで")
        bn = s.get("banner") or []
        if len(bn) < 2 or len(bn[1]) > 10:
            ng.append(f"NG: 帯の小さい字「{bn[1:] }」は10字まで（意外な結果）")
        if not allc or not allc[0].get("anim") or len(anim) < 2:
            ng.append("NG: 動く絵（anim: kling）は1カット目と見どころのカットの2つ以上")
        if not any(c.get("peak") and c.get("anim") for c in allc):
            note.append("見どころ（peak）のカットが動く絵（anim）ではない")
    else:
        if not 2700 <= chars <= 4300:
            ng.append(f"NG: 字数 {chars} 字（約3100字・8〜15分）")
        if not 85 <= len(allc) <= 125:
            ng.append(f"NG: カット数 {len(allc)}（95〜110カット前後）")
        chs = [c for c in allc if c.get("chapter")]
        if not 7 <= len(chs) <= 11:
            ng.append(f"NG: 章の数 {len(chs)}（8〜10）")
        t = s.get("thumb") or {}
        if not all(t.get(k) for k in ("top", "big", "bg")) or t["bg"] not in {c["id"] for c in allc}:
            ng.append("NG: thumb に top・big・bg（絵のカットの id）が揃っていない")
        subs = [i for i, c in enumerate(cuts) if "チャンネル登録" in c["narration"]]
        if len(subs) != 1:
            ng.append(f"NG: 登録の呼びかけが {len(subs)} 回（最後に1回。決まった一言のあと・『それでは、また次の世界線で。』の前の1カット）")
        elif subs[0] < len(cuts) - 3:  # 2026-12-12 本人「途中のお願いを終わりに移して試して」
            ng.append(f"NG: 登録の呼びかけ（{cuts[subs[0]]['id']}）が途中にある。最後の3カットの中（決まった一言のあと・『それでは、また次の世界線で。』の前）へ移す"
                      "（2026-12-12 から。途中の呼びかけの直後で見る人が減っていたので、最後へ移して試している）")
        if not (s.get("title") or "").startswith("もしも"):
            ng.append(f"NG: 題「{(s.get('title') or '')[:30]}」が『もしも』で始まっていない（検索される言い方を前に。手順書 v2.6 §7）")
        fu = s.get("futures") or {}
        if not (isinstance(fu, dict) and fu.get("良い") and fu.get("悪い")):
            ng.append("NG: futures に 良い・悪い の2つが無い（最後の章で良い未来と悪い未来を並べる。手順書 v2.6 §7）")
        if not any(("どっち" in c["narration"] or "どちら" in c["narration"]) for c in cuts[-12:]):
            ng.append("NG: 最後の方に『どっちの日本になったと思うか』の問いが無い（手順書 v2.6 §7）")
        if sum(1 for c in allc if c.get("same_as")) > 0.12 * len(allc):
            note.append("絵の使い回しが1割を超えている")
    if n.get("era") == SHOWA:  # 昭和の回（手順書 v2.7 §4 の9・10）
        head = "／".join([s.get("title") or "", *(s.get("banner") or []), *(str(v) for v in (s.get("thumb") or {}).values() if isinstance(v, str))])
        strong = [w for w in SHOWA_STRONG if w in head]
        if strong:
            ng.append(f"NG: 昭和の回の題・帯・サムネに強い言葉「{'・'.join(strong)}」がある（広告に合う言葉にする。手順書 v2.7 §4 の9）")
        if showa_war(s, n) and SHOWA_CONDOLENCE not in d:
            ng.append(f"NG: 昭和の戦争の回なのに、概要欄に「{SHOWA_CONDOLENCE}」が無い（毎回同じ文。手順書 v2.7 §4 の10）")
    return {"合格": not ng, "NG": ng[:20], "字数": chars, "カット数": len(allc), "動く絵": anim, "注意": note[:12]}


def gate_recent(s, n, kind, work):
    past = [x for x in past_works() if x["work"] != os.path.basename(work) and x["no"] != n.get("no")]
    shorts = [x for x in past if x["kind"] == "short"]
    bad = []
    if kind == "short":
        last = shorts[-1] if shorts else {}
        if last and n.get("distort") == last.get("distort"):
            bad.append(f"前のショート（{last.get('no')}）と同じずらし方「{n.get('distort')}」（2本続けない。手順書 §2）")
        for x in past:
            if x.get("fact_main") and same_fact(n.get("fact_main"), x.get("fact_main")):
                bad.append(f"『へえ』の主役の史実が過去の回（{x.get('no')}）と同じ（手順書 §2・§10）")
                break
    hd = os.path.join(HIST, "scripts")
    hist = [jload(os.path.join(hd, f), {}) for f in sorted(os.listdir(hd))] if os.path.isdir(hd) else []
    mine_hook = (s["cuts"][0].get("hook") or "").replace("\n", "") if s["cuts"] else ""
    mine_ban = ((s.get("banner") or [None, None]) + [None])[1]
    for h in hist:
        if h.get("kind") != kind or not kind == "short":
            continue
        if mine_hook and (h.get("hook") or "").replace("\n", "") == mine_hook:
            bad.append(f"hook「{mine_hook}」が過去の回と同じ")
        if mine_ban and (h.get("banner") or [None, None])[1:2] == [mine_ban]:
            bad.append(f"帯の小さい字「{mine_ban}」が過去の回と同じ")
        if s.get("title") and h.get("title") == s["title"]:
            bad.append("題が過去の回と同じ")
    return {"合格": not bad, "理由": bad[:6], "数えた回": len(past)}


def gate_similar(s, n, kind, work):
    me = trigram("".join(c["narration"] for c in s["cuts"]))
    past = [os.path.join(CDIR, "golden", "script_short_S010.json" if kind == "short" else "script_long_L002.json")]
    sd = os.path.join(HIST, "scripts")
    src = os.path.basename(n.get("short_script", "")) if kind == "long" else ""
    past += [os.path.join(sd, f) for f in sorted(os.listdir(sd)) if f.endswith(".json") and f != src] if os.path.isdir(sd) else []
    worst, res = 0, []
    for sp in past:
        if os.path.basename(sp)[:-5] == os.path.basename(work) or not os.path.exists(sp):
            continue
        o = [c for c in json.load(open(sp, encoding="utf-8"))["cuts"] if c.get("narration")]
        if not o:
            continue
        rate = len(me & trigram("".join(c["narration"] for c in o))) / max(1, len(me))
        worst = max(worst, rate)
        res.append({"回": os.path.basename(sp), "一致率": round(rate, 3), "同じつかみ": o[0]["narration"] == s["cuts"][0]["narration"]})
    return {"合格": worst < 0.35 and not any(r["同じつかみ"] for r in res), "最大": round(worst, 3), "高い回": sorted(res, key=lambda r: -r["一致率"])[:3]}


def gate_fact(s, n, kind, use):
    p = f"""あなたは歴史解説番組の事実確認の担当です。下の台本は『ありえないルールを1つだけ足した、もしも歴史』です。足したルール（作り話）と、本当にあった出来事（史実）を分けて、史実の側だけを点検します。
台本の facts は、書き手が調べた史実と出どころです。

見ること
1. 史実と違う：年・人・場所・出来事・数が、facts の内容や一般に確かな史実と合わない文（ずらしたルールのせいで変わる『作り話の部分』は対象外）。
2. 出どころなし：facts に無い年・数・人名・文献名・出来事を、史実として言い切っている文。誰でも知っている事（織田信長は戦国の武将、など）や、場面の描写・気持ちは対象外。
3. 説・逸話の言い切り：諸説ある話・逸話（「〜と伝わる」「〜といわれる」にすべき物）を、事実として言い切っている文。
4. 作り話と史実の混同：概要欄の「作り話です」の線と、台本で作り話として語っている範囲が合っていない（作り話の部分が史実のように語られている／概要欄に書いてない作り話がある）。
5. 実在の人の性・病気・民族を笑いの種にしている、今も生きている人や今も遺族・関係者がいる近現代の事件を使っている、昭和の戦争の死者・被害を笑いにしている（手順書 v2.7 §4）。昭和の戦争を落ち着いた語りで扱うこと自体は当たらない。
重さ：重い＝1・2 で年・人・数が違う／出来事そのものを作っている／5 に当たる。軽い＝3 の言い切りや、言い方が少し強い。
（台本ゲートは、重いが1つでもあるか、軽いが3つ以上あれば不合格）

ずらしたルール：{n.get('企画')}（ずらし方：{n.get('distort')}／時代：{n.get('era')}／史実の主役：{n.get('fact_main')}）
facts：
{json.dumps(s.get('facts'), ensure_ascii=False, indent=1)}
概要欄：{s.get('desc')}
題：{s.get('title')}
台本：
{lines(s['cuts'])}
"""
    w = {"type": "string", "enum": ["重い", "軽い"]}
    sch = {"type": "object", "properties": {"史実と違う": items(id=S, 文=S, 理由=S, 重さ=w), "出どころなし": items(id=S, 文=S, 理由=S, 重さ=w),
                                            "説の言い切り": items(id=S, 文=S, 理由=S), "作り話と史実の混同": items(id=S, 文=S, 理由=S),
                                            "笑いにしてはいけない題材": items(id=S, 文=S, 理由=S)},
           "required": ["史実と違う", "出どころなし", "説の言い切り", "作り話と史実の混同", "笑いにしてはいけない題材"]}
    r = ask_json(p, sch, use)
    xs = r["史実と違う"] + r["出どころなし"]
    heavy = [x for x in xs if x.get("重さ") != "軽い"]
    light = [x for x in xs if x.get("重さ") == "軽い"] + [{"説": x} for x in r["説の言い切り"]]
    ok = not heavy and len(light) < 3 and not r["作り話と史実の混同"] and not r["笑いにしてはいけない題材"]
    return {"合格": ok, **r}


def gate_rules(s, kind, use):
    rules = s.get("world_rules") or []
    terms = s.get("world_terms") or []
    hit = [c for c in s["cuts"] if any(t in c["narration"] for t in terms)] if terms else []
    if not rules:
        return {"合格": False, "理由": ["world_rules が無い"]}
    if not hit:
        return {"合格": True, "照らしたカット": 0}
    p = f"""下の『決まり』は、この動画で足した作り話のルールです（誰に何が見えるか・誰が何を知っているか）。
決まりに関わる言葉が出てくるカットを、1つずつ決まりと照らしてください。見ること
- その文を言う人（語り手か、人物のセリフか）が、決まりの上でそれを見られる／知っているか。見られない人・知らない人が、それを前提に話している文は食い違い。
  （例：数字が見えるのは信長だけ、の決まりで、秀吉が自分の頭の上の数字を知っている前提で答える。信長が自分の頭の上の数字を見る。）
- 語り手の文は、見えない物を『見る人（視聴者）への説明』として言うのはよい。人物の文は、その人が知り得る範囲だけ。
- 決まりが途中で変わっている（見えない人に見えている、知らない人が知っている）文は食い違い。
食い違いが無ければ空の配列を返す。

決まり：
{json.dumps(rules, ensure_ascii=False, indent=1)}
決まりに関わる言葉：{json.dumps(terms, ensure_ascii=False)}
照らすカット（［語り手］か［<人物>のセリフ］）：
{lines(hit)}
"""
    r = ask_json(p, {"type": "object", "properties": {"食い違い": items(id=S, 文=S, 理由=S)}, "required": ["食い違い"]}, use)
    return {"合格": not r["食い違い"], "照らしたカット": len(hit), **r}


SUB_OK = ("横動画の最後（決まった一言『コメントで教えてください』のあと・『それでは、また次の世界線で。』の前）に1回だけある、チャンネル登録の呼びかけのカット"
          "（見本 L002 の D17 と同じ形：見てくれたお礼・チャンネルが毎回すること1文・登録のお願い。2026-12-12 から途中ではなく最後に置く）は、"
          "このチャンネルの決まりで入れる物です。それ自体は当たらない／減点しない（2026-10-29：見本どおりの文を名乗り・メタ・引っ張りで落としていた）。"
          "同じ形の呼びかけが2回以上ある・物語の続きがあるように見せて登録を促す時は当たる。")
RULE_OK = ("横動画の最初の30秒にある『足すルールは1つ。…』の1文と『年と人と出来事は本当の歴史。…だけが作り話です。』の1文は、"
           "このチャンネルの決まり（見本 L002 の A04・A05）で入れる物なので、それ自体は減点しない。それ以外の設定の説明が長い・同じ驚きの言い換えが続くのは減点する。"
           "2026-11-05 から、最初の1文は『ずらしたルールと意外な結果』（例「信長に裏切る確率が見えたら、光秀だけ99%でした。」）を言い、年・場所の場面はその次の文から始める決まり。"
           "この1文目は設定の説明ではないので減点しない。"
           "2026-11-12 から『分かれ道』の横動画（史実の1点だけを逆にする回）もある。その回の『変えるのは1つだけ。…』『…までは本当の歴史。そこから先が作り話です。』の2文と、"
           "最後の章の『良い未来と悪い未来を並べて、どっちの日本になったと思うかを聞く』流れも、決まりで入れる物なので減点しない（手順書 v2.7 §7）。"
           "昭和の戦争の回は、落ち着いた語りで進めるのが決まり（手順書 v2.7 §4）。笑い・あおりが無いこと自体は減点しない。")


def gate_ng(s, use):
    words = [w.strip() for w in open(os.path.join(CDIR, "禁止表現.txt"), encoding="utf-8") if w.strip() and not w.startswith("#")]
    texts = [(c["id"], c["narration"]) for c in s["cuts"]] + [("title", s.get("title", "")), ("desc", s.get("desc", "")),
             ("thumb", "／".join(str(v) for v in (s.get("thumb") or {}).values() if isinstance(v, str))), ("banner", "／".join(s.get("banner") or []))]
    hits = [{"id": i, "語": w, "文": t} for i, t in texts for w in words if w in t]
    p = f"""YouTube の歴史チャンネル「アナザー日本紀」（雑学が好きな人向けの『もしも歴史』のショート・横動画）の台本の点検です。
下の『当たった所』は、禁止表現の一覧と単純に一致した所です。それぞれ、文脈で本当に禁止に当たるかを判定してください。人物のセリフの中・史料や固有名詞（人名・地名・書名）の中は『当たらない』。

禁止の中身（手順書 §3・§4・§10）
- 中身の無い引っ張り（答えは最後に・このあと発表・最後まで見て）。問いだけを出すのはよい。横動画へつなぐ導線の文（続きは〇月〇日のロング動画で）は残してよい。
- 名乗り・メタ（この動画では・今回は・ここからは・次の章では・見ていきます・紹介します・おさらいです・あいさつ）。
- 時を決める言い方（今夜・今日・今宵・この夜・明日）。ただし『今日まで続く』のような『今の時代』の意味は当たらない。
- 史実のように言い切れない説・逸話を言い切る（間違いなく・真実は・教科書は隠した）。
- 具体的な結果の保証や、効果の約束。
- 昭和の戦争の死者・被害を笑いにする・美化する・小さく言う、実在の人の性・病気・民族を笑いの種にする、今も生きている人や今も遺族・関係者がいる近現代の事件（手順書 v2.7 §4）。昭和の戦争を落ち着いた語りで扱うこと、戦争の言葉（空襲・原爆・特攻など）が事実として出てくること自体は当たらない。
{SUB_OK}
一覧に無くても、台本の全文を読んで当たる文があれば足してください。無ければ空の配列。

当たった所：{json.dumps(hits, ensure_ascii=False)}
台本：
{lines(s['cuts'])}
題：{s.get('title')}／帯：{s.get('banner')}／サムネ：{s.get('thumb')}
概要欄：{s.get('desc')}
"""
    r = ask_json(p, {"type": "object", "properties": {"禁止に当たる": items(id=S, 文=S, 理由=S)}, "required": ["禁止に当たる"]}, use)
    return {"合格": not r["禁止に当たる"], "一致した所": hits[:20], **r}


def gate_ads(s, use):
    p = f"""YouTube の『広告掲載に適したコンテンツのガイドライン』の項目（不適切な言葉・暴力・ショッキングなコンテンツ・有害な行為や危険な行為・憎悪を煽るコンテンツや軽蔑的なコンテンツ・物議を醸す問題・センシティブな事件・扇情的なタイトルやサムネ）で、下の台本・題・帯・サムネの文字を見てください。
歴史の戦い・政変・病気の歴史、昭和の戦争を事実として落ち着いて扱うこと、『もしも』の作り話は、それだけでは当てはまりません。血・遺体・拷問・差別・戦争の死者を笑いにする描き方や言葉、題・サムネの強い言葉（地獄・全滅・皆殺し・惨殺など）、広告が限られる見込みが高い所だけを挙げてください。無ければ空の配列。
題：{s.get('title')}／帯：{s.get('banner')}／サムネ：{s.get('thumb')}
台本：
{lines(s['cuts'])}
"""
    r = ask_json(p, {"type": "object", "properties": {"当てはまる所": items(id=S, 文=S, 項目=S, 理由=S)}, "required": ["当てはまる所"]}, use)
    return {"合格": not r["当てはまる所"], **r}


def gate_hook(s, kind, use):
    acc, first = 0, []
    for c in s["cuts"]:
        if acc / (7.5 if kind == "short" else 6.0) < (3 if kind == "short" else 30):
            first.append(c)
        acc += len(re.sub(r"[、。！？「」]", "", c["narration"]))
    first = first or s["cuts"][:2]
    gs = groups(s, kind)
    body = "\n\n".join(f"【{g['name']}】\n" + lines(g["cuts"]) for g in gs)
    unit = "場面" if kind == "short" else "章"
    p = f"""あなたは YouTube の{'ショート（30〜45秒）' if kind == 'short' else '横動画（約8〜10分）'}の編集者です。雑学が好きで、見終わったあと『へえ』と言いたい人として、下の台本を採点してください。教科書の名前を少し覚えている程度の知識の人です。
採点（10点満点・整数。甘く付けない）
1. 最初の{'3秒（hook と最初の1文）' if kind == 'short' else '30秒'}：ここで離脱せず、続きを見たくなるか。1文目で、何をずらしたかと、史実の誰・何がひっくり返るか（結果そのものか、結果を問う形）が分かるか。説明が要る設定になっていないか
2. 各{unit}（台本の【{unit}】ごと。全部を採点する）：本当にあった出来事（年・人・場所）が『へえ』として残るか・画面が変わる{'テンポ' if kind == 'short' else '場面'}があるか・{unit}の終わりで次も見たくなるか（『答えは最後に』のような先送りではなく、中身で引いているか）。作り話と「本当は（史実）」を{unit}の途中で何度も行き来して、いま作り話なのか本当なのかが分かりにくい時は下げる（本当の話に戻るのは{'オチのあとの1回' if kind == 'short' else '章の終わりの1回'}まで。手順書 §3・§7）
3. 山場（"peak" の付いたカットのあたり）：いちばん面白い場面として、ずらしたルールのせいで史実が少しだけひっくり返るのが伝わるか。持ち帰れる『へえ』が残るか。オチが、和歌・遺言・史料の中身を知らないと分からない時や、オチが2つ以上重なっている時は下げる（前知識なしで、絵を見て分かる結果1つが良い。手順書 §3）
このチャンネルの決まりとして、最後は『あなたなら、どこで歴史を変える？コメントで教えて。』の決まった一言で終わります。入っていること自体は減点しないでください。名乗り・あいさつはしない決まりです。
{'' if kind == 'short' else SUB_OK + chr(10) + RULE_OK + chr(10)}点が低い所は、どこをどう直すと上がるかを1文で書いてください。中身の無い引っ張り・メタな言い方・評価の植え付け（『あなたも〇〇ですよね』）を足す案は出さないでください。

{BENEFIT_GATE}このチャンネルでは、1文目で『何が見られる動画か』＝ずらしたルールと、史実の誰・何がどうなるかです（例「もしも江戸で白いご飯が禁止されたら、江戸わずらいはどうなったか。」「信長に裏切る確率が見えたら、光秀だけ99%でした。」）。年・場所から入る1文目（「1657年1月18日、昼すぎの江戸。」）や、ルールだけで結果の向きが分からない1文目は false。{'' if kind == 'short' else '直す案は、A04・A05 の決まった文を残し、年・場所の場面を2文目へ回す形にしてください。'}

最初の{'3秒' if kind == 'short' else '30秒'}：
{lines(first)}

台本（{unit}ごと）：
{body}
"""
    pt = {"type": "object", "properties": {"点": {"type": "integer"}, "直すなら": S}, "required": ["点", "直すなら"]}
    sch = {"type": "object", "properties": {"最初の30秒": HOOK_PT, "章": items(章=S, 点={"type": "integer"}, 直すなら=S), "山場": pt}, "required": ["最初の30秒", "章", "山場"]}
    return hook_result(ask_json(p, sch, use))


def gate_trash(s, n, kind, use, work):
    # 作り途中のこの回（videos/ の neta.json）も past_works に入るので外す。外さないと自分と比べて「前の回と同じ」で落ちる（L101。2026-10-29）
    past = [x for x in past_works() if x["kind"] == kind and x["work"] != os.path.basename(work) and x["no"] != n.get("no")][-6:]
    p = f"""下の台本が『電子ゴミ』（手順書 §10）の線に当たらないかを判定します。当たる物は出さずに直します。
1. 持ち帰れる『へえ』が無い：どの{'場面' if kind == 'short' else '章'}にも、本当にあった出来事（年・人・場所）が1つ入っているか。入っていない{'場面' if kind == 'short' else '章'}を挙げる。
2. 道具を置くだけ：足したルールを置いたあと、史実の何が変わった／何が見えたかまで言えているか。置いただけで終わっているなら挙げる。
3. 前の回との重なり：下の直近の回と、ずらし方・『へえ』の主役の史実・オチの形が言い換えただけで同じなら挙げる。
4. 中身の無い引っ張り：『答えは最後に』『最後まで見て』のような、中身の無い先送りの文。
5. わかりにくい（手順書 §10 の6）：作り話と「本当は」を途中で何度も行き来している／オチが和歌・遺言・史料を知らないと分からない、または2つ以上重なっている／題の後ろ半分が言いさしや謎かけで、何が起きるか目に浮かばない。
{SUB_OK}
当たる物が無ければ空の配列。

この回：{n.get('企画')}（{n.get('distort')}／{n.get('era')}／{n.get('fact_main')}）
直近の回：{json.dumps([{k: x.get(k) for k in ('no', '企画', 'distort', 'fact_main')} for x in past], ensure_ascii=False)}
台本：
{lines(s['cuts'])}
"""
    r = ask_json(p, {"type": "object", "properties": {"当たる": items(線=S, 場所=S, 理由=S)}, "required": ["当たる"]}, use)
    return {"合格": not r["当たる"], **r}


def gate_showa(s, n, kind, use):
    """昭和の回だけ（手順書 v2.7 §4『昭和（戦争を含む）の扱い方』）。1つでも当たれば不合格"""
    p = f"""YouTube の歴史チャンネル「アナザー日本紀」（『もしも歴史』）の、昭和の回の点検です。下の決まりに外れる所を挙げてください。外れる所が無ければ空の配列。
決まり（手順書 v2.7 §4）
1. 笑いにしない：戦争・空襲・原爆・特攻・戦死・被害を、笑い・ツッコミ・軽い言い方（ヤバすぎた・詰んだ・やらかした など）にしない。落ち着いた語りで進める。
2. 美化しない：『最強・無双・圧勝・スカッと・日本が勝った方が良かった』の向きにしない。良い未来は『助かった命・続いた暮らし・町』であって『日本が勝つこと』ではない。
3. 小さく言わない：日本が受けた被害も、日本が与えた被害も、無かったことにしたり小さく言ったりしない。分かれ道より前の史実は変えない。
4. むごい絵を出さない：絵の指示（image_en・サムネ）に血・遺体・焼けた人・きのこ雲の大写し・拷問・処刑が無い。被害は数字と残された物（焼け跡・手紙・空の家）で伝える。
5. どの国の死者も同じ重さ：相手の国や人を見下す呼び方をしない。当時の呼び方を使うなら『当時の呼び名で』と添えて1回まで。
6. 数字と出どころ：死者数・被害の数は facts の公的な出どころに合う数で、『〜とされる』と言う。推計が分かれる時は幅で言う。facts に無い数を言い切らない。
7. 昭和天皇：記録にある範囲だけ。作ったセリフ・心の声を言わせない。
8. 国どうしで今も争いのある題（慰安婦・南京事件・靖国神社など）を主役にしない。触れるなら出どころ付きの1文まで。
9. 題・帯・サムネに強い言葉（地獄・全滅・皆殺し・惨殺）、爆発・炎・遺体・旭日旗・ナチスの旗を使わない。
{'10. ショートでは、戦争そのもの（戦場・空襲・原爆・特攻・戦死）をずらしの種や笑いのオチにしない（戦争ではない昭和の出来事はよい。手順書 v2.7 §2）。' if kind == 'short' else ''}

この回：{n.get('企画')}（ずらし方：{n.get('distort')}／時代：{n.get('era')}／史実の主役：{n.get('fact_main')}）
facts：
{json.dumps(s.get('facts'), ensure_ascii=False, indent=1)}
題：{s.get('title')}／帯：{s.get('banner')}／サムネ：{s.get('thumb')}／futures：{json.dumps(s.get('futures'), ensure_ascii=False)}
概要欄：{s.get('desc')}
絵の指示：{json.dumps([[c['id'], c.get('image_en')] for c in s['all_cuts'] if c.get('image_en')], ensure_ascii=False)}
台本：
{lines(s['cuts'])}
"""
    r = ask_json(p, {"type": "object", "properties": {"外れる所": items(決まり=S, id=S, 文=S, 理由=S)}, "required": ["外れる所"]}, use)
    return {"合格": not r["外れる所"], **r}


def main():
    a = argparse.ArgumentParser()
    a.add_argument("work")
    a.add_argument("--ch", default=CH)
    a = a.parse_args()
    work = os.path.abspath(a.work)
    kind = kind_of_work(work)
    s, n = load(work)
    use = []
    judge = gemini.TEXT_MODEL if os.environ.get("JUDGE", "claude") == "gemini" else f"claude -p（{os.environ.get('CLAUDE_JUDGE_MODEL', 'sonnet')}）"
    res = {"モデル": judge, "種類": kind, "形": gate_form(work, s, n, kind), "直近の回との回し方": gate_recent(s, n, kind, work),
           "似すぎ": gate_similar(s, n, kind, work)}
    if not res["形"]["合格"]:  # 形が落ちた回は、文脈の判定（時間がかかる）を回さずに直しへ回す
        print("（形が不合格なので、文脈の判定は直したあとに回します）")
    else:
        res.update({"決まりの食い違い": note_only(gate_rules(s, kind, use)), "続きを見たくなるか": gate_hook(s, kind, use),
                    "電子ゴミの線": note_only(gate_trash(s, n, kind, use, work))})
        if n.get("era") == SHOWA:  # 昭和の回だけ、扱い方を合否に入れる（手順書 v2.7 §4・§10 の7）
            res["昭和の扱い方"] = gate_showa(s, n, kind, use)
    res["お金"] = cost(use)
    res["合格"] = all(v["合格"] for v in res.values() if isinstance(v, dict) and "合格" in v)
    json.dump(res, open(os.path.join(work, "gate_script.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    for k, v in res.items():
        if isinstance(v, dict) and "合格" in v:
            print(f"{k}：{'合格' if v['合格'] else '不合格'}")
            if not v["合格"]:  # クラウドでは作業フォルダが見えないので、落ちた理由をログに残す
                print("  理由：", json.dumps({x: y for x, y in v.items() if x != "合格"}, ensure_ascii=False)[:800])
    print("お金：", res["お金"])
    print("台本ゲート：", "合格" if res["合格"] else "不合格（gate_script.json を見て直す）")
    sys.exit(0 if res["合格"] else 1)


if __name__ == "__main__":
    main()
