# A股数据获取的两条路径：网页工具与API怎样按任务验收

**一句话回答：** 网页数据工具与标准API都要检查来源、许可、字段、时点和失败处理；选择取决于任务与实际证据，不能用“免费不稳、付费可靠”概括全部方案。

## 1. 两种路径的区别在接入与维护合同

公开网页或网页接口可以经Python库读取，API服务也经HTTP或SDK返回数据。两者在传输层可能相似，差别更多在来源关系、接口约定、版本、权限与支持方式。不能仅凭使用SDK就断言数据来源正规，也不能将所有开源工具统一称为不稳定爬虫。




```text
研究代码 → 网页数据工具/HTTP → 公开页面或接口 → 原始数据 → 规范化
研究代码 → SDK/HTTP → 数据服务接口 → 原始数据 → 规范化
```



正规授权、允许使用范围与再分发条件都应单独查证。本文不提供法律结论，不把某条技术路径自动判为合规或不合规。无论哪种形式，调用者都要尊重相应访问和数据使用规则。

## 2. 网页与开源工具：探索便利，接口逐项验收

学习时能快速拿到少量资料、观察表格和练习pandas，很有帮助。开源项目也可能覆盖丰富接口并有社区支持，但具体数量、当前维护状态和数据范围需按版本核查，不能把历史介绍当作最新保证。

| 可能的便利 | 长期运行需核对的事项 |
| --- | --- |
| 软件容易安装 | 数据使用条件与上游权限 |
| 示例容易理解 | 字段和复权含义是否一致 |
| 多类公开资料 | 每一接口来源与更新频率 |
| 社区讨论与修复 | 依赖版本及故障恢复路径 |

常见失败形态包括连接中断、空表、字段变化和限流，但不是“用久一定会坏”的结论。某些接口支持批量，某些只能逐代码，性能应按真实实现测量。5000个代码每次等待0.5秒，仅等待项就有2500秒，不能把这个算术外推成所有工具的耗时排名。

下面保留逐代码请求的形态，用参数化函数避免写一个不能独立理解的省略片段。它不绕过限制，也没有在本文执行。




```python
import time

def fetch_sequential(codes,fetch_one,interval=0.5):
    results,errors = {},{}
    for code in codes:
        try:
            frame = fetch_one(code)
            if frame is None or frame.empty:
                errors[code] = "empty"
            else:
                results[code] = frame
        except Exception as exc:
            errors[code] = type(exc).__name__
            if getattr(exc,"status_code",None) in (401,403,429):
                break
        time.sleep(interval)
    return results,errors
# fetch_one可由已核查版本的具体数据工具提供；未完成代码需另记pending。
```



少量标的和一次性探索可以采用较轻流程；但即使学习，也不能为了继续运行就隐瞒失败或随意更换代码。如果是日后需要复核的研究，原始响应和请求窗口仍应保存。

## 3. API：显式参数有帮助，不免除质量检查

标准化方法可以减少重复适配，批量客户端也可能内置分块、并发和错误分类。API仍会遇到权限拒绝、限流、宕机或版本变化，不存在“不会突然失效”这样的普遍保证。

QuantDash示例使用市场集合快照，不预设数量；批量K线则与请求代码清单逐一核对。当前账户覆盖和限制须实际确认，密钥由QUANTDASH_API_KEY环境变量提供。




```python
from quantdash import QuantDash
with QuantDash() as qd:
    snapshot = qd.quotes.get(universes="CN_Stock",to_dataframe=True)
    print("returned_rows",len(snapshot))
    symbols = ["600519.SH","000001.SZ"]
    bars = qd.klines.batch(symbols,period="1d",count=1000,adjust="forward",
                           to_dataframe=True,show_progress=True)
    for symbol in symbols:
        frame = bars.get(symbol)
        print(symbol,"missing" if frame is None or frame.empty else "returned")
```



接口方法覆盖日线、快照、五档，不代表当前账户全部有权限。金额与量的单位、复权定义、日期时区和缺值仍要核验。SDK只统一了部分结构，不能把“无需清洗”当成通用承诺。

API也可能有费用、注册、权限和第三方依赖。具体免费额度、套餐与服务支持按当前说明，本文不列未经核实的数值。选型时比较总体维护成本，而不是假定费用越高就越可靠。

## 4. 常见候选形式先列调查方向

| 候选 | 接入形式 | 建议调查内容 |
| --- | --- | --- |
| akshare | 开源Python库 | 具体接口来源、字段与版本 |
| efinance | Python金融数据工具 | 当前支持范围及使用条件 |
| Tushare | 数据平台与接口 | token、权限与任务覆盖 |
| QuantDash | 行情SDK/API | 市场权限、批量和字段合同 |
| Wind | 终端或接口服务 | 目标数据、许可与费用条款 |
| 聚宽/优矿 | 量化平台 | 内置资料、执行环境与导出条件 |

本表不是对这些服务当前能力的在线测评，不为任何候选作价格或可用率保证。不同工具可以组合，但不同来源同名close不必然等价，切换必须做语义对照。

## 5. 按阶段提高验收强度

入门阶段先把一只股票读入、检查日期、画图，理解K线、指标、信号与回测概念。可以选已经确认可访问的少量数据，不因一次失败就把缺失值填成行情。

策略研究阶段扩大清单后，要保存所有请求代码、实际窗口、缺项和复权。是否改用API取决于当前候选的实际表现，不是“到了研究阶段必须换品牌”的规则。

模拟执行或实盘研究阶段，对时延、可用性、许可和故障处理有更严格要求。日K成功不证明盘中快照适用，静态盘口也不证明能真实成交。不能把任何未经该任务验收的数据源直接用作执行依据。




```python
from quantdash import QuantDash
with QuantDash() as qd:
    quotes = qd.quotes.get(universes="CN_Stock",to_dataframe=True)
    depth = qd.depth.get("600519.SH")
    print("quotes_empty",quotes.empty)
    print("depth_timestamp",depth.get("timestamp"))
# 实时性、缺项、延迟和成交条件需另外验收；本代码不下单。
```



## 6. 免费与成本都要有具体对象

软件免费不意味着数据任意使用或没有维护成本；付费也不表示所有市场、功能和许可都包含。可分别记录软件成本、数据权限、排错时间、依赖更新与失败影响，再按自己的任务权重比较。

学生或业余研究可以使用轻量工具探索，长期任务也可以继续采用经过验证的开源方案。相反，买了服务仍要保存证据和回归样本。没有实际记录，不能以“某类工具维护一定更贵”作结论。

## 7. 解耦获取层与策略层，但保留数据语义

下面以两个文件组织：data_loader.py负责接口与基本验证，strategy.py只接受约定的数据表。仍需登记symbol、复权、实际日期和来源；替换数据源时检查的是合同，不只是函数名。




```python
# data_loader.py
import numpy as np
import pandas as pd
from quantdash import QuantDash

def get_kline(symbol,period="1d",count=1000,adjust="forward",end_time=None):
    with QuantDash() as qd:
        frame = qd.klines.get(symbol,period=period,count=count,adjust=adjust,
                              end_time=end_time,to_dataframe=True)
    if frame.empty or frame["timestamp"].duplicated().any():
        raise ValueError("数据为空或观测重复")
    frame = frame.sort_values("timestamp").reset_index(drop=True)
    frame["close"] = pd.to_numeric(frame["close"],errors="coerce")
    if not np.isfinite(frame["close"]).all() or (frame["close"]<=0).any():
        raise ValueError("收盘价无效")
    if end_time is not None and (frame["timestamp"]>end_time).any():
        raise ValueError("返回越过截止")
    return frame

# strategy.py

def analyze(frame):
    if len(frame)<20:
        raise ValueError("不足20条，不能形成长均线")
    out = frame.copy()
    out["ma5"] = out["close"].rolling(5,min_periods=5).mean()
    out["ma20"] = out["close"].rolling(20,min_periods=20).mean()
    return out

# main.py可导入get_kline与analyze，另行固定截止并保存原始输入。
# 这里仅生成均线，不计算收益或产生下单动作。
```



如果另一个来源的close含不同复权、时间或币种，策略代码即使不改也可能输出不同含义。因此解耦降低改动范围，却不能保证“下游一行不动就正确”。至少应对照一组固定窗口和边界样本，再决定是否接受替换。

## 8. 小结与选择表

| 维度 | 网页/开源工具 | 标准API |
| --- | --- | --- |
| 成本 | 看软件、许可和维护 | 看权限、费用与维护 |
| 稳定性 | 逐接口和版本验证 | 逐接口、账户和服务记录验证 |
| 性能 | 看串行、批量与上游限制 | 看分块、并发和服务限制 |
| 数据质量 | 核查字段、复权和来源 | 同样核查字段、复权和来源 |
| 盘中任务 | 验证时点与使用条件 | 验证时点、权限和使用条件 |
| 适用阶段 | 依任务与证据选择 | 依任务与证据选择 |

把获取层与研究层分开，给每个候选建立真实验收记录，才有依据判断哪个方案适合当前阶段。研究不应被无休止的格式搬运占据，也不能为了省事省略输入与许可核查。

## 9. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)
