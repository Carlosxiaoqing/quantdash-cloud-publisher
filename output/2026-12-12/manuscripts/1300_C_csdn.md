# Python实现TRIX与MATRIX：三重EMA、交叉信号和预热审计

**一句话回答：**对收盘价连续做三次EMA，再对第三层序列计算百分比变化率，即为TRIX；MATRIX是它的m期简单均线。实现必须同时公布EMA初值、信号线口径和预热规则，交叉只是一项历史形态观察。

## 1. 先写清楚公式和字段单位

TRIX不是三条普通均线相加，而是EMA的输出继续送入下一层。本文每层采用相同周期n，第三层的相邻变化率乘100，因而单位是百分比；MATRIX用滚动简单平均，不是第四层EMA。

| 参数或字段 | 约定 |
| --- | --- |
| n | 三层EMA周期，默认12，可研究25 |
| m | MATRIX的SMA窗口，默认9 |
| adjust | False，按首价递归种子 |
| TRIX | EMA3相邻观察的百分比变化 |
| warmup | 默认丢弃前3n+m根显示值 |
| 正/负/零 | 平滑价格变化方向，不等于可交易趋势保证 |

递归平滑通常减少高频波动，也会滞后。但不同样本和参数下，交叉数量及错误信号不一定少于MACD，不能把“只留下真正趋势”当数学性质。

## 2. 单股250根：保留种子和缺失语义

```bash
python -m pip install quantdash pandas numpy
# 使用QUANTDASH_API_KEY环境绑定，不输出密钥。
```

```python
from quantdash import QuantDash
import numpy as np
import pandas as pd
qd = QuantDash()

def closes(raw):
    if raw is None or raw.empty:
        raise ValueError("空日线")
    d = raw[["trade_date", "close"]].copy()
    d["trade_date"] = pd.to_datetime(d["trade_date"], errors="raise")
    if d["trade_date"].isna().any() or d["trade_date"].duplicated().any():
        raise ValueError("交易日期缺失或重复")
    d = d.sort_values("trade_date").reset_index(drop=True)
    d["close"] = pd.to_numeric(d["close"], errors="raise")
    if not np.isfinite(d["close"]).all() or (d["close"] <= 0).any():
        raise ValueError("价格必须为有限正数")
    return d

def trix(close, n=12, m=9, warmup=None):
    if n < 1 or m < 1:
        raise ValueError("周期必须为正整数")
    ema1 = close.ewm(span=n, adjust=False).mean()
    ema2 = ema1.ewm(span=n, adjust=False).mean()
    ema3 = ema2.ewm(span=n, adjust=False).mean()
    tr = ema3.pct_change(fill_method=None) * 100
    matrix = tr.rolling(m, min_periods=m).mean()
    discard = 3*n + m if warmup is None else warmup
    if discard < 0:
        raise ValueError("warmup不能为负")
    tr.iloc[:discard] = np.nan
    matrix.iloc[:discard] = np.nan
    return tr, matrix

def signal(t, s):
    if len(t) < 2 or not np.isfinite([t.iloc[-2], s.iloc[-2], t.iloc[-1], s.iloc[-1]]).all():
        return "不可判定", "不可判定"
    previous, current = t.iloc[-2]-s.iloc[-2], t.iloc[-1]-s.iloc[-1]
    cross = "上穿" if previous <= 0 < current else "下穿" if previous >= 0 > current else "未穿越"
    direction = "正值" if t.iloc[-1] > 0 else "负值" if t.iloc[-1] < 0 else "零值"
    return cross, direction

d = closes(qd.klines.get("600519.SH", period="1d", count=250,
                        adjust="forward", to_dataframe=True))
d["TRIX"], d["MATRIX"] = trix(d["close"], 12, 9)
print(d.tail(5)); print(signal(d["TRIX"], d["MATRIX"]))
```

这里使用前复权连续价格作为输入示例，不能在一条序列里混合不同调整口径。日期缺失、重复或价格非正时先停止核对；补价会改变EMA路径，不宜为了连续画线静默填入。

adjust=False从第一价开始递归，所以三层EMA本身不会天然各等待n根才有数。最初变化率缺少前值，MATRIX又需要m个有效变化率。代码额外遮罩前3n+m根，是公开的展示预热选择，不是pandas自动生成的缺失，更不是任意序列已收敛的证明。

## 3. 交叉与零轴分开解释

金叉定义为上一观察TRIX不高于MATRIX，而当前严格高于；死叉反向。触线未越过不算完成交叉。两个时点必须同时有效，不能让NaN比较自动变成“没有信号”，更不能将其分类为空头。零轴恰为0时独立输出零值。

TRIX正值说明三重平滑序列相对上一观察上升，而非价格本日一定上涨；信号线之上的负TRIX也可能出现上穿。若把交叉或零轴组合成策略，应明确何时生成信号、何时成交，并计算成本，而不是直接使用收盘后才知道的信号在同一收盘成交。

## 4. 五股批量检查及扩展边界

```python
codes = ["600519.SH", "000001.SZ", "601318.SH", "000858.SZ", "300750.SZ"]
def scan_trix(symbols, target_day, count=120, n=12, m=9):
    if count < 3*n+m+2:
        raise ValueError("请求根数不足以留下两个预热后观察")
    data = qd.klines.batch(symbols, period="1d", count=count,
                           adjust="forward", to_dataframe=True)
    hits, audit = [], []
    target = pd.Timestamp(target_day).normalize()
    for symbol in symbols:
        try:
            k = closes(data.get(symbol))
            k = k.loc[k["trade_date"] <= target]
            if k.empty or k["trade_date"].iloc[-1] != target:
                raise ValueError("末日不一致")
            t, s = trix(k["close"], n, m)
            cross, direction = signal(t, s)
            audit.append({"symbol":symbol, "cross":cross, "direction":direction})
            if cross == "上穿":
                hits.append(symbol)
        except Exception as error:
            audit.append({"symbol":symbol, "error":str(error)})
    return hits, pd.DataFrame(audit)
# 示例目标日应先核实为完整且已更新的共同交易日。
# hits, audit = scan_trix(codes, "2026-12-11")
# print(hits); print(audit)
```

这是一组五个代码的样例，不是“全市场已扫描”。要扩大为市场筛选，需先取得有权限的CN_Stock名单，分块调用、保存失败与覆盖范围，并使用同一已完成末日；当前名单回测历史还会带来幸存者偏差。

默认count120给12/9留出观察，但若增大周期，取数与预热都必须重新评估。至少100根只是常见起点；可用更长历史对比同一尾部TRIX，量化初值敏感性，不把某个固定根数说成所有行情都足够。强震荡仍会反复穿越，趋势过滤或ADX需另行定义与验证。

## 5. 常见问题（FAQ）

**Q：1. TRIX与MACD的主要区别是什么？**

**A：** MACD通常看不同周期EMA之差，TRIX看同周期三层EMA之后的百分比变化率。平滑层次和单位不同，响应速度和误差取决于参数与样本，不能保证TRIX总更少假信号。

**Q：2. 12与25周期如何选择？**

**A：** 同一采样频率下，25通常更平滑且反应更慢，12更快。应预先确定研究目标，用多个区间检查敏感性，不在一段历史里反复调出最好结果。

**Q：3. 为什么开头有NaN？**

**A：** 第一项变化率没有前值，MATRIX需要完整的m项变化率；本文还主动遮罩前3n+m根。首价递归EMA和真正充分预热不同，不能只看有没有NaN来判断收敛。

**Q：4. 批量计算是否有固定套餐门槛？**

**A：** 代码需要所用标的、历史长度与batch接口的当前权限。额度和能力以官方现行说明及账号授权为准，不沿用旧套餐名或固定免费数量。

## 6. 小结

可复核的TRIX实现应同时交代三层递归、百分比单位、信号线均值和预热遮罩。将缺失、0值和未穿越分别保存，再以同一截止日检查批量结果，才能避免用一条平滑线掩盖数据与执行假设。

## 7. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
