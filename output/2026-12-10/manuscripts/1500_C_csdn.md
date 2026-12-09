# Python扫描跳空高开与低开：快照清洗、百分比筛选和开盘后走势对照

**一句话回答：**用同一行情快照中的开盘价 `open` 与前收参考价 `prev_close` 计算 `(open / prev_close - 1) × 100`，再按正负阈值分别筛选。代码应先排除未形成有效开盘价、前收非正和非有限数值，核实快照所属交易日；当前价相对开盘价的高低只是价格位置，不能直接解释为资金流入或可成交信号。

## 1. 先定义我们要扫描的“跳空”

这里研究今日开盘相对前收的偏离，不要求今天整个价格区间与昨天完全不重叠。因此，高开3%并不自动等于技术图形上“最低价高于昨日最高价”的完整向上缺口。后者需要昨天最高价、今天最低价以及一致的价格口径，不能只靠开盘快照确认。

高开可能与隔夜消息、情绪变化有关，低开也可能伴随风险事件，但价格本身不能证明消息原因。本文先提供可复核的筛选表，再讨论使用边界，不把一个百分比改写成行情预测。示例阈值3%，更大的5%也可以研究，不同涨跌幅制度下的可比性需要另外处理。

## 2. 准备环境并取得全市场快照

```bash
python -m pip install quantdash pandas numpy
# 在运行环境安全设置 QUANTDASH_API_KEY，代码不打印密钥。
```

```python
from quantdash import QuantDash
import numpy as np
import pandas as pd

qd = QuantDash()
q = qd.quotes.get(universes="CN_Stock", to_dataframe=True)
print([x for x in ("symbol", "open", "prev_close", "last_price")
       if x in q.columns])
```

开始处理之前，必须从实际响应或行情端核对数据日期、时区、交易状态和字段定义。开盘前返回的数据可能仍对应上一交易日；停牌股票也可能保留旧开盘。示例没有假设一个未经确认的时间戳或交易状态字段，因此不会声称下列价格清洗已经解决了日期有效性。应在已确认是目标交易日有效快照后运行下一步。

| 字段 | 本文用途 | 处理约定 |
| --- | --- | --- |
| symbol | 标的标识 | 必须存在，重复标的先报错 |
| open | 该快照交易日开盘价 | 有限且大于0 |
| prev_close | 行情提供的前收参考价 | 有限且大于0，核对除权日口径 |
| last_price | 当前价或收盘后的最新价 | 只有有效时才做开盘后对照 |
| ext.name | 展示名称 | 可选，不参与计算 |
| ext.change_pct | 相对参考价涨跌幅 | 若使用，先确认是小数还是百分数 |

## 3. 一次清洗后计算跳空百分比

```python
def gap_table(snapshot):
    required = {"symbol", "open", "prev_close"}
    if not required.issubset(snapshot.columns):
        raise ValueError(f"缺少字段: {sorted(required - set(snapshot.columns))}")
    out = snapshot.copy()
    if out["symbol"].isna().any() or out["symbol"].duplicated().any():
        raise ValueError("symbol缺失或重复，需先确认快照范围")
    if "ext.name" not in out:
        out["ext.name"] = ""
    for col in ("open", "prev_close"):
        out[col] = pd.to_numeric(out[col], errors="coerce")
    valid = (np.isfinite(out["open"]) & (out["open"] > 0)
             & np.isfinite(out["prev_close"]) & (out["prev_close"] > 0))
    rejected = out.loc[~valid, ["symbol", "open", "prev_close"]].copy()
    out = out.loc[valid].copy()
    out["gap_pct"] = (out["open"] / out["prev_close"] - 1) * 100
    return out, rejected

gaps, rejected = gap_table(q)
cols = ["symbol", "ext.name", "open", "prev_close", "gap_pct"]
print(gaps[cols].head(3).to_string(index=False))
print("价格不合格条数:", len(rejected))
```

除了去掉零或负前收，还要去掉零开盘和非数值数据，否则尚未开盘的记录可能被误判为低开100%。被过滤的记录应留下，而不是悄悄当成没有跳空。新股首日没有可比前收时不能套用公式；复牌日也需要结合实际报价定义判断。

若行情在除权除息日使用调整后的前收参考价，它不一定等于前一根未复权日线的收盘价。不要把前复权历史收盘与未复权实时开盘直接拼起来，也不要为了“修正”而任意替换已定义的参考价。要先确定研究的是交易所参考价变化还是持有人总回报口径。

## 4. 分别筛高开、低开并排序

```python
GAP = 3.0  # 单位为百分数；3.0表示3%，不是0.03。
if not np.isfinite(GAP) or GAP <= 0:
    raise ValueError("阈值必须为正数")
gap_up = gaps.loc[gaps["gap_pct"] >= GAP].sort_values(
    "gap_pct", ascending=False).copy()
gap_down = gaps.loc[gaps["gap_pct"] <= -GAP].sort_values("gap_pct").copy()
print(f"高开至少{GAP}%: {len(gap_up)}只")
print(gap_up[cols].head(5).to_string(index=False))
print(f"低开至少{GAP}%: {len(gap_down)}只")
print(gap_down[cols].head(5).to_string(index=False))
```

这里包含恰好等于阈值的股票。排序和判断使用未四舍五入的数值，展示时才决定小数位。若研究不同板块，应保留对应市场、交易规则和风险警示信息；3%或5%只是统一的绝对涨幅筛选，不能据此断言不同板块处在相同的情绪或涨停进度。

## 5. 看高开以后位于开盘上方还是下方

用当前价与开盘直接比较最直观。也可以把当前价相对同一个 `prev_close` 的涨跌幅，与 `gap_pct` 比较；分母相同且为正时，两种判断等价。

```python
if "last_price" in gap_up:
    gap_up["last_price"] = pd.to_numeric(gap_up["last_price"], errors="coerce")
    ok = np.isfinite(gap_up["last_price"]) & (gap_up["last_price"] > 0)
    observed = gap_up.loc[ok].copy()
    observed["chg_pct"] = (observed["last_price"] / observed["prev_close"] - 1) * 100
    above_open = observed.loc[observed["last_price"] > observed["open"]]
    below_open = observed.loc[observed["last_price"] < observed["open"]]
    at_open = observed.loc[observed["last_price"] == observed["open"]]
    print("高于开盘/低于开盘/等于开盘:", len(above_open), len(below_open), len(at_open))
    print("缺少有效当前价:", int((~ok).sum()))
else:
    print("缺少last_price，跳过开盘后位置判断")

# 仅在确认ext.change_pct为小数、参考价与prev_close一致时，才可这样换算：
if "ext.change_pct" in gaps:
    reported_pct = pd.to_numeric(gaps["ext.change_pct"], errors="coerce") * 100
    print(reported_pct.head(3))
```

“当前高于开盘”没有告诉我们盘中曾经冲到多高，也无法证明资金继续抢筹；“低于开盘”也不是已经确认整天走弱。要描述冲高回落轨迹，需要分时序列或高低价。实时截图会随行情更新，盘后对照又是收盘位置，二者不能混称为同一时刻的结论。

## 6. 可交易性与解释边界

- 一字涨停可能难以成交；五档盘口和成交量只能提供观察，不能保证排队成交。本文没有加入未经核实的盘口接口。
- 缺口是否回补取决于缺口定义、观察期限、市场和样本，不能无条件声称“多数一定回补”。实时扫描不包含回补统计。
- 使用范围受实际账号权限、额度和接口响应约束；全市场返回不完整时不能把筛选条数称为全市场总数。
- 示例只读取行情并本地筛选，不发送交易指令，也没有在本文写作时运行实时扫描或输出今日命中数。

## 7. 常见问题（FAQ）

**Q：1. 跳空幅度怎么算？**

**A：** 开盘除以前收参考价再减1，最后乘100得到百分数。前提是两者有效、对应同一标的和一致参考口径；前收为0时必须排除。

**Q：2. 这和历史跳空缺口研究有什么不同？**

**A：** 这里回答当前快照里哪些股票高开或低开。历史研究还要定义缺口形成、回补价格、最长观察期和样本终止规则，才能计算回补概率，不能从今天的筛选直接推出。

**Q：3. 怎样只检查自选股或某个范围？**

**A：** 用明确的标的列表替代全市场参数，之后沿用同一清洗和筛选函数。比如：

```python
watch = qd.quotes.get(symbols=["600519.SH", "000001.SZ"], to_dataframe=True)
watch_gaps, watch_bad = gap_table(watch)
print(watch_gaps[cols].to_string(index=False))
```

**Q：4. 这个功能需要付费吗？**

**A：** 单标的与全市场访问范围以当前QuantDash账号实际权限和官方说明为准。先验证少量标的能否返回所需字段，再确认扫描范围；本文不承诺固定免费额度、套餐门槛或调用速度。

## 8. 小结

可靠的跳空表从交易日与参考价核对开始，其次是开盘和前收的有效性清洗，最后才是3%之类的阈值筛选。保留异常记录、区别开盘偏离与完整价格缺口、把当前价格位置与盘中轨迹分开，结果才具有可解释性。

## 9. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
