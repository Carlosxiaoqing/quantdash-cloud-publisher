# 给每日股票研究报告配一份 JSON 清单，定位两次运行的差异

**一句话回答：** 把非敏感查询参数、输入指纹、规则版本与输出指纹分开存，复算时先比输入，再比配置，最后检查报告渲染。

## 1. 一次筛选变化为何牵动整份报告

周一的研究表有两行，周二复算只剩一行。若归档时只留了报告 PDF 的摘要值，最多知道文件变了，页眉时间不同也会触发这个结果。把计算数据的指纹与文件指纹拆开，前者锁定实际参与计算的内容，后者负责检查交付物有没有被替换。

| 清单部分|记录项|复查动作 |
| --- | --- | --- |
| query|代码周期条数复权|确认取数请求 |
| input_sha|规范化行序列|检查数据修订 |
| rule|过滤门槛|解释样本变化 |
| revision|代码版本|恢复算法实现 |

## 2. 在隔离环境验证处理逻辑

用两条构造的记录比较 80 和 100 两个门槛。预期只有 rule 和 output_sha 改变。再把第一条记录改为 95，检查 input_sha 如何变化。示例采用整数避免浮点表示差异，毫秒数只是演示顺序，成交量沿用同一输入单位。

```python
import hashlib
import json

def fingerprint(value):
    data = json.dumps(value, ensure_ascii=False, sort_keys=True,
                      allow_nan=False, separators=(",", ":"))
    return hashlib.sha256(data.encode("utf-8")).hexdigest()

def run(rows, minimum):
    data = sorted(rows, key=lambda r: r["timestamp"])
    params = dict(symbol="600519.SH", period="1d", adjust="none", count=30)
    chosen = [r for r in data if r["volume"] >= minimum]
    return dict(schema=1, source="demo", sdk_method="klines.get",
                query=params, rule={"min_volume": minimum},
                revision="demo-v1", rows=len(data),
                input_sha=fingerprint(data), output_sha=fingerprint(chosen))

raw = [dict(timestamp=1000, volume=90), dict(timestamp=2000, volume=120)]
a, b = run(raw, 80), run(raw, 100)
print([key for key in a if a[key] != b[key]])
print(json.dumps(b, ensure_ascii=False, indent=2))
```

## 3. 服务端取数与异常处理

获权服务端从环境读取密钥，取回不复权日线。真实清单应将 demo 改为实际来源、记录客户端版本和取数时刻，用实际发布提交号代替示例代号。转成字典列表前要统一缺失值和数值序列化，amount 为零时还要核对原始数据是否真的提供该字段。

```python
from quantdash import QuantDash

def bars(symbol="600519.SH"):
    qd = QuantDash()
    data = qd.klines.get(symbol, period="1d", count=30,
                         adjust="none", to_dataframe=True)
    if data.empty or data["timestamp"].duplicated().any():
        raise ValueError("check timestamps")
    fields = ["timestamp", "open", "high", "low", "close", "volume", "amount"]
    return data[fields].sort_values("timestamp").copy()
```

## 4. 适用范围与排查顺序

摘要不代表数据本身，更不能用它恢复已被覆盖的历史版本。保留受权限约束的输入快照，先落临时文件再原子切换清单。过滤条件仅允许白名单字段，不能归档密钥、请求头和带凭证的调试地址。跨语言计算还应固定编码和小数表示。

## 5. FAQ

**Q：1. 两次输入相同但 PDF 不同怎么办？**

**A：** 先比较计算结果的指纹。若相同，再查字体、时区、生成时间和模板版本，避免重复拉取行情。

**Q：2. 把当前时间放在输入指纹内好吗？**

**A：** 只有时间本身参加了筛选才纳入计算合同。普通执行时间单独记录，否则每次都会产生无意义的变化。

## 6. 小结

一次复算应当能回答三件事：当时看到了哪些行，用了哪条规则，又交付了哪个文件。让三个答案都能从清单中的独立字段找到。

## 7. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)
