# AKShare 迁移前先审列依赖：静态扫描与六列行情契约

**一句话回答：** 不要一开始就批量换函数名，先列出下游真正消费的字段，再判断新接口能否在一致口径下完整提供这些字段。

## 1. 从旧调用定位到列消费

迁移时常见的假成功是请求返回DataFrame，均线图也能画，但生产导出程序要求成交额，或者曾按列位置取值。调用层“可替换”并不意味着数据合同等价。先使用迁移工具在本地源码目录查找 AKShare 的调用，扫描结果中记录文件、行号、调用名以及候选目标；动态 getattr、运行时别名无法由简单静态分析完整识别，须人工补审。

在对应项目安装工具之后执行：

```bash
quantdash-migrate scan ./research
```

当前扩展开发版提供 history 等候选映射，扫描器不会执行你的策略，也不会自动改代码。严格的首版六列接口 stock_zh_a_hist_em 与 stock_zh_a_hist 只处理不复权 A 股日线；不能将扩展 history 直接当成原六列承诺。

## 2. 把必需与可选字段分开登记

| 消费方式 | 必须检查 |
| --- | --- |
| df["收盘"] / rolling | 收盘数值和交易日期顺序 |
| df.iloc[:, 3] | 第4列真实含义，不能只看第4列存在 |
| rename / to_csv(columns=...) | 映射、导出字段以及顺序 |
| 成交额门槛 | 成交额的来源、量纲和缺失判定 |

以下最小审计针对已经人工核准的六列合同：不读取源码、不改变真实项目，而用合成字段说明门禁。动态列名需补入 required 后才有意义。

```python
six = ["日期", "股票代码", "开盘", "收盘", "最高", "最低"]

def audit(required, optional, actual, positional=None):
    if len(actual) != len(set(actual)):
        raise ValueError("重复列名")
    positional = positional or {}
    missing = sorted(set(required) - set(actual))
    wrong = {i: name for i, name in positional.items()
             if not 0 <= i < len(actual) or actual[i] != name}
    return dict(ready=not missing and not wrong, missing=missing,
                wrong_position=wrong,
                optional_absent=sorted(set(optional)-set(actual)))

ma = audit(["日期", "收盘"], ["股票代码"], six, {3: "收盘"})
turnover = audit(["日期", "收盘", "成交额"], [], six)
print(ma, turnover)
assert ma["ready"] and not turnover["ready"]
assert not audit(["收盘"], [], list(reversed(six)), {3: "收盘"})["ready"]
```

第一条预期通过列合同；缺成交额则保留旧数据源。表头过去稳定不意味着所有历史版本都稳定，逐项确认之后再改成显式列名。

## 3. 获权后再核对实际行情

在本机安装 quantdash，将自己的 Key 通过进程环境注入，不放在仓库。用原生 SDK 检查适配器上游的日期和 OHLC。

```python
from quantdash import QuantDash
qd = QuantDash()
bars = qd.klines.get("600519.SH", period="1d", count=30,
                     adjust="none", to_dataframe=True)
if bars.empty or not bars["timestamp"].is_unique:
    raise ValueError("无法核对日线")
print(bars[["trade_date","open","close","high","low"]]
      .sort_values("trade_date").tail())
```

不要把日期字符串的格式差异当价格差异，也不要用 count=30 推断有30个完整已结束交易日。选择共同截止日与相交窗口；剔除未完成当天；两边保持不复权。先验日期、开高低收，再验均线预热和导出顺序。原严格适配器不输出成交量额；扩展接口需另检验前复权算法、各市场权限、金额与股/手换算。不得把 SDK 缺失字段的填充值解释为真实零。

## 4. FAQ

**Q：1. 扫不到就能说明没有 AKShare 依赖吗？**

**A：** 不能，扫描只认静态可解析的常见导入，动态调用和配置路由还要追踪。

**Q：2. 均线相等是否可以直接切换所有功能？**

**A：** 仅说明所核验窗口内的相关价格计算一致，不证明其它字段、区间或复权等价。

**Q：3. 止于列检查还是要核数量单位？**

**A：** 数值单位也是合同；若读取成交额或成交量须用外部可靠依据及同日数据核验，不代表旧六列适配器支持它们。

## 5. 小结

先保留旧数据源作对照，将静态调用清单变成字段、日期、复权和单位约束。通过两类本地夹具后才启用真实读取，缺项即停止，不用零列或换名掩盖。

## 6. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [AKShare 迁移首版兼容范围](https://github.com/quantdash-net/quantdash-akshare-adapter/blob/2c4af2af89ef434e001e1fe6a370c63fa5b8b7f3/docs/compatibility.md)
- [体验 Skill · AKShare 接口扫描与迁移](https://clawhub.ai/quantdash-net/quantdash-akshare-migration)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)
