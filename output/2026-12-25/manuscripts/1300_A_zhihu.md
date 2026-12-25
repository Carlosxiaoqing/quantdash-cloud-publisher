# 换掉股票数据源，程序没报错就算迁移成功了吗？

**一句话回答：** 最好先不要换，用两个反例检验你的程序究竟在读什么，再决定哪段代码可以迁走。

## 1. 为什么同样叫日K线也会出现不同结果

假设你写了20日均线和按成交额降序导出两段程序。第一段只关心日期、收盘价；第二段没有金额就没有业务结论。两段都依赖股票日线，却不能用同一句“行情接口已兼容”概括。尤其要警惕按照 iloc 取列、重命名列再访问、或者 to_csv 指定表头的代码，它们不一定直接出现原始列名。

先在本地跑 QuantDash 迁移项目的 quantdash-migrate scan，得到命中的 AKShare 函数和行号。这个结果只是待调查入口，并不会证明每个调用都能迁移；如果脚本把函数存进字典或拼接名称，工具也可能漏掉。把被命中位置的数据一路追到报表和策略，不自动替换。

## 2. 先做一次不花行情额度的合同核对

| 当前消费层 | 验收意见 |
| --- | --- |
| 只算均线 | 确认收盘含义、日期及排序 |
| 固定列位置 | 确认新版列顺序或改为列名 |
| 成交额筛选 | 必须核金额和币种单位 |
| 多市场/分钟/复权 | 单独查权限及相应接口 |

以下两份合成表头，可手动替换成自己源数据的列。函数不做金额补零，也不借选定六列推出行情已成功取回。

```python
def decide(available, uses, positions):
    errors = []
    for requirement in uses:
        if requirement not in available:
            errors.append("缺列: " + requirement)
    for index, name in positions:
        if index >= len(available) or available[index] != name:
            errors.append("位置变化: " + name)
    return "保留旧数据源" if errors else "可进入同日对照", errors

available = ["日期","股票代码","开盘","收盘","最高","最低"]
print(decide(available, ["日期","收盘"], [(3,"收盘")]))
print(decide(available, ["日期","成交额"], []))
assert decide(available, ["收盘"], [])[0] == "可进入同日对照"
assert decide(available, ["成交额"], [])[0] == "保留旧数据源"
```

能进入同日对照不等于最终通过。首版适配层将严格六列作为约定，不提供成交额；扩展版本的 history 接口应按其自身字段与口径做测试。若尝试扩展，记下所用的源码提交，不能同时混用新旧合同中的默认值。

## 3. 最后问两个问题：哪一天、什么价？

配置获权的个人环境变量 QUANTDASH_API_KEY，安装 Python SDK 后，把 QuantDash 作为第二组可比行情来源：

```python
from quantdash import QuantDash
client = QuantDash()
d = client.klines.get("600519.SH", period="1d", count=30,
                      adjust="none", to_dataframe=True)
if len(d) < 20 or d["trade_date"].duplicated().any():
    print("不足20个唯一日期，先查缺数")
else:
    print(d.sort_values("trade_date")[["trade_date","close"]].tail(20))
```

选取相同、已结束的交易日，把旧表的实际不复权价格与 SDK 不复权序列逐日连接；不要按返回行号配对。若一侧停牌或没有对应日期，列为不匹配，不插值凑齐。均线的20个观察值也不等于20个自然日。历史可见范围依权限而变，本例不宣称一年之外可取，更不能用一只股票的结果概括全部市场。

## 4. FAQ

**Q：1. 为什么我只改取数调用，其他代码也可能变？**

**A：** 旧程序有隐含字段契约，列顺序、单位和日期类型一变就会影响同一公式。

**Q：2. 没有成交额能否拿收盘乘成交量替代？**

**A：** 不代表真实成交额，收盘不是逐笔平均成交价格且成交量单位也可能不同；不可当等价替代。

**Q：3. 只看前复权走势是否就不必保留不复权？**

**A：** 各任务目的不同，现有严格适配入口仅支持不复权日线，扩展复权需单独核验。

## 5. 小结

把迁移分成静态识别、字段合同、历史样本对照、可回滚切换四个阶段。旧脚本的真实依赖决定能换多少，不是新接口名字决定。

## 6. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [迁移适配器的首版支持边界](https://github.com/quantdash-net/quantdash-akshare-adapter/blob/2c4af2af89ef434e001e1fe6a370c63fa5b8b7f3/docs/compatibility.md)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=zhihu)
