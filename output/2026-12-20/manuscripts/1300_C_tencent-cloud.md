# 行情CSV存到NAS前：用旁车核对schema、复权与窗口

**一句话回答：** 文件名只能提示用途，加载端应先用独立旁车核对schema、复权、窗口与内容，再让资料进入因子计算；同名CSV不代表同一合同。

## 1. 为什么文件都叫daily却不能直接替换

个人NAS里可能有多份相似CSV，来源、调整方式和字段含义却不同。如果策略只检查文件存在，前复权可能替换不复权，多一列也可能改变下游选择。文件名无法充分表达这些差异。

本例为应用自建数据旁车，不是QuantDash官方版本服务或云同步能力。SDK提供日线读取合同，文件版本与加载规则由项目自己维护。

## 2. 旁车应包含哪些可核查内容

至少写schema_id、来源方法、symbol、周期、adjust、请求窗口、实际观测首尾、行数与CSV内容标识。单位没有证据就写unknown，不能为了让manifest完整而猜“手”“股”或金额币种。

| 字段 | 核对的对象 | 不能证明什么 |
| --- | --- | --- |
| schema_id | 列合同版本 | 资料天然正确 |
| adjust | 价格调整口径 | 完整账户总收益 |
| requested_window_ms | 读取边界 | 每个交易日都有返回 |
| observed_timestamp_bounds | 实际首尾 | 独立交易日历 |
| csv_sha256 | 本地内容是否变动 | 来源真实性与许可 |

策略所需合同应独立于文件声明。若加载端完全相信旁车自己说什么，错误文件和错误旁车一致时，仍可能被误当作正确输入。

## 3. 三种相似文件分别给出拒绝原因

下面使用人工OHLCV，不是历史行情。同一CSV只改adjust标签、增加extra列、删除close列时，都不会悄悄进入计算。变体重新计算了文件哈希，说明仅哈希通过还不足以证明合同符合。

```python
import io,json,hashlib
from copy import deepcopy
import numpy as np
import pandas as pd
COLUMNS = ["symbol","timestamp","trade_date","open","high","low","close","volume"]
CONTRACT = {"schema_id":"daily-research-v1","source":"QuantDash klines.get",
            "symbol":"600519.SH","period":"1d","adjust":"none",
            "requested_window_ms":[0,2000000000000]}

def csv_bytes(frame): return frame.to_csv(index=False).encode("utf-8")
def sidecar(content,contract):
    frame = pd.read_csv(io.BytesIO(content))
    return {**deepcopy(contract),"csv_sha256":hashlib.sha256(content).hexdigest(),
            "observed_timestamp_bounds":[int(frame["timestamp"].min()),int(frame["timestamp"].max())],
            "rows":len(frame),"units":{"volume":"unknown"}}

def load_checked(content,meta,expected):
    for key,value in expected.items():
        if meta.get(key)!=value: raise ValueError("contract_mismatch:"+key)
    if hashlib.sha256(content).hexdigest()!=meta.get("csv_sha256"):
        raise ValueError("content_hash_mismatch")
    frame = pd.read_csv(io.BytesIO(content))
    missing = set(COLUMNS)-set(frame.columns)
    extra = set(frame.columns)-set(COLUMNS)
    if missing: raise ValueError("missing_columns:"+",".join(sorted(missing)))
    if extra: raise ValueError("unexpected_columns:"+",".join(sorted(extra)))
    if frame.empty or frame["timestamp"].duplicated().any() or not (frame["symbol"]==expected["symbol"]).all():
        raise ValueError("empty_duplicate_or_wrong_symbol")
    for field in ["timestamp","open","high","low","close","volume"]:
        frame[field] = pd.to_numeric(frame[field],errors="coerce")
    if not np.isfinite(frame[["timestamp","open","high","low","close","volume"]]).all().all():
        raise ValueError("invalid_numeric")
    if (frame[["open","high","low","close"]]<=0).any().any() or (frame["volume"]<0).any():
        raise ValueError("invalid_price_or_volume")
    lo,hi = expected["requested_window_ms"]
    if not frame["timestamp"].between(lo,hi).all(): raise ValueError("outside_window")
    observed = [int(frame["timestamp"].min()),int(frame["timestamp"].max())]
    if observed!=meta["observed_timestamp_bounds"] or len(frame)!=meta["rows"]:
        raise ValueError("manifest_bounds_or_rows_mismatch")
    return frame.sort_values("timestamp").reset_index(drop=True)

# 完全人工的单行CSV；同内容不同复权、额外列、缺必需列分别拒绝。
f = pd.DataFrame([{"symbol":"600519.SH","timestamp":1704178800000,
    "trade_date":"2024-01-02","open":10,"high":12,"low":9,"close":11,"volume":100}],columns=COLUMNS)
content = csv_bytes(f);meta = sidecar(content,CONTRACT)
assert len(load_checked(content,meta,CONTRACT))==1
wrong_adjust = deepcopy(meta);wrong_adjust["adjust"]="forward"
variants = [(content,wrong_adjust,"contract_mismatch:adjust")]
for altered,label in [(f.assign(extra=1),"unexpected_columns:extra"),(f.drop(columns="close"),"missing_columns:close")]:
    data = csv_bytes(altered);variants.append((data,sidecar(data,CONTRACT),label))
for data,info,label in variants:
    try: load_checked(data,info,CONTRACT);raise AssertionError("本应拒绝")
    except ValueError as exc: assert str(exc)==label
print(meta)
```

哈希用于发现内容变化，不是认证来源。正式加载还可核对OHLC关系、日期与市场时区以及会话结束状态，本例不把这些未实现的检查说成已经完成。

## 4. 接口导出先选定schema，再成对保存

QuantDash日线DataFrame可能还带name、trade_time、amount等列。示例明确选择合同列，不让下游依赖无说明的列增删。真实窗口应由用户核实后替换人工边界，不照抄为当前数据范围。

```python
from quantdash import QuantDash
from pathlib import Path
# CONTRACT的窗口为人工夹具；真实使用应换成自己核实且已结束的明确毫秒窗口。
with QuantDash(max_retries=0) as qd:
    frame = qd.klines.get(CONTRACT["symbol"],period="1d",adjust=CONTRACT["adjust"],count=100,
        start_time=CONTRACT["requested_window_ms"][0],end_time=CONTRACT["requested_window_ms"][1],to_dataframe=True)
if frame.empty: raise ValueError("空日线，不导出")
selected = frame[COLUMNS].copy()  # 导出合同明确只含这些列；SDK其他列另行保存，不静默猜义。
content = csv_bytes(selected);meta = sidecar(content,CONTRACT)
load_checked(content,meta,CONTRACT)
# 用户决定实际落盘时，再把content与json.dumps(meta)写入成对的新文件。
# 不覆盖旧快照；NAS同步与权限不在此示例中实现。
```

Key由QUANTDASH_API_KEY读取，不进入旁车。若金额是核心，需检查原始amount是否存在；客户端可能对原始缺字段填零，不能用一列零证明无成交。多次下载相同窗口也可能有修订，应另存版本而非覆盖。

## 5. 加载失败应暂停因子，不自动找相似文件

contract_mismatch、missing_columns等状态应指明替换原因。不要因为本文件不能用，就在目录里挑另一份名字接近的资料继续跑。明确缺口比输出一条来源不明的曲线更有价值。

本文仅适用于本地合同校验与导出流程，不提供NAS同步、数据版本托管或许可判断。文件和旁车成对保存后，仍需受控的访问、备份与实际来源证据。

## 6. FAQ

**Q：1. CSV内容没变，只改复权标签也要拒绝吗？**

**A：** 要。策略依赖的是明确口径，标签冲突说明合同不符，不能以字节相同来忽略语义。

**Q：2. 多一列一定有害吗？**

**A：** 不一定，但本例采用严格schema防止隐式变化。确需扩展应升级合同并验证下游，而不是静默接受。

**Q：3. 哈希和旁车都通过就证明来源真实吗？**

**A：** 不证明。它们只检查本地内容与预期合同，来源、许可和数据质量仍需独立依据。

## 7. 小结

先让文件证明自己符合哪份合同，再计算指标。文件名、哈希和语义各有职责，只有同时保留，替换资料时才不会把版本差异藏起来。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)
