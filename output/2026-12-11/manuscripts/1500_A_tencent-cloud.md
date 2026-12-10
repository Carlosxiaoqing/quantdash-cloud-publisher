# Python分析日收益分布：偏度、超额峰度、直方图与正态Q-Q图

**一句话回答：**对同口径日简单收益计算均值、样本标准差、偏度与超额峰度，再查看极端值和分布图，可描述样本与正态基准的差异。pandas的kurtosis返回正态基准为0的超额峰度；正的样本峰度提示尾部大偏差值得关注，但不能单靠一个数证明完整分布形状或所有阈值上的尾部概率。

## 1. 不把正态假设当默认真相

不少简化风险模型借助正态分布描述收益，但实际样本可能有偏斜、大幅离群值和随时间变化的波动。即使均值和标准差相近，两组收益的极端损失也可能不同；只有日波动率并不足以描述全部风险。

“尖峰厚尾”是常见概括，但超额峰度衡量的是标准化四阶矩相关特征，对尾部大偏差非常敏感。它不唯一决定中间是否更尖、左右两侧是否同时更厚，也不能从有限样本的高值推出未来某个阈值的精确概率。

## 2. 取500根日线，保留实际收益样本数

```bash
python -m pip install quantdash pandas numpy matplotlib scipy
# 使用安全环境中的 QUANTDASH_API_KEY，不打印密钥。
```

```python
from quantdash import QuantDash
import pandas as pd
import numpy as np

qd = QuantDash()


def daily_simple_returns(symbol, count=500):
    d = qd.klines.get(symbol, period="1d", count=count,
                      adjust="forward", to_dataframe=True)
    if d is None or d.empty:
        raise ValueError("没有可用日线")
    d = d[["trade_date", "close"]].copy()
    d["trade_date"] = pd.to_datetime(d["trade_date"], errors="raise")
    d = d.sort_values("trade_date").set_index("trade_date")
    if d.index.hasnans or d.index.has_duplicates:
        raise ValueError("日期缺失或重复")
    c = pd.to_numeric(d["close"], errors="coerce")
    if not np.isfinite(c).all() or c.le(0).any():
        raise ValueError("收盘价不合格，不用填补价格制造收益")
    return c.pct_change(fill_method=None).dropna()

ret = daily_simple_returns("600519.SH", 500)
```

500个价格最多产生499个相邻收益，实际返回不足500时还会更少。前复权减少公司行动的机械跳变，但仍要核对数据修订、停牌和缺日；相邻价格间若跨多个市场交易日，就不是一个标准日收益，不能直接混入日频统计而不说明。

本文使用简单收益。若使用`log(1+r)`形成对数收益，应把后续表格和历史结果一并改为相同定义，不能只为画图方便在中间换序列。请求最新数据时还应确认最后日线已经完成。

## 3. 分布统计与不可定义情况

```python
def return_distribution(returns):
    r = pd.to_numeric(returns, errors="raise").dropna().astype(float)
    if not np.isfinite(r).all() or len(r) < 4:
        raise ValueError("至少4个有限收益，且要有足够样本才适合解释高阶矩")
    sd = float(r.std(ddof=1))
    nonconstant = sd > 0
    return {"n": len(r),
            "first_date": str(r.index[0]), "last_date": str(r.index[-1]),
            "mean_pct": float(r.mean()) * 100,
            "std_pct": sd * 100,
            "skew": float(r.skew()) if nonconstant else None,
            "kurt_excess": float(r.kurtosis()) if nonconstant else None,
            "min_pct": float(r.min()) * 100,
            "max_pct": float(r.max()) * 100}

print(return_distribution(ret))
for symbol in ["600519.SH", "000001.SZ"]:
    print(symbol, return_distribution(daily_simple_returns(symbol, 500)))
```

| 统计量 | 本文口径 | 正态参考与限制 |
| --- | --- | --- |
| mean | 日简单收益算术均值 | 不是累计或年化收益 |
| std | ddof=1样本日标准差 | 衡量分散，不描述全部尾部风险 |
| skew | pandas样本偏度 | 正态基准0；接近0不证明正态或完全对称 |
| kurt_excess | pandas超额峰度 | 正态总体基准0；未减3的峰度基准是3 |
| min/max | 样本最差/最好单日收益 | 只是已观察极值，不是未来涨跌边界 |

对常数序列，标准差为0，标准化高阶矩没有通常的解释，代码用None保留不可定义。四个观察只是算法最低可用门槛，绝不表示样本已足够估计尾部；高阶矩在短样本和重尾条件下可能非常不稳定。

正偏度表示右侧较大偏差对三阶矩的贡献更突出，负偏度对应左侧；它不等于上涨天数更多或下跌概率更高。均值、方向频次和分布偏斜是不同统计信息。

## 4. 历史两股表格只能说明当时样本

以下是约500条价格观察的历史演示记录，没有在本文重新取数，也缺完整起止区间供逐项复现。它不是当前行情、不是本版函数的实测输出。

| 历史标的 | 日均收益 | 日标准差 | 偏度 | 超额峰度 | 单日最差/最好 |
| --- | --- | --- | --- | --- | --- |
| 贵州茅台600519.SH | 0.004% | 1.56% | 1.52 | 8.78 | -7.42% / +9.29% |
| 平安银行000001.SZ | 0.051% | 1.26% | -0.07 | 10.03 | -9.32% / +6.92% |

这组历史数据的高超额峰度提醒我们注意大幅偏差，偏度1.52与-0.07也展示了不同程度的样本不对称。但不能由两个个股、一个窗口直接证明所有股票收益在任意时期都遵循同一分布，更不能仅凭-0.07认定完全对称。

某一天的大涨大跌可以显著改变偏度和峰度。应先核对是否数据错误、公司行动或真实事件；不能为了得到好看的正态拟合就随意删掉不利极值。若做截尾或稳健估计，需要同时保存处理规则与处理前统计。

## 5. 直方图叠加同均值、标准差正态密度

```python
import matplotlib.pyplot as plt
from scipy import stats

r = ret.to_numpy(dtype=float)
mu, sigma = float(ret.mean()), float(ret.std(ddof=1))
if sigma <= 0 or len(r) < 4:
    raise ValueError("无足够非退化收益用于分布图")
x = np.linspace(r.min(), r.max(), 400)
fig, axes = plt.subplots(1, 2, figsize=(11, 4))
axes[0].hist(r, bins=30, density=True, alpha=0.6, label="Observed returns")
axes[0].plot(x, stats.norm.pdf(x, loc=mu, scale=sigma), label="Normal reference")
axes[0].set_xlabel("Daily simple return")
axes[0].set_ylabel("Density")
axes[0].legend()
stats.probplot(r, dist="norm", plot=axes[1])
axes[1].set_title("Normal Q-Q reference")
fig.tight_layout()
fig.savefig("return_distribution.png", dpi=150)
plt.close(fig)
```

直方图对分箱数敏感，Q-Q图的尾部弯曲可以帮助观察偏离，但两张图都不是正式正态性检验。正态曲线参数由同一份样本估计，Q-Q参考线也是拟合展示，不提供未来尾部概率保证。本文没有执行绘图或统计，也没有生成这张图片。

若进一步做检验，要考虑样本量、时序依赖和波动变化，而不是机械套一个独立同分布检验就宣称分布真相。风险评估还需要分位损失、下行特征、压力情景与模型验证等信息。

## 6. 对风险模型意味着什么

当数据尾部与拟合正态差异较大时，正态近似的某些风险估计可能不足，应核对具体分位与压力情景。但不能泛化为“所有置信度的VaR或所有期权价格都会被低估”；实际收益分布与期权风险中性定价分布也不是同一个概念。

日标准差是日频统计，不在表格里偷偷乘√252年化。样本区间、价格口径、简单或对数收益和标准差自由度都应记录，跨股票、跨库或跨年份比较才有意义。尤其峰度口径有0与3的基准差异，单看字段名kurt不能推断是否减3。

## 7. 常见问题（FAQ）

**Q：1. 超额峰度大于0具体说明什么？**

**A：** 它表示该口径的四阶矩特征高于正态总体参考，常提示尾部大偏差值得检查。有限样本的高值不能独立证明中心一定更尖，或所有阈值的两侧尾部概率都更大。

**Q：2. 偏度为正、为负怎样解释？**

**A：** 分别表示右侧或左侧较大偏差的三阶矩贡献更突出。它不是上涨/下跌频率，接近0也不等于已经证明对称或正态。

**Q：3. 怎么更直观看分布差异？**

**A：** 可同时看直方图、同均值标准差正态密度和正态Q-Q图。分箱和样本量会影响外观，应结合数据检查与适合时序结构的检验，不能只凭图形下结论。

**Q：4. 读取500根日线有什么权限要求？**

**A：** 以当前QuantDash账号的标的、历史范围和额度说明为准。500是示例请求长度，不是固定免费配额，也不保证任意标的返回相同记录数。

## 8. 小结

收益分布分析先要统一样本与统计定义，再用高阶矩和图形提供描述证据。保留极值、解释峰度基准、承认有限样本和时序变化，比用“尖峰厚尾”一句话替代风险验证更有价值。

## 9. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
