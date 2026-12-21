#!/usr/bin/env python3
"""HanBlend core: the parts of making a mixed font that must not be improvised (see SKILL.md, references/rules.md).

  hanblend.py check                       Python and dependency check
  hanblend.py license FONT...             licence and reserved names; exit 2 if not all OFL
  hanblend.py fetch --ws W --ids a b      download catalogue fonts, verifying checksums
  hanblend.py candidates --ws W --pairs zh+en ... --out P   fetch + add + auto for catalogue pairs (C1, C2...)
  hanblend.py preview --ws W --params P --out D             quick specimens from a subset build
  hanblend.py add --ws W --id G1 --theme T --zh-name Z --chinese F --latin F [--chinese-var a=b] [--latin-var a=b]
  hanblend.py auto --ws W --ids G1 --out P                  rule-based parameters + risk list
  hanblend.py build --ws W --params P --out D               Text + Display .ttf + licence bundle
  hanblend.py verify | specimen --ws W --params P --out D   ratio table / preview image
  hanblend.py check-params --ws W --params P                tuned values vs rule ranges (reports only)
  hanblend.py tune --ws W [--port 8777]                     serve the optional tuner page
"""
# Copyright (c) 2026 NUL design (Not Usual Lab). See LICENSE.txt: no resale or commercial use of this Skill.
import sys
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.stderr.reconfigure(encoding="utf-8", errors="replace")
import argparse, copy, datetime, functools, hashlib, http.server, importlib.util, json, re, shutil, statistics, subprocess, tempfile, unicodedata, urllib.request
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
SKILL_ID = "NUL-HANBLEND-2026-WXWK001"
CREDIT = "Made with HanBlend Skill by NUL design"
INSTALL = "python -m pip install fonttools uharfbuzz pillow"

def cmd_env(argv):
    v = sys.version_info
    if v < (3, 11):
        print(f"Python {v.major}.{v.minor} 太旧，需要 3.11 或更高。"); sys.exit(2)
    missing = [m for m in ("fontTools", "uharfbuzz", "PIL") if not importlib.util.find_spec(m)]
    if missing:
        print(f"Python {v.major}.{v.minor} 可以。缺少：{', '.join(missing)}。安装命令：{INSTALL}"); sys.exit(3)
    import fontTools, PIL
    print(f"环境正常：Python {v.major}.{v.minor}，fontTools {fontTools.version}，Pillow {PIL.__version__}")

if len(sys.argv) > 1 and sys.argv[1] == "check":
    cmd_env([]); sys.exit(0)
if sys.version_info < (3, 11):
    sys.exit("Python 太旧，需要 3.11 或更高。")
try:
    from fontTools.ttLib import TTFont, newTable
    from fontTools.ttLib.scaleUpem import scale_upem, ScalerVisitor
    from fontTools.varLib.instancer import instantiateVariableFont
    from fontTools import subset
    from fontTools.merge import Merger
    from fontTools.merge.options import Options
    from fontTools.pens.ttGlyphPen import TTGlyphPen
    from fontTools.pens.cu2quPen import Cu2QuPen
    from fontTools.pens.boundsPen import BoundsPen
    from fontTools.pens.recordingPen import DecomposingRecordingPen
    from fontTools.pens.transformPen import TransformPen
    from fontTools.misc.roundTools import otRound
    from fontTools.unicodedata import script
    import uharfbuzz as hb
    from PIL import Image, ImageDraw, ImageFont
except ImportError as e:
    sys.exit(f"缺少依赖（{e.name}）。安装命令：{INSTALL}")

# ~465 common Hanzi used to estimate the ideographic character face when a font has no BASE table.
COMMON_HAN = "的一是不了人我在有他这中大来上国个到说们为子和你地出道也时年得就那要下以生会自着去之过家学对可里后小么心多天而能好都然没日于起还发成事只作当想看文无开手十用主行方又如前所本见经头面公同三已老从动两长知民样现分将外但身些与高意进把法此实回二理美点月明其种声全工己话儿者向情部正名定女问力机给等几很业最间新什打便位因重被走电四第门相次东政海口使教西再平真听世气信北少关并内加化由却代军产入先山五太水万市眼体别处总才场师书比住员九笑性通目华报立马命张活难神数件安表原车白应路期叫死常提感金何更反合放做系计或司利受光王果亲界及今京务制解各任至清物台象记边共风战干接它许八特觉望直服毛林题建南度统色字请交爱让认算论百吃义科怎元社术结六功指思非流每青管夫连远资队跟带花快条院变联言权往展该领传近留红治决周保达办运武半候七必城父强步完革深区即求品士转量空甚众技轻程告江语英基派满式李息写呢识极令黄德收脸钱党倒未持取设始版双历越史商千片容研像找友孩站广改议形委早房音火际则首单据导影失拿网香似斯专石若兵弟谁校读志飞观争究包组造落视济喜离虽坏兴切团跑"

def western(cp):
    """Rule 5: half-width ASCII, digits, Latin/Greek/Cyrillic letters and marks go to the Latin source."""
    ch = chr(cp)
    return 0x20 <= cp <= 0x7E or cp == 0xA0 or "0" <= ch <= "9" or script(ch) in ("Latn", "Grek", "Cyrl") or unicodedata.category(ch).startswith("M")

def bounds(font, ch):
    gs, cm = font.getGlyphSet(), font.getBestCmap()
    if ord(ch) not in cm:
        return None
    pen = BoundsPen(gs); gs[cm[ord(ch)]].draw(pen)
    return pen.bounds

def read_base(font):
    """Return {tag: coord (per 1000 upm)} from the BASE table's Han (or first) script, or {}."""
    if "BASE" not in font or not font["BASE"].table.HorizAxis:
        return {}
    k = 1000 / font["head"].unitsPerEm
    h = font["BASE"].table.HorizAxis
    tags = list(h.BaseTagList.BaselineTag)
    recs = [r for r in h.BaseScriptList.BaseScriptRecord if r.BaseScriptTag == "hani"] or h.BaseScriptList.BaseScriptRecord[:1]
    return dict(zip(tags, [c.Coordinate * k for c in recs[0].BaseScript.BaseValues.BaseCoord]))

def chinese_boxes(font):
    """Em box and ICF (per 1000 upm): BASE table first, measured median of common Hanzi otherwise."""
    k = 1000 / font["head"].unitsPerEm
    tops, bots = [], []
    for ch in set(COMMON_HAN):
        b = bounds(font, ch)
        if b:
            tops.append(b[3] * k); bots.append(b[1] * k)
    ink = {"top": round(statistics.median(tops)), "bottom": round(statistics.median(bots)), "chars": len(tops)}
    em = {"top": 880, "bottom": -120, "source": "default"}
    icf = {"top": ink["top"], "bottom": ink["bottom"], "source": f"measured median of {len(tops)} Hanzi"}
    base = read_base(font)
    if "ideo" in base:
        em = {"top": round(base.get("idtp", base["ideo"] + 1000)), "bottom": round(base["ideo"]), "source": "BASE"}
    elif font["OS/2"].sTypoAscender - font["OS/2"].sTypoDescender == font["head"].unitsPerEm:
        em = {"top": round(font["OS/2"].sTypoAscender * k), "bottom": round(font["OS/2"].sTypoDescender * k), "source": "OS/2 typo"}
    if "icfb" in base and "icft" in base:
        icf = {"top": round(base["icft"]), "bottom": round(base["icfb"]), "source": "BASE"}
    ink["centre"] = round((icf["top"] + icf["bottom"]) / 2)
    return ink, em, icf

def latin_metrics(path, variations):
    """Cap height and x height (per 1000 upm) at the given axis values, plus the axis table."""
    f = TTFont(path)
    axes = {}
    if "fvar" in f:
        axes = {a.axisTag: [a.minValue, a.defaultValue, a.maxValue] for a in f["fvar"].axes}
        instantiateVariableFont(f, {t: variations.get(t, axes[t][1]) for t in axes}, inplace=True)
    k = 1000 / f["head"].unitsPerEm
    return bounds(f, "H")[3] * k, bounds(f, "x")[3] * k, axes

def load_groups(ws):
    p = Path(ws) / "tuner" / "groups.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}

def load_params(path):
    """Accept the tuner's single-group export or its 'export all' file; return {id: {Text, Display}}."""
    d = json.loads(Path(path).read_text(encoding="utf-8"))
    if "groups" in d:
        return {gid: g["presets"] for gid, g in d["groups"].items()}
    return {d["group"]: d["presets"]}

def load(path, axes):
    f = TTFont(path, fontNumber=0, recalcTimestamp=False)
    if "fvar" in f:
        full = {a.axisTag: axes.get(a.axisTag, a.defaultValue) for a in f["fvar"].axes}
        instantiateVariableFont(f, full, inplace=True, optimize=True)
    for tag in ["STAT", "DSIG", "FFTM"]:
        if tag in f: del f[tag]
    return f

def lining_default(f):
    """Make ASCII figures the lining forms when the font defaults to old-style figures."""
    if "GSUB" not in f or not f["GSUB"].table.FeatureList:
        return
    table = f["GSUB"].table
    def alt(sub, g):
        if hasattr(sub, "ExtSubTable"): return alt(sub.ExtSubTable, g)
        return getattr(sub, "mapping", {}).get(g, g)
    recs = [r for r in table.FeatureList.FeatureRecord if r.FeatureTag == "lnum"]
    for cp in range(48, 58):
        g = f.getBestCmap().get(cp)
        if g is None: continue
        orig = g
        for r in recs:
            for i in r.Feature.LookupListIndex:
                for sub in table.LookupList.Lookup[i].SubTable: g = alt(sub, g)
        if g != orig:
            for t in f["cmap"].tables:
                if t.isUnicode() and cp in getattr(t, "cmap", {}): t.cmap[cp] = g

def route(f, cps, drop=()):
    o = subset.Options()
    o.layout_features = [r.FeatureTag for r in f["GSUB"].table.FeatureList.FeatureRecord if r.FeatureTag not in drop] if drop and "GSUB" in f else ["*"]; o.layout_scripts = ["*"]; o.layout_closure = True
    o.hinting = False; o.recalc_timestamp = False; o.name_IDs = ["*"]; o.name_languages = ["*"]; o.name_legacy = True
    s = subset.Subsetter(options=o); s.populate(unicodes=sorted(cps)); s.subset(f)

def quadratic(f):
    if "glyf" in f: return
    f.sfntVersion = "\x00\x01\x00\x00"
    gs, order, out = f.getGlyphSet(), f.getGlyphOrder(), {}
    for n in order:
        pen = TTGlyphPen(None); gs[n].draw(Cu2QuPen(pen, max_err=.5, reverse_direction=True)); out[n] = pen.glyph()
    for tag in ["CFF ", "CFF2", "VORG"]:
        if tag in f: del f[tag]
    f["glyf"] = newTable("glyf"); f["glyf"].glyphs = out; f["glyf"].glyphOrder = order
    f["loca"] = newTable("loca"); f["maxp"] = newTable("maxp"); f["maxp"].tableVersion = 0x00010000
    for fld in ["maxPoints", "maxContours", "maxCompositePoints", "maxCompositeContours", "maxTwilightPoints", "maxStorage",
                "maxFunctionDefs", "maxInstructionDefs", "maxStackElements", "maxSizeOfInstructions", "maxComponentElements", "maxComponentDepth"]:
        setattr(f["maxp"], fld, 0)
    f["maxp"].maxZones = 1; f["maxp"].numGlyphs = len(order)
    for n, g in out.items():
        g.recalcBounds(f["glyf"]); adv, _ = f["hmtx"].metrics[n]; f["hmtx"].metrics[n] = (adv, getattr(g, "xMin", 0))
    f["maxp"].recalc(f)
    f["post"].formatType = 2.0; f["post"].extraNames = []; f["post"].mapping = {}

def shift(f, dy):
    gs, out = f.getGlyphSet(), {}
    for n in f.getGlyphOrder():
        rec = DecomposingRecordingPen(gs); gs[n].draw(rec)
        pen = TTGlyphPen(None); rec.replay(TransformPen(pen, (1, 0, 0, 1, 0, dy))); out[n] = pen.glyph()
    f["glyf"].glyphs = out
    for n, g in out.items():
        g.recalcBounds(f["glyf"]); adv, _ = f["hmtx"].metrics[n]; f["hmtx"].metrics[n] = (adv, getattr(g, "xMin", 0))
    if "GPOS" in f:
        seen = set()
        def visit(o):
            if id(o) in seen: return
            seen.add(id(o))
            if isinstance(o, (list, tuple)):
                for c in o: visit(c)
            elif hasattr(o, "__dict__"):
                if type(o).__name__ == "Anchor" and hasattr(o, "YCoordinate"): o.YCoordinate += dy
                for c in o.__dict__.values(): visit(c)
        visit(f["GPOS"].table)

def track(f, t):
    """Bake Latin tracking (rule 6): add t to every glyph's advance, outlines moved t/2 so the extra space is
    split evenly on both sides. Zero-advance glyphs (combining marks) are left alone; mark anchors are not
    moved, which offsets marks on tracked bases by at most |t|/2."""
    if not t:
        return
    gs, out = f.getGlyphSet(), {}
    for n in f.getGlyphOrder():
        if f["hmtx"].metrics[n][0] == 0:
            continue
        rec = DecomposingRecordingPen(gs); gs[n].draw(rec)
        pen = TTGlyphPen(None); rec.replay(TransformPen(pen, (1, 0, 0, 1, t / 2, 0))); out[n] = pen.glyph()
    for n, g in out.items():
        f["glyf"][n] = g; g.recalcBounds(f["glyf"])
        adv, _ = f["hmtx"].metrics[n]; f["hmtx"].metrics[n] = (max(0, otRound(adv + t)), getattr(g, "xMin", 0))

def align_scripts(l, c):
    """Register the Latin layout under every Latin-like script the Chinese font names explicitly. Otherwise a
    Latin font whose kern / liga sit only under DFLT loses them after merging: shapers pick the merged 'latn'
    script record, which then holds only the Chinese lookups."""
    from fontTools.ttLib.tables import otTables
    for tag in ("GSUB", "GPOS"):
        if tag not in l or tag not in c or not l[tag].table.ScriptList or not c[tag].table.ScriptList: continue
        recs = l[tag].table.ScriptList.ScriptRecord
        have = {r.ScriptTag: r for r in recs}
        src = have.get("latn") or have.get("DFLT")
        if not src: continue
        for r in c[tag].table.ScriptList.ScriptRecord:
            if r.ScriptTag in have or r.ScriptTag not in ("latn", "cyrl", "grek"): continue
            new = otTables.ScriptRecord(); new.ScriptTag = r.ScriptTag; new.Script = copy.deepcopy(src.Script)
            recs.append(new); have[r.ScriptTag] = new
        recs.sort(key=lambda r: r.ScriptTag); l[tag].table.ScriptList.ScriptCount = len(recs)

def base_table(chinese_path):
    src = TTFont(chinese_path, lazy=True, fontNumber=0)
    if "BASE" not in src: return None
    t = copy.deepcopy(src["BASE"]); k = 1000 / src["head"].unitsPerEm
    if k != 1:
        for axis in [t.table.HorizAxis, getattr(t.table, "VertAxis", None)]:
            if not axis: continue
            for rec in axis.BaseScriptList.BaseScriptRecord:
                for c in rec.BaseScript.BaseValues.BaseCoord: c.Coordinate = round(c.Coordinate * k)
    return t

def measured_base(icf, em):
    """Synthesise a BASE table for fonts without one, from the measured ICF and em box (rule 3)."""
    from fontTools.feaLib.builder import addOpenTypeFeaturesFromString
    tmp = TTFont(); tmp.setGlyphOrder([".notdef"])
    for tag in ["head", "hhea", "maxp", "OS/2", "hmtx", "cmap", "post", "name"]: tmp[tag] = newTable(tag)
    fea = (f"table BASE {{ HorizAxis.BaseTagList icfb icft ideo romn; "
           f"HorizAxis.BaseScriptList DFLT romn {icf['bottom']} {icf['top']} {em['bottom']} 0, "
           f"hani ideo {icf['bottom']} {icf['top']} {em['bottom']} 0, latn romn {icf['bottom']} {icf['top']} {em['bottom']} 0; }} BASE;")
    addOpenTypeFeaturesFromString(tmp, fea, tables=["BASE"])
    return tmp["BASE"]

def set_names(f, family, zh_family, style, copyrights):
    ps = family.replace(" ", "") + "-" + style.replace(" ", "")
    f["name"] = newTable("name"); f["name"].names = []
    date = datetime.date.today().strftime("%Y%m%d")
    for plat, enc, lang in [(0, 4, 0), (1, 0, 0), (3, 1, 0x409), (3, 1, 0x804)]:
        zh = lang == 0x804; fam = zh_family if zh else family
        vals = {0: " | ".join(copyrights), 1: f"{fam} {style}", 2: "Regular", 3: f"{ps}:1.100:{date}", 4: f"{fam} {style}",
                5: "Version 1.100", 6: ps, 13: "SIL Open Font License 1.1 (derived from OFL sources; see bundled licences).",
                14: "https://openfontlicense.org", 16: fam, 17: style, 8: CREDIT, 10: f"{CREDIT} ({SKILL_ID})"}
        for nid, val in vals.items():
            if plat == 1: val = val.encode("mac_roman", errors="replace").decode("mac_roman")
            f["name"].setName(val, nid, plat, enc, lang)
    f["OS/2"].fsSelection = (f["OS/2"].fsSelection & ~((1 << 0) | (1 << 5) | (1 << 9))) | (1 << 6) | 0x100
    f["OS/2"].fsType = 0; f["OS/2"].version = max(4, f["OS/2"].version)
    f["head"].macStyle = 0; f["head"].fontRevision = 1.1

def build_one(g, style, p, out_dir, work):
    zpath, lpath = g["chinese"]["source"], g["latin"]["source"]
    c = load(zpath, g["chinese"].get("variations", {}))
    lvar = dict(g["latin"].get("variations", {}))
    if p.get("wght") is not None and "wght" in g["latin"].get("axes", {}): lvar["wght"] = p["wght"]
    l = load(lpath, lvar)
    lining_default(l)
    cp, lp = set(c.getBestCmap()), set(l.getBestCmap())
    latin = {u for u in lp if western(u)} | (lp - cp)  # whatever the Chinese font lacks comes from the Latin font
    han = cp - latin
    copyrights = [x["name"].getDebugName(0) or "" for x in (c, l)]
    expect = {}
    for ch in "田日中文应abcAbgyH0123456789.,:":
        src = l if ord(ch) in latin else c
        b = bounds(src, ch)
        if b:
            k = 1000 / src["head"].unitsPerEm * (p["scale"] if src is l else 1); dy = p["shift"] if src is l else 0
            dx = (p.get("ltrack") or 0) / 2 if src is l else 0
            expect[ch] = [b[0] * k + dx, b[1] * k + dy, b[2] * k + dx, b[3] * k + dy]
    route(l, latin); route(c, han)
    if len(c.getGlyphOrder()) + len(l.getGlyphOrder()) > 65535:
        # Pan-CJK sources (e.g. Source Han) hold JP/KR/TC alternates reachable only via locl; the font's own
        # default (cmap) forms stay, so dropping locl keeps every character while fitting the 65535 glyph limit.
        c = load(zpath, g["chinese"].get("variations", {})); route(c, han, drop=("locl",))
        print(f"  {g_id(g)} {style}: 字形超过 65535，已去掉中文源字体的 locl（日韩繁本地化字形），简体字形不变")
    scale_upem(c, 1000); scale_upem(l, 1000)
    quadratic(c); quadratic(l)
    for src in (c, l):
        for gl in src["glyf"].glyphs.values(): gl.removeHinting()
        for tag in ["fpgm", "prep", "cvt ", "gasp"]:
            if tag in src: del src[tag]
    ScalerVisitor(p["scale"]).visit(l); l["head"].unitsPerEm = 1000
    shift(l, otRound(p["shift"]))
    track(l, p.get("ltrack") or 0)
    l["post"].italicAngle = c["post"].italicAngle
    if "vhea" in c:
        l["vhea"] = copy.deepcopy(c["vhea"]); l["vmtx"] = newTable("vmtx")
        l["vmtx"].metrics = {n: (1000, 880 - getattr(l["glyf"][n], "yMax", 0)) for n in l.getGlyphOrder()}
    else:
        for tag in ["vhea", "vmtx"]:
            if tag in l: del l[tag]
    align_scripts(l, c)
    cp_, lp_ = work / "chinese.ttf", work / "latin.ttf"
    weight = c["OS/2"].usWeightClass
    c.save(cp_); l.save(lp_)
    f = Merger(Options(drop_tables=["BASE", "STAT", "DSIG", "FFTM"])).merge([str(cp_), str(lp_)])
    ref = TTFont(cp_)
    for fld in ["ascent", "descent", "lineGap"]: setattr(f["hhea"], fld, getattr(ref["hhea"], fld))
    for fld in ["sTypoAscender", "sTypoDescender", "sTypoLineGap", "usWidthClass"]: setattr(f["OS/2"], fld, getattr(ref["OS/2"], fld))
    f["OS/2"].usWeightClass = weight
    family, zh_family = f"HanBlend {g['theme']}", f"合字·{g['zh_name']}"
    set_names(f, family, zh_family, style, copyrights)
    for n in f.getGlyphOrder(): f["glyf"][n].recalcBounds(f["glyf"])
    ys = [getattr(x, "yMax", 0) for x in f["glyf"].glyphs.values()]; yn = [getattr(x, "yMin", 0) for x in f["glyf"].glyphs.values()]
    f["OS/2"].usWinAscent = max(ref["OS/2"].usWinAscent, max(ys)); f["OS/2"].usWinDescent = max(ref["OS/2"].usWinDescent, -min(yn))
    m = f.getBestCmap()
    if ord("H") in m: f["OS/2"].sCapHeight = otRound(bounds(f, "H")[3])
    if ord("x") in m: f["OS/2"].sxHeight = otRound(bounds(f, "x")[3])
    bt = base_table(zpath) or measured_base(g["icf_box"], g["em_box"])
    f["BASE"] = bt
    target = out_dir / f"{g_id(g)}-{family.replace(' ', '')}-{style}.ttf"
    f.recalcTimestamp = False; f.save(target); f.close(); ref.close()
    final = TTFont(target, lazy=True); cm = final.getBestCmap()
    assert set(cm) == han | latin, "cmap changed during merge"
    worst = 0
    for ch, b in expect.items():
        actual = bounds(final, ch); err = max(abs(x - y) for x, y in zip(actual, b)); worst = max(worst, err)
        assert err <= 2.5, (style, ch, err, actual, b)
    final.close()
    return target, worst

def g_id(g):
    return g["name"].split()[0]

def licence_bundle(g, params, out_dir):
    lic = out_dir / f"{g_id(g)}-licences"; lic.mkdir(exist_ok=True)
    shutil.copy2(SKILL / "assets" / "OFL-1.1.txt", lic / "OFL.txt")
    rows = []
    for role in ("chinese", "latin"):
        f = TTFont(g[role]["source"], lazy=True, fontNumber=0)
        rows.append(f"- {'中文' if role == 'chinese' else '西文'}：{g[role]['label']}\n  {f['name'].getDebugName(0)}\n  授权：{f['name'].getDebugName(13) or '见原字体 OFL.txt'}")
    t, d = params["Text"], params["Display"]
    (lic / "README.txt").write_text(
        f"HanBlend {g['theme']}（合字·{g['zh_name']}）\n\n"
        f"本字体由以下 OFL 字体合成，按 SIL Open Font License 1.1 发布，不得单独售卖：\n" + "\n".join(rows) + "\n\n"
        f"字体列表里的名字：英文 HanBlend {g['theme']}，中文 合字·{g['zh_name']}。中文系统的 WPS 显示中文名，Figma 显示英文名，找不到时两个都搜一下。\n"
        "样式：Text（32px 以下）、Display（48px 以上），32–48px 两者皆可。\n"
        f"西文字距已写入字体：Text {(t.get('ltrack') or 0) / 10:+.1f}%，Display {(d.get('ltrack') or 0) / 10:+.1f}%（只作用于英文、数字和半角符号；软件字距会在此基础上再加减）。\n"
        f"推荐软件字距：Text {t.get('tracking', t.get('recommended_tracking', 0)) / 10:+.1f}%，Display {d.get('tracking', d.get('recommended_tracking', 0)) / 10:+.1f}%（Figma 字距百分比，中英文都受影响；建议只用来收紧）。\n"
        "中英文之间需要留空时打空格，或在 InDesign 里用中西文间距；字体本身不含中英间距。\n"
        "提示：西文下伸部（g p y）可能低于全角字框，行距小于 1.0 时可能碰到下一行。\n", encoding="utf-8")
    return lic

def cmd_build(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--ws", required=True); ap.add_argument("--params", required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--ids", nargs="*")
    a = ap.parse_args(argv)
    groups, params = load_groups(a.ws), load_params(a.params)
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    rp = out / "build-report.json"
    report = json.loads(rp.read_text(encoding="utf-8")) if rp.exists() and a.ids else []
    for gid, ps in params.items():
        if a.ids and gid not in a.ids: continue
        g = groups[gid]
        for style in ("Text", "Display"):
            with tempfile.TemporaryDirectory() as tmp:
                target, worst = build_one(g, style, ps[style], out, Path(tmp))
            report = [r for r in report if (r["id"], r["style"]) != (gid, style)]
            report.append({"id": gid, "style": style, "file": str(target), "geometry_max_error": round(worst, 2), **ps[style]})
            print(f"PASS {gid} {style}: {target.name}（几何误差 ≤ {worst:.2f}）", flush=True)
        licence_bundle(g, ps, out)
        rp.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

SAMPLE = "Hamburgefonstiv 10.28~10.31 M50 B33 Open 11:00-19:00!"

def width(path, text, variations=None, scale=1.0, ltrack=0):
    f = hb.Font(hb.Face(hb.Blob.from_file_path(path)))
    if variations: f.set_variations(variations)
    b = hb.Buffer(); b.add_str(text); b.guess_segment_properties(); hb.shape(f, b, {"kern": True, "lnum": True})
    return sum(p.x_advance * scale + (ltrack if p.x_advance else 0) for p in b.glyph_positions)

def cmd_verify(argv):
    ap = argparse.ArgumentParser(); ap.add_argument("--ws", required=True); ap.add_argument("--params", required=True); ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    groups, params = load_groups(a.ws), load_params(a.params)
    print("| 字体 | 字族 / 样式 | BASE | 大写/ICF | x/ICF | 句点底 vs 基线 | 西文串宽差 |\n|---|---|---|---|---|---|---|")
    for gid, ps in params.items():
        g = groups[gid]
        for style in ("Text", "Display"):
            p = ps[style]
            path = next(Path(a.out).glob(f"{gid}-*-{style}.ttf"), None)
            if not path:
                print(f"| {gid} {style} | 未找到 | | | | | |"); continue
            f = TTFont(path, lazy=True); n = f["name"]
            base = read_base(f)
            icf = (base.get("icft"), base.get("icfb")) if "icft" in base else (g["icf_box"]["top"], g["icf_box"]["bottom"])
            h = icf[0] - icf[1]
            H, x, dot = bounds(f, "H"), bounds(f, "x"), bounds(f, ".")
            var = dict(g["latin"].get("variations", {}))
            if p.get("wght") is not None and "wght" in g["latin"].get("axes", {}): var["wght"] = p["wght"]
            diff = width(str(path), SAMPLE) - width(g["latin"]["source"], SAMPLE, var, p["scale"] * 1000 / TTFont(g["latin"]["source"], lazy=True)["head"].unitsPerEm, p.get("ltrack") or 0)
            print(f"| {path.name} | {n.getDebugName(16)} / {n.getDebugName(17)} | {'有' if base else '缺'} | "
                  f"{(H[3]-H[1])/h*100:.1f}% | {(x[3]-x[1])/h*100:.1f}% | {dot[1]:.0f} vs {H[1]:.0f} | {diff:+.1f} |")

HEAD = ["上海 PRINT 艺术书展 2026", "字体 Typeface 设计 Design"]
BODY = ["10.28~10.31 · M50 创意园 7号楼 B33 · Open 11:00—19:00 · 免费入场 FREE",
        "中文与 English 混排时，大小、基线和灰度应当一致：Hamburgefonstiv 0123456789。"]
PAPER, INK, GUIDE, MID, BLUE = (242, 240, 234), (17, 17, 17), (200, 197, 189), (224, 122, 122), (47, 59, 255)

def block(draw, font_path, size, lines, x, y, icf, em, p, cap, guides=True):
    f = ImageFont.truetype(font_path, size); k = size / 1000
    asc = f.getmetrics()[0]; lh = size * (1.5 if guides else 1.4)
    for line in lines:
        base = y + asc
        if guides:
            w = draw.textlength(line, font=f)
            for v, col in [(em["top"], GUIDE), (em["bottom"], GUIDE), (icf["top"], BLUE), (icf["bottom"], BLUE), ((icf["top"] + icf["bottom"]) / 2, MID)]:
                draw.line([(x - 8, base - v * k), (x + w + 8, base - v * k)], fill=col, width=1)
            for v in (p["shift"], p["shift"] + cap * p["scale"]):
                yy = base - v * k
                for xx in range(int(x - 8), int(x + w + 8), 8):
                    draw.line([(xx, yy), (xx + 4, yy)], fill=(58, 154, 58), width=1)
        draw.text((x, base), line, font=f, fill=INK, anchor="ls")
        y += lh
    return y

def render(gid, g, ps, files, out):
    """Draw one group's specimen from its built Text and Display files; returns the PNG path."""
    base = read_base(TTFont(files["Display"], lazy=True))
    icf = {"top": base.get("icft", g["icf_box"]["top"]), "bottom": base.get("icfb", g["icf_box"]["bottom"])}
    em = g["em_box"]
    cap = g["latin_metrics"]["cap"] if "latin_metrics" in g else latin_metrics(g["latin"]["source"], g["latin"].get("variations", {}))[0]
    img = Image.new("RGB", (2000, 1180), PAPER); d = ImageDraw.Draw(img)
    label = ImageFont.truetype(str(files["Text"]), 26)
    d.text((60, 40), f"{g['name']} · Display 120px", font=label, fill=BLUE)
    y = block(d, str(files["Display"]), 120, HEAD, 60, 90, icf, em, ps["Display"], cap)
    d.text((60, y + 10), "Text 24px", font=label, fill=BLUE)
    y = block(d, str(files["Text"]), 24, BODY, 60, y + 60, icf, em, ps["Text"], cap, guides=False)
    d.text((60, y + 30), "参考线：灰 = 全角字框　蓝 = 表意字框　红 = 表意字框中线　绿虚线 = 西文基线 / 大写高", font=label, fill=(110, 107, 100))
    img = img.crop((0, 0, 2000, int(y + 90)))
    target = out / f"{gid}-specimen.png"; img.save(target)
    return target

def cmd_specimen(argv):
    ap = argparse.ArgumentParser(); ap.add_argument("--ws", required=True); ap.add_argument("--params", required=True); ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    groups, params = load_groups(a.ws), load_params(a.params)
    out = Path(a.out)
    for gid, ps in params.items():
        g = groups[gid]
        files = {s: next(out.glob(f"{gid}-*-{s}.ttf"), None) for s in ("Text", "Display")}
        if not all(files.values()):
            print(f"{gid}：没找到构建好的字体，跳过"); continue
        target = render(gid, g, ps, files, out)
        print(f"预览图：{target}")

RANGES = {"Text": {"cap": (78, 82), "x": (57, 63)}, "Display": {"cap": (88, 94), "x": (65, 70)}}

def cmd_check(argv):
    ap = argparse.ArgumentParser(); ap.add_argument("--ws", required=True); ap.add_argument("--params", required=True)
    a = ap.parse_args(argv)
    groups, params = load_groups(a.ws), load_params(a.params)
    print("| 组 | 样式 | 大写/ICF | x/ICF | 大写中线−ICF中线 | 西文字重 | 结论 |\n|---|---|---|---|---|---|---|")
    for gid, ps in params.items():
        g = groups[gid]; icf = g["icf_box"]; h = icf["top"] - icf["bottom"]; mid = (icf["top"] + icf["bottom"]) / 2
        # Latin metrics depend on weight; re-measure at the tuned weight.
        res = {}
        for style in ("Text", "Display"):
            p = ps[style]; var = dict(g["latin"].get("variations", {}))
            if p.get("wght") is not None and "wght" in g["latin"].get("axes", {}): var["wght"] = p["wght"]
            cap, x, _ = latin_metrics(g["latin"]["source"], var)
            capr, xr = cap * p["scale"] / h * 100, x * p["scale"] / h * 100
            centre = p["shift"] + cap * p["scale"] / 2 - mid
            notes = []
            lo, hi = RANGES[style]["cap"]
            if not lo - 0.5 <= capr <= hi + 0.5: notes.append(f"大写高超出 {lo}–{hi}%")
            lo, hi = RANGES[style]["x"]
            if not lo - 1 <= xr <= hi + 1: notes.append(f"x 高超出 {lo}–{hi}%")
            if not -25 <= centre <= 12: notes.append("垂直位置偏" + ("高" if centre > 0 else "低"))
            res[style] = p.get("wght")
            print(f"| {gid} | {style} | {capr:.1f}% | {xr:.1f}% | {centre:+.1f} | {p.get('wght') if p.get('wght') is not None else '固定'} | {'；'.join(notes) or '符合'} |")
        if res["Text"] is not None and res["Display"] is not None and res["Display"] >= res["Text"]:
            print(f"|  | ⚠️ | {gid} 的 Display 西文字重没有比 Text 细，放大后可能显黑 |  |  |  |  |")

def parse_vars(items):
    out = {}
    for it in items or []:
        k, v = it.split("="); out[k.strip()] = float(v)
    return out

def cmd_add(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--ws", required=True); ap.add_argument("--id", required=True)
    ap.add_argument("--theme", required=True, help="English family suffix, e.g. Atlas -> HanBlend Atlas")
    ap.add_argument("--zh-name", required=True, help="Chinese family suffix, e.g. 图集 -> 合字·图集")
    ap.add_argument("--chinese", required=True); ap.add_argument("--latin", required=True)
    ap.add_argument("--chinese-label"); ap.add_argument("--latin-label")
    ap.add_argument("--chinese-var", action="append"); ap.add_argument("--latin-var", action="append")
    a = ap.parse_args(argv)

    tuner = Path(a.ws) / "tuner"; tuner.mkdir(parents=True, exist_ok=True)
    if not (tuner / "index.html").exists():
        shutil.copy2(SKILL / "assets" / "tuner" / "index.html", tuner / "index.html")
    dest = tuner / "fonts" / a.id; dest.mkdir(parents=True, exist_ok=True)
    zsrc, lsrc = Path(a.chinese), Path(a.latin)
    zdst, ldst = dest / ("chinese" + zsrc.suffix.lower()), dest / ("latin" + lsrc.suffix.lower())
    shutil.copy2(zsrc, zdst); shutil.copy2(lsrc, ldst)

    zv, lv = parse_vars(a.chinese_var), parse_vars(a.latin_var)
    ink, em, icf = chinese_boxes(TTFont(zsrc, lazy=True, fontNumber=0))
    cap, x, axes = latin_metrics(lsrc, lv)
    h, mid = icf["top"] - icf["bottom"], (icf["top"] + icf["bottom"]) / 2
    w_text = lv.get("wght", axes["wght"][1]) if "wght" in axes else None

    def preset(ratio, wght, tracking, ltrack):
        s = round(ratio * h / cap / 0.005) * 0.005
        return {"scale": round(s, 3), "shift": round((mid - cap * s / 2) * 2) / 2, "wght": wght, "ltrack": ltrack, "tracking": tracking}

    groups = load_groups(a.ws)
    groups[a.id] = {
        "name": f"{a.id} {a.zh_name} / HanBlend {a.theme}", "theme": a.theme, "zh_name": a.zh_name,
        "chinese": {"file": f"fonts/{a.id}/{zdst.name}", "label": a.chinese_label or zsrc.stem, "variations": zv, "source": str(zsrc)},
        "latin": {"file": f"fonts/{a.id}/{ldst.name}", "label": a.latin_label or lsrc.stem, "axes": axes, "variations": lv, "source": str(lsrc)},
        "hanzi_ink": ink, "em_box": em, "icf_box": icf, "latin_metrics": {"cap": round(cap, 1), "x": round(x, 1)},
        "presets": {
            "Text": preset(0.80, w_text, 0, 0),
            "Display": preset(0.91, max(axes["wght"][0], w_text - 36) if w_text is not None else None, 0, -50),
            "原始": {"scale": 1.0, "shift": 0, "wght": w_text, "ltrack": 0, "tracking": 0},
        },
    }
    (tuner / "groups.json").write_text(json.dumps(groups, ensure_ascii=False, indent=2), encoding="utf-8")
    g = groups[a.id]
    print(f"{g['name']}：表意字框 {icf['bottom']}~{icf['top']}（{icf['source']}），西文大写 {cap:.0f}，可变轴 {list(axes) or '无'}")
    print(f"  Text 初值 {g['presets']['Text']}\n  Display 初值 {g['presets']['Display']}")

def risks(g):
    out = []
    icf, em = g["icf_box"], g["em_box"]
    h, mid = icf["top"] - icf["bottom"], (icf["top"] + icf["bottom"]) / 2
    if icf.get("source") != "BASE" and not (860 <= h <= 960 and 340 <= mid <= 420):
        out.append(f"中文字体没有 BASE 表，估算的表意字框 {icf['bottom']}~{icf['top']} 偏离常见范围（高 860–960、中线 340–420），自动结果不一定准")
    if "wght" not in g["latin"].get("axes", {}):
        out.append("西文是静态字体，Display 放大后无法减字重补偿，可能比汉字显黑")
    lf = TTFont(g["latin"]["source"], lazy=True)
    cap, x = g["latin_metrics"]["cap"], g["latin_metrics"]["x"]
    if not 0.68 <= x / cap <= 0.78:
        out.append(f"西文 x 高 / 大写高 = {x / cap:.2f}（常见 0.68–0.78），按大写高对齐时小写会显得{'偏大' if x / cap > 0.78 else '偏小'}")
    name = " ".join(filter(None, (lf["name"].getDebugName(i) for i in (1, 2, 4, 17)))).lower()
    if lf["post"].italicAngle or any(k in name for k in ("italic", "oblique", "script", "hand", "condensed", "narrow")) or lf["OS/2"].usWidthClass != 5:
        out.append("西文是斜体 / 窄体 / 手写类，视觉大小和大写高的关系不稳定")
    return out

def notes(g):
    """Usage notes that go into the licence README but don't call for tuning."""
    lf = TTFont(g["latin"]["source"], lazy=True); d = g["presets"]["Display"]; em = g["em_box"]
    p = bounds(lf, "p")
    if p:
        bottom = p[1] * 1000 / lf["head"].unitsPerEm * d["scale"] + d["shift"]
        if bottom < em["bottom"] - 60:
            return [f"Display 西文下伸部到 {bottom:.0f}（全角字框底 {em['bottom']}），行距小于 1.0 时可能碰到下一行"]
    return []

def cmd_auto(argv):
    ap = argparse.ArgumentParser(); ap.add_argument("--ws", required=True); ap.add_argument("--ids", nargs="+", required=True); ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    groups = load_groups(a.ws)
    result = {"units": "1/1000 em", "mode": "auto", "exported_at": datetime.datetime.now().isoformat(timespec="seconds"), "groups": {}}
    for gid in a.ids:
        g = groups[gid]
        rk, nt = risks(g), notes(g)
        result["groups"][gid] = {"name": g["name"], "tuned": False, "risks": rk, "notes": nt, "presets": {"Text": g["presets"]["Text"], "Display": g["presets"]["Display"]}}
        print(f"{g['name']}：{'可直接构建' if not rk else '建议进调校台看看'}")
        for r in rk:
            print(f"  ⚠️ {r}")
        for n in nt:
            print(f"  ℹ️ {n}")
    Path(a.out).write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"参数已写入 {a.out}")

def download(url, target):
    req = urllib.request.Request(url, headers={"User-Agent": "hanblend-mixed-font"})
    with urllib.request.urlopen(req, timeout=300) as r, open(target, "wb") as w:
        while chunk := r.read(1 << 20):
            w.write(chunk)

def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(1 << 20):
            h.update(chunk)
    return h.hexdigest()

def cmd_fetch(argv):
    ap = argparse.ArgumentParser(); ap.add_argument("--ws", required=True); ap.add_argument("--ids", nargs="+", required=True)
    a = ap.parse_args(argv)
    fonts = {e["id"]: e for e in json.loads((SKILL / "references" / "catalog.json").read_text(encoding="utf-8"))["fonts"]}
    unknown = [i for i in a.ids if i not in fonts]
    if unknown:
        sys.exit(f"清单里没有：{', '.join(unknown)}。只下载清单内的字体。")
    dest = Path(a.ws) / "downloads"; dest.mkdir(parents=True, exist_ok=True)
    for i in a.ids:
        e = fonts[i]; target = dest / e["file"]
        if not (target.exists() and sha(target) == e["sha256"]):
            print(f"下载 {e['label']}（{e['mb']} MB）…", flush=True)
            download(e["url"], target)
            if sha(target) != e["sha256"]:
                target.unlink()
                sys.exit(f"{e['label']} 校验不通过，已删除，没有使用。")
        ofl = dest / f"{i}-OFL.txt"
        if not ofl.exists():
            download(e["ofl_url"], ofl)
        print(f"{i} -> {target}", flush=True)

EXTRA = "田日中文应abcAbgyH0123456789.,:"
ASCII = "".join(chr(c) for c in range(0x20, 0x7F))

def cut(src, chars, target):
    f = TTFont(src, fontNumber=0, recalcTimestamp=False)
    o = subset.Options(); o.layout_features = ["*"]; o.hinting = False; o.notdef_outline = True; o.name_IDs = ["*"]; o.name_languages = ["*"]; o.name_legacy = True
    s = subset.Subsetter(o); s.populate(text=chars); s.subset(f); f.save(target); f.close()
    return str(target)

def cmd_preview(argv):
    ap = argparse.ArgumentParser(); ap.add_argument("--ws", required=True); ap.add_argument("--params", required=True); ap.add_argument("--out", required=True); ap.add_argument("--ids", nargs="*")
    a = ap.parse_args(argv)
    groups, params = load_groups(a.ws), load_params(a.params)
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    made = []
    for gid, ps in params.items():
        if a.ids and gid not in a.ids: continue
        g = copy.deepcopy(groups[gid])
        chars = "".join(HEAD + BODY) + g["name"] + EXTRA + ASCII + "Text Display 参考线：灰=全角字框蓝=表意字框红=表意字框中线绿虚线=西文基线/大写高·px"
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            tmp = Path(tmp)
            g["chinese"]["source"] = cut(g["chinese"]["source"], chars, tmp / "zh.ttf")
            g["latin"]["source"] = cut(g["latin"]["source"], chars, tmp / "en.ttf")
            build = tmp / "build"; build.mkdir()
            files = {}
            for style in ("Text", "Display"):
                work = tmp / style; work.mkdir()
                files[style], _ = build_one(g, style, ps[style], build, work)
            made.append(render(gid, groups[gid], ps, files, out))
        print(f"预览图：{made[-1]}", flush=True)
    if len(made) > 1:
        imgs = [Image.open(p) for p in made]; w = max(i.width for i in imgs); h = sum(i.height for i in imgs)
        sheet = Image.new("RGB", (w, h), PAPER); y = 0
        for i in imgs:
            sheet.paste(i, (0, y)); y += i.height
        sheet.save(out / "candidates.png"); print(f"对比图：{out / 'candidates.png'}")

KINDS = [
    ("OFL-1.1", r"SIL\s+Open\s+Font\s+License|OFL|openfontlicense|scripts\.sil\.org/OFL"),
    ("Apache-2.0", r"Apache\s+License"),
    ("GPL", r"GNU\s+General\s+Public\s+License|\bGPL"),
    ("IPA", r"IPA\s+Font\s+License"),
    ("Ubuntu", r"Ubuntu\s+Font\s+Licen[cs]e"),
]

def inspect(path):
    f = TTFont(path, lazy=True, fontNumber=0)
    n = f["name"]
    text = " ".join(filter(None, (n.getDebugName(i) for i in (0, 13, 14))))
    kinds = [k for k, rx in KINDS if re.search(rx, text, re.I)]
    rfn = []
    for m in re.finditer(r"Reserved\s+Font\s+Names?", text, re.I):
        tail = re.split(r"(?<=[.;])\s|This Font Software", text[m.end(): m.end() + 160])[0]
        rfn += re.findall(r"[\"'“‘<]([^\"'”’>]+)[\"'”’>]", tail)
    return {
        "file": path,
        "family": n.getDebugName(16) or n.getDebugName(1),
        "copyright": n.getDebugName(0),
        "license": kinds or ["unknown"],
        "license_url": n.getDebugName(14),
        "reserved_font_names": sorted({r.strip() for r in rfn if r.strip()}),
        "fsType": f["OS/2"].fsType,
    }

def cmd_license(argv):
    paths = [a for a in argv if not a.startswith("--")]
    rows = [inspect(p) for p in paths]
    if "--json" in argv:
        print(json.dumps(rows, ensure_ascii=False, indent=2))
    ok = True
    for r in rows:
        lic = "/".join(r["license"])
        good = r["license"] == ["OFL-1.1"]
        ok &= good
        print(f"{'✅' if good else '⚠️'} {r['family']}: {lic}")
        print(f"   版权：{r['copyright']}")
        if r["reserved_font_names"]:
            print(f"   保留字体名（新名字不能包含）：{', '.join(r['reserved_font_names'])}")
        if r["fsType"] & 0x2:
            print("   ⚠️ fsType 标记为受限嵌入，需要人工确认授权。")
    if not ok:
        print("\n有字体不是纯 OFL 1.1：先停下来问用户，是换字体，还是只做自用不分发。")
        print("注意：字体内的 name 表可能不完整，以随字体发布的 LICENSE / OFL.txt 原文为准。")
        sys.exit(2)

def cmd_candidates(argv):
    ap = argparse.ArgumentParser(); ap.add_argument("--ws", required=True); ap.add_argument("--pairs", nargs="+", required=True); ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    fonts = {e["id"]: e for e in json.loads((SKILL / "references" / "catalog.json").read_text(encoding="utf-8"))["fonts"]}
    pairs = [p.split("+") for p in a.pairs]
    for zh, en in pairs:
        if fonts.get(zh, {}).get("role") != "chinese" or fonts.get(en, {}).get("role") != "latin":
            sys.exit(f"{zh}+{en}：要写成 中文字体+西文字体，且都在清单里。")
    cmd_fetch(["--ws", a.ws, "--ids", *sorted({i for p in pairs for i in p})])
    dl = Path(a.ws) / "downloads"; ids = []
    for n, (zh, en) in enumerate(pairs, 1):
        gid, z, e = f"C{n}", fonts[zh], fonts[en]; ids.append(gid)
        args = ["--ws", a.ws, "--id", gid, "--theme", f"Candidate{n}", "--zh-name", f"{z['label'].split('（')[0]} × {e['label']}",
                "--chinese", str(dl / z["file"]), "--latin", str(dl / e["file"]), "--chinese-label", z["label"], "--latin-label", e["label"]]
        for k, v in z.get("start", {}).items(): args += ["--chinese-var", f"{k}={v}"]
        for k, v in e.get("start", {}).items(): args += ["--latin-var", f"{k}={v}"]
        cmd_add(args)
    cmd_auto(["--ws", a.ws, "--ids", *ids, "--out", a.out])


def cmd_tune(argv):
    ap = argparse.ArgumentParser(); ap.add_argument("--ws", required=True); ap.add_argument("--port", type=int, default=8777)
    a = ap.parse_args(argv)
    root = Path(a.ws) / "tuner"
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(root))
    print(f"调校台：http://localhost:{a.port}  （Ctrl+C 停止）", flush=True)
    http.server.ThreadingHTTPServer(("127.0.0.1", a.port), handler).serve_forever()

COMMANDS = {"license": cmd_license, "fetch": cmd_fetch, "candidates": cmd_candidates, "preview": cmd_preview, "add": cmd_add, "auto": cmd_auto,
            "build": cmd_build, "verify": cmd_verify, "specimen": cmd_specimen, "check-params": cmd_check, "tune": cmd_tune}

if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in COMMANDS:
        sys.exit(__doc__)
    COMMANDS[sys.argv[1]](sys.argv[2:])
