# A股小时行情往返Excel：分别核对代码、时间身份与价格文本

**一句话回答：** 导出前固定完整标的、毫秒时间戳和价格文本，导回后逐项对账；显示两位小数不能证明数值未改，换时区显示也不一定改变同一瞬间。

## 1. Excel里看起来一样，程序里可能已经不同

小时数据导入表格时，证券代码可能被拆成数字，价格可能被重新舍入，带时区时间也可能被当作普通钟面文本。只看表格能否打开，无法证明导回后的每根bar仍是原来的身份和值。

应保留一份导出前的固定副本，并定义如何比较。完整000001.SZ通常应作文本；若另拆纯数字代码列，更不能丢前导零。本文只讨论A股样例，不把港美历史60分纳入已验证覆盖范围。

## 2. 三个合同不要合成一个格式检查

完整标的和毫秒时间戳组成观测身份，显示时区是表示方式，价格文本是数值保留载体。Excel不擅长直接保存带时区对象，可以导出ISO文本与独立毫秒标识。

| 核对项 | 应保留 | 失败示例 |
| --- | --- | --- |
| 标的 | 完整文本代码 | 000001变1 |
| 时间身份 | 毫秒字符串与含时区ISO | 钟面不变却改时区 |
| 价格 | 导出前数值文本 | 10.1234变10.12 |
| 行范围 | 稳定row_id与行数 | 丢行或重复行 |

row_id只用于这份副本的对账，不是服务原生bar编号。若用同一瞬间的UTC显示替代上海显示，身份未必改变；是否允许展示时区变化可另设规则，不应误判为价格或时间值损坏。

## 3. 故意损坏再验证对账能否发现

样本使用人工亚分价格，不能据此推断市场报价刻度。第一行故意丢零、截价和误改时区；另一个对照只换时区表示，仍是同一瞬间，预期不报身份错误。Excel函数完整给出，但本任务没有运行导出。

```python
import pandas as pd
from decimal import Decimal,InvalidOperation
# 人工亚分价格，不代表真实市场tick或任何实际报价。
original=pd.DataFrame([{"row_id":"R1","symbol":"000001.SZ","timestamp_ms":"1704162600000",
                        "market_time_iso":"2024-01-02T10:30:00+08:00","close_text":"10.1234"},
                       {"row_id":"R2","symbol":"000001.SZ","timestamp_ms":"1704166200000",
                        "market_time_iso":"2024-01-02T11:30:00+08:00","close_text":"10.1235"}])
def audit(before,after):
    columns=list(before.columns)
    if not set(columns).issubset(after.columns):raise ValueError("missing_export_column")
    if before["row_id"].duplicated().any() or after["row_id"].duplicated().any():raise ValueError("duplicate_row_id")
    merged=before.merge(after,on="row_id",how="outer",suffixes=("_old","_new"),indicator=True,validate="one_to_one")
    problems=[]
    for _,r in merged.iterrows():
        if r["_merge"]!="both":problems.append((r["row_id"],"row_missing_or_added"));continue
        if r["symbol_old"]!=r["symbol_new"]:problems.append((r["row_id"],"symbol_changed"))
        if r["timestamp_ms_old"]!=r["timestamp_ms_new"]:problems.append((r["row_id"],"timestamp_token_changed"))
        try:
            text=r["close_text_new"]
            if not isinstance(text,str):problems.append((r["row_id"],"price_text_contract_broken"))
            price=Decimal(str(text));expected=Decimal(r["close_text_old"])
            if not price.is_finite() or price!=expected:problems.append((r["row_id"],"price_value_changed"))
        except InvalidOperation:problems.append((r["row_id"],"invalid_price_text"))
        try:
            t=pd.Timestamp(r["market_time_iso_new"])
            if t.tzinfo is None:raise ValueError("naive_time")
            if t.value//1000000!=int(r["timestamp_ms_new"]):problems.append((r["row_id"],"time_instant_mismatch"))
        except (ValueError,TypeError):problems.append((r["row_id"],"invalid_time"))
    return problems
assert audit(original,original.copy())==[]
bad=original.copy();bad.loc[0,"symbol"]="1.SZ";bad.loc[0,"close_text"]="10.12"
bad.loc[0,"market_time_iso"]="2024-01-02T10:30:00+00:00"  # 保留钟面却换时区，瞬间已变。
issues=audit(original,bad)
assert {x[1] for x in issues} >= {"symbol_changed","price_value_changed","time_instant_mismatch"}
# 换一种时区显示但保留同一瞬间，不应误报时间身份损坏。
same=original.copy();same.loc[0,"market_time_iso"]="2024-01-02T02:30:00+00:00"
assert audit(original,same)==[]
def excel_roundtrip(frame,path):
    with pd.ExcelWriter(path,engine="openpyxl") as writer:
        frame.to_excel(writer,index=False,sheet_name="bars")
        for row in writer.sheets["bars"].iter_rows(min_row=2):
            for cell in row:cell.number_format="@"
    return pd.read_excel(path,sheet_name="bars",dtype=str,keep_default_na=False)
# 需要pandas/openpyxl及写入权限；演示未执行落盘。
# returned=excel_roundtrip(original,"hourly-text.xlsx")
# print(audit(original,returned))
print(issues)
```

## 4. SDK输入边界也要明确

0.1.0周期枚举含60m，示例只表达A股代码的有限请求，不代表当前账户和全部历史区间已验证。Key从QUANTDASH_API_KEY读取，下面未联网执行。

```python
from quantdash import QuantDash
import pandas as pd
with QuantDash(max_retries=0) as qd:
    raw=qd.klines.get("000001.SZ",period="60m",count=5,adjust="none",to_dataframe=False)
if not raw["timestamp"] or len(raw["timestamp"])!=len(raw["close"]):raise ValueError("invalid_window_shape")
rows=[]
for i,(ts,price) in enumerate(zip(raw["timestamp"],raw["close"])):
    time=pd.Timestamp(ts,unit="ms",tz="UTC").tz_convert("Asia/Shanghai")
    rows.append({"row_id":f"R{i}","symbol":"000001.SZ","timestamp_ms":str(ts),
                 "market_time_iso":time.isoformat(),"close_text":str(price)})
export=pd.DataFrame(rows)
print(export)
# 以程序收到的值为保留起点；str(price)不能恢复JSON转浮点前已丢失的精度。
```

JSON进入SDK后可能已成为Python浮点，转字符串只能固定此时收到的值，不能恢复更早丢失的小数。若任务需要更严格十进制合同，应从解析入口保存原始数值标记并独立设计流程，而不是指望一次Excel文本格式修复全部精度问题。

## 5. 展示格式不是业务验收结果

文本导出便于保留内容，但Excel中直接进行数值公式计算时还需显式转换，并保留转换副本。对账应拒绝缺行、重复标识与价格变化；原始数据和导出文件均应保留版本，避免改完表再覆盖参照。

本文仅支持本地往返核对，不保证所有Excel软件或导入设置相同，也不证明小时数据的bar时间究竟代表区间起点还是终点。实际日期、覆盖、OHLC和单位仍需按真实响应与文档核查，不能由“导回一样”推断市场数据必然正确。

## 6. FAQ

**Q：1. 设置显示两位小数会一定改变真实值吗？**

**A：** 不一定，显示格式与存储值不同，所以必须按导回后的数值或文本合同实际对账。

**Q：2. 时间换成UTC就一定损坏了吗？**

**A：** 不一定，同一瞬间可有不同表示；保留钟面却换时区才可能改变瞬间，需要同毫秒标识核对。

**Q：3. SDK浮点转字符串能恢复全部小数吗？**

**A：** 不能，它只能固定当前收到的表示，解析前已丢失的信息不会被导出格式恢复。

## 7. 小结

让代码、时间和价格各有可核对的合同。表格可以改变展示，观测身份与数值是否变化，应由导回后的逐项证据回答。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线练习，打开模板后可运行 Python](https://quantdash-marketlab.pages.dev/?template=export&utm_source=tencent)
