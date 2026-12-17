# 行情表一合并就多一倍，是接口重复了还是连接方式错了？

**一句话回答：** “两张表都能打开”并不说明它们能正确连接；要问的是，一条持仓究竟允许对应几条价格。

## 1. 先看关系，再看DataFrame的形状

合并结果多了一倍，通常不是下载接口凭空返回了双倍成交，而是连接键在两侧都重复。一个左键匹配两个右键，关系连接就会生成两个结果；两边各两行则形成四个组合。把这个机制看清楚，就不会再靠随机去重“修好”估值结果。

对于日线价格，常见约定是完整证券代码和交易日唯一；对于持仓，账户、策略或分批建仓可以让同一个证券日出现多次。必须先确定业务基数，才能选择一对一、多个持仓对一个价格，或其他有意设计的关系。本文选择后者，要求价格表唯一，允许合法持仓多行。

## 2. 为什么接口已经返回DataFrame，还要展开

批量日线不是单股票接口的简单加长版。QuantDash在 `to_dataframe=True` 时给出代码到DataFrame的映射。它保留每只股票的时间轴，不承诺自动构建所有交易日齐备的公共大表。正确做法是逐表校验代码、规范交易日，再合并成长表，同时核对请求代码有没有消失。

下面按排查顺序列出四个问题，避免一开始就讨论性能优化。

| 应问的问题 | 判断依据 |
| --- | --- |
| 证券身份一致吗 | 字典键与表内symbol是否冲突，是否保留市场后缀 |
| 时间含义一致吗 | 是交易日还是带时区的观测时刻，是否混入分钟频率 |
| 一键应有几行 | 行情唯一，持仓多行是否具有账户等合理原因 |
| 没连上怎么办 | 输出缺项，不默认补前收盘或删除持仓 |

## 3. 用一个可失败的样例比对直觉

这个离线例子给 `000001.SZ` 故意放入两条同日日线。若程序默默选一行继续，测试就应判失败。对人工样例明确修正后，还留有一个不存在的交易日，检查三条持仓仍在、价格缺一条、未匹配键只有一个。所有数值只是关系演示，不是真实市场记录。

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

样例把右表唯一性检查放在连接之前，但仍保留 `validate` 作为合并阶段的约束。这并不多余：前者能给出具体冲突键，后者能防止后续改动绕开约定。缺项清单则回答另一个问题——有多少持仓根本没获得当日价格。连接正确与覆盖完整需要分别成立。

## 4. 接上数据源时，把失败显式传出来

真实请求可以放在同一个处理函数前面。读者需具备相应标的权限，Key通过环境配置。这里的 `count=10` 只控制请求数量，不保证十个目标交易日都存在，也不保证批量每个标的都成功。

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

对固定日期估值，更合适的是登记一个明确的目标日或窗口，把返回的交易日集合与预期对照。展平不会替股票补齐停牌日，代码后缀也不能被数字化后丢掉前导零。不同市场的本地日期要先说明定义，不能以同一个UTC日期截断规则套用所有数据。

## 5. 什么时候才允许去重

如果确认两条是同一响应被重复落盘，内容、口径和来源身份都一致，可以在显式修订步骤去掉传输重复并记录数量。如果两条价格不同，或一个不复权一个前复权，应先分开它们的业务键，不能用“保留最后一条”回避选择。文件行顺序不是价格权威性的证据。

未匹配也有类似边界。持仓继续存在，不等于日线必须存在；没有日线，不等于这只股票价值为零。估值规则可能允许使用前一有效报价，但那是额外业务决定，必须携带原价格日期和陈旧标记。本文故意不填NaN，让缺信息留在验收结果里。

匹配成功不代表价格有效，更不代表所有持仓都有当日行情；缺项仍需单独保留和解释。

## 6. FAQ

**Q：1. 用inner join是不是就没有空价格了？**

**A：** 它会把未匹配持仓移除，空值减少可能只是资产被漏算。先输出未匹配清单，再按业务决定是否允许舍弃，不能靠连接方式美化数据。

**Q：2. 重复两行完全相同，能不能直接保留一条？**

**A：** 可以在确认原因后形成有记录的修订，但不应作为通用默认策略。重复可能预示窗口拼接或重试落盘出了问题。

**Q：3. 多个账户持有同一股票，如何避免错误报警？**

**A：** 区分持仓主键与行情主键。账户维度在左侧有业务意义，价格仍要求证券和交易日唯一，此时many_to_one正好表达这种关系。

## 7. 小结

让每条持仓匹配多少价格，是一项数据合同。先核对身份与时间，再检查基数，最后解释缺项，才不会把合并成功误当成业务正确。

## 8. 参考

- [QuantDash Python SDK 0.1.0](https://pypi.org/project/quantdash/0.1.0/)
