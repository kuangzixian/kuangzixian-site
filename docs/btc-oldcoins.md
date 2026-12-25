# BTC 老钱包栏目

页面：`/btc-oldcoins/`（各语言：`/en/btc-oldcoins/`、`/es/btc-oldcoins/`、`/ko/btc-oldcoins/`、`/ja/btc-oldcoins/`）。入口在首页「推荐网站」。旧地址 `/#btc-oldcoins`、`/#btc`、`/#oldcoins` 会跳到新页面。

盯住 5 年以上没动过、突然被转出的比特币，重点是 10 年以上的老币和 2009–2010 年的早期矿工。浏览器只加载本站的 JSON 和自托管的 ECharts，不请求任何外部接口，国内可直接打开（交易链接指向 mempool.space，只是普通外链）。

## 口径

- **老币**：交易花掉的输入，其来源输出（上一次被转入）比花费它的区块早 ≥ 5 年。分层：5–10 年、10–12 年、12 年以上。币龄 =（花费区块时间 − 来源区块时间）/ 365.25 天。
- **早期矿工信号**：老币输入是 P2PK（2009–2010 年挖矿的典型格式），或来源区块高度 < 100,000（2010-12-29 之前）。
- **事件**：一笔含老币输入的交易。≥ 0.5 BTC 或早期矿工的事件单独列出；更小的只计入每日合计。
- **去向**（`kind`）：
  - `exchange`：输出地址命中公开标签里的交易所（≥ 50% 金额，或 ≥ 1 BTC 且 ≥ 20%）。
  - `self`：唯一输出回到某个输入地址。
  - `consolidate`：多个输入归集到一个输出。
  - `new`：一到两个输出，未命中标签。
  - `split`：三个以上输出。
  - 页面「近年著名苏醒」里还用到 `otc`（转给场外交易商，如 Galaxy Digital），只出现在手工维护的 notable.json。
- 标签只用公开来源：bitinfocharts 富豪榜第 1 页的 `wallet:` 标签（`scripts/btc-oldcoins/labels.json`，每周刷新）和 WalletExplorer.com 的钱包聚类名（只查 ≥ 10 BTC 或 ≥ 1 BTC 且 10 年以上事件里 ≥ 0.5 BTC 的输出，每个事件最多 3 个）。交易所新充值地址往往要等交易所归集后才被聚类，所以每次运行会复查 14 天内未标出的事件。绝不手编标签。
- **价格**：blockchain.com 每日均价（UTC 日期）；现价来自 mempool.space `/api/v1/prices`。美元价值 = BTC × 当天均价。
- **日期**：每日合计按北京时间（UTC+8）切日。

## 扫描方法（为什么这样做）

免费接口没有「按币龄查花费」的功能（blockchair 的 outputs 过滤能做，但本机 IP 被它限流封禁），逐笔查所有输入又太重。做法：

1. 每个区块只下载一次原始数据（Esplora `/block/:hash/raw`，约 1.5 MB），本地解析。
2. 候选输入：总输出 ≥ 1 BTC 的交易里的**非隔离见证输入**。2017 年 8 月隔离见证之前产生的币只能这样花，所以 10 年以上老币一定在其中。来源交易在同一区块、或在最近 4,320 个已扫描区块（约 30 天，`cache/blocks/*.npy` 存交易号前缀）里的，直接排除。
3. 剩下的输入查来源交易所在区块（`/tx/:txid/status`，SQLite 缓存）；≥ 5 年的再取完整来源交易拿到金额和脚本类型。
4. 漏掉的情况：总额 < 1 BTC 的交易不计。

接口：mempool.space（主）、blockstream.info，以及两个社区 mempool 实例 mempool.emzy.de、mempool.ninja，客户端限速（合计约 20 次/秒），被 429 的主机自动冷却。日常每个区块约 30–150 次查询；回补约 2–3 秒一个区块。

## 文件

- `data/btc-oldcoins/oldcoins.json`：脚本生成，不要手改。`ranges` 已扫描的区块区间（多段即有缺口），`daily` 每日分层合计（BTC）与扫描区块数，`events` 事件，`prices` 每日价格，`price_now`，`meta` 口径参数。
- `data/btc-oldcoins/notable.json`：手工维护，新闻报道过的著名苏醒，带来源链接。
- `scripts/btc-oldcoins/labels.json`：bitinfocharts 标签快照（脚本刷新）。
- `scripts/btc-oldcoins/cache/`：SQLite 和 npy 缓存，已 gitignore，删掉只会让下次慢一些。

## 更新与部署

```bash
bash scripts/btc-oldcoins/deploy.sh
```

`git pull origin main` → `update.py` 扫新区块，再用剩余时间预算（默认 900 秒）往回补到 30 天 → 数据变了才 `build_dist.py` + `wrangler pages deploy` → 提交并推送数据文件。

- 最后一行输出是摘要，供定时任务判断要不要提醒：
  `SUMMARY: blocks=… gaps=… new_blocks=… new_events_10y=… early_miner_new=… largest_new_10y=50.00BTC age=16.9y funded=2009 kind=consolidate txid=… largest_early=…`
- 失败时非零退出（摘要以 `SUMMARY: FAILED` 开头），已扫完的区块会保留。
- 另一轮更新正在跑时（文件锁），`update.py` 以 75 退出，`deploy.sh` 视为正常，照样发布当前已保存的数据。
- `--force` 强制部署；额外参数传给 `update.py`，例如 `bash scripts/btc-oldcoins/deploy.sh "" --budget 3600 --days 90`。
- 建议每 3 小时跑一次（每次约 18 个新区块，1–3 分钟，加上回补预算）。

提醒阈值建议：单笔 10 年以上苏醒 ≥ 100 BTC，或任何早期矿工（P2PK / 2010 年前）事件中转入交易所的，或 24 小时内早期矿工事件合计 ≥ 500 BTC。
