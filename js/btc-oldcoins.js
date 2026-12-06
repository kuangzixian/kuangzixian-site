/* BTC 老钱包 dashboard: dormant (5y+/10y+) bitcoin that moves. Self-hosted ECharts + JSON. */
(function () {
  var root = document.documentElement;
  var app = document.getElementById("bocApp");
  if (!app) return;
  var TAB = "btc-oldcoins";
  var started = false;
  var charts = [];

  var L = {
    zh: {
      noscan: "这一天还没扫描", noscanShort: "未扫描",
      d1: "近 24 小时", d7: "近 7 天", d30: "近 30 天", dN: "近 {n} 天", moved10: "10 年以上老币转出", events: "{n} 笔",
      price: "BTC 现价", lastEarly: "最近一次早期矿工苏醒", noEarly: "扫描期内没有", early: "早期矿工",
      daily: "每天有多少老币被转出", dailySub: "按币龄分层，BTC；折线为 BTC 价格（美元）",
      t1: "5–10 年", t2: "10–12 年", t3: "12 年以上", priceLine: "BTC 价格",
      scatter: "每一笔苏醒", scatterSub: "横轴时间，纵轴币龄（年），圆越大金额越大",
      dest: "这些币去了哪", destSub: "10 年以上老币，按 BTC 计",
      top: "最大的苏醒", latest: "最新", biggest: "最大", tenOnly: "10年+", all: "5年+",
      when: "时间", amount: "数量", age: "币龄", funded: "上次动", usd: "当时价值", to: "去向",
      kinds: { exchange: "转入交易所", consolidate: "归集到新地址", "new": "转到新地址", split: "分散转出", self: "找零回原地址", otc: "转给场外交易商" },
      hist: "近年著名的老钱包苏醒", histSub: "新闻报道，点链接看原文", src: "来源",
      years: "{n} 年", yrs: "年", blocks: "该日只扫描了 {n} 个区块（不完整）",
      coverage: "覆盖 {a} – {b}（北京时间），区块 {h1}–{h2}{gaps}", gaps: "，有 {n} 段缺口",
      updated: "更新于 {d}", failed: "数据加载失败，请刷新重试。", none: "暂无记录",
      method: "口径和数据来源", p2pk: "P2PK", coinbase: "挖矿所得", tx: "交易",
      methodText: [
        "<b>老币</b>：一笔交易花掉的输入，如果它上一次被转入是在 5 年以前，就算老币。按 5–10 年、10–12 年、12 年以上分层。",
        "<b>早期矿工</b>：输入是 P2PK 格式（2009–2010 年挖矿的典型格式），或在 100,000 号区块（2010 年底）以前产生。",
        "<b>扫描方法</b>：逐个下载区块原始数据（blockstream.info / mempool.space），只检查总额 ≥ 1 BTC 交易里的非隔离见证输入，再查这些输入的来源交易在哪个区块。2017 年隔离见证之前的币只能这样花，所以 10 年以上老币不会漏，但小于 1 BTC 的交易不计。",
        "<b>去向</b>：输出地址只和公开标签比对：bitinfocharts 富豪榜钱包标签和 WalletExplorer 的钱包聚类名。交易所的新充值地址常常要过几天才被标出，所以「转到新地址」里也可能有交易所。",
        "<b>价格</b>：blockchain.com 每日均价；现价来自 mempool.space。美元价值 = 数量 × 当天均价。",
        "时间都是北京时间（UTC+8）。转出不等于卖出：多数老币苏醒是换到更安全的新地址。"
      ]
    },
    en: {
      noscan: "Not scanned yet", noscanShort: "not scanned",
      d1: "Last 24h", d7: "Last 7 days", d30: "Last 30 days", dN: "Last {n} days", moved10: "10y+ coins moved", events: "{n} txs",
      price: "BTC price", lastEarly: "Latest early-miner wakeup", noEarly: "None in range", early: "Early miner",
      daily: "Old coins moved per day", dailySub: "Stacked by coin age, BTC; line = BTC price (USD)",
      t1: "5–10 y", t2: "10–12 y", t3: "12 y+", priceLine: "BTC price",
      scatter: "Every wakeup", scatterSub: "x = time, y = coin age (years), bubble = BTC",
      dest: "Where the coins went", destSub: "10y+ coins, by BTC",
      top: "Biggest wakeups", latest: "Latest", biggest: "Biggest", tenOnly: "10y+", all: "5y+",
      when: "Time", amount: "Amount", age: "Age", funded: "Last moved", usd: "Value then", to: "To",
      kinds: { exchange: "To exchange", consolidate: "Consolidated", "new": "New address", split: "Split out", self: "Back to same address", otc: "To OTC desk" },
      hist: "Famous wakeups in recent years", histSub: "From news reports; links go to the article", src: "Sources",
      years: "{n} y", yrs: "y", blocks: "Only {n} blocks scanned this day (partial)",
      coverage: "Covers {a} – {b} (UTC+8), blocks {h1}–{h2}{gaps}", gaps: ", {n} gaps",
      updated: "Updated {d}", failed: "Could not load the data. Please refresh.", none: "Nothing yet",
      method: "Method and sources", p2pk: "P2PK", coinbase: "mined", tx: "tx",
      methodText: [
        "<b>Old coins</b>: a spent input whose funding output was created 5+ years before the spending block. Tiers: 5–10, 10–12 and 12+ years.",
        "<b>Early miner</b>: a P2PK input (the typical 2009–2010 mining format) or one created before block 100,000 (end of 2010).",
        "<b>Scan</b>: every block is downloaded raw (blockstream.info / mempool.space). Non-SegWit inputs of transactions moving ≥ 1 BTC are checked against the block of their funding tx. Pre-2017 coins can only be spent this way, so no 10y+ coin is missed, but transactions under 1 BTC are not counted.",
        "<b>Destination</b>: outputs are matched only against public labels: bitinfocharts rich-list wallet tags and WalletExplorer cluster names. Fresh exchange deposit addresses are often labeled days later, so “new address” may include exchanges.",
        "<b>Price</b>: blockchain.com daily average; current price from mempool.space. USD value = amount × that day's average.",
        "Times are UTC+8. Moving is not selling: most wakeups are moves to newer, safer addresses."
      ]
    },
    es: {
      noscan: "Aún sin escanear", noscanShort: "sin escanear",
      d1: "Últimas 24 h", d7: "Últimos 7 días", d30: "Últimos 30 días", dN: "Últimos {n} días", moved10: "Monedas de 10+ años movidas", events: "{n} tx",
      price: "Precio de BTC", lastEarly: "Último minero temprano despierto", noEarly: "Ninguno en el periodo", early: "Minero temprano",
      daily: "Monedas antiguas movidas por día", dailySub: "Apiladas por antigüedad, BTC; línea = precio de BTC (USD)",
      t1: "5–10 años", t2: "10–12 años", t3: "12+ años", priceLine: "Precio BTC",
      scatter: "Cada despertar", scatterSub: "x = fecha, y = antigüedad (años), burbuja = BTC",
      dest: "Adónde fueron", destSub: "Monedas de 10+ años, en BTC",
      top: "Mayores despertares", latest: "Recientes", biggest: "Mayores", tenOnly: "10+ años", all: "5+ años",
      when: "Fecha", amount: "Cantidad", age: "Antig.", funded: "Último mov.", usd: "Valor", to: "Destino",
      kinds: { exchange: "A exchange", consolidate: "Consolidado", "new": "Dirección nueva", split: "Repartido", self: "Vuelta a la misma", otc: "A mesa OTC" },
      hist: "Despertares famosos recientes", histSub: "Según la prensa; los enlaces llevan al artículo", src: "Fuentes",
      years: "{n} años", yrs: "a", blocks: "Solo {n} bloques escaneados ese día (parcial)",
      coverage: "Cubre {a} – {b} (UTC+8), bloques {h1}–{h2}{gaps}", gaps: ", {n} huecos",
      updated: "Actualizado {d}", failed: "No se pudieron cargar los datos. Recarga la página.", none: "Nada todavía",
      method: "Método y fuentes", p2pk: "P2PK", coinbase: "minado", tx: "tx",
      methodText: [
        "<b>Monedas antiguas</b>: una entrada gastada cuya salida de origen se creó 5+ años antes del bloque que la gasta. Niveles: 5–10, 10–12 y 12+ años.",
        "<b>Minero temprano</b>: una entrada P2PK (el formato típico de minería de 2009–2010) o creada antes del bloque 100.000 (fin de 2010).",
        "<b>Escaneo</b>: se descarga cada bloque en bruto (blockstream.info / mempool.space). Se comprueban las entradas no SegWit de transacciones de ≥ 1 BTC contra el bloque de su transacción de origen. Las monedas anteriores a 2017 solo pueden gastarse así, por lo que no se pierde ninguna de 10+ años, pero no se cuentan transacciones de menos de 1 BTC.",
        "<b>Destino</b>: solo se cruzan las salidas con etiquetas públicas: etiquetas de carteras del ranking de bitinfocharts y nombres de clústeres de WalletExplorer. Las direcciones de depósito nuevas suelen etiquetarse días después, así que «dirección nueva» puede incluir exchanges.",
        "<b>Precio</b>: media diaria de blockchain.com; precio actual de mempool.space. Valor en USD = cantidad × media de ese día.",
        "Horas en UTC+8. Mover no es vender: la mayoría de los despertares son traslados a direcciones nuevas y más seguras."
      ]
    },
    ko: {
      noscan: "아직 스캔 안 됨", noscanShort: "미스캔",
      d1: "최근 24시간", d7: "최근 7일", d30: "최근 30일", dN: "최근 {n}일", moved10: "10년 이상 코인 이동", events: "{n}건",
      price: "BTC 현재가", lastEarly: "최근 초기 채굴자 깨어남", noEarly: "기간 내 없음", early: "초기 채굴자",
      daily: "하루에 이동한 오래된 코인", dailySub: "코인 연령별 누적, BTC; 선 = BTC 가격(달러)",
      t1: "5–10년", t2: "10–12년", t3: "12년 이상", priceLine: "BTC 가격",
      scatter: "모든 깨어남", scatterSub: "가로 = 시간, 세로 = 코인 연령(년), 원 크기 = BTC",
      dest: "코인이 간 곳", destSub: "10년 이상 코인, BTC 기준",
      top: "가장 큰 깨어남", latest: "최신", biggest: "최대", tenOnly: "10년+", all: "5년+",
      when: "시간", amount: "수량", age: "연령", funded: "마지막 이동", usd: "당시 가치", to: "목적지",
      kinds: { exchange: "거래소로", consolidate: "새 주소로 통합", "new": "새 주소로", split: "분산 전송", self: "같은 주소로 잔돈", otc: "장외 거래 데스크로" },
      hist: "최근 몇 년의 유명한 깨어남", histSub: "언론 보도 기준, 링크는 원문 기사", src: "출처",
      years: "{n}년", yrs: "년", blocks: "이날은 블록 {n}개만 스캔(불완전)",
      coverage: "범위 {a} – {b} (UTC+8), 블록 {h1}–{h2}{gaps}", gaps: ", 공백 {n}곳",
      updated: "{d} 업데이트", failed: "데이터를 불러오지 못했습니다. 새로고침해 주세요.", none: "아직 없음",
      method: "방법과 데이터 출처", p2pk: "P2PK", coinbase: "채굴", tx: "거래",
      methodText: [
        "<b>오래된 코인</b>: 사용된 입력의 출처 출력이 사용 블록보다 5년 이상 전에 만들어진 경우. 5–10년, 10–12년, 12년 이상으로 나눕니다.",
        "<b>초기 채굴자</b>: P2PK 입력(2009–2010년 채굴의 전형적 형식)이거나 100,000번 블록(2010년 말) 이전에 생성된 입력.",
        "<b>스캔</b>: 모든 블록을 원본으로 내려받아(blockstream.info / mempool.space) 1 BTC 이상 거래의 비 SegWit 입력을 출처 거래의 블록과 대조합니다. 2017년 이전 코인은 이렇게만 쓸 수 있어 10년 이상 코인은 빠지지 않지만, 1 BTC 미만 거래는 세지 않습니다.",
        "<b>목적지</b>: 공개 라벨과만 대조합니다: bitinfocharts 부자 순위 지갑 태그와 WalletExplorer 클러스터 이름. 거래소의 새 입금 주소는 며칠 뒤에야 표시되는 경우가 많아 ‘새 주소’에 거래소가 섞여 있을 수 있습니다.",
        "<b>가격</b>: blockchain.com 일평균, 현재가는 mempool.space. 달러 가치 = 수량 × 그날 평균가.",
        "시간은 UTC+8입니다. 이동은 매도가 아닙니다: 대부분은 더 안전한 새 주소로 옮기는 것입니다."
      ]
    },
    ja: {
      noscan: "まだスキャンしていません", noscanShort: "未スキャン",
      d1: "直近 24 時間", d7: "直近 7 日", d30: "直近 30 日", dN: "直近 {n} 日", moved10: "10 年超のコインの移動", events: "{n} 件",
      price: "BTC 現在価格", lastEarly: "直近の初期マイナーの目覚め", noEarly: "期間内なし", early: "初期マイナー",
      daily: "1 日に動いた古いコイン", dailySub: "コイン年齢別の積み上げ、BTC。線は BTC 価格（ドル）",
      t1: "5–10 年", t2: "10–12 年", t3: "12 年超", priceLine: "BTC 価格",
      scatter: "目覚めた一件一件", scatterSub: "横 = 時刻、縦 = コイン年齢（年）、円の大きさ = BTC",
      dest: "コインの行き先", destSub: "10 年超のコイン、BTC ベース",
      top: "大きな目覚め", latest: "新着", biggest: "最大", tenOnly: "10年超", all: "5年超",
      when: "時刻", amount: "数量", age: "年齢", funded: "前回の移動", usd: "当時の価値", to: "行き先",
      kinds: { exchange: "取引所へ", consolidate: "新アドレスへ集約", "new": "新アドレスへ", split: "分散送金", self: "同じアドレスへおつり", otc: "OTC デスクへ" },
      hist: "近年の有名な目覚め", histSub: "報道ベース。リンクは元記事", src: "出典",
      years: "{n} 年", yrs: "年", blocks: "この日は {n} ブロックのみスキャン（不完全）",
      coverage: "対象 {a} – {b}（UTC+8）、ブロック {h1}–{h2}{gaps}", gaps: "、欠落 {n} か所",
      updated: "{d} 更新", failed: "データを読み込めませんでした。再読み込みしてください。", none: "まだありません",
      method: "方法とデータ出典", p2pk: "P2PK", coinbase: "採掘", tx: "取引",
      methodText: [
        "<b>古いコイン</b>：使われた入力の元の出力が、使ったブロックより 5 年以上前に作られたもの。5–10 年、10–12 年、12 年超に分けます。",
        "<b>初期マイナー</b>：P2PK 入力（2009–2010 年の採掘で典型的な形式）、またはブロック 100,000（2010 年末）より前に作られた入力。",
        "<b>スキャン</b>：全ブロックを生データで取得し（blockstream.info / mempool.space）、合計 1 BTC 以上の取引の非 SegWit 入力について元の取引のブロックを調べます。2017 年以前のコインはこの方法でしか使えないので 10 年超のコインは漏れませんが、1 BTC 未満の取引は数えません。",
        "<b>行き先</b>：公開ラベルとだけ照合します：bitinfocharts 長者番付のウォレットタグと WalletExplorer のクラスター名。取引所の新しい入金アドレスは数日後にラベルが付くことが多く、「新アドレス」に取引所が含まれる場合があります。",
        "<b>価格</b>：blockchain.com の日次平均、現在価格は mempool.space。ドル価値 = 数量 × その日の平均価格。",
        "時刻は UTC+8。移動は売却ではありません。多くは新しく安全なアドレスへの移し替えです。"
      ]
    }
  };
  var TIER_COLORS = ["#f3c969", "#f08a3c", "#d4382c"];
  var KIND_COLORS = { exchange: "#d4382c", consolidate: "#4a7fd4", "new": "#3fb6a8", split: "#8e6fd8", self: "#9aa5b1", otc: "#a3261c" };
  var GOLD = "#e0a800";

  function loc() {
    var I = window.KUANG_I18N || {};
    var l = I.locale || (root.getAttribute("lang") || "zh").slice(0, 2);
    return L[l] ? l : "zh";
  }
  function t(key, vars) {
    var s = (L[loc()] || L.zh)[key];
    if (s == null) s = L.zh[key];
    if (s == null) s = key;
    if (vars) Object.keys(vars).forEach(function (k) { s = String(s).replace("{" + k + "}", vars[k]); });
    return s;
  }
  function kindName(k) { return (t("kinds") || {})[k] || k; }
  function nf(v, d) {
    return new Intl.NumberFormat(loc() === "es" ? "es-ES" : "en-US", { maximumFractionDigits: d == null ? 2 : d, minimumFractionDigits: 0 }).format(v);
  }
  function f1(v) { return new Intl.NumberFormat(loc() === "es" ? "es-ES" : "en-US", { minimumFractionDigits: 1, maximumFractionDigits: 1 }).format(v); }
  function btc(v) {
    var a = Math.abs(v);
    return nf(v, a >= 1000 ? 0 : a >= 10 ? 1 : 2) + " BTC";
  }
  function usd(v) {
    if (v == null) return "–";
    var l = loc(), a = Math.abs(v);
    if (l === "zh" || l === "ja") {
      if (a >= 1e8) return nf(v / 1e8, 2) + (l === "zh" ? " 亿美元" : " 億ドル");
      if (a >= 1e4) return nf(v / 1e4, a >= 1e6 ? 0 : 1) + (l === "zh" ? " 万美元" : " 万ドル");
      return "$" + nf(v, 0);
    }
    if (l === "ko") {
      if (a >= 1e8) return nf(v / 1e8, 2) + "억 달러";
      if (a >= 1e4) return nf(v / 1e4, a >= 1e6 ? 0 : 1) + "만 달러";
      return "$" + nf(v, 0);
    }
    if (a >= 1e9) return "$" + nf(v / 1e9, 2) + (l === "es" ? " mil M" : "B");
    if (a >= 1e6) return "$" + nf(v / 1e6, 1) + "M";
    if (a >= 1e3) return "$" + nf(v / 1e3, 0) + "K";
    return "$" + nf(v, 0);
  }
  function bj(ts) { // unix seconds -> Date shifted to UTC+8 fields
    return new Date((ts + 8 * 3600) * 1000);
  }
  function pad(n) { return (n < 10 ? "0" : "") + n; }
  function fmtTime(ts, withYear) {
    var d = bj(ts);
    var s = pad(d.getUTCMonth() + 1) + "/" + pad(d.getUTCDate()) + " " + pad(d.getUTCHours()) + ":" + pad(d.getUTCMinutes());
    return withYear ? d.getUTCFullYear() + "/" + s : s;
  }
  function fmtDate(ts) { var d = bj(ts); return d.getUTCFullYear() + "-" + pad(d.getUTCMonth() + 1) + "-" + pad(d.getUTCDate()); }
  function el(tag, cls, html) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (html != null) e.innerHTML = html;
    return e;
  }
  function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); }
  function cssVar(name, fb) { var v = getComputedStyle(root).getPropertyValue(name); return (v && v.trim()) || fb; }
  function txLink(txid, text) {
    return '<a href="https://mempool.space/tx/' + esc(txid) + '" target="_blank" rel="noopener noreferrer" class="boc-tx">' + esc(text || txid.slice(0, 8) + "…") + "</a>";
  }
  function loadScript(src) {
    return new Promise(function (res, rej) {
      if (window.echarts) return res();
      var s = document.createElement("script");
      s.src = src; s.async = true;
      s.onload = function () { res(); };
      s.onerror = function () { rej(new Error("load " + src)); };
      document.head.appendChild(s);
    });
  }
  function getJSON(url) {
    return fetch(url, { cache: "no-cache" }).then(function (r) {
      if (!r.ok) throw new Error(url + " " + r.status);
      return r.json();
    });
  }
  function start() {
    if (started) return;
    started = true;
    Promise.all([
      loadScript("/js/vendor/echarts.min.js"),
      getJSON("/data/btc-oldcoins/oldcoins.json"),
      getJSON("/data/btc-oldcoins/notable.json")
    ]).then(function (r) { render(r[1], r[2]); })
      .catch(function (e) {
        started = false;
        app.innerHTML = '<p class="boc-loading">' + esc(t("failed")) + "</p>";
        if (window.console) console.error(e);
      });
  }
  function baseOpt() {
    var ink = cssVar("--ink", "#1d2a38"), muted = cssVar("--muted", "#5a6b7a");
    return {
      textStyle: { color: ink, fontFamily: '"PingFang SC","Microsoft YaHei",system-ui,sans-serif' },
      grid: { left: 8, right: 12, top: 36, bottom: 8, containLabel: true },
      tooltip: { trigger: "axis", confine: true, backgroundColor: "rgba(255,255,255,0.96)", textStyle: { color: "#1d2a38", fontSize: 12 } },
      legend: { top: 0, textStyle: { color: muted, fontSize: 11 }, itemWidth: 12, itemHeight: 8, type: "scroll" },
      _muted: muted, _line: cssVar("--qz-line", "#9bc4e8")
    };
  }
  function mount(container, cls) {
    var div = el("div", "boc-chart" + (cls ? " " + cls : ""));
    container.appendChild(div);
    var c = window.echarts.init(div, null, { renderer: "canvas" });
    charts.push(c);
    return c;
  }
  function card(title, sub, extra) {
    var c = el("section", "card boc-card");
    var h = el("div", "boc-card-head");
    var tt = el("div", "boc-titles");
    tt.appendChild(el("h3", "boc-h3", esc(title)));
    if (sub) tt.appendChild(el("p", "boc-sub", esc(sub)));
    h.appendChild(tt);
    if (extra) h.appendChild(extra);
    c.appendChild(h);
    return c;
  }
  function seg(options, onPick, initial) {
    var s = el("div", "boc-seg");
    options.forEach(function (o) {
      var b = el("button", "boc-seg-btn" + (o[0] === initial ? " is-on" : ""), esc(o[1]));
      b.type = "button";
      b.addEventListener("click", function () {
        s.querySelectorAll("button").forEach(function (x) { x.classList.remove("is-on"); });
        b.classList.add("is-on");
        onPick(o[0]);
      });
      s.appendChild(b);
    });
    return s;
  }
  function ten(e) { return (e.tiers[1] || 0) + (e.tiers[2] || 0); }

  function render(D, N) {
    app.innerHTML = "";
    var ev = (D.events || []).slice().sort(function (a, b) { return a.t - b.t; });
    var ranges = D.ranges || [];
    var scanned = Object.keys(D.daily || {}).sort();
    var days = [];
    if (scanned.length) {
      for (var dd = new Date(scanned[0] + "T00:00:00Z"), endD = new Date(scanned[scanned.length - 1] + "T00:00:00Z"); dd <= endD; dd = new Date(+dd + 86400000)) {
        days.push(dd.toISOString().slice(0, 10));
      }
    }
    var now = D.updated || Math.floor(Date.now() / 1000);
    var firstT = ev.length ? ev[0].t : now;
    var covDays = scanned.length;
    var sumSince = function (secs) {
      var s = 0, n = 0;
      ev.forEach(function (e) { if (e.t >= now - secs && ten(e) > 0) { s += ten(e); n++; } });
      return [s, n];
    };

    // early-miner banner
    var early = ev.filter(function (e) { return e.early; });
    var le = early.length ? early[early.length - 1] : null;
    if (le) {
      var recent = early.filter(function (e) { return e.t >= now - 7 * 86400; });
      var recentBtc = recent.reduce(function (s, e) { return s + e.btc; }, 0);
      var b = el("section", "card boc-alert");
      b.innerHTML = '<span class="boc-alert-tag">' + esc(t("early")) + '</span><div class="boc-alert-body"><strong>' + esc(t("lastEarly")) + "</strong>" +
        "<span>" + esc(fmtTime(le.t)) + " · " + esc(btc(le.btc)) + " · " + esc(t("funded")) + " " + le.fy + " (#" + nf(le.fh, 0) + ")" +
        (le.p2pk ? " · " + t("p2pk") : "") + " → " + esc(kindName(le.kind)) + " · " + txLink(le.txid) + "</span>" +
        (recent.length > 1 ? '<span class="boc-alert-sum">' + esc(t("d7")) + ": " + esc(t("events", { n: recent.length })) + " · " + esc(btc(recentBtc)) + "</span>" : "") +
        "</div>";
      app.appendChild(b);
    }

    // KPIs
    var kpis = el("div", "boc-kpis");
    var spans = [[t("d1"), 86400], [t("d7"), 7 * 86400], [covDays >= 30 ? t("d30") : t("dN", { n: covDays }), 30 * 86400]];
    spans.forEach(function (k) {
      var r = sumSince(k[1]);
      var c = el("div", "card boc-kpi");
      c.appendChild(el("span", "boc-kpi-label", esc(k[0]) + " · " + esc(t("moved10"))));
      c.appendChild(el("strong", "boc-kpi-val", esc(btc(r[0]))));
      c.appendChild(el("span", "boc-kpi-sub", esc(t("events", { n: r[1] }))));
      kpis.appendChild(c);
    });
    var pc = el("div", "card boc-kpi boc-kpi-price");
    pc.appendChild(el("span", "boc-kpi-label", esc(t("price"))));
    pc.appendChild(el("strong", "boc-kpi-val", D.price_now ? "$" + esc(nf(D.price_now.usd, 0)) : "–"));
    pc.appendChild(el("span", "boc-kpi-sub", D.price_now ? esc(fmtTime(D.price_now.time)) + " · mempool.space" : ""));
    kpis.appendChild(pc);
    app.appendChild(kpis);

    // Daily stacked bars + price
    var c1 = card(t("daily"), t("dailySub"));
    app.appendChild(c1);
    var ch1 = mount(c1, "boc-chart-lg");
    var o = baseOpt();
    var prices = days.map(function (d) {
      var p = (D.prices || {})[d];
      if (p == null) { // prices keyed by UTC date; fall back to previous days
        var dt = new Date(d + "T00:00:00Z");
        for (var k = 1; k < 4 && p == null; k++) { p = D.prices[new Date(dt - k * 86400000).toISOString().slice(0, 10)]; }
      }
      return p == null ? null : Math.round(p);
    });
    if (D.price_now && days.length) prices[prices.length - 1] = prices[prices.length - 1] || D.price_now.usd;
    o.legend.data = [t("t1"), t("t2"), t("t3"), t("priceLine")];
    o.legend.top = null; o.legend.bottom = 0;
    o.grid = { left: 8, right: 12, top: 28, bottom: 30, containLabel: true };
    o.xAxis = { type: "category", data: days.map(function (d) { return d.slice(5).replace("-", "/"); }), axisLabel: { color: o._muted, fontSize: 11 }, axisLine: { lineStyle: { color: o._line } } };
    o.yAxis = [
      { type: "value", name: "BTC", nameTextStyle: { color: o._muted, fontSize: 11 }, axisLabel: { color: o._muted, fontSize: 11 }, splitLine: { lineStyle: { color: o._line, opacity: 0.35 } } },
      { type: "value", name: "USD", min: function (v) { return Math.floor(v.min * 0.8 / 5000) * 5000; }, max: function (v) { return Math.ceil(v.max * 1.03 / 5000) * 5000; }, nameTextStyle: { color: o._muted, fontSize: 11 }, axisLabel: { color: o._muted, fontSize: 11, formatter: function (v) { return (v / 1000).toFixed(0) + "k"; } }, splitLine: { show: false } }
    ];
    o.tooltip.formatter = function (ps) {
      var i = ps[0].dataIndex, d = D.daily[days[i]];
      var h = "<b>" + days[i] + "</b>";
      ps.forEach(function (p) {
        if (p.value == null) return;
        h += "<br>" + p.marker + esc(p.seriesName) + ": " + (p.seriesIndex === 3 ? "$" + nf(p.value, 0) : esc(btc(p.value)));
      });
      if (!d) h += '<br><span style="color:#b26b00">' + esc(t("noscan")) + "</span>";
      else if (d.blocks < 120) h += '<br><span style="color:#b26b00">' + esc(t("blocks", { n: d.blocks })) + "</span>";
      return h;
    };
    var tierSeries = [0, 1, 2].map(function (k) {
      return {
        name: t(["t1", "t2", "t3"][k]), type: "bar", stack: "a", barMaxWidth: 26,
        itemStyle: { color: TIER_COLORS[k], borderRadius: k === 2 ? [3, 3, 0, 0] : 0 },
        data: days.map(function (d) { var x = D.daily[d]; return x ? Math.round(x.t[k] * 100) / 100 : null; })
      };
    });
    var gapsArea = [], gs = null;
    days.forEach(function (d, i) {
      if (!D.daily[d]) { if (gs == null) gs = i; }
      else if (gs != null) { gapsArea.push([{ xAxis: gs }, { xAxis: i - 1 }]); gs = null; }
    });
    if (gapsArea.length) tierSeries[0].markArea = { silent: true, itemStyle: { color: "rgba(140,150,160,0.13)" }, label: { color: o._muted, fontSize: 10, position: "insideTop" },
      data: gapsArea.map(function (g) { g[0].name = t("noscanShort"); return g; }) };
    tierSeries.push({ name: t("priceLine"), type: "line", yAxisIndex: 1, smooth: false, connectNulls: true, symbol: "circle", symbolSize: 4, lineStyle: { width: 2, color: "#2c3e50" }, itemStyle: { color: "#2c3e50" }, data: prices });
    o.series = tierSeries;
    if (days.length > 45) o.dataZoom = [{ type: "inside", start: 100 - 45 / days.length * 100, end: 100 }];
    ch1.setOption(o);

    // row: scatter + destination donut
    var row = el("div", "boc-row");
    app.appendChild(row);
    var c2 = card(t("scatter"), t("scatterSub"));
    row.appendChild(c2);
    var ch2 = mount(c2, "boc-chart-md");
    var o2 = baseOpt();
    var maxBtc = Math.max.apply(null, ev.map(function (e) { return e.btc; }).concat([1]));
    var kinds = ["exchange", "consolidate", "new", "split", "self"];
    o2.legend.data = kinds.map(kindName);
    o2.tooltip = { trigger: "item", confine: true, backgroundColor: "rgba(255,255,255,0.96)", textStyle: { color: "#1d2a38", fontSize: 12 },
      formatter: function (p) {
        var e = p.data.e;
        return "<b>" + esc(btc(e.btc)) + "</b> · " + esc(t("years", { n: f1(e.age) })) + "<br>" + esc(fmtTime(e.t)) + " · " + esc(t("funded")) + " " + e.fy +
          (e.early ? ' · <b style="color:' + GOLD + '">' + esc(t("early")) + "</b>" : "") + "<br>" + esc(kindName(e.kind)) + (e.usd ? " · " + esc(usd(e.usd)) : "");
      } };
    o2.grid = { left: 8, right: 16, top: 28, bottom: 34, containLabel: true };
    o2.legend.top = null; o2.legend.bottom = 0;
    o2.xAxis = { type: "time", minInterval: 86400000, axisLabel: { color: o2._muted, fontSize: 11, hideOverlap: true, formatter: function (v) { var d = bj(v / 1000); return pad(d.getUTCMonth() + 1) + "/" + pad(d.getUTCDate()); } }, axisLine: { lineStyle: { color: o2._line } }, splitLine: { show: false } };
    o2.yAxis = { type: "value", name: t("yrs"), min: 5, max: function (v) { return Math.max(18, Math.ceil(v.max)); }, nameTextStyle: { color: o2._muted, fontSize: 11 }, axisLabel: { color: o2._muted, fontSize: 11 }, splitLine: { lineStyle: { color: o2._line, opacity: 0.35 } } };
    o2.series = kinds.map(function (k) {
      return {
        name: kindName(k), type: "scatter",
        itemStyle: { color: KIND_COLORS[k], opacity: 0.72, borderColor: "#fff", borderWidth: 0.5 },
        symbolSize: function (v) { return 5 + 34 * Math.sqrt(v[2] / maxBtc); },
        data: ev.filter(function (e) { return e.kind === k; }).map(function (e) {
          return { value: [e.t * 1000, e.age, e.btc], e: e, itemStyle: e.early ? { borderColor: GOLD, borderWidth: 2 } : undefined };
        })
      };
    });
    o2.series.push({ type: "line", markLine: { silent: true, symbol: "none", label: { color: o2._muted, fontSize: 10, formatter: "10y" }, lineStyle: { color: "#d4382c", type: "dashed", opacity: 0.5 }, data: [{ yAxis: 10 }] }, data: [] });
    ch2.setOption(o2);

    var c3 = card(t("dest"), t("destSub"));
    row.appendChild(c3);
    var ch3 = mount(c3, "boc-chart-md");
    var byKind = {};
    ev.forEach(function (e) { var v = ten(e); if (v > 0) byKind[e.kind] = (byKind[e.kind] || 0) + v; });
    var o3 = baseOpt();
    o3.tooltip = { trigger: "item", confine: true, formatter: function (p) { return esc(p.name) + "<br><b>" + esc(btc(p.value)) + "</b> (" + p.percent + "%)"; } };
    o3.legend = { bottom: 0, textStyle: { color: o3._muted, fontSize: 11 }, itemWidth: 10, itemHeight: 8, type: "scroll" };
    var tot10 = Object.keys(byKind).reduce(function (s, k) { return s + byKind[k]; }, 0);
    o3.title = { text: btc(tot10), subtext: t("moved10"), left: "center", top: "37%", textStyle: { fontSize: 15, fontWeight: 800, color: cssVar("--ink", "#1d2a38") }, subtextStyle: { fontSize: 11, color: o3._muted } };
    o3.series = [{
      type: "pie", radius: ["48%", "72%"], center: ["50%", "45%"], avoidLabelOverlap: true,
      label: { show: true, position: "inside", color: "#fff", fontWeight: 700, formatter: function (p) { return p.percent >= 6 ? p.percent.toFixed(0) + "%" : ""; }, fontSize: 11 },
      labelLine: { show: false },
      itemStyle: { borderColor: "#fff", borderWidth: 2 },
      data: kinds.filter(function (k) { return byKind[k]; }).map(function (k) { return { name: kindName(k), value: Math.round(byKind[k] * 100) / 100, itemStyle: { color: KIND_COLORS[k] } }; })
    }];
    ch3.setOption(o3);

    // Table: biggest / latest, 10y+ / 5y+
    var mode = { sort: "big", ten: true };
    var controls = el("div", "boc-controls");
    controls.appendChild(seg([["big", t("biggest")], ["new", t("latest")]], function (v) { mode.sort = v; drawTable(); }, "big"));
    controls.appendChild(seg([["ten", t("tenOnly")], ["all", t("all")]], function (v) { mode.ten = v === "ten"; drawTable(); }, "ten"));
    var c4 = card(t("top"), null, controls);
    var tw = el("div", "boc-table-wrap");
    c4.appendChild(tw);
    app.appendChild(c4);
    function destCell(e) {
      var lab = null;
      (e.outs || []).some(function (o) { if (o[2] && o[2][0]) { lab = o[2][0]; return true; } return false; });
      var k = '<span class="boc-kind" style="--k:' + KIND_COLORS[e.kind] + '">' + esc(kindName(e.kind)) + "</span>";
      if (e.ex && e.ex.length) k += ' <span class="boc-lab">' + esc(e.ex.join(", ")) + "</span>";
      else if (lab) k += ' <span class="boc-lab">' + esc(lab) + "</span>";
      return k;
    }
    function drawTable() {
      var rows = ev.filter(function (e) { return mode.ten ? ten(e) > 0 : true; });
      rows = rows.slice().sort(mode.sort === "big" ? function (a, b) { return b.btc - a.btc; } : function (a, b) { return b.t - a.t; }).slice(0, 15);
      if (!rows.length) { tw.innerHTML = '<p class="boc-loading">' + esc(t("none")) + "</p>"; return; }
      var maxb = Math.max.apply(null, rows.map(function (e) { return e.btc; }));
      var h = '<table class="boc-table"><thead><tr><th>' + esc(t("when")) + '</th><th class="num">' + esc(t("amount")) + '</th><th class="num">' + esc(t("age")) +
        '</th><th class="num col-f">' + esc(t("funded")) + '</th><th class="num col-u">' + esc(t("usd")) + "</th><th>" + esc(t("to")) + "</th></tr></thead><tbody>";
      rows.forEach(function (e) {
        var w = Math.round(e.btc / maxb * 100);
        h += "<tr" + (e.early ? ' class="is-early"' : "") + "><td>" + txLink(e.txid, fmtTime(e.t)) + (e.early ? ' <span class="boc-early" title="' + esc(t("early")) + '">⛏</span>' : "") +
          '</td><td class="num boc-amt"><span class="boc-bar" style="width:' + w + '%"></span><span class="boc-amt-t">' + esc(nf(e.btc, e.btc >= 100 ? 0 : 2)) + "</span></td>" +
          '<td class="num">' + esc(f1(e.age)) + '</td><td class="num col-f">' + e.fy + '</td><td class="num col-u">' + esc(usd(e.usd)) + "</td><td>" + destCell(e) + "</td></tr>";
      });
      tw.innerHTML = h + "</tbody></table>";
    }
    drawTable();

    // Notable history
    var NE = (N && N.events) || [];
    if (NE.length) {
      var c5 = card(t("hist"), t("histSub"));
      app.appendChild(c5);
      var ch5 = mount(c5, "boc-chart-sm");
      var o5 = baseOpt();
      o5.grid = { left: 8, right: 16, top: 16, bottom: 8, containLabel: true };
      o5.tooltip = { trigger: "item", confine: true, formatter: function (p) { var e = p.data.e; return "<b>" + esc(e.date) + "</b> · " + esc(btc(e.btc)) + "<br>" + esc(t("funded")) + " " + esc(e.funded); } };
      var lastN = NE.reduce(function (m, e) { return e.date > m ? e.date : m; }, "");
      o5.xAxis = { type: "time", max: new Date(+new Date(lastN + "T00:00:00Z") + 40 * 86400000).toISOString().slice(0, 10), axisLabel: { color: o5._muted, fontSize: 11, hideOverlap: true }, axisLine: { lineStyle: { color: o5._line } }, splitLine: { show: false } };
      o5.yAxis = { type: "log", name: "BTC", min: 10, nameTextStyle: { color: o5._muted, fontSize: 11 }, axisLabel: { color: o5._muted, fontSize: 11 }, splitLine: { lineStyle: { color: o5._line, opacity: 0.35 } } };
      o5.series = [{
        type: "scatter",
        symbolSize: function (v) { return 10 + 6 * Math.log10(v[1]); },
        label: { show: true, position: "right", fontSize: 10, color: o5._muted, formatter: function (p) { return nf(p.data.e.btc, 0); } },
        data: NE.map(function (e) { return { value: [e.date, e.btc], e: e, itemStyle: { color: KIND_COLORS[e.kind] || "#888", borderColor: e.early ? GOLD : "#fff", borderWidth: e.early ? 2 : 1 } }; })
      }];
      ch5.setOption(o5);
      var ul = el("ol", "boc-hist");
      NE.forEach(function (e) {
        var li = el("li");
        var txt = (e.t && (e.t[loc()] || e.t.en)) || "";
        li.innerHTML = '<span class="boc-hist-d">' + esc(e.date + (e.end ? " – " + e.end.slice(5) : "")) + '</span><span class="boc-hist-b">' + esc(btc(e.btc)) +
          '</span> <span class="boc-kind" style="--k:' + (KIND_COLORS[e.kind] || "#888") + '">' + esc(kindName(e.kind)) + "</span>" + (e.early ? ' <span class="boc-early">⛏</span>' : "") +
          '<p>' + esc(txt) + '</p><p class="boc-hist-s">' + esc(t("src")) + ": " + e.sources.map(function (s) {
            return '<a href="' + esc(s.url) + '" target="_blank" rel="noopener noreferrer">' + esc(s.name) + "</a>";
          }).join(" · ") + "</p>";
        ul.appendChild(li);
      });
      c5.appendChild(ul);
    }

    // Method + coverage
    var det = el("details", "card boc-method");
    var lo = ranges.length ? ranges[0][0] : 0, hi = ranges.length ? ranges[ranges.length - 1][1] : 0;
    var covTxt = t("coverage", { a: days[0] || "–", b: days[days.length - 1] || "–", h1: nf(lo, 0), h2: nf(hi, 0), gaps: ranges.length > 1 ? t("gaps", { n: ranges.length - 1 }) : "" });
    det.innerHTML = "<summary>" + esc(t("method")) + "</summary><ul>" + t("methodText").map(function (x) { return "<li>" + x + "</li>"; }).join("") + "</ul>";
    app.appendChild(det);
    app.appendChild(el("p", "boc-foot", esc(covTxt) + " · " + esc(t("updated", { d: fmtTime(D.updated, true) }))));

    setTimeout(resize, 50);
  }

  function resize() { charts.forEach(function (c) { try { c.resize(); } catch (e) {} }); }
  window.addEventListener("resize", function () { clearTimeout(resize._t); resize._t = setTimeout(resize, 120); });
  if (window.ResizeObserver) {
    var lastW = 0;
    new ResizeObserver(function (ents) {
      var w = Math.round(ents[0].contentRect.width);
      if (w && w !== lastW) { lastW = w; clearTimeout(resize._t); resize._t = setTimeout(resize, 60); }
    }).observe(app);
  }
  function check() {
    if (root.getAttribute("data-tab") === TAB) { start(); setTimeout(resize, 60); }
  }
  window.addEventListener("qzone:tabchange", function (e) {
    if (e.detail && e.detail.tab === TAB) { start(); setTimeout(resize, 60); }
  });
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", check); else check();
})();
