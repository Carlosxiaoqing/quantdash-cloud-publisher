# period参数怎样填写：8种K线周期、大小写与未收线处理

**一句话回答：** 所给QuantDash接口契约使用1m、5m、15m、30m、60m、1d、1w、1M八种周期字符串；分钟m与月线M区分大小写，count表示所请求周期的观察根数，合法周期也不能证明返回完整或最后一根已经结束。

## 1. 不同工具的周期写法不能直接混用

某个工具接受D、W、day或1min，不代表另一套接口也接受。尤其把月线1M统一转成小写，会得到合法但含义完全不同的1m：这类错误甚至可能没有参数异常，只是在研究中悄悄用了分钟线。

周期还涉及边界。周线、月线可由服务端直接返回，并不意味着盘中请求时最后一根必然已完成。策略若使用未结束周期的最高、最低或收盘，历史重跑时数值变化也不应被误认为接口随机失效。

本文保留日/周/月各5根、5分钟48根、60分钟8根及错误参数示例，没有执行这些请求，也未核查当前账户覆盖。

## 2. 将八种取值集中保存

| period | 含义 | 常见技术观察用途 |
| --- | --- | --- |
| `1m` | 1分钟 | 分钟级细节，不等于逐笔或毫秒高频 |
| `5m` | 5分钟 | 日内窗口与盘中观察 |
| `15m` | 15分钟 | 更长日内观察 |
| `30m` | 30分钟 | 多周期比较 |
| `60m` | 60分钟 | 小时级窗口，边界依交易会话 |
| `1d` | 日线 | 日频研究、指标与回测 |
| `1w` | 周线 | 周期更长的趋势观察 |
| `1M` | 月线 | 月度窗口与长期研究 |

这是本例材料支持的取值，不把它描述为未来版本永不变化的集合。发生参数错误时，当前SDK与服务端文档、结构化错误信息可共同核对；不能将一次异常当作所有接口状态的唯一权威说明。

```bash
python -m pip install quantdash pandas
export QUANTDASH_API_KEY='your-api-key'
```

```python
from quantdash import QuantDash

PERIODS = ("1m", "5m", "15m", "30m", "60m", "1d", "1w", "1M")


def check_period(value):
    if value not in PERIODS:
        raise ValueError("本例支持的period为：" + ", ".join(PERIODS))
    return value  # 保留大小写，不使用lower()


qd = QuantDash()
```

本地白名单方便检查应用参数，但不能冒充服务端新版本的全部支持范围。扩展时应在有依据后调整，不因想取2小时线就自行猜一个SDK没有确认的字符串。

## 3. 日线、周线和月线直接查询

```python
day = qd.klines.get("600519.SH", period="1d", count=5,
                    adjust="forward", to_dataframe=True)
week = qd.klines.get("600519.SH", period="1w", count=5,
                     adjust="forward", to_dataframe=True)
month = qd.klines.get("600519.SH", period="1M", count=5,
                      adjust="forward", to_dataframe=True)
for label, frame in [("day", day), ("week", week), ("month", month)]:
    if frame is None or frame.empty or not {"trade_date", "close"}.issubset(frame.columns):
        raise ValueError(label + "没有满足展示要求的记录")
    print(label, "实际根数", len(frame))
    print(frame[["trade_date", "close"]].tail(2).to_string(index=False))
```

count=5在这里分别请求5根日、周或月观察，不是相同的时间跨度。服务端已有周/月周期时，可以使用其既定聚合；若自行用日线resample，则必须明确交易日历、周边界、假期和未完成周期，不能默认与服务端逐值一致。

需要自定义锚点或聚合规则时，可以另行定义，但那是另一种数据口径。仅把日期标签改成周五，并不能证明完成了正确的周线合成。

## 4. 分钟根数与交易会话不是一回事

```python
m5 = qd.klines.get("600519.SH", period="5m", count=48, to_dataframe=True)
m60 = qd.klines.get("600519.SH", period="60m", count=8, to_dataframe=True)
for label, frame in [("5m", m5), ("60m", m60)]:
    if frame is None or frame.empty:
        raise ValueError(label + "没有返回记录")
    print(label, "返回根数", len(frame))
    if "trade_date" in frame:
        print("实际交易日", frame["trade_date"].astype(str).unique().tolist())
```

48根5分钟线在常规A股日内时长下容易让人联想到一天，但请求可能跨日，或者末根仍在形成；8根60分钟线更不能一概称作一天。午休、交易会话和周期锚点也会影响小时窗口边界。

分钟历史深度可能不同于日线，count较大不保证拿满。应记录实际日期、数量和缺失，不要用补零K线填成期望长度。分钟价格跨除权事件时也需要一致口径，不能断言adjust只对日线及以上有意义；具体周期是否支持、如何调整，要按接口能力确认。

## 5. 错误取值要和其他错误分开处理

```python
from quantdash import BadRequestError

try:
    qd.klines.get("600519.SH", period="1min", count=3, to_dataframe=True)
except BadRequestError as error:
    print("请求不符合周期或参数契约，请核对合法值",
          "code", getattr(error, "code", None),
          "status_code", getattr(error, "status_code", None))
```

这段有意演示错误参数，不应在正式任务中重复发送。`1min`应对照1m，day对照1d，week对照1w，D不等于1d。小写1m若被当成月线，可能请求成功却拿错数据，不能等异常来发现。

SDK或服务端对非法参数可能返回BadRequestError并提示支持值；鉴权、限频、网络故障则不能一律归因于period。示例只输出必要的分类与代码，不打印完整请求、凭证或异常上下文。

## 6. 未完成周期应由明确规则处理

判断一根日、周或月线是否结束，需要其对应的市场日历、周期边界和数据时点。不能永远删除最后一根，也不能永远把它当成已完成。收盘后最后一根可能已经有效，盘中最后一根则可能仍在变化。

策略应保存自己的“可用截至时点”和剔除规则，再让信号只使用当时已经完成的观察。本文不为SDK发明is_closed字段或交易日历方法，无法确认时应保留缺项，而不是在回测中默认知道最终收盘值。

## 7. 常见问题 FAQ

**Q：1. 小时线应该传1h还是60m？**

**A：** 本文所给契约使用60m，不自行猜测1h别名。若安装版本另有支持，应以经过核实的当前说明为准。

**Q：2. 周线、月线必须自己合成吗？**

**A：** 此接口分别支持1w和1M，可直接取既定服务端周期。自定义合成仍有用途，但日历和边界应单独验证，不默认与服务端完全相同。

**Q：3. 1m为什么不是月线？**

**A：** 小写m表示分钟，月线使用大写M。不要对用户输入统一lower，也不能只检查“参数是否合法”而不核对实际返回周期。

**Q：4. D报错后应该怎样改？**

**A：** 对照本例应写1d。还需看错误是否确实属于参数问题，凭证或网络失败不能靠更换周期解决；诊断时保留必要结构化信息即可。

**Q：5. 各周期是否都在固定免费额度内？**

**A：** 实际市场、周期、回溯和频次权限需按当前账户核查。本文没有核实免费范围或套餐，不能由一个周期成功推定其他周期均可访问。

## 8. 小结

period的大小写、根数与周期结束状态是三件不同的事。先使用有依据的取值，再核对真实时间覆盖，最后以明确定义的已完成观察进入研究，才能避免“请求成功却数据含义错误”。

## 9. 参考

- QuantDash Python SDK：https://docs.quantdash.net/zh-Hans/sdk/python-quickstart
