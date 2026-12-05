# bazi

A deterministic Four Pillars (BaZi / 八字) chart calculator. Give it a birth
date, time and gender, and it returns the four pillars, hidden stems, ten
gods, day-master strength data and luck pillars (dayun) as JSON — computed by
fixed rules, not guessed by a language model.

## What it computes

- Four pillars (year / month / day / hour) with stems, branches, elements,
  yin-yang, hidden stems and ten gods
- Day master (日主) and its element
- Element balance (五行力量: four stems plus weighted hidden stems, month
  branch doubled) and day-master strength (月令加权的帮身占比, with a
  得令 / 得地 / 得势 breakdown)
- Supportive and unfavorable elements (喜用神 / 忌神) by the 扶抑 method
- Branch relations (地支关系): 六合, 三合, 六冲, 相刑 (三刑 / 自刑) and 六害
- Nayin, twelve growth stages (十二长生), xun / xunkong
- Luck pillars (大运) with start age, and yearly pillars (流年); with
  `query_year`, the luck-pillar and year branches are compared with the four
  pillars using the same relation table, plus 岁运并临 / 岁运反吟 flags
- True solar time correction (optional) and leap-month handling

Ruleset: `bazi-ziping-v1` — year changes at Lichun (立春), month changes at
the solar terms (节), night-zi (23:00–00:00) keeps the same day pillar by
default. The exact rules are printed in the `ruleset` field of every output.

## Usage

```bash
pip install -r requirements.txt
```

Write the birth data to a JSON file:

```json
{
  "calendar_type": "solar",
  "birth_time": "1990-05-15 10:00",
  "is_leap_month": false,
  "gender": "男"
}
```

Run the chart:

```bash
python3 scripts/bazi_cli.py --input input.json --output output.json
```

Example output (1990-05-15 10:00, male):

```text
year:  庚午   month: 辛巳   day: 庚辰   hour: 辛巳
day master: 庚金 (Yang Metal)
lunar: 庚午年四月廿一 巳时
```

`calendar_type` can be `solar` (Gregorian) or `lunar`. For lunar dates set
`is_leap_month` when the birth month was a leap month. `gender` is `男` or
`女` (it decides the direction of the luck pillars).

## Tests

```bash
pip install pytest
python3 -m pytest scripts/tests/
```

The tests check the pillars against an independent pure-arithmetic
calculation (sexagenary cycle, five-tiger / five-rat stem rules) and verify
the hidden stems and ten gods against `references/tiangan-dizhi.md`.

## Requirements

- Python 3.10+
- `lunar_python` and `tzdata` (see `requirements.txt`)

## Attribution

The chart-calculation scripts (`bazi_cli.py`, `calendar_core.py`) are adapted
from [FANzR-arch/Numerologist_skills](https://github.com/FANzR-arch/Numerologist_skills)
(MIT License, Copyright (c) 2026 FANzR-arch). The calendar math uses the
[lunar_python](https://github.com/6tail/lunar-python) library. The full MIT
license text is in [LICENSE](LICENSE).

## Disclaimer

A BaZi chart describes tendencies, structures and life themes — not a fixed
fate. It is for study and entertainment, not a substitute for professional
medical, legal or financial advice.

---

## 中文说明

确定性四柱八字排盘工具。输入出生日期、时间和性别，输出四柱、藏干、
十神、日主、大运流年的 JSON，全部按固定规则算出，不是模型现编的。
另外输出 `wuxing`（五行加权力量、表面个数、缺失五行）、
`day_master_strength`（月令加权的帮身占比与得令/得地/得势）、`yongshen`
（扶抑法喜用神与忌神）和 `relations`（四柱地支的六合、三合、六冲、相刑、六害）。
传 `query_year` 时，`liunian` 里另给大运/流年与四柱的合冲刑害，并标记
岁运并临、岁运反吟。

```bash
pip install -r requirements.txt
python3 scripts/bazi_cli.py --input input.json --output output.json
```

输入示例：

```json
{"calendar_type": "solar", "birth_time": "1990-05-15 10:00",
 "is_leap_month": false, "gender": "男"}
```

输出示例（1990-05-15 10:00，男）：年庚午、月辛巳、日庚辰、时辛巳，
日主庚金。`calendar_type` 也支持 `lunar`（农历，闰月请标
`is_leap_month`）。测试：`python3 -m pytest scripts/tests/`。

排盘脚本改编自 FANzR-arch/Numerologist_skills（MIT 协议），历法计算使用
lunar_python 库，完整协议见 LICENSE 文件。命盘只讲倾向，不讲注定。
