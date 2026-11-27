"""手机号与座机号码规范化及无效号码识别（S2-IMP-011 最小可验证样品）。

纯函数 normalize_phone(raw) -> PhoneResult，供所有映射器复用。
只用 Python 标准库；不调用任何 AI 模型；测试号码全部虚构。

处理顺序（与任务描述一致）：
  1. 占位文本（无 / 暂无 / 不详 / - / 0 / 空）-> PHONE_PLACEHOLDER
  2. 含星号的掩码号码 -> PHONE_MASKED（保留原值，不参与查重）
  3. Excel 科学计数法形态（含 E+）-> error PHONE_SCIENTIFIC_NOTATION
  4. 全角数字与符号转半角；去掉空格、连字符、点号、括号
  5. 一个单元格含多个号码（以 / 、 ， , ; 「或」分隔）时拆分，
     第一个为主号码，其余进 alternates，并记 warning MULTIPLE_PHONES
  6. 去掉 +86 / 0086 前缀，以及 86 开头且剩余为 11 位手机号的情况
  7. 带「转」「分机」「ext」「x」「#」后缀的判为 landline_ext 并拆出分机号
  8. 分类：1 开头、第二位为 3-9 的 11 位数字判为 mobile；
     区号（0 加 2-3 位）+ 7-8 位号码判为 landline；
     以 00 或 + 开头的非中国大陆号码判为 intl 且原样保留
  9. 同一数字重复或连续递增的号码记 PHONE_FAKE；位数不符记 PHONE_LENGTH

铁律：任何情况下不得补全或猜测缺失的数字。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

ISSUE_PLACEHOLDER = "PHONE_PLACEHOLDER"
ISSUE_FAKE = "PHONE_FAKE"
ISSUE_MASKED = "PHONE_MASKED"
ISSUE_SCIENTIFIC = "PHONE_SCIENTIFIC_NOTATION"
ISSUE_LENGTH = "PHONE_LENGTH"
WARNING_MULTIPLE = "MULTIPLE_PHONES"

#: 本单的 6 种问题代码（5 种 issues + 1 种 warning）。
ALL_ISSUE_CODES = (
    ISSUE_PLACEHOLDER,
    ISSUE_FAKE,
    ISSUE_MASKED,
    ISSUE_SCIENTIFIC,
    ISSUE_LENGTH,
    WARNING_MULTIPLE,
)

PLACEHOLDERS = {"", "无", "暂无", "不详", "-", "0"}

#: 手机号第二位允许的数字（3-9）。
MOBILE_SECOND_DIGITS = "3456789"

#: 11 位总长时，区号占 2 位（0 之后 2 位）的城市：北京 10、上海 21、天津 22、重庆 23。
#: 其余 11 位座机按区号 3 位 + 号码 7 位切分；10 位按区号 2 位 + 号码 7 位；
#: 12 位按区号 3 位 + 号码 8 位。
TWO_DIGIT_AREA_CODES = {"10", "21", "22", "23"}

_SCI_RE = re.compile(r"^[0-9]*\.?[0-9]+[eE]\+[0-9]+$")
_EXT_RE = re.compile(r"^(.*?)(转|分机|ext|x|#)(\d*)$", re.IGNORECASE)
_MULTI_SPLIT_RE = re.compile(r"[/、,;]|或")

# 全角 ASCII（U+FF01-U+FF5E）转半角 + 全角空格转半角空格。
_FW_TABLE = {0x3000: 0x20}
_FW_TABLE.update({cp: cp - 0xFEE0 for cp in range(0xFF01, 0xFF5F)})


@dataclass
class PhoneResult:
    """normalize_phone 的返回类型。

    national: 规范化后的国内号码（mobile 为 11 位；landline/landline_ext 为
        区号 + 号码；intl 为清洗后的原值，保留 00/+ 前缀；无效时为空，
        但 PHONE_MASKED 例外：保留原值）。
    e164: +86 开头的 E.164 形式（mobile 为 +86 + 11 位；landline 为
        +86 + 去掉首位 0 的区号 + 号码；intl 为 + 形式；无效时为空）。
    kind: mobile / landline / landline_ext / intl，无效时为 "invalid"。
    alternates: 同一单元格内除主号码外的其余号码（规范化后的 national；
        无法规范化的取清洗后的原值）。
    issues: 问题代码列表（见 ALL_ISSUE_CODES）。
    extension: 分机号（仅 landline_ext 有值；任务描述要求拆出分机号，
        故在规定的五个字段之外另加此字段）。
    """

    national: str = ""
    e164: str = ""
    kind: str = "invalid"
    alternates: list = field(default_factory=list)
    issues: list = field(default_factory=list)
    extension: str = ""


def _fullwidth_to_half(text: str) -> str:
    return text.translate(_FW_TABLE)


def _strip_separators(text: str) -> str:
    return re.sub(r"[\s\-.)(]", "", text)


def _is_fake(digits: str) -> bool:
    """同一数字重复，或连续递增（按 mod 10，9 -> 0 也算递增）。"""
    if len(digits) < 7:
        return False
    if len(set(digits)) == 1:
        return True
    return all((int(digits[i + 1]) - int(digits[i])) % 10 == 1 for i in range(len(digits) - 1))


def _landline_shape(digits: str) -> bool:
    """区号（0 加 2-3 位）+ 7-8 位号码：总长 10-12 位，以 0 开头。"""
    if not digits.startswith("0") or not digits.isdigit():
        return False
    if len(digits) == 10:
        return True  # 区号 2 位 + 号码 7 位
    if len(digits) == 12:
        return True  # 区号 3 位 + 号码 8 位
    if len(digits) == 11:
        return True  # 区号 2 位 + 号码 8 位，或区号 3 位 + 号码 7 位
    return False


def _mobile_shape(digits: str) -> bool:
    return (
        len(digits) == 11
        and digits.startswith("1")
        and digits[1] in MOBILE_SECOND_DIGITS
        and digits.isdigit()
    )


def _classify_single(cleaned: str) -> PhoneResult:
    """规范化单个号码（已做全角转半角、去分隔符，不含多号码拆分）。"""
    # 1. 占位文本。
    if cleaned in PLACEHOLDERS:
        return PhoneResult(issues=[ISSUE_PLACEHOLDER])

    # 2. 掩码号码：保留原值，不参与查重。
    if "*" in cleaned:
        return PhoneResult(national=cleaned, issues=[ISSUE_MASKED])

    # 3. 科学计数法形态。
    if _SCI_RE.match(cleaned):
        return PhoneResult(issues=[ISSUE_SCIENTIFIC])

    # 7. 分机后缀：拆出分机号，判为 landline_ext。
    ext_match = _EXT_RE.match(cleaned)
    extension = ""
    base = cleaned
    if ext_match and ext_match.group(3):
        base, extension = ext_match.group(1), ext_match.group(3)
    elif ext_match:
        # 有后缀标记但无分机数字：忽略标记，按无分机处理。
        base = ext_match.group(1)

    # 6. 去掉 +86 / 0086 前缀，以及 86 开头且剩余为 11 位手机号的情况。
    digits = base
    if digits.startswith("+86"):
        digits = digits[3:]
    elif digits.startswith("0086"):
        digits = digits[4:]
    elif digits.startswith("86") and len(digits) == 13 and _mobile_shape(digits[2:]):
        digits = digits[2:]

    # 9. 同一数字重复或连续递增（须在 intl 分支之前：00000000000 这类
    #    全零号码以 00 开头，否则会被 intl 分支先截住）。
    if digits.isdigit() and _is_fake(digits):
        return PhoneResult(issues=[ISSUE_FAKE])

    if extension:
        if _mobile_shape(digits):
            return PhoneResult(
                national=digits, e164="+86" + digits,
                kind="landline_ext", extension=extension,
            )
        if _landline_shape(digits):
            return PhoneResult(
                national=digits, e164="+86" + digits[1:],
                kind="landline_ext", extension=extension,
            )
        return PhoneResult(issues=[ISSUE_LENGTH])

    # 8. 非中国大陆号码：以 00 或 + 开头，原样保留。
    #    去前缀后的核心若是重复/递增假号，仍记 PHONE_FAKE。
    if digits.startswith("00") and len(digits) > 2 and digits[2:].isdigit():
        if _is_fake(digits[2:]):
            return PhoneResult(issues=[ISSUE_FAKE])
        return PhoneResult(national=digits, e164="+" + digits[2:], kind="intl")
    if digits.startswith("+") and len(digits) > 1 and digits[1:].isdigit():
        if _is_fake(digits[1:]):
            return PhoneResult(issues=[ISSUE_FAKE])
        return PhoneResult(national=digits, e164=digits, kind="intl")

    # 8. 手机号：1 开头、第二位为 3-9 的 11 位数字。
    if _mobile_shape(digits):
        return PhoneResult(national=digits, e164="+86" + digits, kind="mobile")

    # 8. 座机：区号（0 加 2-3 位）+ 7-8 位号码。
    if _landline_shape(digits):
        return PhoneResult(national=digits, e164="+86" + digits[1:], kind="landline")

    # 9. 位数不符（以及含无法归类的残留字符的情况）。
    return PhoneResult(issues=[ISSUE_LENGTH])


def normalize_phone(raw: str) -> PhoneResult:
    """规范化一个单元格的电话号码，返回 PhoneResult。

    raw 不是字符串时按空字符串处理（记 PHONE_PLACEHOLDER）。
    """
    if not isinstance(raw, str):
        return PhoneResult(issues=[ISSUE_PLACEHOLDER])

    stripped = raw.strip()
    # 占位文本先在原值上判断（全角转半角不影响这几个词）。
    if stripped in PLACEHOLDERS:
        return PhoneResult(issues=[ISSUE_PLACEHOLDER])

    converted = _fullwidth_to_half(stripped)
    if "*" in converted:
        return PhoneResult(national=stripped, issues=[ISSUE_MASKED])

    # 科学计数法在去分隔符前判断（点号与 E+ 是其形态的一部分）。
    nospace = re.sub(r"\s+", "", converted)
    if _SCI_RE.match(nospace):
        return PhoneResult(issues=[ISSUE_SCIENTIFIC])

    cleaned = _strip_separators(converted)

    # 5. 一个单元格含多个号码时拆分：第一个为主号码，其余进 alternates。
    parts = [p for p in _MULTI_SPLIT_RE.split(cleaned) if p]
    if len(parts) > 1:
        main = _classify_single(parts[0])
        alternates = []
        for part in parts[1:]:
            sub = _classify_single(part)
            alternates.append(sub.national if sub.national else part)
        main.alternates = alternates
        if WARNING_MULTIPLE not in main.issues:
            main.issues = main.issues + [WARNING_MULTIPLE]
        return main

    return _classify_single(cleaned)
