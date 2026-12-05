"""bazi_cli.py 测试。

四柱用独立的纯算术推算（六十甲子序数、五虎遁、五鼠遁、甲子日基准）核对，
不调用 lunar_python；藏干与十神核对 references/tiangan-dizhi.md，确保脚本与参考表一致。
"""
import random
import re
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest

from bazi_cli import branch_relations, build_output, suiyun_combination

STEMS = "甲乙丙丁戊己庚辛壬癸"
BRANCHES = "子丑寅卯辰巳午未申酉戌亥"
REFERENCE = (Path(__file__).resolve().parents[2] / "references" / "tiangan-dizhi.md").read_text(encoding="utf-8")

# 十二节的公历日期（1900-2100 年间实际日期在此 ±1 天内），值为该节起始的月支
NOMINAL_JIE = [(1, 6, "丑"), (2, 4, "寅"), (3, 6, "卯"), (4, 5, "辰"), (5, 6, "巳"), (6, 6, "午"),
               (7, 7, "未"), (8, 8, "申"), (9, 8, "酉"), (10, 8, "戌"), (11, 7, "亥"), (12, 7, "子")]
JIAZI_DAY = date(1949, 10, 1)  # 甲子日


def _chart(birth_time, gender="男", **extra):
    return build_output({"birth_time": birth_time, "gender": gender, **extra})


def _ganzhi(index):
    return STEMS[index % 10] + BRANCHES[index % 12]


def _sexagenary(gz):
    return next(i for i in range(60) if _ganzhi(i) == gz)


def _near_jie(d):
    return any(abs((d - date(d.year, m, day)).days) <= 3 for m, day, _ in NOMINAL_JIE)


def _expected_pillars(dt, late_zi_rule="same_day"):
    """纯算术四柱：立春换年、节换月；next_day 23:00 换日，same_day 日柱不换、时干按次日起。"""
    d = dt.date()
    year = d.year if (d.month, d.day) >= (2, 4) else d.year - 1
    year_gz = _ganzhi(year - 4)

    month_branch = "子"  # 12 月 7 日之后、次年 1 月 6 日之前
    for m, day, branch in NOMINAL_JIE:
        if (d.month, d.day) >= (m, day):
            month_branch = branch
    offset = (BRANCHES.index(month_branch) - 2) % 12  # 寅月为正月
    month_stem = (STEMS.index(year_gz[0]) % 5 * 2 + 2 + offset) % 10
    month_gz = STEMS[month_stem] + month_branch

    next_day_gz = _ganzhi((d + timedelta(days=1) - JIAZI_DAY).days)
    day_gz = _ganzhi((d - JIAZI_DAY).days)
    if dt.hour == 23 and late_zi_rule == "next_day":
        day_gz = next_day_gz

    hour_branch = (dt.hour + 1) // 2 % 12
    hour_day_stem = next_day_gz[0] if dt.hour == 23 else day_gz[0]
    hour_stem = (STEMS.index(hour_day_stem) % 5 * 2 + hour_branch) % 10
    return [year_gz, month_gz, day_gz, STEMS[hour_stem] + BRANCHES[hour_branch]]


def _pillars(output):
    return [output["pillars"][k]["ganzhi"] for k in ("year", "month", "day", "time")]


class TestPillarsAgainstArithmetic:
    def test_random_dates(self):
        rng = random.Random(20261122)
        checked = 0
        while checked < 1500:
            dt = datetime(1901, 1, 1) + timedelta(minutes=rng.randrange(199 * 365 * 24 * 60))
            if _near_jie(dt.date()):
                continue
            assert _pillars(_chart(dt.strftime("%Y-%m-%d %H:%M"))) == _expected_pillars(dt), dt
            checked += 1

    def test_random_late_zi_next_day(self):
        rng = random.Random(23)
        for _ in range(200):
            dt = datetime(1901, 1, 1, 23, rng.randrange(60)) + timedelta(days=rng.randrange(199 * 365))
            if _near_jie(dt.date()):
                continue
            output = _chart(dt.strftime("%Y-%m-%d %H:%M"), late_zi_rule="next_day")
            assert _pillars(output) == _expected_pillars(dt, "next_day"), dt

    def test_known_chart(self):
        assert _pillars(_chart("1990-05-15 10:00")) == ["庚午", "辛巳", "庚辰", "辛巳"]


class TestJieBoundary:
    def test_lichun_switches_year_and_month_at_exact_time(self):
        # 2024 立春 02-04 16:27
        before, after = _chart("2024-02-04 16:00"), _chart("2024-02-04 17:00")
        assert _pillars(before)[:2] == ["癸卯", "乙丑"]
        assert _pillars(after)[:2] == ["甲辰", "丙寅"]
        assert any("节气" in w for w in before["warnings"])

    @pytest.mark.parametrize("birth", ["2024-03-05 08:00", "2024-03-05 12:00", "2024-02-04 16:26", "2024-02-04 16:28"])
    def test_prev_and_next_jie_bracket_birth_on_jie_day(self, birth):
        # 2024 惊蛰 03-05 10:22，立春 02-04 16:27：交节当天也要按时刻分前后
        calendar = _chart(birth)["calendar"]
        assert calendar["prev_jie"]["time"] <= birth + ":00" < calendar["next_jie"]["time"]

    def test_far_from_jie_has_no_jie_warning(self):
        assert not any("节气" in w for w in _chart("1990-05-15 10:00")["warnings"])


class TestLateZi:
    def test_same_day_is_default(self):
        output = _chart("1990-05-10 23:30")
        # 夜子时：日柱仍取当日乙亥，时柱按次日日干起子时
        assert _pillars(output)[2:] == ["乙亥", "戊子"]
        assert output["calendar"]["day_rollover_applied"] is False
        assert output["normalized_input"]["late_zi_rule"] == "same_day"
        assert any("夜子时" in w for w in output["warnings"])

    def test_next_day(self):
        output = _chart("1990-05-10 23:30", late_zi_rule="next_day")
        assert _pillars(output)[2:] == ["丙子", "戊子"]
        assert output["calendar"]["day_rollover_applied"] is True

    def test_before_23_unaffected(self):
        assert _pillars(_chart("1990-05-10 22:59"))[2] == "乙亥"


class TestReferenceConsistency:
    def _hidden_table(self):
        rows = re.findall(r"^\| ([子丑寅卯辰巳午未申酉戌亥]) \|.*\| ([甲乙丙丁戊己庚辛壬癸]+) \|$", REFERENCE, re.M)
        assert len(rows) == 12
        return dict(rows)

    def test_hidden_stems_match_reference(self):
        table = self._hidden_table()
        for zhi in BRANCHES:
            # 找一个时支为 zhi 的时刻
            hour = (BRANCHES.index(zhi) * 2 - 1) % 24 + 1 if zhi != "子" else 0
            hide = [h["gan"] for h in _chart(f"1990-05-15 {hour:02d}:30")["pillars"]["time"]["hide_gan"]]
            assert set(hide) == set(table[zhi]), zhi
            assert hide[0] == table[zhi][0], f"{zhi} 本气"

    def test_shishen_matches_reference_rule(self):
        relation = {}
        for line in re.findall(r"^\| (生我|同我|我生|我克|克我) \| (\S+) \| (\S+) \|$", REFERENCE, re.M):
            relation[line[0]] = (re.sub(r"（.*）", "", line[1]), re.sub(r"（.*）", "", line[2]))
        assert len(relation) == 5
        element = "木木火火土土金金水水"
        gen = {"木": "火", "火": "土", "土": "金", "金": "水", "水": "木"}
        ctl = {"木": "土", "土": "水", "水": "火", "火": "金", "金": "木"}

        def expect(me, other):
            a, b = element[STEMS.index(me)], element[STEMS.index(other)]
            kind = ("同我" if a == b else "我生" if gen[a] == b else "生我" if gen[b] == a
                    else "我克" if ctl[a] == b else "克我")
            return relation[kind][0 if STEMS.index(me) % 2 == STEMS.index(other) % 2 else 1]

        rng = random.Random(7)
        for _ in range(200):
            dt = datetime(1950, 1, 1) + timedelta(hours=rng.randrange(70 * 365 * 24))
            p = _chart(dt.strftime("%Y-%m-%d %H:%M"))["pillars"]
            me = p["day"]["gan"]
            assert p["day"]["shishen_gan"] == "日主"
            for key in ("year", "month", "time"):
                assert p[key]["shishen_gan"] == expect(me, p[key]["gan"]), (dt, key)
            for key in ("year", "month", "day", "time"):
                for h in p[key]["hide_gan"]:
                    assert h["shishen"] == expect(me, h["gan"]), (dt, key)


class TestDayun:
    @pytest.mark.parametrize("birth,gender", [
        ("1990-05-15 10:00", "男"), ("1990-05-15 10:00", "女"),
        ("1985-11-20 03:15", "男"), ("1985-11-20 03:15", "女"),
    ])
    def test_structure(self, birth, gender):
        output = _chart(birth, gender)
        year_stem = output["pillars"]["year"]["gan"]
        forward = (STEMS.index(year_stem) % 2 == 0) == (gender == "男")
        dayun = output["dayun"]
        assert dayun["direction"] == ("顺排" if forward else "逆排")

        periods = dayun["periods"]
        # 交运前以月柱为大运
        assert periods[0]["ganzhi"] == output["pillars"]["month"]["ganzhi"]
        assert periods[0]["start_age"] == 1
        step = 1 if forward else -1
        month_idx = _sexagenary(output["pillars"]["month"]["ganzhi"])
        birth_year = int(birth[:4])
        for i, period in enumerate(periods[1:], start=1):
            assert period["ganzhi"] == _ganzhi(month_idx + step * i)
            assert period["end_age"] - period["start_age"] == 9
            assert period["start_year"] - birth_year + 1 == period["start_age"]
        for prev, cur in zip(periods, periods[1:]):
            assert cur["start_age"] == prev["end_age"] + 1

    @pytest.mark.parametrize("birth,gender", [
        ("1990-05-15 10:00", "男"), ("1990-05-15 10:00", "女"),
        ("1985-11-20 03:15", "男"), ("2001-08-01 17:40", "女"),
    ])
    def test_start_age_counts_shichen_to_jie(self, birth, gender):
        # 3 天 1 年：按时辰计数，36 个时辰 = 1 年，3 个时辰 = 1 个月，1 个时辰 = 10 天
        output = _chart(birth, gender)
        forward = output["dayun"]["direction"] == "顺排"
        jie = datetime.fromisoformat(output["calendar"]["next_jie" if forward else "prev_jie"]["time"])
        born = datetime.fromisoformat(birth)
        early, late = (born, jie) if forward else (jie, born)
        shichen = (late.date() - early.date()).days * 12 + (late.hour + 1) // 2 % 12 - (early.hour + 1) // 2 % 12
        start = output["dayun"]["start"]
        assert (start["years"], start["months"], start["days"]) == (shichen // 36, shichen % 36 // 3, shichen % 3 * 10)

    def test_liunian(self):
        output = _chart("1990-05-15 10:00", query_year=2026)
        liunian = output["liunian"]
        assert liunian["ganzhi"] == _ganzhi(2026 - 4)
        assert liunian["age"] == 37
        period = next(p for p in output["dayun"]["periods"] if p["start_year"] <= 2026 <= p["end_year"])
        assert liunian["dayun_ganzhi"] == period["ganzhi"]


class TestInput:
    def test_lunar_equals_solar(self):
        # 农历 1990 年四月廿一 = 公历 1990-05-15
        lunar = _chart({"year": 1990, "month": 4, "day": 21, "hour": 10}, calendar_type="lunar")
        assert _pillars(lunar) == _pillars(_chart("1990-05-15 10:00"))

    def test_leap_month(self):
        # 2020 年闰四月初一 = 公历 2020-05-23
        leap = _chart({"year": 2020, "month": 4, "day": 1, "hour": 12, "is_leap_month": True}, calendar_type="lunar")
        assert _pillars(leap) == _pillars(_chart("2020-05-23 12:00"))

    @pytest.mark.parametrize("payload,message", [
        ({"birth_time": "1990-05-15 10:00"}, "gender"),
        ({"birth_time": "1990-05-15", "gender": "男"}, "出生时间"),
        ({"birth_time": {"year": 2021, "month": 4, "day": 1, "hour": 1, "is_leap_month": True},
          "calendar_type": "lunar", "gender": "男"}, "闰4月"),
        ({"birth_time": "1990-05-15 10:00", "gender": "男", "late_zi_rule": "x"}, "late_zi_rule"),
        ({"birth_time": "1990-05-15 10:00", "gender": "男", "query_year": 1980}, "query_year"),
    ])
    def test_rejects_bad_input(self, payload, message):
        with pytest.raises(ValueError, match=message):
            build_output(payload)

    def test_born_before_lichun_warns_about_age(self):
        assert any("立春前" in w for w in _chart("2024-01-10 10:00")["warnings"])
        assert not any("立春前" in w for w in _chart("2024-03-10 10:00")["warnings"])

    def test_hour_boundary_warning(self):
        assert any("时辰交界" in w for w in _chart("1990-05-15 10:58")["warnings"])


class TestTrueSolarTime:
    def test_urumqi_moves_hour_pillar(self):
        # 乌鲁木齐东经 87.6°：北京时间 10:30 约为真太阳时 08:32，巳时变辰时
        output = _chart("1990-12-01 10:30", true_solar_time=True, location={"longitude": 87.6})
        assert output["pillars"]["time"]["zhi"] == "辰"
        assert output["normalized_input"]["true_solar_time"]["true_solar_datetime"].startswith("1990-12-01 08:3")
        assert "真太阳时" in output["ruleset"]["time_rule"]
        assert _chart("1990-12-01 10:30")["pillars"]["time"]["zhi"] == "巳"

    def test_requires_longitude(self):
        with pytest.raises(ValueError, match="longitude"):
            _chart("1990-12-01 10:30", true_solar_time=True)

    def test_china_dst_warning(self):
        assert any("夏令时" in w for w in _chart("1990-05-15 10:00")["warnings"])
        dst_free = _chart("1990-05-15 10:00", true_solar_time=True, location={"longitude": 120})
        assert not any("夏令时" in w for w in dst_free["warnings"])

    def test_dst_warning_follows_location_timezone(self):
        output = _chart("1986-07-01 12:00", location={"timezone": "America/New_York"})
        assert [w for w in output["warnings"] if "夏令时" in w and "Asia/Shanghai" in w] == []


class TestWuxing:
    def test_scores_weight_stems_and_hidden_stems_by_reference(self):
        # 计分口径：天干各 1，藏干按参考表顺序本气 1 / 中气 0.5 / 余气 0.2，月支加倍
        rows = dict(re.findall(r"^\| ([子丑寅卯辰巳午未申酉戌亥]) \|.*\| ([甲乙丙丁戊己庚辛壬癸]+) \|$", REFERENCE, re.M))
        element, stems = "木木火火土土金金水水", "甲乙丙丁戊己庚辛壬癸"
        output = _chart("1990-05-15 10:00")
        expected = {e: 0.0 for e in "木火土金水"}
        for key, pillar in output["pillars"].items():
            expected[pillar["gan_wuxing"]] += 1
            factor = 2 if key == "month" else 1
            for weight, gan in zip((1.0, 0.5, 0.2), rows[pillar["zhi"]]):
                expected[element[stems.index(gan)]] += weight * factor
        assert output["wuxing"]["scores"] == {e: round(v, 2) for e, v in expected.items()}
        assert output["wuxing"]["scores"] == {"木": 0.5, "火": 4.0, "土": 3.0, "金": 4.6, "水": 0.2}
        assert output["wuxing"]["visible_counts"] == {"木": 0, "火": 3, "土": 1, "金": 4, "水": 0}
        assert output["wuxing"]["missing"] == []


class TestDayMasterStrength:
    def test_support_ratio_and_verdict(self):
        output = _chart("1990-05-15 10:00")
        strength = output["day_master_strength"]
        assert strength["support_elements"] == ["金", "土"]
        scores = output["wuxing"]["scores"]
        assert strength["support_ratio"] == 0.62
        assert strength["support_ratio"] == round((scores["金"] + scores["土"]) / sum(scores.values()), 2)
        assert strength["verdict"] == "偏强"

    def test_verdict_tracks_support_ratio(self):
        rng = random.Random(99)
        seen = set()
        for _ in range(150):
            dt = datetime(1950, 1, 1) + timedelta(minutes=rng.randrange(70 * 365 * 24 * 60))
            strength = _chart(dt.strftime("%Y-%m-%d %H:%M"))["day_master_strength"]
            seen.add(strength["verdict"])
            if strength["verdict"] == "偏强":
                assert strength["support_ratio"] >= 0.55
            elif strength["verdict"] == "偏弱":
                assert strength["support_ratio"] <= 0.45
            else:
                assert 0.45 <= strength["support_ratio"] <= 0.55
        assert seen == {"偏强", "偏弱", "中和"}

    def test_season_and_factors(self):
        # 庚金生于巳月（火），火克金为死，不得令；地支巳藏庚为根，天干庚辛辛帮身为势
        strength = _chart("1990-05-15 10:00")["day_master_strength"]
        assert strength["factors"]["season"] == "死"
        assert strength["factors"]["de_ling"] is False
        assert strength["factors"]["de_di"] is True
        assert [r["pillar"] for r in strength["factors"]["roots"]] == ["month", "time"]
        assert strength["factors"]["de_shi"] is True
        assert len(strength["factors"]["supporting_stems"]) == 3

        # 庚金生于酉月为旺，得令；天干只有年干庚帮身，不得势
        strong = _chart("1970-10-07 01:21")["day_master_strength"]
        assert strong["factors"]["season"] == "旺"
        assert strong["factors"]["de_ling"] is True
        assert strong["factors"]["de_shi"] is False
        assert strong["verdict"] == "偏强"

    def test_deling_is_one_component_not_a_verdict(self):
        # 戊戌 戊午 丙子 戊戌：丙火午月得令，但四土泄身、子水克身，仍判偏弱（得令已含在占比里）
        strength = _chart("1958-06-28 19:32")["day_master_strength"]
        assert strength["factors"]["de_ling"] is True
        assert strength["verdict"] == "偏弱"
        assert strength["support_ratio"] == 0.3


class TestYongshen:
    def test_strong_chart_uses_ke_xie_hao(self):
        # 1990-05-15：庚金偏强，用官杀（火）> 财（木）> 食伤（水），忌比劫（金）、印（土）
        assert _chart("1990-05-15 10:00")["yongshen"] == {
            "method": "扶抑",
            "strength": "偏强",
            "directive": "克泄耗",
            "yongshen": [{"role": "官杀", "element": "火"}, {"role": "财", "element": "木"},
                         {"role": "食伤", "element": "水"}],
            "jishen": [{"role": "比劫", "element": "金"}, {"role": "印", "element": "土"}],
        }

    def test_weak_chart_uses_sheng_fu(self):
        # 1945-03-14 09:20：乙酉 己卯 壬午 乙巳，壬水偏弱，用印（金）> 比劫（水）
        yongshen = _chart("1945-03-14 09:20")["yongshen"]
        assert yongshen["directive"] == "生扶"
        assert yongshen["yongshen"] == [{"role": "印", "element": "金"}, {"role": "比劫", "element": "水"}]
        assert yongshen["jishen"] == [{"role": "财", "element": "火"}, {"role": "官杀", "element": "土"},
                                       {"role": "食伤", "element": "木"}]

    def test_zhonghe_takes_reference_side(self):
        # 1994-02-12 22:21：甲戌 丙寅 己巳 乙亥，己土中和，按占比所在侧取参考
        output = _chart("1994-02-12 22:21")
        assert output["day_master_strength"]["verdict"] == "中和"
        assert output["yongshen"]["strength"] == "中和"
        assert output["yongshen"]["directive"] == "生扶"

    def test_yongshen_partitions_elements_and_follows_ratio(self):
        rng = random.Random(77)
        for _ in range(60):
            dt = datetime(1960, 5, 1) + timedelta(days=rng.randrange(60 * 365))
            output = _chart(dt.strftime("%Y-%m-%d %H:%M"))
            yongshen, strength = output["yongshen"], output["day_master_strength"]
            used = [item["element"] for item in yongshen["yongshen"]]
            avoided = [item["element"] for item in yongshen["jishen"]]
            assert set(used).isdisjoint(avoided)
            assert set(used) | set(avoided) == set("木火土金水")
            assert yongshen["strength"] == strength["verdict"]
            if yongshen["directive"] == "克泄耗":
                assert strength["support_ratio"] >= 0.5
            else:
                assert strength["support_ratio"] <= 0.5


def _branches(year, month, day, time):
    return list(zip(("year", "month", "day", "time"), (year, month, day, time)))


class TestBranchRelations:
    def test_liuhe(self):
        relations = branch_relations(_branches("子", "丑", "寅", "辰"))
        assert relations["liuhe"] == [{"type": "六合", "branches": ["子", "丑"], "pillars": ["year", "month"], "hua": "土"}]
        assert relations["chong"] == [] and relations["hai"] == [] and relations["xing"] == []

    def test_chong(self):
        relations = branch_relations(_branches("子", "午", "辰", "戌"))
        assert [e["branches"] for e in relations["chong"]] == [["子", "午"], ["辰", "戌"]]

    def test_hai(self):
        relations = branch_relations(_branches("子", "未", "寅", "卯"))
        assert relations["hai"] == [{"type": "六害", "branches": ["子", "未"], "pillars": ["year", "month"]}]

    def test_sanhe(self):
        relations = branch_relations(_branches("申", "子", "辰", "午"))
        assert relations["sanhe"] == [{"type": "三合", "branches": ["申", "子", "辰"], "pillars": ["year", "month", "day"], "hua": "水"}]
        # 缺一支不算三合
        assert branch_relations(_branches("申", "子", "寅", "卯"))["sanhe"] == []

    def test_sanxing_reported_once(self):
        relations = branch_relations(_branches("寅", "巳", "申", "子"))
        assert relations["xing"] == [{"type": "三刑", "branches": ["寅", "巳", "申"], "pillars": ["year", "month", "day"], "note": "无恩之刑"}]
        # 寅申仍是六冲，但不再重复报相刑
        assert [e["branches"] for e in relations["chong"]] == [["寅", "申"]]

    def test_partial_xing_and_self_xing(self):
        relations = branch_relations(_branches("寅", "巳", "午", "午"))
        assert {"type": "相刑", "branches": ["寅", "巳"], "pillars": ["year", "month"], "note": "无恩之刑"} in relations["xing"]
        assert {"type": "相刑", "branches": ["午", "午"], "pillars": ["day", "time"], "note": "自刑"} in relations["xing"]

    def test_hai_matches_reference(self):
        rows = dict(re.findall(r"^\| ([子丑寅卯辰巳午未申酉戌亥]) \| ([子丑寅卯辰巳午未申酉戌亥]) \|$", REFERENCE, re.M))
        assert len(rows) == 6
        for first, second in rows.items():
            relations = branch_relations(_branches(first, second, "午", "辰"))
            assert {"type": "六害", "branches": [first, second], "pillars": ["year", "month"]} in relations["hai"], (first, second)

    def test_real_chart_relations(self):
        # 1970-10-07 01:21：庚戌 乙酉 庚申 丁丑 —— 戌丑恃势之刑、戌酉相害
        relations = _chart("1970-10-07 01:21")["relations"]
        assert relations["xing"] == [{"type": "相刑", "branches": ["戌", "丑"], "pillars": ["year", "time"], "note": "恃势之刑"}]
        assert relations["hai"] == [{"type": "六害", "branches": ["戌", "酉"], "pillars": ["year", "month"]}]
        # 2012-04-09 15:02：壬辰 甲辰 庚子 甲申 —— 申子辰三合水局
        assert [e["branches"] for e in _chart("2012-04-09 15:02")["relations"]["sanhe"]] == [["申", "子", "辰"]]

    def test_relations_are_well_formed_on_random_charts(self):
        rng = random.Random(31)
        for _ in range(60):
            dt = datetime(1975, 3, 1) + timedelta(days=rng.randrange(40 * 365))
            output = _chart(dt.strftime("%Y-%m-%d %H:%M"))
            relations, pillars = output["relations"], output["pillars"]
            assert set(relations) == {"liuhe", "sanhe", "chong", "xing", "hai"}
            for bucket in relations.values():
                for entry in bucket:
                    for key, zhi in zip(entry["pillars"], entry["branches"]):
                        assert pillars[key]["zhi"] == zhi
            for bucket in ("liuhe", "chong", "hai"):
                pairs = [tuple(sorted(e["pillars"])) for e in relations[bucket]]
                assert len(pairs) == len(set(pairs))


class TestSuiyunRelations:
    def test_combination(self):
        assert suiyun_combination("庚辰", "庚辰") == "岁运并临"
        # 甲木克戊土、辰戌冲
        assert suiyun_combination("甲辰", "戊戌") == "岁运反吟"
        # 丙午与庚辰既不相克也不相冲
        assert suiyun_combination("庚辰", "丙午") is None

    def test_liunian_relations_use_same_tables(self):
        # 1990-05-15 + 2026（丙午）：大运甲申，巳申既六合又带无恩之刑，流年午与年支午自刑
        relations = _chart("1990-05-15 10:00", query_year=2026)["liunian"]["relations"]
        assert relations["liuhe"] == [
            {"type": "六合", "branches": ["巳", "申"], "pillars": ["month", "dayun"], "hua": "水"},
            {"type": "六合", "branches": ["巳", "申"], "pillars": ["time", "dayun"], "hua": "水"},
        ]
        assert {"type": "相刑", "branches": ["午", "午"], "pillars": ["year", "liunian"], "note": "自刑"} in relations["xing"]
        assert relations["sanhe"] == [] and relations["hai"] == []

    def test_combination_absent_is_null(self):
        # 大运甲申、流年丙午：既非并临也非反吟
        assert _chart("1990-05-15 10:00", query_year=2026)["liunian"]["combination"] is None

    def test_liunian_relations_only_cover_suiyun(self):
        for year in (2018, 2026):
            relations = _chart("1990-05-15 10:00", query_year=year)["liunian"]["relations"]
            assert set(relations) == {"liuhe", "sanhe", "chong", "xing", "hai"}
            for bucket in relations.values():
                for entry in bucket:
                    assert {"dayun", "liunian"} & set(entry["pillars"]), (year, entry)

    def test_sanhe_across_natal_and_liunian(self):
        # 2002-03-04 00:00 男，2018（戊戌）大运甲辰：天克地冲为反吟，流年戌与月寅、年午三合火局
        liunian = _chart("2002-03-04 00:00", "男", query_year=2018)["liunian"]
        assert (liunian["dayun_ganzhi"], liunian["ganzhi"]) == ("甲辰", "戊戌")
        assert liunian["combination"] == "岁运反吟"
        assert liunian["relations"]["sanhe"] == [
            {"type": "三合", "branches": ["寅", "午", "戌"], "pillars": ["month", "year", "liunian"], "hua": "火"}]
        assert [e["branches"] for e in liunian["relations"]["chong"]] == [["辰", "戌"]]

    def test_suiyun_binglin_on_real_chart(self):
        # 同盘 2025：大运乙巳、流年乙巳
        liunian = _chart("2002-03-04 00:00", "男", query_year=2025)["liunian"]
        assert liunian["dayun_ganzhi"] == liunian["ganzhi"] == "乙巳"
        assert liunian["combination"] == "岁运并临"

    def test_prejiaoyun_period_does_not_fake_dayun(self):
        # 1970-10-07 男，1970 年仍在 period 0（交运前，大运干支为空）
        liunian = _chart("1970-10-07 01:21", query_year=1970)["liunian"]
        assert liunian["dayun_ganzhi"] == "乙酉"  # 展示仍按惯例用月柱
        assert liunian["combination"] is None
        for bucket in liunian["relations"].values():
            for entry in bucket:
                assert "dayun" not in entry["pillars"], entry
        # 剩下的应只有流年与四柱的真实关系：酉戌六害、丑戌恃势之刑
        assert [e["pillars"] for e in liunian["relations"]["hai"]] == [["month", "liunian"]]
        assert [e["pillars"] for e in liunian["relations"]["xing"]] == [["time", "liunian"]]

    def test_natal_relations_stay_natal(self):
        output = _chart("1970-10-07 01:21", query_year=2026)
        assert output["relations"]["xing"] and output["relations"]["hai"]
        for bucket in output["relations"].values():
            for entry in bucket:
                assert set(entry["pillars"]) <= {"year", "month", "day", "time"}
