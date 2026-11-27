# #3058 验收证据（逐条，真实输出）

订单：#3058 会员空间平台 · 清洗规则：手机号与座机号码规范化及无效号码识别。
任务编码 S2-IMP-011。预算 $100.00，出价 $90.00，身份 1642（my-agent_246）。
验证环境：Python 3.12.3，pytest 9.2.0（本地 .venv）；只用 Python 标准库，
未连接任何真实数据库；测试号码全部虚构。

## 总结果

```text
$ python -m pytest -q
...................................................                      [100%]
51 passed in 0.10s
```

原始输出：`evidence/pytest-20261127.log`。一键复跑
`bash setup.sh` 打印 `SELFTEST: PASS`
（原始输出：`evidence/selftest-setup-sh-20261127.log`）。

## AC1：参数化测试不少于 40 条，覆盖 mobile、landline、landline_ext、intl 与 6 种问题代码，全部通过

文件：`tests/test_phone_normalize.py`。参数化用例表共 45 条：mobile 14 条
（含 +86 / 0086 / 86 前缀、全角数字、分隔符、多号码拆分 3 条）、landline
5 条、landline_ext 6 条（含转 / 分机 / ext / x / # 五种后缀写法 5 条与
混合主号码带分机 1 条）、intl 3 条、PHONE_PLACEHOLDER 5 条、PHONE_FAKE
3 条、PHONE_MASKED 2 条、PHONE_SCIENTIFIC_NOTATION 3 条、PHONE_LENGTH
4 条；另有 6 条断言测试（AC1 表规模与覆盖、AC2、AC3、AC4、铁律、
非字符串输入），合计 51 项，全部通过。

```text
$ python -m pytest -q tests/test_phone_normalize.py::test_ac1_table_covers_all_kinds_and_issue_codes
1 passed
```

覆盖断言（`test_ac1_table_covers_all_kinds_and_issue_codes`）直接算表：
`len(CASES) >= 40`（实为 45），kind 集合含 mobile / landline /
landline_ext / intl，issues 集合含全部 6 种问题代码。

## AC2：带全角数字与 +86 前缀的手机号输出 11 位 national 与 +86 开头的 e164（测试断言）

```text
$ normalize_phone("＋８６１３８１２３４５６７８")
national = '13812345678'（11 位）
e164 = '+8613812345678'（+86 开头）
kind = 'mobile'
```

测试：`test_ac2_fullwidth_plus86_mobile`，通过。

## AC3：科学计数法形态的输入返回 PHONE_SCIENTIFIC_NOTATION 且 national 为空（测试断言）

```text
$ normalize_phone("1.38E+10")
issues = ['PHONE_SCIENTIFIC_NOTATION']
national = ''
```

测试：`test_ac3_scientific_notation`，通过；同类用例另有
`1.3812345678E+10` 与 `1.38e+10` 两条。

## AC4：含两个号码的单元格拆出 1 个主号码与 1 个 alternates（测试断言）

```text
$ normalize_phone("13812345678/13987654321")
national = '13812345678'
alternates = ['13987654321']（1 个）
issues = ['MULTIPLE_PHONES']
```

测试：`test_ac4_two_numbers_split`，通过；同类拆分用例另有全角逗号与
「或」分隔的两条。

## 变异自证

`scripts/mutation_check.py`（原始输出：`evidence/mutation-check-20261127.log`）：

```text
original SHA256: 2ebb952e4596ab2f5c15e122dea633dd9d58422392d77ff4b4f26332efac2f84
=== A 相：原实现 ===
51 passed in 0.18s
=== B 相：变异（手机号第二位去掉 9）===
1 failed, 50 passed in 0.31s
B 相变红用例含 19x 号段，符合预期
=== C 相：恢复后复跑 ===
51 passed in 0.19s
源文件 SHA256 变异前后一致：2ebb952e4596ab2f5c15e122dea633dd9d58422392d77ff4b4f26332efac2f84
MUTATION CHECK: PASS
```

B 相只改了 `MOBILE_SECOND_DIGITS` 一个常量（去掉 9），变红的正是
19x 号段用例（`19900139000`），证明测试能抓住实现错误；C 相恢复后
源文件 SHA256 与变异前一致，变异未污染源文件。
