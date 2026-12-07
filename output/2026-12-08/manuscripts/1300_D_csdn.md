# 让 Agent 生成收盘复盘：全市场快照、本地统计与受约束叙述

**一句话回答：** 将取数、统计和文字组织拆开：QuantDash 提供全 A 股快照，pandas 计算涨跌家数和榜单，叙述模块只解释已经得到的结构化结果。正式运行还要核实交易日、数据日期和涨跌停口径；定时触发本身不能证明数据已经适合写成当天复盘。

## 1. 自动复盘最需要固定的是事实链路

让模型“自己看全市场”，并没有提供真实行情；把几千行交给模型数涨跌家数，也难以建立可复核的统计过程。更清晰的职责是由代码完成取数和计算，再把小规模、带定义的结果交给叙述层。

这种拆分不要求模型承担数据访问与口算。每个结论都可以指向保存的样本和统计字段，文字即使需要调整，也不改变涨跌数量、排序结果和时间范围。

还要明确数据范围：快照中的价量和涨跌幅不能解释所有新闻、资金流或板块原因。只拿到行情时，报告应描述行情，不编造消息、机构动向或未来方向。

## 2. 先约定报告日，再安排触发

以北京时间收盘后约 15:10 为触发示例。cron 或 APScheduler 可以负责唤醒，但应用仍应使用经过核实的交易日历，并确认所用数据属于目标报告日。

星期一到星期五只能做粗筛，不能覆盖节假日。下面的纯检查函数要求调用者提供真实交易日集合与已经核实的数据日期，不把当前系统日期冒充行情日期：

```python
from datetime import datetime
from zoneinfo import ZoneInfo

def validate_report_day(now, trading_dates, verified_snapshot_date):
    if now.tzinfo is None:
        raise ValueError("需要带时区的运行时刻")
    local = now.astimezone(ZoneInfo("Asia/Shanghai"))
    report_day = local.date()
    if report_day not in trading_dates:
        return None
    if (local.hour, local.minute) < (15, 10):
        return None
    if verified_snapshot_date != report_day:
        raise ValueError("行情日期未与报告日核实一致，不生成当天复盘")
    return report_day
```

`trading_dates` 应来自实际可信的交易日历，`verified_snapshot_date` 应依据数据的真实时间定义核查。最后成交时间、数据生成时间和接口请求时间可能不是同一概念，不能随便取其中一个字段就完成验证。

这里没有为 SDK 编造日历方法，也没有建立任何定时器。检查通过后再取数、统计和保存；未通过就保留具体原因，避免假日或旧数据被写成今天的市场情况。

## 3. 获取全市场快照并处理无效涨跌幅

```bash
pip install quantdash pandas
export QUANTDASH_API_KEY="your-api-key"
```

全市场入口与单只证券入口不同，需要相应授权：

```python
from quantdash import QuantDash
import pandas as pd

qd = QuantDash()
q = qd.quotes.get(universes="CN_Stock", to_dataframe=True)
change_column = "ext.change_pct"
if q is None or q.empty:
    raise ValueError("快照为空，不能直接统计")
required = {"symbol", change_column}
if not required.issubset(q.columns):
    raise ValueError("快照缺少证券或涨跌幅字段")
if q["symbol"].isna().any() or q["symbol"].duplicated().any():
    raise ValueError("证券代码缺失或重复，不能直接统计")

change = pd.to_numeric(q[change_column], errors="coerce").replace(
    [float("inf"), float("-inf")], float("nan")
)
valid = change.notna()
up = int((change > 0).sum())
down = int((change < 0).sum())
flat = int((change == 0).sum())
missing_change = int((~valid).sum())
if up + down + flat != int(valid.sum()):
    raise ValueError("涨跌平统计与有效样本数不一致")
```

`ext.change_pct` 是小数，`0.03` 表示 `3%`。缺失或无法转换的涨跌幅单列为无效样本，不当成平盘。报告的涨跌比例应说明分母是有效样本，而不是悄悄用所有返回行。

历史示例曾有约 `5577` 行全 A 股快照；实际数量随覆盖与市场状态变化，不能把这个值当成今天的固定证券数。成功查询也不自动证明每行都属于同一更新时间，需要按数据约定核查。

## 4. 本地计算榜单与近似阈值统计

先在程序中排序，只向叙述层提供必要结果：

```python
ranked = q.loc[valid, ["symbol"]].copy()
ranked["change_pct"] = change.loc[valid]
top = ranked.sort_values("change_pct", ascending=False).head(5)

near_up_10 = int((change >= 0.0995).sum())
near_down_10 = int((change <= -0.0995).sum())
recap_stats = {
    "快照样本数": int(len(q)),
    "涨跌幅有效样本数": int(valid.sum()),
    "缺失涨跌幅数": missing_change,
    "上涨": up,
    "下跌": down,
    "平盘": flat,
    "达到约10%上侧阈值": near_up_10,
    "达到约10%下侧阈值": near_down_10,
    "涨幅前5": [
        {"symbol": row["symbol"], "涨跌幅百分数": round(float(row["change_pct"]) * 100, 2)}
        for _, row in top.iterrows()
    ],
}
```

`±0.0995` 只是接近 10% 的筛查阈值，不能把结果直接命名为精确涨跌停数。常见板块和特殊状态可能涉及 20%、5% 等不同规则，实际制度还应按证券与日期核查。

需要更准确时，可以结合 `instruments` 的当日 `limit_up`、`limit_down` 等元数据和价格精度，逐证券比较。但最后价触及限价，也不等于全天封板或具有特定成交状态；报告必须写清“触价”“封板”等词的定义。

不应仅按证券代码字符串硬编码全部规则，也不能在缺失限价元数据时以 10% 阈值冒充精确统计。示例保留近似字段名，就是为了把这一边界带进后续叙述。

## 5. 将已计算结果交给叙述层

提示文本应保留数值、范围和限制，模型不负责重新计数：

```python
import json

prompt = (
    "请只依据下面的结构化行情统计写中文收盘复盘。"
    "引用上涨、下跌、平盘的实际数量，并说明有效样本基数。"
    "约10%字段是阈值近似，不要改写成精确涨跌停数。"
    "可以客观描述分布与榜单，不得编造消息、指数点位、资金流或原因。"
    "数据不含消息面与资金流，不预测、不荐股。\n"
    + json.dumps(recap_stats, ensure_ascii=False)
)
```

可以把这段文本交给已经明确配置的叙述方式，但此处没有创建模型客户端或调用模型 API。即使使用自然语言模型，应用也应核对最终文字是否修改数字、遗漏近似限定或加入没有数据支持的解释。

“涨多跌少”可以直接由数量得到；“某消息带动资金进入”则需要额外证据。不能让文字听起来更像复盘，就补入行情表没有提供的事实。

## 6. 保存统计与文字，明确数据来源

验证报告日后，可以把目标日期、统计字段和最终文字一起存档。下面只说明保存形态，不包含发送渠道：

```python
from pathlib import Path

def save_recap(report_day, stats, narrative, output_dir):
    target = Path(output_dir)
    target.mkdir(parents=True, exist_ok=True)
    record = {
        "report_date": report_day.isoformat(),
        "scope": "CN_Stock 快照样本，范围以实际返回与核查为准",
        "stats": stats,
        "narrative": narrative,
    }
    path = target / f"{report_day.isoformat()}-recap.json"
    path.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
    return path
```

在实际流水线中，触发、交易日验证、数据日期核查、统计、叙述审核和保存应有各自状态。生成 JSON、生成文字与已经发送，是不同结果，不能合并成一个“成功”。

| 环节 | 输入或来源 | 保留的边界 |
| --- | --- | --- |
| 全市场数据 | `quotes.get(universes="CN_Stock")` | 覆盖与授权按实际结果 |
| 涨跌幅 | `ext.change_pct` | 小数比例，缺失单列 |
| 涨跌家数 | 本地比较与求和 | 说明有效样本基数 |
| 涨跌停相关统计 | 近似阈值或限价元数据 | 区分近似、触价和封板 |
| 定时触发 | cron 或 APScheduler 等 | 仍需真实交易日和数据日期验证 |

## 7. FAQ

**Q：1. 可以把复盘接到自动推送流程吗？**

**A：** 可以在保存和核对之后接入已经配置的渠道，但触发、取数、生成与发送应分别记录结果。本文只展示事实链路和存档结构，没有实现邮件或 IM 发送。

**Q：2. 示例中的涨跌停数是否精确？**

**A：** `±9.95%` 只是近似筛查。精确统计需要证券当日限价、价格精度和明确的状态定义，不能用同一阈值覆盖全部板块与特殊情况。

**Q：3. 为什么先计算再让模型写文字？**

**A：** 数量和排序由确定性代码完成，才容易保存与核对。叙述层拿到的是已经定义的小结果，仍需检查它没有改数或编造额外事实。

**Q：4. 全市场数据的使用条件怎样核查？**

**A：** 需要有效 API Key 和对应整池、数量及频率授权，以当前账号和官方说明为准。示例规模不构成额度或套餐承诺。

## 8. 小结

自动复盘应先有可核查的事实链路，再有通顺的文字。交易日与数据日期核实、本地统计、明确的近似口径以及独立的保存状态，能让每一项描述找到依据；模型只参与组织语言，不能补出没有取得的数据。

## 9. 参考

[Python SDK 文档](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
