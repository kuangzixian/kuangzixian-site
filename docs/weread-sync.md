# 读书数据同步（微信读书 → 个人站）

`scripts/sync_weread.py` 从微信读书 Agent API 拉取最新的阅读数据，重写站内所有带阅读数据的文件。
整套流程（拉取 → 构建 → 部署 → 提交）约 2 分钟，其中拉取约 80 秒。

## 每周运行

```bash
cd /workspace/kuang-site
git pull origin main
export WEREAD_API_KEY=...            # 微信读书 Agent API key（wrk-…），不要打印或提交
python3 scripts/sync_weread.py       # 拉取 + 合并 + 重写数据/页面
python3 scripts/build_dist.py        # 生成 dist/
export CLOUDFLARE_ACCOUNT_ID=5c671af519baf38ea22b836d9430674a
mkdir -p node_modules/.cache         # wrangler 需要一个可写的缓存目录（node_modules/ 已被 git 忽略）
npx --yes wrangler pages deploy dist --project-name kuangzixian --branch main --commit-dirty=true
git add -A && git commit -m "Sync reading data from WeChat Reading ($(date +%F))" && git push origin main
```

或者一条命令：`bash scripts/weekly_weread.sh`（同样的步骤；`DRY=1` 只打印不执行）。

其他参数：

- `python3 scripts/sync_weread.py --dry-run`：只拉取并打印新旧数字对比，不写任何文件。
- `python3 scripts/sync_weread.py --render-only`：不联网，用现有 `data/reading.json` 重新生成页面、i18n 句子和 `play-data.js`。
- `--allow-missing-terms`：见下文“翻译”。

部署认证：wrangler 的 OAuth 登录保存在 `~/.config/.wrangler/config/default.toml`，过期后会在下次部署时用 refresh token 自动续期。
如果续期失败，要么重新 `npx wrangler login`，要么设置 `CLOUDFLARE_API_TOKEN`（权限见 README）。
如果部署报 `Affected path: /node_modules/.cache/wrangler`，先 `mkdir -p node_modules/.cache`。

## 脚本改了哪些文件

| 文件 | 内容 |
| --- | --- |
| `data/reading.json` | 全部阅读数据：累计/今年/本月统计、分类偏好、书架、在读、读完、简介、划线、笔记数 |
| `data/profile.json` | 其中的 `reading` 摘要 |
| `js/play-data.js` | “随机抽一本书”“换一句”用的数据 |
| `images/books/` | 新上架书的封面；不再公开的书，封面会被删掉 |
| `index.html` | `<!-- WEREAD:READING:BEGIN/END -->` 之间的整个读书页，`<!-- WEREAD:HERO:BEGIN/END -->` 之间的首页四个阅读数字；以及首页那句“我从 … 起在微信读书留下记录…”和“数据来源”里的读书一条 |
| `data/i18n.json` | 上面这些带数字/日期的句子的 zh/en/es/ko/ja 五个语种版本 |

标记注释之间的内容完全由脚本生成，不要手改；要改版式就改 `scripts/sync_weread.py` 里对应的函数。
`scripts/build_dist.py` 会再用 `data/reading.json` 生成 `/reading.md`、`/llms.txt` 等；`scripts/build_ai.py` 取最新的 `year_YYYY` / `month_YYYY_MM`，不用改。

## 数据规则

- **隐私**：`secret=1` 的书、私密有声书和「文章收藏」(`mp`) 一律不收录；之前收录过但现在不在公开书架上的书，会从在读、读完、简介、划线、play-data 和封面里一起去掉。
- **正在读**：公开电子书里进度在 1%–99% 的，按最近阅读时间取前 6 本。进度来自 `/book/getprogress`；有读完时间但又翻开的书标“重读”。
- **读完**：公开电子书里 `/book/getprogress` 带 `finishTime` 的，按读完日期倒序。
- **月度块**：自动换成当前月（`month_YYYY_MM`）；年度块用当前年（`year_YYYY`）。跨年时脚本会生成新的年份键和“2027 年”标题，旧年份键不再显示。
- **简介和划线**：`featured_summaries`、`curated_notes` 里的文字保持原样（这些是挑选过的），只刷新每本的笔记数；书不在公开书架上了才会被去掉。想换书/换划线，直接改 `data/reading.json` 里这两项再 `--render-only`。
- **分类偏好条**：取 `/readdata/detail?mode=overall` 里 `preferCategory` 的前 6 个，宽度按完整列表里最长的那个分类归一化（保存在 `stats.overall.prefer_bar_max_sec`）。

## 翻译

- 书名、作者、简介、划线保持中文原文，这是站里一贯的做法。
- **数字/日期句子是模板生成的**（`sentence_defs()`，五种语言一起生成，写入 `data/i18n.json`），不需要人工翻译。模板已用旧数据回放验证过，能逐字节还原当前页面。
- **新的分类名**需要人工补译：脚本发现 `data/reading_terms.json` 里没有的分类（书架分类、偏好分类、偏好时段）会报错退出，并列出缺的词。给每个词补上 `en`、`es`、`ko`、`ja` 四种译文：

  ```json
  "期刊杂志": {"en": "Magazines & Periodicals", "es": "Revistas y publicaciones periódicas", "ko": "잡지·정기간행물", "ja": "雑誌・定期刊行物"}
  ```

  然后重新运行。`--allow-missing-terms` 会放行，缺的词在其他语言页面里就显示中文，只用于应急。
- 首页那句 “…多在夜里读，最常读文学” 对应官方的偏好文案（`偏好阅读文学`、`偏好夜晚阅读`）。如果官方偏好变了，脚本会警告，需要手动改 `scripts/sync_weread.py` 里 `sentence_defs()` 中的首页句子（五种语言）。
- 不要加小红书、微博、抖音、掘金的链接。

## 常见问题

- `getprogress` 偶发 HTTP 499：每次调用会自动重试（最多 4 次），仍失败的少量书当作未知进度；失败太多就退出，稍后重跑即可。
- API 回包里的 `upgrade_info`（skill 有新版）可以忽略，不影响数据。
