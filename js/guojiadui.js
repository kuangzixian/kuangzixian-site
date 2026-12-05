/* 国家队动向 dashboard. Self-hosted: ECharts and data are served from this site. */
(function () {
  var root = document.documentElement;
  var app = document.getElementById("gjdApp");
  if (!app) return;
  var started = false;
  var charts = [];

  var L = {
    zh: {
      latest: "{d} 净流入", d5: "近5个交易日", d20: "近20个交易日", h2: "7月以来累计",
      daily: "每日净流入", cum: "累计（{d}起）", weekly: "每周按指数", byIndex: "各指数净流入",
      p5: "近5日", p20: "近20日", pH2: "7月以来",
      table: "单日明细：买了啥、卖了啥", etf: "ETF", idx: "指数", dShares: "份额变化", flow: "净流入", total: "合计",
      sharesTitle: "核心ETF份额变化", holdTitle: "现在持有什么",
      holdTotal: "国家队持股市值", holdCos: "{n} 家公司", asOf: "截至 {d}", etfHold: "汇金系ETF持仓",
      byEntity: "按主体", topStocks: "重仓股（前十大流通股东）", estimates: "机构估算",
      who: "来源", amount: "金额", scope: "口径",
      sources: "数据来源", footnote: "官方不公布每日买入；ETF申购也含险资等其他资金，仅作量级参考。",
      updated: "更新于 {d}", inflow: "流入", outflow: "流出", failed: "数据加载失败，请刷新重试。",
      buy: "买入", sell: "卖出", yoy: "持股市值较上年同期"
    },
    en: {
      latest: "Net inflow {d}", d5: "Last 5 trading days", d20: "Last 20 trading days", h2: "Since Jul 1",
      daily: "Daily net inflow", cum: "Cumulative (from {d})", weekly: "Weekly by index", byIndex: "Net inflow by index",
      p5: "5 days", p20: "20 days", pH2: "Since Jul",
      table: "Daily detail: bought and sold", etf: "ETF", idx: "Index", dShares: "Δ shares", flow: "Net inflow", total: "Total",
      sharesTitle: "Shares of core ETFs", holdTitle: "Current holdings",
      holdTotal: "State fund stock holdings", holdCos: "{n} companies", asOf: "As of {d}", etfHold: "Huijin ETF holdings",
      byEntity: "By holder", topStocks: "Top stock holdings", estimates: "Broker estimates",
      who: "Source", amount: "Amount", scope: "Scope",
      sources: "Data sources", footnote: "Daily buying is never published; ETF creations also include insurers and others. Use for scale only.",
      updated: "Updated {d}", inflow: "Inflow", outflow: "Outflow", failed: "Could not load the data. Please refresh.",
      buy: "Buy", sell: "Sell", yoy: "Change vs a year earlier"
    },
    es: {
      latest: "Entrada neta {d}", d5: "Últimas 5 sesiones", d20: "Últimas 20 sesiones", h2: "Desde el 1 de julio",
      daily: "Entrada neta diaria", cum: "Acumulado (desde {d})", weekly: "Semanal por índice", byIndex: "Entrada neta por índice",
      p5: "5 días", p20: "20 días", pH2: "Desde julio",
      table: "Detalle diario: compras y ventas", etf: "ETF", idx: "Índice", dShares: "Δ particip.", flow: "Entrada neta", total: "Total",
      sharesTitle: "Participaciones de los ETF clave", holdTitle: "Cartera actual",
      holdTotal: "Acciones de fondos estatales", holdCos: "{n} empresas", asOf: "A {d}", etfHold: "ETF de Huijin",
      byEntity: "Por entidad", topStocks: "Principales acciones", estimates: "Estimaciones de brókeres",
      who: "Fuente", amount: "Importe", scope: "Alcance",
      sources: "Fuentes de datos", footnote: "Las compras diarias nunca se publican; las suscripciones de ETF incluyen aseguradoras y otros. Solo orientativo.",
      updated: "Actualizado {d}", inflow: "Entrada", outflow: "Salida", failed: "No se pudieron cargar los datos. Recarga la página.",
      buy: "Compra", sell: "Venta", yoy: "Variación interanual"
    },
    ko: {
      latest: "{d} 순유입", d5: "최근 5거래일", d20: "최근 20거래일", h2: "7월 이후 누적",
      daily: "일별 순유입", cum: "누적 ({d}부터)", weekly: "주간 지수별", byIndex: "지수별 순유입",
      p5: "5일", p20: "20일", pH2: "7월 이후",
      table: "일별 상세: 매수와 매도", etf: "ETF", idx: "지수", dShares: "좌수 변화", flow: "순유입", total: "합계",
      sharesTitle: "핵심 ETF 좌수 변화", holdTitle: "현재 보유",
      holdTotal: "국가대 보유 주식 시가", holdCos: "{n}개 회사", asOf: "{d} 기준", etfHold: "후이진 ETF 보유",
      byEntity: "주체별", topStocks: "주요 보유 종목", estimates: "기관 추정",
      who: "출처", amount: "금액", scope: "범위",
      sources: "데이터 출처", footnote: "일별 매수액은 공개되지 않으며 ETF 설정에는 보험사 등 다른 자금도 포함됩니다. 규모 참고용입니다.",
      updated: "{d} 업데이트", inflow: "유입", outflow: "유출", failed: "데이터를 불러오지 못했습니다. 새로고침해 주세요.",
      buy: "매수", sell: "매도", yoy: "전년 동기 대비"
    },
    ja: {
      latest: "{d} 純流入", d5: "直近5営業日", d20: "直近20営業日", h2: "7月以降の累計",
      daily: "日次純流入", cum: "累計（{d}から）", weekly: "週次・指数別", byIndex: "指数別の純流入",
      p5: "5日", p20: "20日", pH2: "7月以降",
      table: "日次明細：買いと売り", etf: "ETF", idx: "指数", dShares: "口数変化", flow: "純流入", total: "合計",
      sharesTitle: "主要ETFの口数推移", holdTitle: "現在の保有",
      holdTotal: "国家隊の保有株時価", holdCos: "{n} 社", asOf: "{d} 時点", etfHold: "匯金系のETF保有",
      byEntity: "主体別", topStocks: "主な保有銘柄", estimates: "証券会社の推計",
      who: "出典", amount: "金額", scope: "範囲",
      sources: "データ出典", footnote: "日々の買い付け額は公表されず、ETF設定には保険会社など他の資金も含まれます。規模の目安です。",
      updated: "{d} 更新", inflow: "流入", outflow: "流出", failed: "データを読み込めませんでした。再読み込みしてください。",
      buy: "買い", sell: "売り", yoy: "前年同期比"
    }
  };
  var GROUP_NAMES = {
    en: { "沪深300": "CSI 300", "上证50": "SSE 50/180", "中证500": "CSI 500", "中证1000": "CSI 1000", "科创50": "STAR 50", "创业板": "ChiNext", "中证A500": "CSI A500" },
    zh: { "上证50": "上证50/180" }
  };
  var ENTITY_NAMES = {
    en: { huijin: "Central Huijin", nssf: "Social Security Fund", csf: "China Securities Finance", csfam: "CSF asset mgmt", sasac: "SASAC firms (Guoxin, Chengtong)" },
    es: { huijin: "Central Huijin", nssf: "Fondo de la Seguridad Social", csf: "China Securities Finance", csfam: "CSF gestión de activos", sasac: "Empresas de la SASAC" },
    ko: { huijin: "중앙후이진", nssf: "사회보장기금", csf: "중국증권금융", csfam: "증권금융 자산운용", sasac: "국자위 산하 기업" },
    ja: { huijin: "中央匯金", nssf: "社会保障基金", csf: "中国証券金融", csfam: "証券金融資産運用", sasac: "国資委系企業（国新・誠通）" }
  };
  var COLORS = ["#d9534f", "#f0ad4e", "#5b9bd5", "#8e6fd8", "#3fb6a8", "#e377c2", "#7f8c8d"];
  var RED = "#e03c3c", GREEN = "#1f9d55";

  function loc() {
    var I = window.KUANG_I18N || {};
    var l = I.locale || (root.getAttribute("lang") || "zh").slice(0, 2);
    return L[l] ? l : "zh";
  }
  function t(key, vars) {
    var s = (L[loc()] || L.zh)[key] || L.zh[key] || key;
    if (vars) Object.keys(vars).forEach(function (k) { s = s.replace("{" + k + "}", vars[k]); });
    return s;
  }
  function gname(g) {
    var l = loc();
    var m = GROUP_NAMES[l] || (l === "zh" ? GROUP_NAMES.zh : GROUP_NAMES.en);
    return m[g] || g;
  }
  function ename(e) {
    var m = ENTITY_NAMES[loc()];
    return (m && m[e.key]) || e.name;
  }
  // value in 亿元
  function money(v, opts) {
    opts = opts || {};
    var l = loc();
    var sign = opts.sign && v > 0 ? "+" : "";
    var a = Math.abs(v);
    if (l === "zh" || l === "ja" || l === "ko") {
      var unitWan = { zh: "万亿", ja: "兆元", ko: "조 위안" }[l];
      var unitYi = { zh: "亿", ja: "億元", ko: "억 위안" }[l];
      if (a >= 10000) return sign + (v / 10000).toFixed(2) + (l === "ko" ? "" : "") + unitWan;
      return sign + v.toFixed(a >= 100 ? 0 : 1) + unitYi;
    }
    var bn = v / 10;
    var nf = new Intl.NumberFormat(l === "es" ? "es-ES" : "en-US", { maximumFractionDigits: Math.abs(bn) >= 100 ? 0 : 1 });
    var nf2 = new Intl.NumberFormat(l === "es" ? "es-ES" : "en-US", { maximumFractionDigits: 2 });
    if (Math.abs(bn) >= 1000) return sign + (l === "es" ? nf2.format(bn / 1000) + " billones ¥" : "¥" + nf2.format(bn / 1000) + "tn");
    return sign + (l === "es" ? nf.format(bn) + " mil M¥" : "¥" + nf.format(bn) + "bn");
  }
  function axisUnit() {
    return { zh: "亿元", ja: "億元", ko: "억 위안", en: "¥bn", es: "mil M¥" }[loc()];
  }
  function axisVal(v) { return (loc() === "en" || loc() === "es") ? v / 10 : v; }
  function sharesFmt(v) { // v in 份
    var l = loc();
    if (l === "en" || l === "es") return (v / 1e9).toFixed(2) + (l === "en" ? "bn" : " mil M");
    return (v / 1e8).toFixed(2) + { zh: "亿份", ja: "億口", ko: "억 좌" }[l];
  }
  function shortDate(d) { return d.slice(5).replace("-", "/"); }
  function el(tag, cls, html) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (html != null) e.innerHTML = html;
    return e;
  }
  function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); }
  function cssVar(name, fb) {
    var v = getComputedStyle(root).getPropertyValue(name);
    return (v && v.trim()) || fb;
  }
  function color(v) { return v >= 0 ? RED : GREEN; }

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
      getJSON("/data/guojiadui/flows.json"),
      getJSON("/data/guojiadui/holdings.json")
    ]).then(function (r) { render(r[1], r[2]); })
      .catch(function (e) {
        started = false;
        app.innerHTML = '<p class="gjd-loading">' + esc(t("failed")) + "</p>";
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
    var div = el("div", "gjd-chart" + (cls ? " " + cls : ""));
    container.appendChild(div);
    var c = window.echarts.init(div, null, { renderer: "canvas" });
    charts.push(c);
    return c;
  }
  function card(title, extra) {
    var c = el("section", "card gjd-card");
    var h = el("div", "gjd-card-head");
    h.appendChild(el("h3", "gjd-h3", esc(title)));
    if (extra) h.appendChild(extra);
    c.appendChild(h);
    return c;
  }

  function render(F, H) {
    app.innerHTML = "";
    var dates = F.dates.slice(1); // first stored day is the baseline
    var codes = F.etfs.map(function (e) { return e.code; });
    var meta = {}; F.etfs.forEach(function (e) { meta[e.code] = e; });
    var n = dates.length;
    var flowAt = function (code, i) { return F.flow[code][i + 1] || 0; };
    var total = dates.map(function (_, i) { return codes.reduce(function (s, c) { return s + flowAt(c, i); }, 0); });
    var cum = []; total.reduce(function (s, v, i) { cum[i] = s + v; return cum[i]; }, 0);
    var sum = function (from, to) { var s = 0; for (var i = from; i < to; i++) s += total[i]; return s; };
    var h2Start = dates.findIndex(function (d) { return d >= dates[n - 1].slice(0, 4) + "-07-01"; });
    if (h2Start < 0) h2Start = 0;
    var last = dates[n - 1];

    // KPIs
    var kpis = el("div", "gjd-kpis");
    [[t("latest", { d: shortDate(last) }), total[n - 1]], [t("d5"), sum(n - 5, n)], [t("d20"), sum(n - 20, n)], [t("h2"), sum(h2Start, n)]]
      .forEach(function (k) {
        var c = el("div", "card gjd-kpi");
        c.appendChild(el("span", "gjd-kpi-label", esc(k[0])));
        var v = el("strong", "gjd-kpi-val", esc(money(k[1], { sign: true })));
        v.style.color = color(k[1]);
        c.appendChild(v);
        kpis.appendChild(c);
      });
    app.appendChild(kpis);

    // Daily bars + cumulative line
    var c1 = card(t("daily") + " · " + axisUnit());
    app.appendChild(c1);
    var ch1 = mount(c1, "gjd-chart-lg");
    var o = baseOpt();
    var startZoom = Math.max(0, 100 - (60 / n) * 100);
    o.legend.data = [t("daily"), t("cum", { d: shortDate(dates[0]) })];
    o.grid.bottom = 44;
    o.xAxis = { type: "category", data: dates.map(shortDate), axisLabel: { color: o._muted, fontSize: 10 }, axisLine: { lineStyle: { color: o._line } } };
    o.yAxis = [
      { type: "value", axisLabel: { color: o._muted, fontSize: 10 }, splitLine: { lineStyle: { color: o._line, opacity: 0.35 } } },
      { type: "value", axisLabel: { color: o._muted, fontSize: 10 }, splitLine: { show: false } }
    ];
    o.dataZoom = [{ type: "inside", start: startZoom, end: 100 }, { type: "slider", start: startZoom, end: 100, height: 18, bottom: 6, borderColor: "transparent" }];
    o.tooltip.valueFormatter = function (v) { return v == null ? "-" : money(loc() === "en" || loc() === "es" ? v * 10 : v, { sign: true }); };
    o.series = [
      { name: t("daily"), type: "bar", itemStyle: { color: RED }, data: total.map(function (v) { return { value: +axisVal(v).toFixed(2), itemStyle: { color: color(v) } }; }), barMaxWidth: 14 },
      { name: t("cum", { d: shortDate(dates[0]) }), type: "line", yAxisIndex: 1, data: cum.map(function (v) { return +axisVal(v).toFixed(1); }), symbol: "none", smooth: true, lineStyle: { width: 2, color: "#3b86d0" }, itemStyle: { color: "#3b86d0" }, areaStyle: { color: "rgba(59,134,208,0.08)" } }
    ];
    ch1.setOption(o);

    // Weekly stacked by index
    var weeks = [], wkIdx = {};
    dates.forEach(function (d, i) {
      var dt = new Date(d + "T00:00:00Z");
      var day = (dt.getUTCDay() + 6) % 7;
      var mon = new Date(dt.getTime() - day * 864e5).toISOString().slice(0, 10);
      if (!(mon in wkIdx)) { wkIdx[mon] = weeks.length; weeks.push({ mon: mon, g: {} }); }
      codes.forEach(function (c) {
        var g = meta[c].group;
        weeks[wkIdx[mon]].g[g] = (weeks[wkIdx[mon]].g[g] || 0) + flowAt(c, i);
      });
    });
    var c2 = card(t("weekly") + " · " + axisUnit());
    app.appendChild(c2);
    var ch2 = mount(c2, "gjd-chart-lg");
    o = baseOpt();
    o.tooltip.axisPointer = { type: "shadow" };
    o.tooltip.valueFormatter = function (v) { return v == null ? "-" : money(loc() === "en" || loc() === "es" ? v * 10 : v, { sign: true }); };
    o.xAxis = { type: "category", data: weeks.map(function (w) { return shortDate(w.mon); }), axisLabel: { color: o._muted, fontSize: 10 }, axisLine: { lineStyle: { color: o._line } } };
    o.yAxis = { type: "value", axisLabel: { color: o._muted, fontSize: 10 }, splitLine: { lineStyle: { color: o._line, opacity: 0.35 } } };
    o.grid.top = 48;
    o.series = F.groups.map(function (g, gi) {
      return { name: gname(g), type: "bar", stack: "w", itemStyle: { color: COLORS[gi % COLORS.length] }, barMaxWidth: 22,
        data: weeks.map(function (w) { return +axisVal(w.g[g] || 0).toFixed(1); }) };
    });
    ch2.setOption(o);

    // By index for a period
    var seg = el("div", "gjd-seg");
    var periods = [["p5", n - 5], ["p20", n - 20], ["pH2", h2Start]];
    var c3 = card(t("byIndex"), seg);
    app.appendChild(c3);
    var ch3 = mount(c3, "gjd-chart-md");
    function drawIndex(from) {
      var vals = F.groups.map(function (g) {
        var s = 0;
        for (var i = Math.max(0, from); i < n; i++) codes.forEach(function (c) { if (meta[c].group === g) s += flowAt(c, i); });
        return s;
      });
      var oo = baseOpt();
      oo.legend.show = false;
      oo.tooltip.axisPointer = { type: "shadow" };
      oo.tooltip.valueFormatter = function (v) { return money(loc() === "en" || loc() === "es" ? v * 10 : v, { sign: true }); };
      oo.grid.top = 8; oo.grid.right = 56;
      oo.yAxis = { type: "category", inverse: true, data: F.groups.map(gname), axisLabel: { color: oo._muted, fontSize: 11 }, axisLine: { lineStyle: { color: oo._line } }, axisTick: { show: false } };
      oo.xAxis = { type: "value", axisLabel: { color: oo._muted, fontSize: 10 }, splitLine: { lineStyle: { color: oo._line, opacity: 0.35 } } };
      oo.series = [{ type: "bar", barMaxWidth: 18,
        data: vals.map(function (v) { return { value: +axisVal(v).toFixed(1), itemStyle: { color: color(v) } }; }),
        label: { show: true, position: "right", fontSize: 10, color: oo._muted, formatter: function (p) { return money(loc() === "en" || loc() === "es" ? p.value * 10 : p.value, { sign: true }); } } }];
      ch3.setOption(oo, true);
    }
    periods.forEach(function (p, i) {
      var b = el("button", "gjd-seg-btn" + (i === 1 ? " is-on" : ""), esc(t(p[0])));
      b.type = "button";
      b.addEventListener("click", function () {
        seg.querySelectorAll("button").forEach(function (x) { x.classList.remove("is-on"); });
        b.classList.add("is-on");
        drawIndex(p[1]);
      });
      seg.appendChild(b);
    });
    drawIndex(n - 20);

    // Daily table
    var sel = el("select", "gjd-select");
    sel.setAttribute("aria-label", t("table"));
    for (var i = n - 1; i >= Math.max(0, n - 60); i--) {
      var op = el("option", null, dates[i]); op.value = String(i); sel.appendChild(op);
    }
    var c4 = card(t("table"), sel);
    var tblWrap = el("div", "gjd-table-wrap");
    c4.appendChild(tblWrap);
    app.appendChild(c4);
    function drawTable(i) {
      var rows = codes.map(function (c) {
        var s0 = F.shares[c][i], s1 = F.shares[c][i + 1];
        return { c: c, ds: s1 - s0, f: flowAt(c, i) };
      }).sort(function (a, b) { return b.f - a.f; });
      var tot = rows.reduce(function (s, r) { return s + r.f; }, 0);
      var maxAbs = Math.max.apply(null, rows.map(function (r) { return Math.abs(r.f); }).concat([1]));
      var h = '<table class="gjd-table"><thead><tr><th>' + esc(t("etf")) + "</th><th>" + esc(t("idx")) + '</th><th class="num">' + esc(t("dShares")) + '</th><th class="num">' + esc(t("flow")) + "</th></tr></thead><tbody>";
      rows.forEach(function (r) {
        var m = meta[r.c];
        var w = Math.round(Math.abs(r.f) / maxAbs * 100);
        var cls = r.f > 0.05 ? "up" : (r.f < -0.05 ? "down" : "flat");
        h += '<tr class="' + cls + '"><td><span class="gjd-etf">' + esc(m.name) + '</span><span class="gjd-code">' + m.code + "</span></td><td>" + esc(gname(m.group)) +
          '</td><td class="num">' + (r.ds > 0 ? "+" : "") + esc(sharesFmt(r.ds)) +
          '</td><td class="num gjd-flowcell"><span class="gjd-bar" style="width:' + w + '%"></span><span class="gjd-flowtxt">' + esc(money(r.f, { sign: true })) + "</span></td></tr>";
      });
      h += '</tbody><tfoot><tr><td colspan="3">' + esc(t("total")) + '</td><td class="num" style="color:' + color(tot) + '">' + esc(money(tot, { sign: true })) + "</td></tr></tfoot></table>";
      tblWrap.innerHTML = h;
    }
    sel.addEventListener("change", function () { drawTable(+sel.value); });
    drawTable(n - 1);

    // ETF shares at period ends + latest
    var core = ["510300", "510310", "510330", "159919", "510050", "510500", "512100", "159845", "588000", "588080", "159915", "563360"];
    var anchors = Object.keys(F.anchors || {}).sort();
    var snapNames = anchors.concat([last]);
    var c5 = card(t("sharesTitle") + " · " + sharesFmt(1e8).replace(/^[\d.]+/, "").trim());
    app.appendChild(c5);
    var ch5 = mount(c5, "gjd-chart-xl");
    o = baseOpt();
    o.tooltip.axisPointer = { type: "shadow" };
    o.grid.top = 40;
    var unitDiv = (loc() === "en" || loc() === "es") ? 1e9 : 1e8;
    o.yAxis = { type: "category", inverse: true, data: core.map(function (c) { return meta[c].name.replace("ETF", " ") + " " + c; }), axisLabel: { color: o._muted, fontSize: 10 }, axisTick: { show: false }, axisLine: { lineStyle: { color: o._line } } };
    o.xAxis = { type: "value", axisLabel: { color: o._muted, fontSize: 10 }, splitLine: { lineStyle: { color: o._line, opacity: 0.35 } } };
    var snapColors = ["#c7d7e8", "#9dbbd9", "#6f9fcb", "#f0ad4e", "#e03c3c"];
    o.series = snapNames.map(function (d, si) {
      return { name: d, type: "bar", barGap: "10%", barMaxWidth: 8, itemStyle: { color: snapColors[snapColors.length - snapNames.length + si] || "#999" },
        data: core.map(function (c) {
          var v = si < anchors.length ? F.anchors[d][c] : F.shares[c][F.shares[c].length - 1];
          return v == null ? null : +(v / unitDiv).toFixed(2);
        }) };
    });
    ch5.setOption(o);

    // Holdings
    var hh = el("div", "gjd-subhead");
    hh.appendChild(el("h3", null, esc(t("holdTitle"))));
    app.appendChild(hh);
    var hk = el("div", "gjd-kpis gjd-kpis-3");
    [[t("holdTotal"), money(H.total.value_yi), t("holdCos", { n: H.total.companies }) + " · " + t("asOf", { d: H.as_of })],
     [t("etfHold"), money(H.etf_holdings_2025.total_yi), t("asOf", { d: H.etf_holdings_2025.as_of })],
     [t("yoy"), "+" + money(H.total.value_yi - H.total.prev_year_yi), t("asOf", { d: H.as_of })]]
      .forEach(function (k) {
        var c = el("div", "card gjd-kpi");
        c.appendChild(el("span", "gjd-kpi-label", esc(k[0])));
        c.appendChild(el("strong", "gjd-kpi-val", esc(k[1])));
        c.appendChild(el("span", "gjd-kpi-sub", esc(k[2])));
        hk.appendChild(c);
      });
    app.appendChild(hk);

    var row = el("div", "gjd-row");
    app.appendChild(row);
    var c6 = card(t("byEntity"));
    row.appendChild(c6);
    var ch6 = mount(c6, "gjd-chart-md");
    var ENT_COLORS = { huijin: "#e03c3c", nssf: "#3b86d0", csf: "#f0ad4e", csfam: "#8e6fd8", sasac: "#3fb6a8" };
    o = baseOpt();
    o.legend.show = false;
    o.tooltip = { trigger: "item", confine: true, formatter: function (p) { return esc(p.name) + "<br>" + esc(money(p.value)) + " (" + p.percent + "%)"; } };
    o.series = [{ type: "pie", radius: ["36%", "60%"], center: ["50%", "52%"], avoidLabelOverlap: true,
      label: { color: o._muted, fontSize: 11, width: 84, overflow: "break", alignTo: "edge", edgeDistance: 4, formatter: function (p) { return p.percent >= 3 ? p.name + "\n" + p.percent.toFixed(1) + "%" : ""; } },
      data: H.entities.map(function (e) { return { name: ename(e), value: e.value_yi, itemStyle: { color: ENT_COLORS[e.key] } }; }) }];
    ch6.setOption(o);

    var c7 = card(t("topStocks"));
    row.appendChild(c7);
    var ch7 = mount(c7, "gjd-chart-md");
    var groupsT = {};
    H.stocks.forEach(function (s) {
      (groupsT[s.entity] = groupsT[s.entity] || []).push({ name: s.name + (s.holder ? "·" + s.holder.replace("汇金资管", "资管") : ""), value: s.value_yi });
    });
    o = baseOpt();
    o.legend.show = false;
    o.tooltip = { trigger: "item", confine: true, formatter: function (p) { return esc(p.name) + "<br>" + esc(money(p.value)); } };
    o.series = [{ type: "treemap", roam: false, nodeClick: false, breadcrumb: { show: false }, width: "100%", height: "100%", top: 0, left: 0, right: 0, bottom: 0,
      label: { fontSize: 11, formatter: function (p) { return p.name + "\n" + money(p.value); } },
      itemStyle: { borderColor: "#fff", borderWidth: 1, gapWidth: 1 },
      levels: [{ itemStyle: { borderWidth: 0, gapWidth: 3 } }, { itemStyle: { borderWidth: 1, gapWidth: 1, borderColor: "#fff" } }],
      data: H.entities.filter(function (e) { return groupsT[e.key]; }).map(function (e) {
        return { name: ename(e), itemStyle: { color: ENT_COLORS[e.key] }, children: groupsT[e.key] };
      }) }];
    ch7.setOption(o);
    var chips = el("div", "gjd-chips");
    H.entities.filter(function (e) { return groupsT[e.key]; }).forEach(function (e) {
      chips.insertAdjacentHTML("beforeend", '<span><i style="background:' + ENT_COLORS[e.key] + '"></i>' + esc(ename(e)) + "</span>");
    });
    c7.appendChild(chips);

    // Estimates table
    var c8 = card(t("estimates"));
    var eh = '<div class="gjd-table-wrap"><table class="gjd-table gjd-est"><thead><tr><th>' + esc(t("who")) + '</th><th class="num">' + esc(t("amount")) + "</th><th>" + esc(t("scope")) + "</th></tr></thead><tbody>";
    var lk = loc() === "zh" ? "" : "_" + loc();
    H.estimates.forEach(function (e) { var g = function (k) { return e[k + lk] || e[k + "_en"] || e[k]; }; eh += "<tr><td>" + esc(g("who")) + '</td><td class="num">' + esc(g("value")) + "</td><td>" + esc(g("scope")) + "</td></tr>"; });
    c8.insertAdjacentHTML("beforeend", eh + "</tbody></table></div>");
    app.appendChild(c8);

    // footnote + sources
    var foot = el("p", "gjd-foot", esc(t("footnote")) + " " + esc(t("updated", { d: (F.updated || "").slice(0, 16).replace("T", " ") })));
    app.appendChild(foot);
    var det = el("details", "card gjd-sources");
    det.appendChild(el("summary", null, esc(t("sources"))));
    var ul = el("ul");
    H.sources.forEach(function (s) {
      ul.insertAdjacentHTML("beforeend", '<li><a href="' + esc(s.url) + '" target="_blank" rel="noopener noreferrer">' + esc(s.title) + "</a></li>");
    });
    ul.insertAdjacentHTML("beforeend", '<li><a href="/data/guojiadui/flows.json">flows.json</a> · <a href="/data/guojiadui/holdings.json">holdings.json</a></li>');
    det.appendChild(ul);
    app.appendChild(det);

    setTimeout(resize, 50);
  }

  function resize() { charts.forEach(function (c) { try { c.resize(); } catch (e) {} }); }
  window.addEventListener("resize", function () { clearTimeout(resize._t); resize._t = setTimeout(resize, 120); });

  function maybeStart() {
    if (root.getAttribute("data-tab") === "guojiadui") { start(); setTimeout(resize, 60); }
  }
  window.addEventListener("qzone:tabchange", function (e) {
    if (e.detail && e.detail.tab === "guojiadui") { start(); setTimeout(resize, 60); }
  });
  maybeStart();
})();
