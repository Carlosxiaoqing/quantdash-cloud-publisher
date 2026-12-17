# pandas合并行情为什么翻倍：批量日线展平、主键和基数验收

**一句话回答：** 合并后多出行通常是键不唯一造成的一对多或多对多展开，先检查 `symbol+trade_date` 的基数，再决定采用哪一种 `merge(validate=...)`。

## 1. 行数膨胀发生在什么地方

一张持仓表有某只股票某一天的两行，一张行情表也有同一天的两行，按代码和日期合并会得到四个组合。pandas并没有多造行情，而是忠实完成关系连接。错误出在把“每只每天唯一”当成默认前提。仅仅查看DataFrame前五行，很难发现位于文件尾部的重复键。

日线任务可以用 `symbol+trade_date` 做行情主键；分钟线还需时间戳、周期和调整口径等维度。持仓可能按账户或批次多行，因此本文允许持仓多对行情一，但要求右表行情唯一。若账户也必须唯一，应把账户字段纳入左表约束，不能为套示例而丢掉业务层次。

## 2. 先识别SDK返回容器，再谈长表

QuantDash的 `klines.batch(..., to_dataframe=True)` 返回按代码索引的DataFrame字典，不是一个已经合并的DataFrame。逐个复制后补上代码，才能拼成长表。即使返回中已有symbol列，也要检查与字典键一致；不能无条件覆盖后让错误消失。日期统一为明确的交易日字符串，代码保持字符串及市场后缀，不用中文名称，也不用行号连接。

| 检查点 | 错误表现 | 应对动作 |
| --- | --- | --- |
| 返回容器 | 把字典当表，列语义错位 | 按代码逐表展开 |
| 键的完整性 | None日期、空代码 | 在merge前拒绝 |
| 键的唯一性 | 一日两条价格 | 输出冲突行，回查来源 |
| 连接基数 | 持仓合法多行却强制一对一 | 选择many_to_one |
| 覆盖 | 行数没变但价格全空 | 看未匹配清单及close空值 |

## 3. 完整离线验收：让重键明确失败

下面模拟两只股票的批量结果，故意让第一只股票同日重复。程序先拒绝，再用明确的人工修订得到三行持仓、一行未匹配。真实任务不应照抄 `iloc[:1]` 自动清理，它只是把测试构造恢复成已知基准。重复值相同也要先诊断，因为重复可能来自窗口重叠、不同口径拼接或错误重试。

```python
import pandas as pd

KEY = ["symbol", "trade_date"]

def flatten(frames):
    parts = []
    for symbol, frame in frames.items():
        one = frame.copy()
        if "symbol" in one and not one["symbol"].eq(symbol).all():
            raise ValueError("字典键与行内代码不一致")
        one["symbol"] = symbol
        one["trade_date"] = pd.to_datetime(one["trade_date"], errors="raise").dt.strftime("%Y-%m-%d")
        if one[KEY].isna().any().any():
            raise ValueError("行情主键有空值")
        parts.append(one)
    if not parts:
        raise ValueError("批量结果为空")
    out = pd.concat(parts, ignore_index=True)
    if out.duplicated(KEY).any():
        raise ValueError("行情重键: " + out.loc[out.duplicated(KEY, keep=False), KEY].to_json())
    return out

def attach(holdings, prices):
    h = holdings.copy()
    h["trade_date"] = pd.to_datetime(h["trade_date"], errors="raise").dt.strftime("%Y-%m-%d")
    if h[KEY].isna().any().any():
        raise ValueError("持仓主键为空")
    out = h.merge(prices[KEY + ["close"]], on=KEY, how="left",
                  validate="many_to_one", indicator=True)
    missing = out.loc[out["_merge"] != "both", KEY].drop_duplicates()
    assert len(out) == len(h)
    return out, missing

# 人工批量响应，不含真实行情；保留两只股票的独立DataFrame。
frames = {
    "000001.SZ": pd.DataFrame({"trade_date": ["2024-01-02", "2024-01-02"], "close": [10.0, 10.0]}),
    "600519.SH": pd.DataFrame({"trade_date": ["2024-01-02"], "close": [100.0]}),
}
holdings = pd.DataFrame({"symbol": ["000001.SZ", "600519.SH", "600519.SH"],
                         "trade_date": ["2024-01-02", "2024-01-02", "2024-01-03"],
                         "quantity": [100, 200, 200]})
try:
    flatten(frames)
except ValueError as exc:
    print("预期拒绝:", exc)
else:
    raise AssertionError("未拒绝重复行情键")
# 人工样例已确认第一只重复行是测试构造；真实任务须回查来源后再形成修订。
frames["000001.SZ"] = frames["000001.SZ"].iloc[:1].copy()
joined, missing = attach(holdings, flatten(frames))
assert len(joined) == 3
assert joined["close"].isna().sum() == 1
assert len(missing) == 1
print(joined)
print("未匹配清单:\n", missing)
```

`validate="many_to_one"` 在右表重键时拒绝继续，`indicator=True` 则保留每行是否匹配的事实。只核对最终行数还不够：左连接通常会保留左表数量，右侧缺行情仍可能被隐藏在NaN中。行数和未匹配键必须同时检查。价格列里的业务缺值与未匹配要分别统计，不能只用一个空值数量替代连接验收。

## 4. 把真实批量请求接入同一个检查口

安装 `quantdash`、`pandas` 并在自己的环境设置Key后，可使用下面入口。请求本身不保证每个代码都有完整历史，先比较请求集合和返回集合，再进入逐表主键检查。批量部分成功时，如果只遍历已有返回键，恰好会把缺标的漏掉。

```python
from quantdash import QuantDash
with QuantDash() as qd:
    frames = qd.klines.batch(["000001.SZ", "600519.SH"], period="1d",
                             adjust="none", count=10, to_dataframe=True)
# frames是“代码 -> DataFrame”字典，不是已经展开的长表。
missing_symbols = set(["000001.SZ", "600519.SH"]) - set(frames)
if missing_symbols:
    raise ValueError(f"批量缺少标的: {sorted(missing_symbols)}")
# 接到上节：prices = flatten(frames)
```

若想固定研究日，应进一步限定起止毫秒并检查实际覆盖。`trade_date` 表示当地交易日，不是随意对UTC字符串截取前十位。对一个已知仅含A股日线的表统一日期是合理的，跨市场、分钟频率或字符串中混入时区时，应先按各自市场定义转换。

## 5. 不要用去重和前向填充掩盖问题

`drop_duplicates` 会把多对多问题变成“看起来能跑”，但并未说明该保留哪一行。两行收盘价不同，取最后一行可能只是依赖文件读入顺序。应保存冲突键、输入文件身份、请求窗口及调整标签，确认是完全重复的传输记录还是实质冲突，再产生一份有理由的修订。

同样，持仓日期没有对应行情，不代表价格应自动沿用前一天。休市、停牌、权限不足和遗漏都需要不同解释。估值业务若允许沿用，需要单独保存价格来源日及陈旧天数；本文的连接示例只列缺项，不替业务决定填充规则。这样数量守恒和信息真实才能同时满足。

## 6. FAQ

**Q：1. 持仓表同一只股票同一天多行，是不是一定错？**

**A：** 未必，不同账户或批次可能合法。只要每条持仓对应唯一行情，many_to_one可以成立；业务要求账户唯一时，还需另做左侧主键检查。

**Q：2. 为什么不能直接按股票名称连接？**

**A：** 名称可能变化、重复或缺失，也可能带不同简称。完整代码加正确时间维度更适合作键，名称用于展示，不承担身份匹配。

**Q：3. 合并后的行数正确，是否已经通过验收？**

**A：** 还需要查未匹配和字段空值。左连接可能保持行数同时没有得到有效价格，本文同时输出清单而非只打印shape。

## 7. 小结

从返回容器到主键，再到基数约束和缺项清单，连接是一组可检验的合同。拒绝静默丢冲突，远比在膨胀结果上继续计算估值可靠。

## 8. 参考

- [QuantDash SDK 0.1.0批量日线实现](https://pypi.org/project/quantdash/0.1.0/)
