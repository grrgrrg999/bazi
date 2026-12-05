#!/usr/bin/env python3
"""四柱八字确定性排盘脚本。

历法、四柱、藏干、十神、大运由 lunar_python 计算；口径见输出的 ruleset 字段，
藏干与十神规则对应 references/tiangan-dizhi.md。模型只读脚本输出做解读，不手排。
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from lunar_python import Lunar, Solar

from calendar_core import (
    apply_true_solar_time,
    clock_warnings,
    hour_boundary_warning,
    parse_datetime_string,
    parse_gender,
    run_cli,
    validate_leap_month,
)

DEFAULT_RULESET = "bazi-ziping-v1"
STEMS = "甲乙丙丁戊己庚辛壬癸"
STEM_WUXING = "木木火火土土金金水水"

# lunar_python EightChar 的 sect：1 = 23:00 起日柱取次日；2 = 夜子时，日柱仍取当日
LATE_ZI_RULES = {
    "next_day": (1, "23:00 起换日，日柱取次日（早晚子不分），与本仓库紫微斗数、奇门遁甲脚本口径相同（用户口径为 23 点换日时使用）"),
    "same_day": (2, "夜子时（默认）：23:00-00:00 日柱仍取当日，时柱按次日日干起子时"),
}
MISSING_TIME = "缺少出生时间：八字时柱需要出生时辰，请先向用户确认"
JIE_WARNING_HOURS = 24
PILLAR_KEYS = ("year", "month", "day", "time")
ZHI = "子丑寅卯辰巳午未申酉戌亥"
ZHI_WUXING = "水土木木土火火土金金土水"
ELEMENTS = "木火土金水"
STEM_ELEMENT = dict(zip(STEMS, STEM_WUXING))
ZHI_ELEMENT = dict(zip(ZHI, ZHI_WUXING))
GENERATES = {"木": "火", "火": "土", "土": "金", "金": "水", "水": "木"}
CONTROLS = {"木": "土", "土": "水", "水": "火", "火": "金", "金": "木"}
# 藏干按 references/tiangan-dizhi.md 的顺序计分：本气 1、中气 0.5、余气 0.2
# （lunar_python 的藏干顺序与参考表不同，不能按下标取值）
HIDDEN_STEMS_BY_ZHI = {"子": "癸", "丑": "己辛癸", "寅": "甲丙戊", "卯": "乙",
                       "辰": "戊乙癸", "巳": "丙戊庚", "午": "丁己", "未": "己丁乙",
                       "申": "庚壬戊", "酉": "辛", "戌": "戊辛丁", "亥": "壬甲"}
HIDDEN_WEIGHTS = (1.0, 0.5, 0.2)
# 月令为提纲：月支藏干按双倍计，得令通过月支加倍进入判定
MONTH_WEIGHT = 2.0
USE_ROLES = {"克泄耗": ("官杀", "财", "食伤"), "生扶": ("印", "比劫")}
AVOID_ROLES = {"克泄耗": ("比劫", "印"), "生扶": ("财", "官杀", "食伤")}

# 地支关系（rules 见 references/tiangan-dizhi.md）
LIU_HE = {"子丑": "土", "寅亥": "木", "卯戌": "火", "辰酉": "金", "巳申": "水", "午未": "土"}
LIU_CHONG = ("子午", "丑未", "寅申", "卯酉", "辰戌", "巳亥")
LIU_HAI = ("子未", "丑午", "寅巳", "卯辰", "申亥", "酉戌")
SAN_HE = (("申子辰", "水"), ("亥卯未", "木"), ("寅午戌", "火"), ("巳酉丑", "金"))
SAN_XING = (("寅巳申", "无恩之刑"), ("丑戌未", "恃势之刑"))
XING_PAIRS = {"子卯": "无礼之刑", "寅巳": "无恩之刑", "巳申": "无恩之刑", "寅申": "无恩之刑",
              "丑戌": "恃势之刑", "戌未": "恃势之刑", "丑未": "恃势之刑"}
SELF_XING = "辰午酉亥"
LIU_HE_MAP = {frozenset(pair): hua for pair, hua in LIU_HE.items()}
CHONG_MAP = {frozenset(pair) for pair in LIU_CHONG}
HAI_MAP = {frozenset(pair) for pair in LIU_HAI}
XING_MAP = {frozenset(pair): note for pair, note in XING_PAIRS.items()}


def normalize_input(payload: dict[str, Any]) -> dict[str, Any]:
    calendar_type = str(payload.get("calendar_type") or "solar").strip().lower()
    raw_input = payload.get("birth_time")
    if raw_input in (None, ""):
        raise ValueError("缺少 birth_time")

    if isinstance(raw_input, dict):
        if "hour" not in raw_input:
            raise ValueError(MISSING_TIME)
        raw = {key: int(raw_input.get(key, 0)) for key in ("year", "month", "day", "hour", "minute")}
        is_leap = bool(raw_input.get("is_leap_month", False))
    else:
        raw = parse_datetime_string(str(raw_input), MISSING_TIME)
        is_leap = bool(payload.get("is_leap_month", False))

    if not (0 <= raw["hour"] <= 23 and 0 <= raw["minute"] <= 59):
        raise ValueError("出生时间超出范围，小时应为 0-23，分钟 0-59")

    if calendar_type == "solar":
        civil = datetime(raw["year"], raw["month"], raw["day"], raw["hour"], raw["minute"])
    elif calendar_type == "lunar":
        if is_leap:
            validate_leap_month(raw["year"], raw["month"])
        month = -raw["month"] if is_leap else raw["month"]
        civil = to_datetime(Lunar.fromYmdHms(raw["year"], month, raw["day"], raw["hour"], raw["minute"], 0).getSolar())
    else:
        raise ValueError(f"不支持的 calendar_type: {calendar_type}（只接受 solar 或 lunar）")

    late_zi_rule = payload.get("late_zi_rule") or "same_day"
    if late_zi_rule not in LATE_ZI_RULES:
        raise ValueError(f"late_zi_rule 只接受 {sorted(LATE_ZI_RULES)}")

    birth, true_solar = apply_true_solar_time(payload, civil)
    return {
        "calendar_type": calendar_type,
        "original_birth_time": raw_input,
        "civil": civil,
        "birth": birth,
        "true_solar_time": true_solar,
        "gender": parse_gender(payload.get("gender"), "性别决定大运顺逆"),
        "late_zi_rule": late_zi_rule,
    }


def to_datetime(solar: Solar) -> datetime:
    return datetime(solar.getYear(), solar.getMonth(), solar.getDay(), solar.getHour(), solar.getMinute(), solar.getSecond())


def build_pillar(eight_char: Any, key: str) -> dict[str, Any]:
    prefix = key.capitalize()

    def get(name: str) -> Any:
        return getattr(eight_char, f"get{prefix}{name}")()

    gan = get("Gan")
    wuxing = get("WuXing")
    hide_gan = get("HideGan")
    return {
        "ganzhi": getattr(eight_char, f"get{prefix}")(),
        "gan": gan,
        "zhi": get("Zhi"),
        "gan_wuxing": wuxing[0],
        "zhi_wuxing": wuxing[1],
        "gan_yinyang": "阳" if STEMS.index(gan) % 2 == 0 else "阴",
        "shishen_gan": get("ShiShenGan"),
        "hide_gan": [{"gan": g, "shishen": s} for g, s in zip(hide_gan, get("ShiShenZhi"))],
        "nayin": get("NaYin"),
        "dishi": get("DiShi"),
        "xun": get("Xun"),
        "xunkong": get("XunKong"),
    }


def element_roles(day_element: str) -> dict[str, str]:
    """十神五组对应的五行：比劫、印、食伤、财、官杀。"""
    yin = next(element for element in ELEMENTS if GENERATES[element] == day_element)
    officer = next(element for element in ELEMENTS if CONTROLS[element] == day_element)
    return {"比劫": day_element, "印": yin, "食伤": GENERATES[day_element],
            "财": CONTROLS[day_element], "官杀": officer}


def pick_yongshen(day_element: str, verdict: str, ratio: float) -> dict[str, Any]:
    """扶抑法取用：偏强取克泄耗、偏弱取生扶；中和按占比在 0.5 两侧取参考。"""
    roles = element_roles(day_element)
    directive = "克泄耗" if ratio > 0.5 else "生扶"
    return {
        "method": "扶抑",
        "strength": verdict,
        "directive": directive,
        "yongshen": [{"role": role, "element": roles[role]} for role in USE_ROLES[directive]],
        "jishen": [{"role": role, "element": roles[role]} for role in AVOID_ROLES[directive]],
    }


def analyze_wuxing(pillars: dict[str, Any], day_master: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    """五行力量（天干 1 分 + 藏干本气/中气/余气加权，月支加倍）、日主强弱与扶抑用神。"""
    scores = {element: 0.0 for element in ELEMENTS}
    visible = {element: 0 for element in ELEMENTS}
    for key in PILLAR_KEYS:
        pillar = pillars[key]
        scores[pillar["gan_wuxing"]] += 1.0
        visible[pillar["gan_wuxing"]] += 1
        visible[pillar["zhi_wuxing"]] += 1
        multiplier = MONTH_WEIGHT if key == "month" else 1.0
        for hidden in pillar["hide_gan"]:
            weight = HIDDEN_WEIGHTS[HIDDEN_STEMS_BY_ZHI[pillar["zhi"]].index(hidden["gan"])] * multiplier
            scores[STEM_ELEMENT[hidden["gan"]]] += weight

    total = sum(scores.values())
    me = day_master["wuxing"]
    yin = next(element for element in ELEMENTS if GENERATES[element] == me)
    support = scores[me] + scores[yin]
    ratio = support / total

    month_element = ZHI_ELEMENT[pillars["month"]["zhi"]]
    if month_element == me:
        season = "旺"
    elif GENERATES[month_element] == me:
        season = "相"
    elif GENERATES[me] == month_element:
        season = "休"
    elif CONTROLS[me] == month_element:
        season = "囚"
    else:
        season = "死"

    roots = [{"pillar": key, "branch": pillars[key]["zhi"]} for key in PILLAR_KEYS
             if any(STEM_ELEMENT[hidden["gan"]] == me for hidden in pillars[key]["hide_gan"])]
    supporting_stems = [{"pillar": key, "gan": pillars[key]["gan"]} for key in PILLAR_KEYS
                        if key != "day" and STEM_ELEMENT[pillars[key]["gan"]] in (me, yin)]
    verdict = "偏强" if ratio > 0.55 else "偏弱" if ratio < 0.45 else "中和"

    wuxing = {
        "scores": {element: round(score, 2) for element, score in scores.items()},
        "visible_counts": visible,
        # 八个字的表面五行都会计分，所以力量为 0 即八个字与藏干都不见
        "missing": [element for element in ELEMENTS if scores[element] == 0],
    }
    strength = {
        "verdict": verdict,
        "support_ratio": round(ratio, 2),
        "support_elements": [me, yin],
        "factors": {
            "season": season,
            "de_ling": season in ("旺", "相"),
            "de_di": bool(roots),
            "roots": roots,
            "de_shi": len(supporting_stems) >= 2,
            "supporting_stems": supporting_stems,
        },
    }
    return wuxing, strength, pick_yongshen(me, verdict, ratio)


def branch_relations(items: list[tuple[str, str]]) -> dict[str, list[dict[str, Any]]]:
    """地支两两比较：六合、三合、六冲、相刑（含三刑、自刑）、六害。items 为（位置标签, 地支）。"""
    present = {zhi for _, zhi in items}
    result: dict[str, list[dict[str, Any]]] = {"liuhe": [], "sanhe": [], "chong": [], "xing": [], "hai": []}

    def add(bucket: str, kind: str, group: list[tuple[str, str]], **extra: Any) -> None:
        result[bucket].append({"type": kind, "branches": [zhi for _, zhi in group],
                               "pillars": [key for key, _ in group], **extra})

    def positions(order: str) -> list[tuple[str, str]]:
        chosen, used = [], set()
        for zhi in order:
            key = next(key for key, value in items if value == zhi and key not in used)
            used.add(key)
            chosen.append((key, zhi))
        return chosen

    full_xing = [combo for combo in SAN_XING if all(zhi in present for zhi in combo[0])]
    for combo, note in full_xing:
        add("xing", "三刑", positions(combo), note=note)
    xing_covered = [frozenset(combo) for combo, _ in full_xing]

    for index, (key_a, zhi_a) in enumerate(items):
        for key_b, zhi_b in items[index + 1:]:
            pair = frozenset((zhi_a, zhi_b))
            group = [(key_a, zhi_a), (key_b, zhi_b)]
            if pair in LIU_HE_MAP:
                add("liuhe", "六合", group, hua=LIU_HE_MAP[pair])
            if pair in CHONG_MAP:
                add("chong", "六冲", group)
            if pair in HAI_MAP:
                add("hai", "六害", group)
            if zhi_a == zhi_b and zhi_a in SELF_XING:
                add("xing", "相刑", group, note="自刑")
            elif zhi_a != zhi_b and pair in XING_MAP and not any(pair < covered for covered in xing_covered):
                add("xing", "相刑", group, note=XING_MAP[pair])

    for combo, hua in SAN_HE:
        if all(zhi in present for zhi in combo):
            add("sanhe", "三合", positions(combo), hua=hua)
    return result


def suiyun_relations(pillars: dict[str, Any], dayun_ganzhi: str | None,
                     liunian_ganzhi: str) -> dict[str, list[dict[str, Any]]]:
    """大运支、流年支并入四柱用同一套表比较，只保留涉及大运/流年的条目。

    交运前（大运 index 0）没有真正的大运，dayun_ganzhi 传 None，只比较流年，
    避免把月柱当大运重复报一遍。
    """
    items = [(key, pillars[key]["zhi"]) for key in PILLAR_KEYS]
    if dayun_ganzhi:
        items.append(("dayun", dayun_ganzhi[1]))
    items.append(("liunian", liunian_ganzhi[1]))
    relations = branch_relations(items)
    return {bucket: [entry for entry in entries if {"dayun", "liunian"} & set(entry["pillars"])]
            for bucket, entries in relations.items()}


def suiyun_combination(dayun_ganzhi: str | None, liunian_ganzhi: str) -> str | None:
    """岁运并临（干支相同）或岁运反吟（天干相克且地支六冲）；两者互斥，无大运则为 None。"""
    if not dayun_ganzhi:
        return None
    if dayun_ganzhi == liunian_ganzhi:
        return "岁运并临"
    dayun_element, liunian_element = STEM_ELEMENT[dayun_ganzhi[0]], STEM_ELEMENT[liunian_ganzhi[0]]
    stem_clash = CONTROLS[dayun_element] == liunian_element or CONTROLS[liunian_element] == dayun_element
    branch_clash = frozenset((dayun_ganzhi[1], liunian_ganzhi[1])) in CHONG_MAP
    return "岁运反吟" if stem_clash and branch_clash else None


def build_output(payload: dict[str, Any]) -> dict[str, Any]:
    info = normalize_input(payload)
    birth = info["birth"]
    lunar = Solar.fromYmdHms(birth.year, birth.month, birth.day, birth.hour, birth.minute, birth.second).getLunar()
    sect, late_zi_text = LATE_ZI_RULES[info["late_zi_rule"]]
    eight_char = lunar.getEightChar()
    eight_char.setSect(sect)
    pillars = {key: build_pillar(eight_char, key) for key in PILLAR_KEYS}

    boundary = hour_boundary_warning(birth.hour, birth.minute, "时柱会改变")
    warnings = ([boundary] if boundary else []) + clock_warnings(payload, info["civil"])
    day_rollover = birth.hour == 23 and info["late_zi_rule"] == "next_day"
    if day_rollover:
        warnings.append("出生于 23 点后，已按次日排日柱；若用户既定口径为夜子时，请改用 late_zi_rule=same_day 重排。")
    elif birth.hour == 23:
        warnings.append("出生于 23 点后，按夜子时口径日柱仍取当日、时柱按次日日干起子时；若用户口径为 23 点换日，请改用 late_zi_rule=next_day 重排。")
    if lunar.getYearGanIndexExact() != (birth.year - 4) % 10:
        warnings.append(f"出生于 {birth.year} 年立春前，年柱属上一年；大运与流年的虚岁按公历年计，比按立春/农历年算的虚岁少 1 岁，向用户报年龄时请说明。")

    prev_jie, next_jie = lunar.getPrevJie(), lunar.getNextJie()
    jie_info = {}
    for label, jie in (("prev_jie", prev_jie), ("next_jie", next_jie)):
        jie_time = to_datetime(jie.getSolar())
        jie_info[label] = {"name": jie.getName(), "time": jie_time.isoformat(sep=" ")}
        hours = abs((jie_time - birth).total_seconds()) / 3600
        if hours < JIE_WARNING_HOURS:
            pillar = "年柱与月柱" if jie.getName() == "立春" else "月柱"
            warnings.append(f"出生时间距节气 {jie.getName()}（{jie_time:%Y-%m-%d %H:%M}）仅 {hours:.1f} 小时，出生时间有误差时{pillar}可能改变，请向用户确认准确时间。")

    yun = eight_char.getYun(1 if info["gender"] == "男" else 0, 1)
    periods = []
    for da_yun in yun.getDaYun():
        periods.append({
            "index": da_yun.getIndex(),
            # 交运前以月柱干支为大运（references/prompt-template.md 排运规则）
            "ganzhi": da_yun.getGanZhi() or pillars["month"]["ganzhi"],
            "start_age": da_yun.getStartAge(),
            "end_age": da_yun.getEndAge(),
            "start_year": da_yun.getStartYear(),
            "end_year": da_yun.getEndYear(),
        })

    day_master = {
        "gan": pillars["day"]["gan"],
        "wuxing": STEM_WUXING[STEMS.index(pillars["day"]["gan"])],
        "yinyang": pillars["day"]["gan_yinyang"],
    }
    wuxing, strength, yongshen = analyze_wuxing(pillars, day_master)

    output: dict[str, Any] = {
        "normalized_input": {
            "calendar_type": info["calendar_type"],
            "original_birth_time": info["original_birth_time"],
            "civil_solar_datetime": info["civil"].isoformat(sep=" ", timespec="minutes"),
            "true_solar_time": info["true_solar_time"],
            "gender": info["gender"],
            "late_zi_rule": info["late_zi_rule"],
        },
        "ruleset": {
            "id": str(payload.get("ruleset") or DEFAULT_RULESET),
            "source": "references/tiangan-dizhi.md；历法与四柱由 lunar_python 计算",
            "year_rule": "以立春交节时刻换年。",
            "month_rule": "以十二节交节时刻换月，月干按年上起月法。",
            "late_zi_rule": late_zi_text,
            "yun_rule": "阳年男、阴年女顺排，阴年男、阳年女逆排；起运岁数 = 出生至下一个（顺）或上一个（逆）节的天数 ÷ 3（3 天 1 年、1 天 4 个月、1 个时辰 10 天）。",
            "age_rule": "虚岁 = 公历年 − 出生公历年 + 1（lunar_python 口径，立春前出生者比农历虚岁少 1）；交运前以月柱为大运；流年 query_year 为公历年，流年干支取该年立春后的干支。",
            "time_rule": "按真太阳时排盘（经度时差 + 均时差，见 normalized_input.true_solar_time）。" if info["true_solar_time"] else "按输入的民用时间排盘，未做真太阳时校正。",
            "wuxing_rule": "五行力量 = 四柱天干各 1 + 地支藏干本气 1、中气 0.5、余气 0.2（藏干顺序按 references/tiangan-dizhi.md），月支为提纲，藏干加倍；visible_counts 为八个字表面五行个数，missing 为力量为 0 的五行。帮身 = 比劫（同我）+ 印（生我），verdict 只看月令加权后的帮身占比（> 0.55 偏强、< 0.45 偏弱、其间中和）；得令/得地/得势是同一占比的拆解，其中得令（月令旺相）已通过月支加倍计入判定，其余柱克泄过重时仍可判偏弱，三者不单独另加权重。只讲倾向。",
            "yongshen_rule": "扶抑法：帮身占比 > 0.5 取克泄耗为用（官杀 > 财 > 食伤）、比劫与印为忌，< 0.5 取生扶为用（印 > 比劫）、财官食伤为忌；中和者按 0.5 两侧取参考。调候（寒暖燥湿）与从格、化格未纳入。",
            "relation_rule": "地支关系按四柱两两比较，取六合、三合、六冲、相刑（含三刑、自刑）、六害，见 relations；query_year 时把大运支、流年支并入同一套表比较（liunian.relations），并标出岁运并临（大运流年干支相同）与岁运反吟（天干相克且地支六冲），见 liunian.combination（无则为 null）；合化与刑名以 references/tiangan-dizhi.md 为准。",
        },
        "calendar": {
            "lunar_text": f"{lunar.getYearInGanZhi()}年{lunar.getMonthInChinese()}月{lunar.getDayInChinese()} {lunar.getTimeZhi()}时",
            "day_rollover_applied": day_rollover,
            **jie_info,
        },
        "day_master": day_master,
        "day_master_strength": strength,
        "yongshen": yongshen,
        "wuxing": wuxing,
        "pillars": pillars,
        "relations": branch_relations([(key, pillars[key]["zhi"]) for key in PILLAR_KEYS]),
        "dayun": {
            "direction": "顺排" if yun.isForward() else "逆排",
            "start": {
                "years": yun.getStartYear(),
                "months": yun.getStartMonth(),
                "days": yun.getStartDay(),
                "hours": yun.getStartHour(),
                "solar_date": yun.getStartSolar().toYmd(),
            },
            "periods": periods,
        },
        "warnings": warnings,
    }

    query_year = payload.get("query_year")
    if query_year not in (None, ""):
        query_year = int(query_year)
        da_yun = next((d for d in yun.getDaYun() if d.getStartYear() <= query_year <= d.getEndYear()), None)
        if da_yun is None:
            raise ValueError(f"query_year {query_year} 不在大运范围 {periods[0]['start_year']}-{periods[-1]['end_year']} 内")
        liu_nian = next(n for n in da_yun.getLiuNian() if n.getYear() == query_year)
        active_dayun = da_yun.getGanZhi()
        liunian_ganzhi = liu_nian.getGanZhi()
        output["liunian"] = {
            "year": query_year,
            "ganzhi": liunian_ganzhi,
            "age": liu_nian.getAge(),
            # 交运前没有真正的大运，展示仍按惯例用月柱
            "dayun_ganzhi": active_dayun or pillars["month"]["ganzhi"],
            "relations": suiyun_relations(pillars, active_dayun, liunian_ganzhi),
            "combination": suiyun_combination(active_dayun, liunian_ganzhi),
        }
    return output


def main() -> int:
    return run_cli(build_output, "Compute a structured bazi chart payload.")


if __name__ == "__main__":
    raise SystemExit(main())
