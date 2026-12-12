# 本机只读投研与策略提案

这是一个与交易进程隔离的最小研究入口，复用 vnpy 数据库和 AlphaLab 的 parquet 信号。

## 安全边界

- 不创建 `MainEngine`，不加载 CTP/XTP 等交易网关，不读取账户或持仓。
- 不提供下单、撤单、连接网关或订阅实时行情接口。
- 不加载 pickle 模型/数据集，只读取 parquet 信号。
- 提案固定为 `status=draft`、`executable=false`，不包含订单数量或审批令牌。
- 行情出现非正价格、非有限值或高低价矛盾时直接报错，不用其他品种或零值替代。
- 只有显式执行 `ask --confirm-send` 才会调用 Anthropic API；其他命令不发送数据。

## 依赖

离线数据库和信号功能需要 `polars`、`pyarrow`。AI 功能另需官方 `anthropic` SDK，测试需要 `pytest`：

```bash
python -m pip install polars pyarrow
python -m pip install anthropic  # 仅使用 AI 时安装
python -m pip install pytest     # 仅运行测试时安装
```

请使用项目的 `vnpy-env` Python 执行安装和命令。无需安装完整的 Alpha 机器学习依赖。

## 离线使用

以下命令从仓库根目录执行：

```bash
# 查看 vnpy 配置数据库中的 K 线目录；不会下载数据
python examples/alpha_research/research_cli.py overview

# 查看已有 AlphaLab 信号
python examples/alpha_research/research_cli.py --lab-path /path/to/alpha_lab signals

# 最新一期信号选前 10 名，95% 等权目标仓位
python examples/alpha_research/research_cli.py --lab-path /path/to/alpha_lab proposal my_signal --top-k 10

# 增加信号阈值并新建提案文件；已有文件不会被覆盖
python examples/alpha_research/research_cli.py --lab-path /path/to/alpha_lab proposal my_signal --min-signal 0.5 --output proposal.json
```

数据库由 vnpy 的 `database.*` 配置决定，默认 SQLite 文件位于用户目录的 `.vntrader` 下。信号目录应为 `<lab-path>/signal/<name>.parquet`，且包含 `datetime`、`vt_symbol`、`signal` 三列。

提案记录完整信号文件的 SHA-256、最新数据时间、筛选参数、目标权重和警告。目标权重尚未考虑手数、费用、涨跌停、可用资金或当前持仓，不能直接执行。

## 可选 Claude 投研

默认模型为 `claude-opus-4-8`，启用自适应思考。可使用 `ant auth login` 配置本机凭据，或设置 `ANTHROPIC_API_KEY`；不要把密钥写入源码、提案或报告。

```bash
python examples/alpha_research/research_cli.py --lab-path /path/to/alpha_lab ask "本地有哪些信号？根据最新信号生成研究提案并说明局限。" --confirm-send --output research_report.json
```

`--confirm-send` 表示你确认把问题及工具返回的本地行情、信号和提案发送到 Anthropic。不要发送账户信息、券商凭据或其他敏感数据。

AI 只能调用四个白名单工具：数据目录、历史 K 线、信号列表和草稿提案计算。默认最多 6 轮模型请求、12 次工具调用。报告保存模型回答、工具参数、工具结果、证据编号和 API 请求编号，不保存隐藏推理。

## 测试

```bash
python -m pytest tests/test_research.py -v
```

测试使用合成行情、临时 parquet 文件和伪 Claude 响应，不需要交易账户、API Key 或网络。

## 当前范围

这一阶段是本机 CLI，不是网络服务；也不包含新闻搜索、自动回测、提案审批或实盘部署。后续如需服务化，应把只读服务绑定到本机，并保持交易审批和 vnpy 风控在独立进程中。
