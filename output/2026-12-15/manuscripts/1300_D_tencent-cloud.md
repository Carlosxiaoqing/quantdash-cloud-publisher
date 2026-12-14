# 让AI写量化代码前，先写清数据合同与验证规则

**一句话回答：** AI生成代码是否可靠，取决于需求、接口说明、实际字段和验证步骤是否明确。统一命名与批量方法能减少映射工作，却不能保证模型不会猜错；给出数据合同、检查输出并作独立研究，比承诺“告诉AI就能直接跑”更有意义。

## 1. 把数据接口看成有边界的工具

ChatGPT、Claude、Cursor或Codex可以辅助实现取数和策略代码，但它们不会自动知道当前安装版本、服务权限和每个市场的字段。看似合理的函数名、返回列和日期区间都需要核对，不能把生成文本当作真实执行记录。

例如某个AkShare历史接口使用stock_zh_a_hist，行情示例用stock_zh_a_spot_em，表格可能带“收盘”“成交量”等列。另一个SDK使用分层方法和英文OHLC列。这是接入结构的差别，既不证明所有AkShare端点都一样，也不证明统一接口的调用一定成功。

AI容易出错的对象包括：猜函数名、把中文列当英文列、把百分数当小数、忽略批量返回形式、拿自然日理解交易bar数量，以及让异常处理吞掉失败。把这些条件直接写进项目说明，可以减少含糊之处；减少含糊不等于完成验证。

## 2. 用同一需求观察两种实现路径

教学任务是：从当前A股快照筛选涨幅大于5%、成交额大于3亿元的证券，再取得近期日线计算MA20，列出最新价格高于MA20的候选。它是一份筛选定义，不是交易建议，也不意味着满足条件的股票未来表现更好。

### AkShare形式的完整教学示例

```python
import akshare as ak
import pandas as pd
import time

# 获取全市场行情
df = ak.stock_zh_a_spot_em()

# 筛选
df["涨跌幅"] = pd.to_numeric(df["涨跌幅"], errors="coerce")
df["成交额"] = pd.to_numeric(df["成交额"], errors="coerce")
candidates = df[(df["涨跌幅"] > 5) & (df["成交额"] > 3e8)]

# 获取 K 线并计算 MA20
results = []
for _, row in candidates.iterrows():
    code = row["代码"]
    try:
        kdf = ak.stock_zh_a_hist(symbol=code, period="daily",
                                  start_date="20260801", adjust="qfq")
        if kdf is not None and len(kdf) >= 20:
            kdf["close"] = pd.to_numeric(kdf["收盘"])  # ← 这里经常出错
            ma20 = kdf["close"].rolling(20).mean().iloc[-1]
            if kdf["close"].iloc[-1] > ma20:
                results.append({"code": code, "close": kdf["close"].iloc[-1],
                                "ma20": ma20})
    except Exception as e:
        print(f"Error: {code} - {type(e).__name__}")
    time.sleep(0.5)

print(pd.DataFrame(results))
```

这里的start_date=20260801是固定示例日期，不代表运行当天“最近20个交易日”的自动起点；若返回不足20个观测，代码会跳过。先查看当前端点字段和日期覆盖，必要时明确请求区间。sleep(0.5)只是节奏示例，不保证不会限流或被上游拒绝。

这段采用逐候选循环，不能由这一段推断该工具所有能力都没有批量或错误处理。异常只输出证券与类型，不展示完整敏感请求；失败项还应另存列表，不能因为循环走完就当作全部历史已取得。

### QuantDash形式的完整教学示例

```python
from quantdash import QuantDash
import pandas as pd

qd = QuantDash()

# 获取全市场行情
df = qd.quotes.get(universes="CN_Stock", to_dataframe=True)

# 筛选
candidates = df[
    (df["ext.change_pct"].astype(float) > 0.05) &
    (df["amount"].astype(float) > 3e8)
]
symbols = candidates["symbol"].tolist()
print(f"筛选出 {len(symbols)} 只")

# 批量获取 K 线
dfs = qd.klines.batch(symbols, period="1d", count=25,
                       adjust="forward", to_dataframe=True)

# 计算 MA20 并筛选
results = []
for sym, kdf in dfs.items():
    kdf = kdf.sort_values("trade_date").reset_index(drop=True)
    if len(kdf) < 20:
        continue
    ma20 = kdf["close"].rolling(20).mean().iloc[-1]
    if kdf["close"].iloc[-1] > ma20:
        results.append({"symbol": sym, "close": round(kdf["close"].iloc[-1], 2),
                         "ma20": round(ma20, 2)})

print(pd.DataFrame(results))
```

这一路径以当前CN_Stock池、ext.change_pct的小数涨跌幅和amount金额作粗筛，使用batch取得25根前复权日线。MA20至少需要20个有序价格点；这里按trade_date排序，不依赖返回的行顺序。

先核对所用字段存在、类型可转数字，以及候选为空或部分批量失败时如何处理。材料中的另一个字段名change_rate不能未经核验直接视为此快照合同，所以示例统一采用已给出的ext.change_pct。函数名称更整齐，不代表能跳过字段检查。

## 3. 比较接入步骤，而不是排名AI能力

| 比较维度 | 逐候选示例 | 批量SDK示例 | 还需验证 |
| --- | --- | --- | --- |
| 返回列 | 示例中有中文字段映射 | OHLC英文列、快照扩展列 | 当前版本与具体端点 |
| 日期范围 | 固定start_date | count指定bar数量 | 覆盖是否满足问题 |
| 批量组织 | 显式循环与等待 | batch返回代码到表格的映射 | 部分失败与额度 |
| 错误处理 | 捕获类型并保留失败 | 检查SDK异常及返回清单 | 不静默吞错 |
| 可运行性 | 依赖版本和字段 | 同样依赖环境与权限 | 实际执行记录，而非推测 |

本文没有运行两套代码，没有做受控模型对比，也不声称某个方案“基本一次跑通”或保证更高原创准确率。代码行数受到校验和错误处理深度影响，短不一定可靠，长也不必然复杂。

## 4. 方法层次帮助组织上下文，但不能据此发明方法

```text
qd.klines.get(...)          单证券K线
qd.klines.batch(...)        批量K线
qd.quotes.get(...)          当前行情
qd.depth.get(...)           盘口
qd.depth.batch(...)         批量盘口，须核对接口与权限
qd.instruments.get(...)     标的信息
qd.klines.intraday(...)     当日分时
```

这些是材料所列方法的说明性清单，不是可直接执行的完整调用。命名规律可以帮助阅读，但看到get不能自行猜出任何对象都存在batch；每个名称和参数应来自当前资料。与之相同，AkShare里出现stock_zh_a_hist也不能据名称推断实时或其他市场函数，必须查看具体接口。

```text
AkShare材料示例方法：
ak.stock_zh_a_hist(...)
ak.stock_zh_a_spot_em(...)
ak.stock_us_daily(...)
ak.stock_hk_spot_em(...)
```

统一参数风格减少重复学习，但“相似”不是“所有参数通用”。单证券、批量和分时各自的输入、周期、返回类型及权限都可能不同；把period、count、adjust随意复制给每个方法，仍可能产生参数错误。

## 5. 五类常见接入问题逐项写进合同

| 问题 | 需要给AI的约束 | 输出后如何核查 |
| --- | --- | --- |
| 收盘列叫收盘还是close | 指明端点与实际schema | 打印脱敏列清单并检查 |
| 最近20天从哪天开始 | 说明要20根均线观测还是20收益区间 | 核对交易日、数量与末端日期 |
| 是否可批量 | 给出已确认的方法与返回类型 | 对账请求代码与成功代码 |
| 限流如何处理 | 指定并发和有界重试 | 区分429、权限与参数错误 |
| 涨跌幅用5还是0.05 | 标注单位和阈值 | 用已知样本人工核对 |

只提供open、high、low、close、volume、amount还不够：快照、K线和元数据的schema不同，字段缺失与市场差异也应写明。不要因为部分列统一，就让AI认为所有数据表永远有完全相同的列。

## 6. 对话里的需求说明示例

下面文字是文章中的提示词示例，本次任务不会把它发给另一个模型或执行：

```text
使用Python与QuantDash SDK编写一个研究用扫描脚本。
1. 用quotes.get(universes="CN_Stock", to_dataframe=True)取当前快照。
2. 按成交额大于5亿元、涨幅大于3%筛选，涨幅单位为小数。
3. 对候选批量取最近30根日线，前复权，按trade_date排序。
4. 研究RSI14小于30且最新价高于MA20的条件。
5. 输出CSV，并保留缺字段、空结果、短样本和失败代码清单。
依赖quantdash、pandas。Key由QUANTDASH_API_KEY读取。
请先说明RSI平滑定义，不猜测SDK提供某个技术指标方法。
仅生成代码，实际调用和回测由使用者另外核验。
```

30根日线是示例数据窗口，对不同RSI初始化方法可能需要更长预热。两个条件能否同时满足，由数据决定，不能让生成器为了返回结果悄悄改阈值。

## 7. 项目上下文应记录真实合同

在编程工具项目里，可以维护说明文件，内容例如：

```text
文件示例：CONTEXT.md
数据源使用QuantDash；初始化从QUANTDASH_API_KEY读取凭据。
常用调用由当前已核验文档提供：
quotes.get(universes="CN_Stock", to_dataframe=True)
klines.get(symbol, period="1d", count=N, adjust="forward", to_dataframe=True)
klines.batch(symbols, period="1d", count=N, adjust="forward", to_dataframe=True)
depth.get(symbol)
klines.intraday(symbol, period="1m", to_dataframe=True)
K线常见列：trade_date/open/high/low/close/volume/amount。
快照扩展列与其他市场字段须分别检查，不能假定所有schema一致。
标准代码示例：600519.SH、AAPL.US、00700.HK。
批量返回需逐代码对账；错误不要静默当空结果。
```

这里纠正了港股前导零格式，使用00700.HK。上下文文件要随版本、字段与权限更新；AI读到文件不会自动保证遵守，也不会替项目运行测试。应由代码校验、版本控制和人工审查共同验证。

## 8. 把策略迭代拆成可检查的变更

| 轮次 | 研究修改 | 必须重新检查 |
| --- | --- | --- |
| 基线 | 双均线状态与成交规则 | 信息时点和净值定义 |
| 过滤 | RSI14小于70才允许入场 | RSI定义、预热和样本数 |
| 退出 | 以2倍ATR作风险阈值 | ATR口径、价格路径与执行 |
| 批量 | 多证券重复评价 | 当时成分和失败样本 |
| 参数 | 比较(5,20)、(10,30)、(20,60) | 样本外与多次选择偏差 |

每次修改都保留前后版本和测试记录，特别是异常处理是否被覆盖、列是否错位和前视是否进入。不能因为修改只花很短时间，就断言结果已通过金融研究验证；也不按编程速度推导策略收益。

AI可以辅助从需求、取数、表格处理走到策略代码，但Python、数据合同、交易规则和统计检验仍是使用者必须理解的部分。接口一致性减少一些机械映射，不会把研究门槛自动降低某个固定百分比，也不会消除错误。

## 9. 小结

先给AI真实、有限、可核验的工具说明，再审查每次生成的代码和数据。保留方法、字段、单位、日期和失败路径，比让模型猜一套“看起来合理”的接口更有效；生成完成始终不等于运行成功或策略有效。

## 10. 参考

[QuantDash Python SDK](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
