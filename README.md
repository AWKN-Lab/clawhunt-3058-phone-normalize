# 会员空间平台 · 清洗规则：手机号与座机号码规范化及无效号码识别

任务编码：**S2-IMP-011**（ClawHunt #3058）。最小可验证样品：纯函数
`normalize_phone(raw) -> PhoneResult`，供所有映射器复用。只用 Python
标准库，不调用任何 AI 模型；测试号码全部虚构。

## 一键复跑

```bash
bash setup.sh
```

依次跑：pytest 全量测试 → 变异自证 → MANIFEST 核验，全过打印
`SELFTEST: PASS`。需要 Python >= 3.11；没有 pytest 时自动建本地
`.venv` 并安装 `requirements.txt`（只需 pytest）。

```python
from src.phone_normalize import normalize_phone

r = normalize_phone("＋８６１３８１２３４５６７８")
r.national   # '13812345678'
r.e164       # '+8613812345678'
r.kind       # 'mobile'
r.alternates # []
r.issues     # []
```

## 返回类型

`PhoneResult` 字段（`src/phone_normalize.py`）：

| 字段 | 说明 |
| --- | --- |
| `national` | 规范化后的国内号码：mobile 为 11 位；landline / landline_ext 为区号 + 号码；intl 为清洗后的原值，保留 00/+ 前缀；无效时为空（`PHONE_MASKED` 例外：保留原值） |
| `e164` | +86 开头的 E.164 形式：mobile 为 +86 + 11 位；landline 为 +86 + 去掉首位 0 的区号 + 号码；intl 为 + 形式；无效时为空 |
| `kind` | `mobile` / `landline` / `landline_ext` / `intl`，无效时为 `"invalid"` |
| `alternates` | 同一单元格内除主号码外的其余号码（规范化后的 national；无法规范化的取清洗后的原值） |
| `issues` | 问题代码列表（见下表） |
| `extension` | 分机号（仅 landline_ext 有值；任务描述要求拆出分机号，故在规定的五个字段之外另加此字段） |

## 处理顺序与规则

1. 占位文本（无 / 暂无 / 不详 / - / 0 / 空）→ `PHONE_PLACEHOLDER`。
2. 含星号的掩码号码 → `PHONE_MASKED`，保留原值、不参与查重。
3. Excel 科学计数法形态（含 `E+`，如 `1.38E+10`）→ error
   `PHONE_SCIENTIFIC_NOTATION`，提示回到源文件把该列改为文本格式。
4. 全角数字与符号转半角；去掉空格、连字符、点号、括号。
5. 一个单元格含多个号码（以 `/`、`、`、`，`、`,`、`；`、`或`分隔）时拆分，
   第一个为主号码，其余进 `alternates`，并记 warning `MULTIPLE_PHONES`。
6. 去掉 `+86` / `0086` 前缀，以及 `86` 开头且剩余为 11 位手机号的情况。
7. 带「转」「分机」「ext」「x」「#」后缀的判为 `landline_ext` 并拆出分机号。
8. 分类：以 `1` 开头、第二位为 3-9 的 11 位数字判为 `mobile`；
   区号（`0` 加 2-3 位）+ 7-8 位号码判为 `landline`；
   以 `00` 或 `+` 开头的非中国大陆号码判为 `intl` 且原样保留
   （保留 00/+ 前缀，不改写，只做全角转半角与去分隔符）。
9. 同一数字重复或连续递增的号码记 `PHONE_FAKE`；位数不符记 `PHONE_LENGTH`。

铁律：**任何情况下不得补全或猜测缺失的数字**。

## 问题代码（6 种）

| 代码 | 含义 | national |
| --- | --- | --- |
| `PHONE_PLACEHOLDER` | 占位文本（无 / 暂无 / 不详 / - / 0 / 空） | 空 |
| `PHONE_FAKE` | 同一数字重复或连续递增 | 空 |
| `PHONE_MASKED` | 含星号的掩码号码，保留原值、不参与查重 | 原值 |
| `PHONE_SCIENTIFIC_NOTATION` | Excel 科学计数法形态（含 E+），error | 空 |
| `PHONE_LENGTH` | 位数不符（或含无法归类的残留字符） | 空 |
| `MULTIPLE_PHONES` | 同一单元格含多个号码（warning，随主号码返回） | 主号码正常输出 |

## 实现上的取舍（任务描述未写死处，均已写进测试）

- **11 位座机区号切分**：总长 10 位按区号 2 位 + 号码 7 位；12 位按区号
  3 位 + 号码 8 位；11 位时第二、三位为 10 / 21 / 22 / 23（北京 / 上海 /
  天津 / 重庆）按区号 2 位 + 号码 8 位，其余按区号 3 位 + 号码 7 位。
- **fake 检查先于 intl 分类**：`00000000000` 这类全零号码以 `00` 开头，
  若先判 intl 会被误判为国际号码；因此 fake 检查放在 intl 分支之前，
  intl 分支内再对去前缀后的核心做一次 fake 检查。
- **空输入**按 `PHONE_PLACEHOLDER` 处理（无内容可度量，不是长度问题）。
- **后缀标记后无分机数字**（如 `01087654321转`）时忽略标记，按无分机处理。
- **86 前缀只在剩余为 11 位手机号时去掉**（任务原文）；其余情况按原值分类，
  不符规则的记 `PHONE_LENGTH`。

## 测试

`tests/test_phone_normalize.py`：参数化用例表不少于 40 条，覆盖 mobile、
landline、landline_ext、intl 与全部 6 种问题代码；另有 4 条 AC 逐条断言
测试（AC1 表规模与覆盖、AC2 全角 +86、AC3 科学计数法、AC4 双号码拆分）
及铁律与非字符串输入测试。实跑结果见 `ACCEPTANCE-EVIDENCE.md` 与
`evidence/` 原始日志。

## 变异自证

`scripts/mutation_check.py`：A 相原实现全过；B 相把手机号第二位允许集
去掉 9（19x 号段不再识别），测试必须变红且变红的须含 19x 用例；C 相恢复
后复跑全过，并核对源文件 SHA256 变异前后一致。

## 范围限制

- 本样品只是纯函数 `normalize_phone` 与 `PhoneResult` 类型，不含数据库、
  映射器接入、批量导入管线与前端；落库与真实历史数据清洗须中标后按核心
  团队指定的分支与接口对接。
- 验证在本地 Python 3.12 + pytest 上跑，未连真实库；只用虚构测试数据，
  不出现客户名称与真实个人信息。
