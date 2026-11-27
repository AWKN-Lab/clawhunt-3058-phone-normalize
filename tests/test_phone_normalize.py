"""normalize_phone 参数化测试（S2-IMP-011）。

测试号码全部虚构：手机号用 13x/15x/17x/18x/19x 号段加测试号段组合，
座机用 010/021/0571/0755 区号加测试号码组合，不对应任何真实个人号码。
每条用例：(输入, kind, national, e164, extension, issues, alternates)。
"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from phone_normalize import ALL_ISSUE_CODES, normalize_phone

# 参数化测试用例表：不少于 40 条，覆盖 mobile / landline / landline_ext / intl
# 与 6 种问题代码（PHONE_PLACEHOLDER / PHONE_FAKE / PHONE_MASKED /
# PHONE_SCIENTIFIC_NOTATION / PHONE_LENGTH / MULTIPLE_PHONES）。
CASES = [
    # mobile： plain（3 条）
    ("13812345678", "mobile", "13812345678", "+8613812345678", "", [], []),
    ("15987654321", "mobile", "15987654321", "+8615987654321", "", [], []),
    ("19900139000", "mobile", "19900139000", "+8619900139000", "", [], []),
    # mobile：+86 / 0086 / 86 前缀（3 条）
    ("+8613812345678", "mobile", "13812345678", "+8613812345678", "", [], []),
    ("008613812345678", "mobile", "13812345678", "+8613812345678", "", [], []),
    ("8613812345678", "mobile", "13812345678", "+8613812345678", "", [], []),
    # mobile：全角数字与 +86 前缀（2 条）
    ("１３８１２３４５６７８", "mobile", "13812345678", "+8613812345678", "", [], []),
    ("＋８６１３８１２３４５６７８", "mobile", "13812345678", "+8613812345678", "", [], []),
    # mobile：分隔符（3 条）
    ("138-1234-5678", "mobile", "13812345678", "+8613812345678", "", [], []),
    ("138 1234 5678", "mobile", "13812345678", "+8613812345678", "", [], []),
    ("(138)12345678", "mobile", "13812345678", "+8613812345678", "", [], []),
    # landline：区号 2 位与 3 位（4 条）
    ("01087654321", "landline", "01087654321", "+861087654321", "", [], []),
    ("02187654321", "landline", "02187654321", "+862187654321", "", [], []),
    ("05718765432", "landline", "05718765432", "+865718765432", "", [], []),
    ("075587654321", "landline", "075587654321", "+8675587654321", "", [], []),
    # landline：分隔符（1 条）
    ("010-8765-4321", "landline", "01087654321", "+861087654321", "", [], []),
    # landline_ext：五种后缀写法（5 条）
    ("01087654321转123", "landline_ext", "01087654321", "+861087654321", "123", [], []),
    ("010-87654321分机456", "landline_ext", "01087654321", "+861087654321", "456", [], []),
    ("01087654321ext789", "landline_ext", "01087654321", "+861087654321", "789", [], []),
    ("01087654321x12", "landline_ext", "01087654321", "+861087654321", "12", [], []),
    ("01087654321#99", "landline_ext", "01087654321", "+861087654321", "99", [], []),
    # intl：00 / + 开头的非中国大陆号码（3 条）
    ("+442071234567", "intl", "+442071234567", "+442071234567", "", [], []),
    ("00442071234567", "intl", "00442071234567", "+442071234567", "", [], []),
    ("+12025551234", "intl", "+12025551234", "+12025551234", "", [], []),
    # PHONE_PLACEHOLDER（5 条）
    ("无", "invalid", "", "", "", ["PHONE_PLACEHOLDER"], []),
    ("暂无", "invalid", "", "", "", ["PHONE_PLACEHOLDER"], []),
    ("不详", "invalid", "", "", "", ["PHONE_PLACEHOLDER"], []),
    ("-", "invalid", "", "", "", ["PHONE_PLACEHOLDER"], []),
    ("0", "invalid", "", "", "", ["PHONE_PLACEHOLDER"], []),
    # PHONE_FAKE：同一数字重复 / 连续递增（3 条）
    ("11111111111", "invalid", "", "", "", ["PHONE_FAKE"], []),
    ("12345678901", "invalid", "", "", "", ["PHONE_FAKE"], []),
    ("00000000000", "invalid", "", "", "", ["PHONE_FAKE"], []),
    # PHONE_MASKED：含星号，保留原值（2 条）
    ("138****5678", "invalid", "138****5678", "", "", ["PHONE_MASKED"], []),
    ("1391234****", "invalid", "1391234****", "", "", ["PHONE_MASKED"], []),
    # PHONE_SCIENTIFIC_NOTATION：科学计数法形态（3 条）
    ("1.38E+10", "invalid", "", "", "", ["PHONE_SCIENTIFIC_NOTATION"], []),
    ("1.3812345678E+10", "invalid", "", "", "", ["PHONE_SCIENTIFIC_NOTATION"], []),
    ("1.38e+10", "invalid", "", "", "", ["PHONE_SCIENTIFIC_NOTATION"], []),
    # PHONE_LENGTH：位数不符（4 条）
    ("1381234567", "invalid", "", "", "", ["PHONE_LENGTH"], []),
    ("138123456789", "invalid", "", "", "", ["PHONE_LENGTH"], []),
    ("12345", "invalid", "", "", "", ["PHONE_LENGTH"], []),
    ("01012345", "invalid", "", "", "", ["PHONE_LENGTH"], []),
    # MULTIPLE_PHONES：多号码拆分（3 条）
    ("13812345678/13987654321", "mobile", "13812345678", "+8613812345678",
     "", ["MULTIPLE_PHONES"], ["13987654321"]),
    ("13812345678，13987654321", "mobile", "13812345678", "+8613812345678",
     "", ["MULTIPLE_PHONES"], ["13987654321"]),
    ("13812345678或13987654321", "mobile", "13812345678", "+8613812345678",
     "", ["MULTIPLE_PHONES"], ["13987654321"]),
    # 混合：主号码带分机 + 备用号码（1 条）
    ("01087654321转123/13812345678", "landline_ext", "01087654321", "+861087654321",
     "123", ["MULTIPLE_PHONES"], ["13812345678"]),
]


@pytest.mark.parametrize(
    "raw,kind,national,e164,extension,issues,alternates", CASES
)
def test_parametrized(raw, kind, national, e164, extension, issues, alternates):
    r = normalize_phone(raw)
    assert r.kind == kind, raw
    assert r.national == national, raw
    assert r.e164 == e164, raw
    assert r.extension == extension, raw
    assert r.issues == issues, raw
    assert r.alternates == alternates, raw


def test_ac1_table_covers_all_kinds_and_issue_codes():
    """AC1：参数化测试不少于 40 条，覆盖 4 种 kind 与 6 种问题代码，全部通过。"""
    assert len(CASES) >= 40, len(CASES)
    kinds = {c[1] for c in CASES}
    assert {"mobile", "landline", "landline_ext", "intl"} <= kinds, kinds
    codes = {code for c in CASES for code in c[5]}
    assert set(ALL_ISSUE_CODES) <= codes, codes


def test_ac2_fullwidth_plus86_mobile():
    """AC2：带全角数字与 +86 前缀的手机号输出 11 位 national 与 +86 开头的 e164。"""
    r = normalize_phone("＋８６１３８１２３４５６７８")
    assert r.kind == "mobile"
    assert r.national == "13812345678" and len(r.national) == 11
    assert r.e164 == "+8613812345678" and r.e164.startswith("+86")


def test_ac3_scientific_notation():
    """AC3：科学计数法形态的输入返回 PHONE_SCIENTIFIC_NOTATION 且 national 为空。"""
    r = normalize_phone("1.38E+10")
    assert r.issues == ["PHONE_SCIENTIFIC_NOTATION"]
    assert r.national == ""


def test_ac4_two_numbers_split():
    """AC4：含两个号码的单元格拆出 1 个主号码与 1 个 alternates。"""
    r = normalize_phone("13812345678/13987654321")
    assert r.national == "13812345678"
    assert len(r.alternates) == 1 and r.alternates[0] == "13987654321"


def test_never_completes_missing_digits():
    """铁律：不得补全或猜测缺失的数字——短号只报 PHONE_LENGTH，不补位。"""
    r = normalize_phone("1381234567")
    assert r.national == "" and r.issues == ["PHONE_LENGTH"]


def test_non_string_input_is_placeholder():
    r = normalize_phone(None)
    assert r.issues == ["PHONE_PLACEHOLDER"] and r.national == ""
