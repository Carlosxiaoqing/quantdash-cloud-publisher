# 给同事交付一键运行的日线报告：安全启动器、模拟模式和真实模式

**一句话回答：** 把依赖检查、演示与真实取数拆成可见步骤，提供本地可双击的启动器，错误清晰报告而不是在窗口闪退后让使用者猜原因。

## 1. 决定交付物而不是先打包秘密

一个最小行情小工具包括 report.py、启动脚本、依赖说明、独立输出目录。默认模式应为模拟报表，不网络查询；用户明确选择真实模式后，检查解释器、依赖和个人凭据。真实数据不能在查询失败后静默替成示例。打包时不要包含 .env、令牌或个人历史数据。Windows的启动器和macOS的运行方式不同，本文只给 Windows 批处理设计思路和跨平台Python主文件；不声称任何系统已经实测。

| 入口 | 预期行为 |
| --- | --- |
| 模拟双击 | 无Key也能生成明确标记的样例 |
| 指定真实模式 | 要求依赖和授权 |
| 失败 | 非零退出、去敏提示、保留旧结果 |
| 成功 | 输出新的日期编号文件 |

## 2. 编写独立主程序

保存为 report.py；模拟模式不需要SDK。真实读取依赖 quantdash，校验 symbol、timestamp、OHLC、volume、amount 等字段。SDK某些默认填充值需核原始字段，本文仅将这些列作为待核数据导出，不据此判定市场成交质量。

```python
import argparse,csv,os,sys
from datetime import datetime
from pathlib import Path
def main():
    p=argparse.ArgumentParser()
    p.add_argument("--live",action="store_true")
    opt=p.parse_args()
    cols=["symbol","trade_date","timestamp","open","high","low","close","volume","amount"]
    if opt.live:
        if not os.getenv("QUANTDASH_API_KEY"): raise RuntimeError("缺少个人Key")
        from quantdash import QuantDash
        qd=QuantDash()
        df=qd.klines.get("600519.SH",period="1d",count=30,adjust="none",to_dataframe=True)
        if df.empty or not set(cols)<=set(df) or not df.timestamp.is_unique:
            raise RuntimeError("缺字段或重复行情")
        if set(df.symbol)!={"600519.SH"}: raise RuntimeError("标的不符")
        rows=df.sort_values("timestamp")[cols].to_dict("records")
    else:
        rows=[dict(zip(cols,["DEMO.SZ","2026-01-05",1767571200000,10,11,9,10,1000,10000]))]
    out=Path(__file__).resolve().parent/"reports"
    out.mkdir(exist_ok=True)
    name=("live_review_" if opt.live else "synthetic_")+datetime.now().strftime("%Y%m%d_%H%M%S_%f")+".csv"
    with (out/name).open("x",encoding="utf-8-sig",newline="") as fp:
        writer=csv.DictWriter(fp,fieldnames=cols)
        writer.writeheader();writer.writerows(rows)
    print("文件保存在",out/name)
if __name__=="__main__":
    try: main()
    except Exception as exc:
        print("运行失败，请检查解释器、依赖、授权和数据。错误类型:",type(exc).__name__,file=sys.stderr)
        sys.exit(1)
```

人工记录的时间戳和日期仅用于展示结构，不是可解释行情。生产真实模式须另外校验时间戳与市场日期匹配、已结束交易日、数值有限及量纲，并以原子临时输出后重命名方式防止失败时半文件。不能把字段存在等同于数据已经过全面校验。

## 3. 启动入口及用户测试

Windows 为当前程序选择已核实的 Python 安装路径，使用批处理从自身目录执行；下面是文本文件 run-demo.cmd 内容（文本代码块不是跨平台Shell）。真实模式单独命名并加入 --live，而不是修改默认为真实。

```text
@echo off
cd /d "%~dp0"
where python >nul 2>nul
if errorlevel 1 (
  echo Python not found
  pause
  exit /b 1
)
python report.py
if errorlevel 1 echo Failed, review the error above.
pause
```

where python 可以命中系统应用别名，实际还应核解释器版本和路径。先用模拟双击确认输出，再安装 SDK（例如 python -m pip install quantdash），设置自己的受保护 QUANTDASH_API_KEY；不让用户将Key附在对话或发送给维护者。历史深度与接口权限依账户为准，本篇未实测双击和网络调用。

## 4. FAQ

**Q：1. 同事机器没有Python怎么办？**

**A：** 提供经过核验的安装步骤或另做便携包，并在目标系统实测，不默认任何安装状态。

**Q：2. 真实失败后继续显示上次报表可以吗？**

**A：** 可以供查阅，但标明旧数据时点和本次失败，不覆盖或当成新结果。

**Q：3. 报价CSV能否当成实时交易记录？**

**A：** 不代表逐笔成交；这里只导出历史日线数据，未验证全部单位与完整性。

## 5. 小结

把安装与执行、模拟与真实、数据和凭据、成功与错误都分离。先从目标用户双击入口验收，再考虑制作完整安装包。

## 6. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)
