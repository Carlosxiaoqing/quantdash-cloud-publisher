# 用三种数据入口完成同一筛选：先统一成交额、涨幅和MA20口径

**一句话回答：** 对比AKShare、Tushare和QuantDash的选股代码之前，应先把交易日、金额单位、复权、时间排序和失败统计统一；否则代码更短可能只是少做了校验，三份结果也未必回答同一个问题。

## 1. 把任务合同固定下来

演示任务是：筛出成交额超过5亿元、涨幅超过3%，且所选交易日的前复权收盘价高于20日均线的股票。计算均线需要至少20个有效交易日，而不是20个自然日。最新价、收盘价和前复权价格在不同条件下可能不同，不能因为列名都含“价格”就混合计算。

任务拆成四步：获取候选范围内的行情；将单位转为统一的元和小数涨幅；读取候选标的历史K线；对前复权收盘计算MA20并保存结果。原生批量入口可以减少应用层循环，但也必须核对请求与返回集合。

| 项目 | 本文约定 | 不满足时的处理 |
| --- | --- | --- |
| 日期 | 一个已确认收盘的交易日 | 中止当轮，避免混入其他日期 |
| 涨幅 | `0.03`表示3% | 从百分数形式转换后比较 |
| 金额 | 统一为元，阈值`5e8` | 未确认单位不进入比较 |
| 均线 | 前复权收盘、20个有效观测 | 不足窗口或口径不同单列 |
| 最后价格 | 同一前复权序列的末值 | 不拿实时快照价替代 |

AKShare快照与QuantDash快照都可能用于当前时点初筛，Tushare的`daily`则是指定交易日的日行情。若使用历史日期，不能把今天快照与过去的`daily`并排当成同一个市场。下面的快照示例限定为当前日期收盘后的人工验收环境；若没有可核查的行情日期，结果只能标待验证。

## 2. 公共筛选逻辑独立于数据源

将数据入口与指标逻辑拆开，可以看见真正的迁移成本。以下函数要求日线先映射成`date/close`，一旦发生缺失、重复或无效数值便拒绝。排序是算法的一部分，不能依赖供应商“通常返回正序”。

```python
import pandas as pd


def evaluate_daily(frame, as_of):
    if frame is None or not {"date", "close"}.issubset(frame.columns):
        raise ValueError("日线缺列")
    f = frame[["date", "close"]].copy()
    f["date"] = pd.to_datetime(f["date"], errors="raise").dt.normalize()
    f["close"] = pd.to_numeric(f["close"], errors="raise")
    if f.isna().any().any() or f["date"].duplicated().any():
        raise ValueError("日期或收盘缺失、日期重复")
    if f["close"].isin([float("inf"), -float("inf")]).any() or (f["close"] <= 0).any():
        raise ValueError("收盘价不是有效正数")
    f = f.sort_values("date")
    target = pd.Timestamp(as_of).normalize()
    f = f[f["date"] <= target]
    if len(f) < 20 or f["date"].iloc[-1] != target:
        raise ValueError("交易日不一致或MA20窗口不足")
    ma20 = float(f["close"].tail(20).mean())
    last = float(f["close"].iloc[-1])
    return last > ma20, last, ma20


def select_snapshot(frame):
    required = {"symbol", "amount_yuan", "change_fraction"}
    if not required.issubset(frame.columns):
        raise ValueError("初筛字段不完整")
    f = frame.copy()
    if f["symbol"].isna().any() or f["symbol"].duplicated().any():
        raise ValueError("代码缺失或重复")
    for c in ("amount_yuan", "change_fraction"):
        f[c] = pd.to_numeric(f[c], errors="raise")
        if f[c].isna().any() or f[c].isin([float("inf"), -float("inf")]).any():
            raise ValueError("筛选字段含非有限数值")
    return f.loc[f["amount_yuan"].gt(5e8) & f["change_fraction"].gt(0.03)].copy()
```

统一函数没有读取文件、网络或账号信息。可以先用自己构造的小表验证边界：金额恰好5亿元不满足“超过”，涨幅恰好3%也不满足；少于20根K线不能返回一个看似正常的均线。离线测试只证明程序分支符合规则，不证明任何数据源行情正确。

## 3. AKShare入口：处理中文列名与接口更名

当前相关更新记录明确指出：`stock_zh_a_hist`在1.20.46更名为`stock_zh_a_hist_em`，旧名称不能普遍假定为自动别名。这里按新名称编写；部署时应记录实际安装版本并核对该版本字段。

```python
import time
import akshare as ak
import pandas as pd


def scan_akshare(as_of, start_date, interval=1.0):
    spot = ak.stock_zh_a_spot_em()
    if spot is None or spot.empty:
        raise RuntimeError("AKShare快照为空")
    # 以下映射以已核实的该接口版本、金额为元且涨跌幅为百分数为前提
    normalized = pd.DataFrame({
        "symbol": spot["代码"].astype("string"),
        "amount_yuan": pd.to_numeric(spot["成交额"], errors="raise"),
        "change_fraction": pd.to_numeric(spot["涨跌幅"], errors="raise") / 100,
    })
    candidates = select_snapshot(normalized)
    rows, failed = [], []
    for code in candidates["symbol"]:
        try:
            daily = ak.stock_zh_a_hist_em(
                symbol=str(code), period="daily", start_date=start_date,
                end_date=as_of.replace("-", ""), adjust="qfq",
            )
            f = daily.rename(columns={"日期": "date", "收盘": "close"})
            chosen, close, ma = evaluate_daily(f, as_of)
            if chosen:
                rows.append({"symbol": code, "close": close, "ma20": ma})
        except Exception as exc:
            failed.append({"symbol": str(code), "error_type": type(exc).__name__})
        finally:
            time.sleep(interval)  # 仍以真实服务规则设置，不承诺该间隔一定足够
    return pd.DataFrame(rows, columns=["symbol", "close", "ma20"]), failed
```

这个入口用一次快照获取初筛范围，再逐标的取日线。中文列名本身不是缺点，真正需要管理的是字段合同与版本变化。字符串代码要保留前导零；不要把`000001`读成整数1后再猜它属于哪个市场。

快照若没有可核验的行情日期，应在整批报告中标记这一缺口，并用来源说明或对照样本确认时点。请求完成时间不等于行情时间，收盘后调用也不自动证明上游返回的就是当日完整结果。

## 4. Tushare入口：千元换算与复权因子对齐

`daily`演示用指定交易日，不能称为盘中实时快照。按该接口合同中成交额为千元的约定，转成元后与`5e8`比较；不要直接把`amount`与其他来源同名列拼接。权限及频率条件应查当前账号，不沿用固定积分或免费调用次数。

```python
import os
import time
import tushare as ts
import pandas as pd


def scan_tushare(as_of, start_date, interval=1.0):
    pro = ts.pro_api(os.environ["TUSHARE_TOKEN"])
    end = as_of.replace("-", "")
    spot = pro.daily(trade_date=end)
    if spot is None or spot.empty:
        raise RuntimeError("指定日行情为空，不能当零匹配")
    normalized = pd.DataFrame({
        "symbol": spot["ts_code"].astype("string"),
        "amount_yuan": pd.to_numeric(spot["amount"], errors="raise") * 1000,
        "change_fraction": pd.to_numeric(spot["pct_chg"], errors="raise") / 100,
    })
    candidates = select_snapshot(normalized)
    rows, failed = [], []
    for code in candidates["symbol"]:
        try:
            bars = pro.daily(ts_code=code, start_date=start_date, end_date=end)
            factors = pro.adj_factor(ts_code=code, start_date=start_date, end_date=end)
            if bars is None or factors is None or bars.empty or factors.empty:
                raise ValueError("缺日线或复权因子")
            if bars["trade_date"].duplicated().any() or factors["trade_date"].duplicated().any():
                raise ValueError("日线或复权因子日期重复")
            merged = bars.merge(
                factors[["trade_date", "adj_factor"]], on="trade_date", how="left",
                validate="one_to_one",
            ).sort_values("trade_date")
            factor = pd.to_numeric(merged["adj_factor"], errors="raise")
            if factor.isna().any() or factor.le(0).any() or factor.isin([float("inf")]).any():
                raise ValueError("复权因子缺失或无效")
            close = pd.to_numeric(merged["close"], errors="raise")
            adjusted = close * factor / factor.iloc[-1]
            f = pd.DataFrame({"date": pd.to_datetime(merged["trade_date"], format="%Y%m%d"),
                              "close": adjusted})
            chosen, last, ma = evaluate_daily(f, as_of)
            if chosen:
                rows.append({"symbol": code, "close": last, "ma20": ma})
        except Exception as exc:
            failed.append({"symbol": str(code), "error_type": type(exc).__name__})
        finally:
            time.sleep(interval)
    return pd.DataFrame(rows, columns=["symbol", "close", "ma20"]), failed
```

公式以本次区间最后一个复权因子作归一化锚点。不同来源如果锚点、四舍五入或公司行动处理不同，即使都称“前复权”，价格也可能存在差异。先验证因子覆盖与日期连接，不能用内连接悄悄丢掉缺因子的交易日；上例用左连接并检查空值。

## 5. QuantDash入口：快照与批量K线分两层检查

原生SDK支持`quotes.get`按`universes`查询，也支持`klines.batch`。快照里不要直接假设存在`change_rate`；这里从最新价和昨收计算小数涨幅。成交额阈值仍以已经确认其单位为元为前提。

```python
from quantdash import QuantDash
import pandas as pd


def scan_quantdash(as_of):
    with QuantDash(timeout=15.0, max_retries=2) as qd:
        spot = qd.quotes.get(universes="CN_Stock", to_dataframe=True)
        if spot.empty:
            raise RuntimeError("快照为空")
        last = pd.to_numeric(spot["last_price"], errors="raise")
        prev = pd.to_numeric(spot["prev_close"], errors="raise")
        if prev.isna().any() or prev.le(0).any():
            raise ValueError("昨收缺失或为零")
        day = pd.to_datetime(spot["timestamp"], unit="ms", utc=True).dt.tz_convert(
            "Asia/Shanghai").dt.strftime("%Y-%m-%d")
        if not day.eq(as_of).all():
            raise ValueError("快照中有其他日期的行情，需先定义停牌/缺数处理")
        normalized = pd.DataFrame({"symbol": spot["symbol"],
            "amount_yuan": spot["amount"], "change_fraction": last / prev - 1})
        candidates = select_snapshot(normalized)
        symbols = candidates["symbol"].tolist()
        # 截止所选交易日，避免后续新K线进入这个观察窗口
        end_ms = int((pd.Timestamp(as_of, tz="Asia/Shanghai") + pd.Timedelta(days=1)).timestamp()*1000)-1
        histories = qd.klines.batch(
            symbols, period="1d", count=30, end_time=end_ms, adjust="forward",
            to_dataframe=True, max_workers=2, show_progress=True,
        ) if symbols else {}
    rows, failed = [], []
    for symbol in symbols:
        try:
            f = histories[symbol].copy()
            f["date"] = pd.to_datetime(f["timestamp"], unit="ms", utc=True).dt.tz_convert(
                "Asia/Shanghai").dt.tz_localize(None).dt.normalize()
            chosen, close, ma = evaluate_daily(f, as_of)
            if chosen:
                rows.append({"symbol": symbol, "close": close, "ma20": ma})
        except Exception as exc:
            failed.append({"symbol": symbol, "error_type": type(exc).__name__})
    return pd.DataFrame(rows, columns=["symbol", "close", "ma20"]), failed
```

SDK批量会分块取数，不能把“一次方法调用”写成“一次HTTP请求”。应用依然遍历各标的结果计算指标，失败的块或缺失的键必须进入异常清单。快照与历史K线的覆盖面可能不同，账号有快照权限也不自动证明拥有所需的历史深度。

## 6. 对比结果应报告哪些信息

运行三套入口前，分别安装并记录实际库版本、账号权限与时间范围。示例安装命令只是依赖说明，不包含账号注册或权限获取操作：

```bash
python -m pip install akshare tushare quantdash pandas
```

对每个实现记录相同的项目：规范化输入的标的数、金额和涨幅筛选数量、有效历史标的数、缺数/错误数、最终结果数、总耗时、请求和重试数量。结果表保存到CSV时明确代码后缀规则，展示行数之外还要比较集合差异。

| 对比维度 | 可以从代码确认 | 仍需实际核对 |
| --- | --- | --- |
| 中文/英文字段 | 本文映射关系 | 所安装版本的真实返回列 |
| 批量路径 | 循环或SDK批量入口 | 分块、并发、账号限频与总耗时 |
| 复权 | 参数或因子计算公式 | 锚点、历史修订、数值误差 |
| 时间排序 | 本文统一排序 | 交易日和未完成K线的语义 |
| 运行质量 | 缺数和失败单列 | 不同时间段的连续可用性 |
| 费用与权限 | 代码没有权益保证 | 当前服务说明与账号合同 |

不要用固定的“40行对20行”“几秒对几分钟”替代同条件运行记录。这里三个入口并未实际执行，也没有新的供应商速度、稳定性或选股结果结论。若某个入口缺少同一口径的时点证据，应先补齐该证据，而不是把结果不同归因于策略。

## 7. 小结

跨数据源比较最有价值的部分，是把原来隐含在脚本中的假设变成明确合同。共同的筛选函数可以复用，输入映射、权限和复权却需要分别确认。先保证三套流程计算的是同一个交易日、同一种价格和相同单位，再讨论代码量、维护工作与执行效率。

## 8. 参考

- [QuantDash Python SDK](https://pypi.org/project/quantdash/0.1.0/)
- [AKShare更新日志](https://github.com/akfamily/akshare/blob/main/docs/changelog.md)
