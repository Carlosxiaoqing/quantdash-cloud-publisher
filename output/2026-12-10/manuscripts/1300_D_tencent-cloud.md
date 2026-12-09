# 统一沪深京港美证券代码：格式转换与标的身份验证分开做

**一句话回答：** 可以把`600519.SH`、`000001.SZ`、`920819.BJ`、`00700.HK`和`AAPL.US`作为统一符号形式，再用证券元数据验证代码、市场和品种。文本转换只整理已知后缀或明确来源，不能靠六位数字前缀保证标的存在，也不能把没有交易所信息的`000001`直接判成唯一证券。

## 1. 字符串看起来一样，不代表标的身份一样

不同数据源可能用`sh600519`、`600519.SS`、`600519.XSHG`或`600519.SH`表达相近目标。转换时应保留来源中已经明确给出的交易所，而不是先把所有非数字内容删掉，再重新猜市场。单独的六位代码还可能在股票、指数或其他品种中产生歧义。

在给定SDK约定中，后缀可用SH、SZ、BJ、HK、US表示市场。这里US是统一的美国市场标识，并不等于实际挂牌交易所只有一个；NYSE、Nasdaq等概念不能被这个后缀替代。`region`也是数据源的市场归属字段，不应自动解释为发行人注册地或法律国籍。

## 2. 先看元数据字段，再验证单只证券

下面代码采用带`symbols`参数并可返回DataFrame的调用形式，与批量场景共用一种结构；实际安装版本若有其他返回方式，应依对应文档处理，不能把dict、list和表格混用。

```bash
pip install quantdash pandas
export QUANTDASH_API_KEY='your-api-key'
```

```python
from quantdash import QuantDash
import pandas as pd

qd = QuantDash()

def instrument_table(symbols):
    result = qd.instruments.get(symbols=symbols, to_dataframe=True)
    if not isinstance(result, pd.DataFrame):
        raise TypeError('本例需要DataFrame返回形式')
    columns = ['symbol', 'code', 'exchange', 'region', 'type', 'name']
    if not set(columns).issubset(result.columns):
        raise ValueError('证券元数据字段不齐全')
    if result['symbol'].duplicated().any():
        raise ValueError('返回symbol不唯一，需核对数据契约')
    return result[columns].copy()

single = instrument_table(['600519.SH'])
if len(single) != 1 or single.iloc[0]['symbol'] != '600519.SH':
    raise ValueError('没有找到唯一的目标记录')
print(single.to_string(index=False))
```

| 字段 | 本文用途 | 示例或边界 |
| --- | --- | --- |
| `symbol` | 数据源标准标识 | `600519.SH`，唯一性限于该数据集约定 |
| `code` | 不带市场后缀的部分 | 必须保留为字符串，不能丢前导0 |
| `exchange` | 数据源市场代码 | SH/SZ/BJ/HK/US，不全等同物理交易所 |
| `region` | 数据源市场归类 | CN/HK/US，非自动等于注册地 |
| `type` | 品种分类 | 如stock、etf，不能只靠前缀猜 |
| `name` | 当前返回简称 | 名称变化与历史映射需另外保存 |

元数据存在也不保证任何日期、任何接口都有行情。历史、退市或更名证券可能缺失，当前记录也不能直接代表历史时点的挂牌状态。

## 3. 批量检查六个沪深京港美示例

```python
codes = ['600519.SH', '000001.SZ', '920819.BJ',
         '510300.SH', '00700.HK', 'AAPL.US']
metadata = instrument_table(codes)
by_symbol = metadata.set_index('symbol')
missing = [code for code in codes if code not in by_symbol.index]
for code in codes:
    if code not in by_symbol.index:
        continue
    row = by_symbol.loc[code]
    print(code, row['exchange'], row['region'], row['type'], row['name'])
print('未返回:', missing)
```

这一步实现一次请求多个标的的识别，输出按请求清单组织，不假设服务端返回顺序一定一致。某些接口形式会另提供批量方法，但不能因为名称相似就假设本机必然存在`instruments.batch`；本例始终使用同一个已明确的带列表参数调用约定。

示例中的`600519.SH`、`000001.SZ`是股票形式，`510300.SH`用于展示ETF与股票共享市场后缀但品种不同，`00700.HK`保留五位前导0，`AAPL.US`展示美国市场。代码出现并不意味着本轮已查询、验证其当前元数据或可用权限，实际以运行返回记录为准。

## 4. 规范格式时只使用明确的市场信息

以下转换器支持显式前缀/后缀的已知别名，也允许由外部已核实映射补全裸代码。它不再把所有60、68、00、30等前缀当成完整证券分类器。

```python
import re

ALIASES = {'SH': 'SH', 'SS': 'SH', 'XSHG': 'SH',
           'SZ': 'SZ', 'XSHE': 'SZ', 'BJ': 'BJ', 'HK': 'HK', 'US': 'US'}

def split_symbol(symbol):
    value = str(symbol).strip().upper()
    if '.' not in value:
        raise ValueError('需要显式市场后缀')
    code, suffix = value.rsplit('.', 1)
    exchange = ALIASES.get(suffix)
    if exchange is None:
        raise ValueError('不支持的市场别名')
    if exchange in {'SH', 'SZ', 'BJ'} and not re.fullmatch(r'\d{6}', code):
        raise ValueError('此例的内地证券代码应为六位字符串')
    if exchange == 'HK' and not re.fullmatch(r'\d{5}', code):
        raise ValueError('此例的港股代码应为五位字符串')
    if exchange == 'US' and not re.fullmatch(r'[A-Z][A-Z0-9.-]*', code):
        raise ValueError('美股代码格式不符合此例约定')
    return code, exchange

def to_symbol(value, exchange=None, known_mapping=None):
    value = str(value).strip().upper()
    explicit = re.fullmatch(r'(SH|SZ|BJ)(\d{6})', value)
    if explicit:
        value = explicit.group(2) + '.' + explicit.group(1)
    if '.' not in value:
        if exchange is not None:
            suffix = ALIASES.get(str(exchange).upper())
            if suffix is None:
                raise ValueError('未知市场')
            value = value + '.' + suffix
        elif known_mapping is not None and value in known_mapping:
            value = known_mapping[value]
        else:
            raise ValueError('裸代码有歧义，请提供市场或已核实映射')
    code, market = split_symbol(value)
    if exchange is not None and ALIASES.get(str(exchange).upper()) != market:
        raise ValueError('显式市场信息互相冲突')
    return code + '.' + market

print(to_symbol('sh600519'))
print(to_symbol('600519.SS'))
print(to_symbol('600519.XSHG'))
print(to_symbol('000001', exchange='SZ'))
print(split_symbol('000001.SZ'))
```

`rsplit('.', 1)`只拆最后一个点，避免将含点的代码部分提前截断；它仅保留结构，不保证任意美股类别股的写法均被当前供应商接受。港股少于五位时是否补0，也应根据输入来源明确决定，不能在不知道市场时把任何数字都补成港股。

如果本地表已把`000001`读成整数1，信息已经丢失，应在读取CSV/Excel时就指定代码字符串类型；不能对所有市场一律`zfill(6)`。上述函数的成功输出只是格式检查通过，仍要用元数据核对存在性和品种。

## 5. 转换后检查返回身份，而非只检查有没有数据

```python
candidate = to_symbol('000001', exchange='SZ')
verified = instrument_table([candidate])
if len(verified) != 1:
    raise ValueError('没有唯一元数据')
record = verified.iloc[0]
code, market = split_symbol(candidate)
if str(record['symbol']).upper() != candidate or str(record['exchange']).upper() != market:
    raise ValueError('标准代码或市场不一致')
if str(record['code']) != code:
    raise ValueError('代码部分不一致，检查前导0或返回契约')
print('格式和当前返回身份相符:', candidate, record['type'])
```

常见前缀有助于理解，但不应变成无条件补全依据：

| 市场后缀 | 常见示例段 | 使用限制 |
| --- | --- | --- |
| `.SH` | 600/601/603/605、688、部分5开头ETF | 不是所有品种完整枚举 |
| `.SZ` | 000/001/002、300/301、部分1开头基金 | 1开头不自动都属于同一品种 |
| `.BJ` | 历史43/83/87及92等 | 代码改革、迁移与历史映射要核对 |
| `.HK` | 如00700 | 保留五位形式，验证数据源约定 |
| `.US` | 如AAPL | 代表市场，不标明NYSE或Nasdaq |

异常处理也应保留缺项：若某些标的解析失败，记录证券与异常类型，不要换一个猜测后缀重试直到“有结果”。`000001`在股票、指数等语境下的歧义，更需要明确品种，而不是只验证某个请求恰好返回了一个对象。

## 6. 用全A股票池作归类统计

```python
quotes = qd.quotes.get(universes='CN_Stock', to_dataframe=True)
if quotes is None or quotes.empty or 'symbol' not in quotes:
    raise ValueError('没有可用全A清单')
standard = quotes['symbol'].dropna().drop_duplicates().astype(str)
markets = standard.map(lambda value: split_symbol(value)[1])
print(markets.value_counts())
```

这是按数据源返回股票池的标准后缀统计当前清单，不自动等于交易所上市总数。池定义、更新时间、权限、停牌/退市收录和去重规则都会影响数量。某一组历史输出曾列出SZ **2901**、SH **2320**、BJ **344**，本文仅保留为历史示例，没有重新统计，也不称北交所当前一定有344只。

若要按实际挂牌场所或资产类型分组，应读取相应元数据，而不是将US后缀当成一个物理交易所。历史回测还需要时点证券主表；仅凭当前代码转换不能恢复更名前、换市场前或退市后的身份。

## 7. FAQ

**Q：1. 600开头能直接认定为沪市吗？**

**A：** 600等是常见沪市股票段，但规则转换应使用已明确的市场信息，并核对元数据和品种。一个前缀列表不等于完整、跨历史有效的证券主表。

**Q：2. 北交所后缀是什么，数量是多少？**

**A：** 本文标准形式使用`.BJ`，如`920819.BJ`。344仅是历史示例的池内计数，不能作为当前上市数量；当前统计应说明股票池定义和实际返回时间。

**Q：3. SS、XSHG、sh前缀形式如何转换？**

**A：** 保留来源明确给出的市场，用受控别名映射成SH等后缀，再核对证券元数据。不要先提取任意六位数字就丢掉市场信息，也不要把这些写法全部归为某一个第三方工具的统一格式。

**Q：4. 元数据和全池访问需要付费吗？**

**A：** 需要有效API Key，单标的、列表参数和股票池的访问范围及额度以当前账户和官方说明为准。本文没有实际调用、验证当前套餐或承诺历史退市证券都可解析。

## 8. 小结

跨市场统一代码包含两层工作：将已知格式规范化，再用元数据确认标的身份。明确市场、保留前导0、记录缺项和品种，比扩大一个猜前缀列表更可靠。本文没有运行取数或当前证券数量统计。

## 9. 参考

- [QuantDash Python SDK文档](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
