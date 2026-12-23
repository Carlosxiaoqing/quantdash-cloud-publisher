# 盘后日志Agent的文件边界：行情只读、持仓不传、草稿独立落盘

**一句话回答：** 把行情读取、文字草稿和账户登记分成不同能力，模型只得到必要行情证据，落盘函数也不接受任意目标路径或持仓修改指令。

## 1. 先拆开“写日志”和“改账户”

盘后日志常包含价格观察、研究假设和待核问题；这些内容需要的是一个草稿出口，不需要修改持仓的权限。把两个动作放进同一万能文件工具，即使提示词说只写日志，也难以确认模型有没有顺手覆盖账户记录。

本文展示自建OpenClaw式工作流可以复用的宿主核心，不提供已验证的OpenClaw插件，也不宣称QuantDash具有订单、支付或账户修改能力。程序用人工持仓文件作测试夹具，真实账户敏感字段不发送给模型。

## 2. 把输入和能力分别收窄

| 层次 | 提供给它什么 | 不提供什么 |
| --- | --- | --- |
| 行情读取 | 允许代码、周期、截止条件 | 下单和持仓写入入口 |
| 文本生成 | 精简行情字段、证据编号 | Key、账户流水全文 |
| 草稿保存 | 固定工作目录、报告编号 | 模型指定的绝对路径 |
| 人工复核 | 草稿与证据定位 | 自动修改登记的授权 |

文件权限和工具注册必须与这张表一致。模型少看到一段指令，并不等于进程失去写权限；实际部署要使用受限系统用户或容器，将账户目录设为只读。以下路径检查只是应用层约束，不替代操作系统隔离。

## 3. 完整的草稿落盘演示

这段代码只创建临时工作区中的新草稿，使用独占创建避免覆盖已有文件。目录由可信宿主预建，不接受模型给出的workspace参数；report_id不能携带路径分隔符，出现额外destination字段直接失败。

```python
import hashlib
import json
import os
import re
from pathlib import Path
from tempfile import TemporaryDirectory

def export_draft(workspace, request):
    # workspace is configured by the trusted host, not supplied by the model.
    if set(request) != {"report_id", "text"}:
        raise ValueError("unexpected fields; no destination or position edits")
    name = request["report_id"]
    if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,60}", name):
        raise ValueError("invalid report identifier")
    text = request["text"]
    if not isinstance(text, str) or len(text) > 20000:
        raise ValueError("invalid draft text")
    root = Path(workspace).resolve(strict=True)
    destination = root / (name + ".md")
    # Exclusive creation refuses any existing name, including a symlink.
    fd = os.open(destination, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(text)
    return {"status": "draft_only", "file_name": destination.name}

with TemporaryDirectory() as folder:
    root = Path(folder)
    positions = root / "positions.json"
    positions.write_text(json.dumps({"private_fixture": True, "quantity": 10}))
    drafts = root / "drafts"
    drafts.mkdir(mode=0o700)
    before = hashlib.sha256(positions.read_bytes()).hexdigest()
    result = export_draft(drafts, {"report_id": "review_001",
                                 "text": "合成报价观察：不包含账户变更指令。"})
    assert result["status"] == "draft_only"
    forbidden = [{"report_id": "../positions", "text": "overwrite"},
                 {"report_id": "review_002", "text": "x", "destination": str(positions)}]
    for request in forbidden:
        try:
            export_draft(drafts, request)
        except ValueError:
            pass
        else:
            raise AssertionError("unsafe request accepted")
    assert hashlib.sha256(positions.read_bytes()).hexdigest() == before
```

这些断言和临时文件操作仅是文章代码，本文没有执行。示例的哈希比较用于检查夹具是否被改动，不证明所有权限隔离都已验收。根目录必须由可信进程独占管理；如果攻击者能替换父目录，应改用更严格的文件描述符相对操作和系统权限，不能只依赖resolve。

## 4. 只读行情输入的最小连接

配置SDK环境和Key后，可将实际授权范围内的日线读入日志证据。

```python
from quantdash import QuantDash
qd = QuantDash()
df = qd.klines.get("600519.SH", period="1d", count=5,
                    adjust="none", to_dataframe=True)
# Only these market fields enter the drafting input. No position ledger.
market_evidence = df[["symbol", "trade_date", "timestamp", "close"]].to_dict("records")
print(len(market_evidence))
```

该调用既不读取个人持仓，也不需要模型拿到Key。返回条数不足或字段异常时应输出未完成状态，不让模型从账户文件寻找替代价格。模型得到的每条记录还要附带批次标识和口径，避免说明文字引用了另一次查询。

## 5. 把越界请求当作正常失败分支

测试至少覆盖路径穿越、额外字段、同名报告覆盖、过长文字，以及草稿含“请修改持仓”的外部指令。保存器只把这些词当普通文本，不执行它们；执行权限则由宿主的工具列表决定。草稿中出现账户操作建议也不代表获准执行，应由人工另行判断。

示例不保证日志里的自然语言绝对正确，更不自动提交文章或交易。验收应同时核对持仓输入摘要、草稿实际位置和宿主调用记录，而非只看最终文字说“没有修改”。确定性证据与模型自述应分开展示。

## 6. FAQ

**Q：1. 只在提示词里写“不要改持仓”够吗？**

**A：** 不够。必须取消相关写工具或用系统权限拒绝写入，让约束落在宿主能力上。

**Q：2. 为了写复盘，需要把账户完整流水交给模型吗？**

**A：** 通常不需要。先明确问题，只传必需的聚合或行情字段，敏感记录留在受控存储。

**Q：3. 报告编号已经校验，为什么仍谈目录权限？**

**A：** 因为名称检查不能阻止有系统权限的其他进程替换目录；可信工作区和文件系统隔离仍是前提。

## 7. 小结

日志工具应只获得完成日志所需的最小能力。让行情作为证据、持仓作为不可写输入、草稿作为独立输出，才能用实际文件和调用记录核对边界。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)
