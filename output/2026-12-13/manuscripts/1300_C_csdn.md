# 个人接入A股实时行情：快照字段、5秒轮询与延迟核对

**一句话回答：**个人可以在符合数据方准入和授权的范围内使用行情API。quotes.get提供的是时点快照；接入时应核对字段单位、行情时间、缺失和调用频率，不把快照刷新间隔等同端到端延迟，也不把可读权限当转售许可。

## 1. 先分清行情、交易通道和数据许可

| 路径 | 应核对的范围 | 不应预先承诺 |
| --- | --- | --- |
| 新浪/东财等页面相关入口 | 具体访问规则、字段与维护责任 | 免费就必定稳定或个人使用自动获准 |
| Tushare等数据接口 | 对应接口权益与更新语义 | 产品名代表所有实时能力 |
| 券商QMT/Ptrade等通道 | 账户条件、行情和下单接口范围 | 有行情就自动有全部交易权限 |
| QuantDash快照SDK | API Key、字段、频率及许可 | 收费或鉴权就等于SLA与商用权 |
| 交易所授权Level-2产品 | 逐笔/深度的实际合同定义 | 所有个人渠道一概不可用或可转售 |

接入不应先从注册或购买动作开始，而是先列需求：少量自选还是全市场、快照还是逐笔、研究还是对外展示。身份和用途不同，需要的许可可能不同。

## 2. 单次快照与有限轮询的完整示例

```bash
python -m pip install quantdash pandas numpy
# 凭证使用QUANTDASH_API_KEY安全环境变量，不打印。
```

```python
from quantdash import QuantDash
import pandas as pd
import numpy as np
import time
qd = QuantDash()

def snapshot(symbols):
    start = time.perf_counter()
    q = qd.quotes.get(symbols=symbols,to_dataframe=True)
    elapsed = time.perf_counter()-start
    fields = ["symbol","last_price","ext.change_pct","ext.amplitude",
              "ext.turnover_rate","trade_time"]
    if q is None or q.empty or not set(fields).issubset(q.columns):
        raise ValueError("快照为空或字段不足")
    if q["symbol"].duplicated().any() or q["symbol"].isna().any():
        raise ValueError("代码重复或缺失")
    missing = set(symbols)-set(q["symbol"])
    out = q.copy()
    for name in ["last_price","ext.change_pct","ext.amplitude","ext.turnover_rate"]:
        out[name] = pd.to_numeric(out[name],errors="coerce")
    return out, missing, elapsed

q, missing, request_seconds = snapshot(["600519.SH","000001.SZ"])
print(q[["symbol","last_price","ext.change_pct","ext.amplitude","ext.turnover_rate","trade_time"]])
print("未返回代码",sorted(missing),"客户端请求耗时秒",request_seconds)
# 客户端耗时不是交易所到本机的行情延迟。

symbols = ["600519.SH","000001.SZ","300750.SZ"]
for attempt in range(3):
    q, missing, seconds = snapshot(symbols)
    for _,row in q.iterrows():
        change = row["ext.change_pct"]
        percent = f"{change*100:+.2f}%" if np.isfinite(change) else "涨跌幅未知"
        print(row["symbol"],row["last_price"],percent,"行情时间原值",row["trade_time"])
    print("缺失",sorted(missing))
    if attempt < 2:
        time.sleep(5)  # 仅当账号允许该频率；示例共三轮，不是常驻任务。
```

涨跌幅按输入字段契约是比例，0.0078展示为+0.78%；振幅与换手也应按各自定义核对单位。没有返回的代码和缺失值不直接视为0，最后时间原值要结合交易日期与市场时区解释。

循环只做三轮、间隔5秒，不是创建每日调度或保证所有账号可这样高频。频率仍受当前授权和服务限额约束；收到限频或认证错误，应按真实契约处理，而不是加线程或换IP继续访问。

## 3. 约3秒刷新不等于测得3秒延迟

历史资料曾把快照描述为约3秒刷新级别，本次没有实测，也不把它写成当前端到端延迟保证。供应方采样、缓存、传输和客户端处理都会影响用户看到的时间。

代码中的perf_counter只测一轮客户端请求耗时；它无法知道交易所事件何时产生。行情trade_time也必须核对表示市场时点、服务处理时点还是其他含义。要研究延迟，需要可比时钟、同步方式与稳定测试窗口，不能从一次请求得出可靠结论。

quotes是快照，depth是五档，不是逐笔Level-2。两次快照差额可能混合成交、撤单和新单，不能还原完整事件流，也不能替代毫秒级撮合或交易执行接口。

## 4. 规模化和对外展示需要额外验收

全市场可以用已授权的universes入口管理范围，通常不必用大量单股轮询代替；但一次响应仍需核对代码集合、缺数与时点，不能自动宣称全覆盖或不限频。本文未默认调用全市场，以免把少量权限推导成更广权限。

个人研究也应遵守数据来源规则；对外App、小程序展示、再分发或转售更需核对许可。接口有Key、商业名称或客户端重试，都不能单独证明你有这些权利。相同地，免费接口也不能被一概判定违规或必定不适用于任何生产场景，应依据具体契约和验证结果判断。

## 5. 常见问题（FAQ）

**Q：1. 实时延迟大约是多少？**

**A：** 约3秒是历史刷新级别描述，不是本文新测出的端到端时延或SLA。应检查真实行情时点、时钟与服务说明；客户端请求耗时不能替代市场延迟。

**Q：2. 少量自选股能否固定免费盯盘？**

**A：** 可用范围、次数和频率以当前账号和官方说明为准，本文不承诺固定免费数量或某种套餐。例子每5秒三次也只是代码演示，未实际运行。

**Q：3. 这个SDK能提供交易所逐笔吗？**

**A：** 本文所用范围是快照与五档，不包括交易所逐笔、十档或完整队列。需要更细数据时应使用相应用途已授权的专门产品，不能从快照轮询中推导出来。

## 6. 小结

实时接入的难点是时点、范围与权利边界，而不只是打印出一个价格。明确单位和缺失，限制轮询规模，再独立核验延迟与授权，才能知道系统实际拿到了什么，而不是依赖“实时”这个标签。

## 7. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
