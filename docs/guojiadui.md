# 国家队动向栏目

页面：`/national-team/`（各语言：`/en/national-team/`、`/es/national-team/`、`/ko/national-team/`、`/ja/national-team/`）。入口在首页「推荐网站」。旧地址 `/#guojiadui`、`/#gjd` 会跳到新页面。

## 数据

- `data/guojiadui/flows.json`：脚本生成，不要手改。21 只宽基 ETF 每个交易日的份额、单位净值和估算净流入。
  - 净流入（亿元）=（当日份额 − 前一交易日份额）× 当日单位净值 / 1e8。
  - 份额：上交所 ETF 规模（`query.sse.com.cn`）和深交所基金规模（`szse.cn` `scsj_fund_jjgm`）；净值：天天基金。
  - `anchors` 是季末份额快照（2025-12-31、2026-03-31、2026-06-30、2026-09-30），用于「核心ETF份额变化」图。
  - 官方不公布国家队每日买入；ETF 申购也包括险资等其他资金，只能看量级。
- `data/guojiadui/holdings.json`：手工维护。季报前十大流通股东口径的持仓（按主体、重仓股）、机构估算和数据来源。每个季报季结束后更新。

## 更新与部署

```bash
bash scripts/guojiadui/deploy.sh
```

这条命令会：`git pull origin main` → `python3 scripts/guojiadui/update.py` 抓最新交易日 → 有新数据才 `build_dist.py` 并 `wrangler pages deploy` → 提交并推送 `data/guojiadui/flows.json`。

- 可以重复运行：只写入份额和净值都齐全的交易日，非交易日不会出现；数据没变化就不改文件、不部署。
- 抓取或校验失败时以非零状态退出，原文件不动。
- 当晚净值或份额还没发布时，会跳过当天，下次运行再补。建议每个交易日次日早上（如周二至周六 08:30，北京时间）运行一次。
- `--force` 强制部署；`python3 scripts/guojiadui/update.py --rebuild` 从 2026-06-01 起重抓全部数据。
- ETF 名单、起始日期和季末快照日期在 `scripts/guojiadui/update.py` 顶部。

图表用自托管的 ECharts（`js/vendor/echarts.min.js`，Apache-2.0），只在打开该栏目时加载，不依赖任何外部 CDN。
