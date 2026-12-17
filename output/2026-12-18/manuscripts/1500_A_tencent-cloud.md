# Python五档盘口分析：价差、不平衡、静态深度和时间序列

**一句话回答：** 五档盘口可描述价差、可见挂单不平衡和静态深度，不能由此认定主力意图、完整Level-2信息或保证成交；数量单位和采样时点是计算前提。

## 1. 先按字典结构验收盘口

QuantDash客户端返回MarketDepth字典，使用方括号读取，不使用对象属性。完整结构包含symbol、毫秒timestamp以及四个买卖价量数组。下面公共函数拒绝缺档、非正价格、异常方向和交叉盘口，后续指标只在满足本例五档要求后计算。若业务允许部分档位，需另定义指标，不能继续叫完整五档深度。



```python
import math
import os
from zoneinfo import ZoneInfo

def checked_depth(client, symbol):
    d = client.depth.get(symbol)
    if d.get("symbol") != symbol or not isinstance(d.get("timestamp"), int):
        raise ValueError("盘口身份或时间未知")
    for side, descending in [("bid", True), ("ask", False)]:
        prices, volumes = d.get(side+"_prices", []), d.get(side+"_volumes", [])
        if len(prices) != 5 or len(volumes) != 5:
            raise ValueError("本例依赖完整五档，缺档先排查")
        if any(not math.isfinite(float(x)) or x <= 0 for x in prices):
            raise ValueError("价格无效")
        if any(not math.isfinite(float(x)) or x < 0 for x in volumes):
            raise ValueError("挂单数量无效")
        if any((a <= b if descending else a >= b) for a,b in zip(prices, prices[1:])):
            raise ValueError("档位方向异常")
    if d["bid_prices"][0] > d["ask_prices"][0]:
        raise ValueError("交叉盘口，需核查")
    return d

def quantity_multiplier():
    # 单位由读者核实，缺失时拒绝金额估算，不默认把“手”当“股”。
    value = float(os.environ["DEPTH_VOLUME_MULTIPLIER"])
    if not math.isfinite(value) or value <= 0:
        raise ValueError("数量换算必须为正有限数")
    return value
```





```python
from quantdash import QuantDash

qd = QuantDash()

depth = checked_depth(qd, "600519.SH")

print("=== 卖盘（Ask）===")
for i in range(len(depth['ask_prices']) - 1, -1, -1):
    print(f"  卖{i+1}: {depth['ask_prices'][i]:.2f}  挂单量: {depth['ask_volumes'][i]}")

print(f"\n--- 最新价 ---")

print("\n=== 买盘（Bid）===")
for i in range(len(depth['bid_prices'])):
    print(f"  买{i+1}: {depth['bid_prices'][i]:.2f}  挂单量: {depth['bid_volumes'][i]}")
```



| 字段 | 含义 |
| --- | --- |
| bid_prices / bid_volumes | 买侧价格递减及配对数量 |
| ask_prices / ask_volumes | 卖侧价格递增及配对数量 |
| symbol | 完整证券身份 |
| timestamp | 行情观测时点，保留毫秒值 |

## 2. 买卖价差与基点

价差为卖一减买一，除中间价乘10000得到bps。五只股票的示例代码保留，跨证券比较还受价格、步长、时点与交易规模影响。价差较小只是一项流动性观测，不等于实际交易成本一定低。



```python
from quantdash import QuantDash

qd = QuantDash()

def calc_spread(symbol: str) -> dict:
    depth = checked_depth(qd, symbol)

    bid1 = depth['bid_prices'][0]
    ask1 = depth['ask_prices'][0]
    mid_price = (bid1 + ask1) / 2
    spread = ask1 - bid1
    spread_bps = spread / mid_price * 10000

    return {
        "symbol": symbol,
        "bid1": bid1,
        "ask1": ask1,
        "spread": round(spread, 4),
        "spread_bps": round(spread_bps, 2),
        "mid_price": round(mid_price, 4),
    }

symbols = ["600519.SH", "000001.SZ", "601318.SH", "300750.SZ", "000858.SZ"]

for sym in symbols:
    info = calc_spread(sym)
    print(f"{info['symbol']}: 买一={info['bid1']:.2f} 卖一={info['ask1']:.2f} "
          f"价差={info['spread']:.4f} ({info['spread_bps']:.1f} bps)")
```



<5、5–20、20–50和>50bps可以作为自定义分组，不是通用市场评级。无滑点回测与显示价差明显不符时，应复核成交假设；单次盘口也不能给出自己的真实排队价格。

## 3. 委托不平衡度

两侧数量总和比较，取值范围在有正总量时为[-1,1]。±0.2只是展示阈值，分母零不应解释成市场均衡。即使挂单持续不平衡，也要经过独立样本检验才能讨论预测关联，不能把挂单意愿当成成交事实。



```python
from quantdash import QuantDash

qd = QuantDash()

def order_imbalance(symbol: str) -> dict:
    depth = checked_depth(qd, symbol)

    total_bid = sum(depth['bid_volumes'])
    total_ask = sum(depth['ask_volumes'])
    total = total_bid + total_ask

    if total <= 0:
        return {"symbol": symbol, "total_bid_vol": total_bid, "total_ask_vol": total_ask,
                "imbalance": None, "interpretation": "没有可用挂单数量"}
    imbalance = (total_bid - total_ask) / total

    return {
        "symbol": symbol,
        "total_bid_vol": total_bid,
        "total_ask_vol": total_ask,
        "imbalance": round(imbalance, 4),
        "interpretation": "买盘强" if imbalance > 0.2 else ("卖盘强" if imbalance < -0.2 else "相对均衡"),
    }

symbols = ["600519.SH", "000001.SZ", "601318.SH", "300750.SZ", "002594.SZ"]

for sym in symbols:
    info = order_imbalance(sym)
    print(f"{info['symbol']}: 买盘={info['total_bid_vol']:>10,} "
          f"卖盘={info['total_ask_vol']:>10,} "
          f"不平衡度={info['imbalance']} → {info['interpretation']}")
```





```python
def imbalance_value(total_bid, total_ask):
    total = total_bid + total_ask
    return (total_bid-total_ask)/total if total > 0 else None
```



## 4. 静态吃单情景与未覆盖部分

沿卖档累加金额，假定挂单不撤、可连续分割成交、不排队，得到静态情景均价。数量单位需由读者核实后给DEPTH_VOLUME_MULTIPLIER；报价货币和目标金额也必须同量纲。这个连续数量模型没有整手和实际可成交约束，不是下单工具。五档不足时只计算已覆盖金额/已覆盖数量，不能用目标总金额除已覆盖数量。



```python
from quantdash import QuantDash

qd = QuantDash()

def estimate_impact(symbol: str, buy_amount: float) -> dict:
    """估算买入指定金额时的价格冲击"""
    depth = checked_depth(qd, symbol)

    multiplier = quantity_multiplier()
    if not math.isfinite(buy_amount) or buy_amount <= 0:
        raise ValueError("目标金额必须为正有限数")
    filled_amount = 0
    filled_volume = 0
    levels_consumed = 0
    last_fill_price = 0

    for i in range(len(depth['ask_prices'])):
        price = depth['ask_prices'][i]
        vol = depth['ask_volumes'][i] * multiplier
        level_amount = price * vol

        if filled_amount + level_amount >= buy_amount:
            remaining = buy_amount - filled_amount
            partial_vol = remaining / price
            filled_volume += partial_vol
            filled_amount += remaining
            last_fill_price = price
            levels_consumed = i + 1
            break
        else:
            filled_amount += level_amount
            filled_volume += vol
            last_fill_price = price
            levels_consumed = i + 1

    avg_price = filled_amount / filled_volume if filled_volume > 0 else 0
    ask1_price = depth['ask_prices'][0]
    impact_bps = (avg_price / ask1_price - 1) * 10000 if ask1_price > 0 else 0

    return {
        "symbol": symbol,
        "buy_amount": buy_amount,
        "avg_fill_price": round(avg_price, 4),
        "ask1_price": ask1_price,
        "impact_bps": round(impact_bps, 2),
        "levels_consumed": levels_consumed,
        "fully_filled": filled_amount + 1e-8 >= buy_amount,
        "visible_filled_amount": filled_amount,
        "unfilled_amount": max(0, buy_amount-filled_amount),
    }

symbols = ["600519.SH", "000001.SZ", "300750.SZ"]

for sym in symbols:
    result = estimate_impact(sym, buy_amount=1_000_000)
    status = "✓ 可填满" if result["fully_filled"] else "✗ 五档不够"
    print(f"{result['symbol']}: "
          f"卖一={result['ask1_price']:.2f} "
          f"均价={result['avg_fill_price']:.2f} "
          f"冲击={result['impact_bps']:.1f}bps "
          f"吃掉{result['levels_consumed']}档 {status}")
```



修正后的fully_filled只表示静态目标金额是否覆盖，另返回未覆盖金额；99%近似不再冒充全部成交。五档外价格未知，不能外推剩余部分，也不能把50万或200万等示例情景写成实测冲击结果。

## 5. 连续采样保留两种时间

10秒、5分钟仅为读者自测参数，实际频率需符合账户限制。墙钟保存本地到达时刻，monotonic控制时长，原行情timestamp与symbol同时保留。响应重复不代表发生新变化；采样失败与缺档先记录，不把失败替成一条平静盘口。



```python
import time
import json
from datetime import datetime
from quantdash import QuantDash

qd = QuantDash()

def collect_depth_snapshots(symbol: str, interval: int = 10, duration_minutes: int = 5):
    """每隔 interval 秒采样一次盘口快照"""
    snapshots = []
    if interval <= 0 or duration_minutes <= 0:
        raise ValueError("间隔和时长必须为正")
    end_time = time.monotonic() + duration_minutes * 60

    print(f"开始采样 {symbol} 盘口数据，间隔 {interval}s，持续 {duration_minutes} 分钟")

    while time.monotonic() < end_time:
        try:
            depth = checked_depth(qd, symbol)
            snapshot = {
                "time": datetime.now(ZoneInfo("Asia/Shanghai")).isoformat(),
                "timestamp": depth["timestamp"],
                "symbol": depth["symbol"],
                "bid_prices": depth['bid_prices'],
                "bid_volumes": depth['bid_volumes'],
                "ask_prices": depth['ask_prices'],
                "ask_volumes": depth['ask_volumes'],
            }
            snapshots.append(snapshot)

            total_bid = sum(depth['bid_volumes'])
            total_ask = sum(depth['ask_volumes'])
            imbalance = (total_bid - total_ask) / (total_bid + total_ask) if (total_bid + total_ask) > 0 else float("nan")

            print(f"[{snapshot['time'][-8:]}] "
                  f"bid1={depth['bid_prices'][0]:.2f} ask1={depth['ask_prices'][0]:.2f} "
                  f"imbalance={imbalance:+.3f}")

        except Exception as e:
            print("本轮采样失败:", type(e).__name__)

        time.sleep(interval)

    filename = f"depth_{symbol.replace('.', '_')}_{datetime.now(ZoneInfo("Asia/Shanghai")).strftime('%Y%m%d_%H%M')}.json"
    with open(filename, "w") as f:
        json.dump(snapshots, f, ensure_ascii=False, indent=2)

    print(f"\n采样完成，共 {len(snapshots)} 条，已保存到 {filename}")
    return snapshots

snapshots = collect_depth_snapshots("600519.SH", interval=10, duration_minutes=5)
```



本教程没有实际采样、写入真实盘口或创建任务。实际程序应记录失败轮次和请求参数，文件是否允许对外共享另按许可处理。固定休眠并不保证每10秒恰好获得一个独立观测。

## 6. 从快照文件计算时序特征

设置DEPTH_SNAPSHOT_FILE指向自己已验收的文件。按行情时间排序，同标的同timestamp同内容仅保留一次；同键不同内容停止检查，不把本地接收时间当作市场新鲜度证据。6个观测的移动均值是计数窗口，实际间隔可能并不精确等于一分钟。



```python
import os
import pandas as pd
import json

with open(os.environ["DEPTH_SNAPSHOT_FILE"], "r") as f:
    snapshots = json.load(f)

records = []
seen = {}
ordered = sorted(snapshots, key=lambda s: s["timestamp"])
snapshots = []
for snap in ordered:
    key = (snap["symbol"], snap["timestamp"])
    content = {k:snap[k] for k in ["bid_prices", "bid_volumes", "ask_prices", "ask_volumes"]}
    if key in seen:
        if seen[key] != content:
            raise ValueError("同标的同时间盘口内容冲突")
        continue
    seen[key] = content
    snapshots.append(snap)
if not snapshots:
    raise ValueError("没有有效快照")
for snap in snapshots:
    total_bid = sum(snap["bid_volumes"])
    total_ask = sum(snap["ask_volumes"])
    imbalance = (total_bid - total_ask) / (total_bid + total_ask) if (total_bid + total_ask) > 0 else float("nan")
    spread = snap["ask_prices"][0] - snap["bid_prices"][0]
    mid = (snap["ask_prices"][0] + snap["bid_prices"][0]) / 2

    records.append({
        "time": snap["time"],
        "timestamp": snap["timestamp"],
        "mid_price": mid,
        "spread": spread,
        "imbalance": imbalance,
        "total_bid": total_bid,
        "total_ask": total_ask,
    })

depth_df = pd.DataFrame(records)
depth_df["time"] = pd.to_datetime(depth_df["time"])

depth_df["imbalance_ma"] = depth_df["imbalance"].rolling(6).mean()

depth_df["mid_return"] = depth_df["mid_price"].pct_change(fill_method=None)

corr = depth_df["imbalance_ma"].corr(depth_df["mid_return"].shift(-1))
print(f"委托不平衡度与下一期中间价变动的相关性: {corr:.4f}")

print("\n=== 盘口时序数据 ===")
print(depth_df[["time", "mid_price", "spread", "imbalance", "imbalance_ma"]].to_string(index=False))
```



与下一期中间价变化的相关性只是这批观测中的描述。重叠窗口、重复采样、选择时段和样本数量都会影响它；没有样本外、成本与执行约束，不能据此称为有效高频信号。

## 7. 能做什么与证据之外的内容

| 可开展的工作 | 需要保留的限制 |
| --- | --- |
| 价差/可见深度比较 | 仅限当前展示档位与时点 |
| 委托不平衡监控 | 不证明交易者身份与意图 |
| 静态冲击情景 | 不含撤单、队列、五档外及动态成交 |
| 大额挂单提示 | 不等于大额真实成交或价格预测 |
| 辅助研究规则 | 仍需成本、样本外与实际市场制度 |

五档不是逐笔委托，也不是完整订单簿。需要何种Level-2/逐笔资料取决于任务，不能把一个统一层级名称当作能力保证。旧快照可能不适合当前判断，但陈旧原因仍需结合会话与活跃度解释。

## 8. 三类应用保留不同输出

用于回测时，静态吃单只是敏感性情景，不可直接冒充真实成交。用于候选过滤，价差<20bps、可见金额>500000只是一套演示规则，需要先核单位。用于大挂单提示，5倍均值只是阈值，打印的是原字段数量，不擅自称“手”或机构防线。



```python
from quantdash import QuantDash

qd = QuantDash()

candidate_symbols = ["600519.SH", "000001.SZ", "002594.SZ", "300750.SZ"]

for sym in candidate_symbols:
    depth = checked_depth(qd, sym)
    spread = depth['ask_prices'][0] - depth['bid_prices'][0]
    mid = (depth['ask_prices'][0] + depth['bid_prices'][0]) / 2
    spread_bps = spread / mid * 10000

    ask_depth = sum(p * v * quantity_multiplier() for p, v in zip(depth['ask_prices'], depth['ask_volumes']))

    status = "通过" if spread_bps < 20 and ask_depth > 500_000 else "排除"
    print(f"{sym}: 价差={spread_bps:.1f}bps 卖盘深度={ask_depth:,.0f}报价货币单位 → {status}")
```





```python
from quantdash import QuantDash

qd = QuantDash()

def check_large_orders(symbol: str, threshold_multiplier: float = 5.0):
    depth = checked_depth(qd, symbol)

    all_volumes = depth['bid_volumes'] + depth['ask_volumes']
    avg_vol = sum(all_volumes) / len(all_volumes) if all_volumes else 0

    alerts = []
    for i, (price, vol) in enumerate(zip(depth['bid_prices'], depth['bid_volumes'])):
        if vol > avg_vol * threshold_multiplier:
            alerts.append(f"买{i+1} {price:.2f} 挂单 {vol:,} 原字段数量（平均的 {vol/avg_vol:.1f} 倍）")

    for i, (price, vol) in enumerate(zip(depth['ask_prices'], depth['ask_volumes'])):
        if vol > avg_vol * threshold_multiplier:
            alerts.append(f"卖{i+1} {price:.2f} 挂单 {vol:,} 原字段数量（平均的 {vol/avg_vol:.1f} 倍）")

    if alerts:
        print(f"[{symbol}] 发现大单:")
        for a in alerts:
            print(f"  {a}")
    else:
        print(f"[{symbol}] 未触发演示挂单阈值，不表示没有风险")

check_large_orders("600519.SH")
check_large_orders("000001.SZ")
```



## 9. 与其他研究模块组合

| 既有模块 | 可以加入的盘口审查 |
| --- | --- |
| 均线信号 | 信号时点附近的价差与深度是否满足本地要求 |
| 全市场筛选 | 同时点资格通过后的流动性排序 |
| ETF轮动 | 资金规模与静态深度的敏感性比较 |
| 监控 | 与价格告警并列的挂单变化记录 |

组合更多数据并不自动接近真实交易；时间、字段单位和资料覆盖一致才有意义。先保存原观测和资格，再计算指标，避免多个接口异步拼接制造虚假的精度。

## 10. 小结

从字典取数、价差、不平衡、静态深度、采样到相关性与过滤，完整链路都能逐项检查。保留未覆盖金额和未知单位，限制挂单意图推断，让盘口分析成为可复核的补充维度，而不是承诺收益或主力识别工具。

## 11. 参考

- [QuantDash SDK 0.1.0盘口结构](https://pypi.org/project/quantdash/0.1.0/)
