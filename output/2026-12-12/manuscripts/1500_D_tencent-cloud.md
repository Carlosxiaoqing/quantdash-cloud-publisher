# 网页取数与行情SDK怎么选：字段契约、限频和失败审计

**一句话回答：**稳定性需要从授权、字段契约、额度、错误处理和观测记录一起评估。API Key与SDK能够提供更明确的调用边界，却不等于永不封禁、永不失败或自动拥有商用权；低频临时读取也应符合来源规则。

## 1. 先区分页面接口、正式接口和客户端封装

页面背后的接口可能随前端变动，未经稳定性契约支持的字段和返回结构需要使用方承担维护。正式API通常有更明确的认证和额度说明，但具体服务等级、重试和错误类型必须看文档与合同，不能仅凭“SDK”三个字作保证。

| 维度 | 自行读取页面接口 | 积分或额度制接口，如Tushare | 行情SDK，如本文QuantDash示例 |
| --- | --- | --- | --- |
| 身份与权限 | 需核对来源允许的用途 | 当前凭证与权益范围 | API Key及当前账号范围 |
| 字段契约 | 页面变化可能影响结构，需监测 | 以对应文档为准 | 按SDK和服务实际契约校验 |
| 限频 | 应遵守公开规则，不以换IP绕过 | 积分、频率与接口规则需核对 | batch与universes仍受额度约束 |
| 重试 | 仅对适合重试的只读失败设计 | 按响应与客户端能力处理 | SDK内置机制也需核对范围 |
| 复权 | 需说明基准和算法 | 以具体接口定义为准 | 显式adjust及事件审计 |
| 商业使用 | 看授权，不能仅凭网页可访问 | 看数据许可和合同 | SDK或Key本身不等于转售授权 |

不能一概说个人使用就没问题、商用爬取一定违法，或正规SDK必然有SLA。实际权利、来源条款、可用范围和服务承诺需要具体确认，本文不替第三方下统一结论。

## 2. 同一批三只股票，返回结构和异常都检查

```bash
python -m pip install quantdash pandas numpy
# QUANTDASH_API_KEY经安全环境绑定，不写入日志或正文。
```

```python
from quantdash import QuantDash
import pandas as pd
import numpy as np
qd = QuantDash()
codes = ["600519.SH","000001.SZ","300750.SZ"]
# 最大工作数是请求端并发设置，不代表服务端额度或稳定性承诺。
data = qd.klines.batch(codes,period="1d",count=120,adjust="forward",
                       to_dataframe=True,max_workers=5)
rows = []
for symbol in codes:
    try:
        frame = data.get(symbol)
        if frame is None or frame.empty:
            raise ValueError("空或缺失日线")
        d = frame[["trade_date","close"]].copy()
        d["trade_date"] = pd.to_datetime(d["trade_date"],errors="raise")
        if d["trade_date"].isna().any() or d["trade_date"].duplicated().any():
            raise ValueError("日期异常")
        d = d.sort_values("trade_date")
        d["close"] = pd.to_numeric(d["close"],errors="raise")
        if not np.isfinite(d["close"]).all() or (d["close"] <= 0).any():
            raise ValueError("价格异常")
        rows.append({"symbol":symbol,"status":"received","rows":len(d),
                     "last_date":str(d["trade_date"].iloc[-1]),
                     "last_close":float(d["close"].iloc[-1])})
    except Exception as error:
        rows.append({"symbol":symbol,"status":str(error)})
print(pd.DataFrame(rows).to_string(index=False))
# 全市场快照需先核对当前账号权限与容量，不在示例里默认调用。
# q = qd.quotes.get(universes="CN_Stock",to_dataframe=True)
```

batch(to_dataframe=True)在这里是symbol到DataFrame的映射，不是一个大DataFrame。遍历请求代码而非只遍历返回项，可发现缺失标的；空表、重复时间和异常价格也不应被一个成功HTTP响应掩盖。示例输出received只说明结构检查通过，仍需同交易日和来源交叉验证，不能据此宣布价格准确或服务长期稳定。

max_workers=5沿用并发示例，不代表每个账号都允许该负载。实际使用可减少并发、分块和缓存，保留每次请求范围、时间、返回数与失败原因；不要为了完成全量而持续发送已被拒绝的请求。

## 3. 重试应该有边界，失败要能解释

```python
import time

def bounded_read_retry(read_call, retryable=(TimeoutError,ConnectionError), attempts=3):
    if attempts < 1:
        raise ValueError("attempts至少为1")
    for attempt in range(attempts):
        try:
            return read_call()
        except retryable:
            if attempt+1 == attempts:
                raise
            time.sleep(min(0.5*(2**attempt),4.0))
# retryable要按实际SDK异常契约选择；这里的内建异常不是SDK类型声明。
# 对有明确Retry-After的限频响应，应先遵守该等待时间，再决定是否允许重试。
# 未确认的权限、认证和字段错误不要放入retryable。
```

这段只读重试骨架有次数上限，采用递增等待，不是对任何异常都重试。实际SDK可能包装网络错误，应用必须根据真实异常文档和返回信息选择；本文没有编造类型化异常类名或限频错误码。若SDK已内置重试，外层还需计算总时长与总尝试数，避免多层重试放大负载。

认证失败、权限不足、字段契约变化和非法参数通常需要停止并修正。若服务返回限频及Retry-After，应尊重其等待说明；若受限制，不用代理池、换身份或换IP绕过。超时也不等于服务“封IP”，应区分连接、认证、额度和数据形状问题。

## 4. 从研究脚本走向长期运行，还缺哪些证据

临时读取成功一次不能证明定时任务可持续。应观察多个运行窗口中的成功率、响应时间、缺数、错误分类和恢复能力，明确缓存有效期、历史修订与版本回滚。klines、quotes、depth、instruments各有自己的范围，batch或universes也不保证一次调用返回全市场完整数据。

输入契约包括复权五种模式及ex_factors事件审计，但字段稳定和重试承诺仍需核对实际版本。数据商业使用、展示、再分发和转售的权利各不相同，应以明确授权处理；数据可读并不意味着所有用途都被允许。

本文没有对新浪、东财或Tushare做新稳定性测试，没有当前封禁率、时延或SLA测量，也不声称QuantDash不会因滥用、账号异常或其他原因限制访问。选择方案时把这些未知写清楚，而不是用宣传对照表代替证据。

## 5. 常见问题（FAQ）

**Q：1. 页面取数完全不能用于研究吗？**

**A：** 不能一概而论。是否允许取决于来源规则、授权、访问方式与用途；低频临时工作也需要遵守边界，长期任务则尤其要考虑接口变动、额度、数据质量与维护成本。

**Q：2. 使用SDK就不会限制IP或账号吗？**

**A：** 没有这种保证。服务仍可能限频、限制账号或因异常流量拒绝访问。应依据真实响应和文档识别原因，减少负载、尊重等待规则，不把认证或额度错误当可无限重试的故障。

**Q：3. 批量和全市场是否有固定免费额度？**

**A：** 具体标的、历史深度、频率及商业许可以当前账号和官方说明为准。本文不使用历史套餐名称、固定免费数量或升级建议，API Key也不自动赋予商用转售权。

## 6. 小结

选择数据路径的重点是可解释的契约和失败处理。把授权、额度、结构校验、覆盖审计与有限重试纳入同一流程，才能区分一次研究成功与长期可用；SDK是工程入口，不能替代数据和服务验收。

## 7. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
