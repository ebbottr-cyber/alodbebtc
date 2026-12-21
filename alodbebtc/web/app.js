import { drawPriceChart } from "/price-chart.mjs";

import { isV7Page, renderV7 } from "/v7-panel.mjs";

const byId = (id) => document.getElementById(id);
const labels = {
  portfoy: { title: "Merkezi portföy", market: "PAPER" },
  freqai: { title: "Binance USDⓈ-M Futures", market: "FREQAI" },
  kaiser: { title: "Solana Meme Coin", market: "KAISER" },
  bist: { title: "BIST", market: "PAPER" },
  nasdaq: { title: "NASDAQ", market: "PAPER" },
  haberler: { title: "Haberler", market: "KRİPTO HABER AKIŞI" },
  "yapay-zeka": { title: "Yapay zekâ", market: "MODEL VE AKADEMİ DURUMU" },
  bealod: { title: "Solana Meme Coin", market: "BEALOD", currency: "USD" },
  etre: { title: "Binance USDⓈ-M Futures", market: "ETRE", currency: "USDT" },
};
const number = (value, digits = 2) => value == null ? "—" :
  new Intl.NumberFormat("tr-TR", { maximumFractionDigits: digits }).format(Number(value));
const percent = (value) => value == null ? "—" : "%" + number(value * 100, 1);
const timestamp = (ts) => ts ? new Date(ts * 1000).toLocaleString("tr-TR") : "—";
const direction = (side) => ({ long: "Long", short: "Short", flat: "Nötr" })[side] ?? "—";
let dataset;
let v7 = {};
let legacy;
let table = "watch";
const selected = {};
const resources = new Map();
const priceRequests = new Set();
const bealodTables = new Set(["decisions", "counterfactuals"]);
let displayedInstrument;
let displayedPage;
let chartPeriod = 172800;

const fillHint = "Dolum fiyatı için işlem etiketini seç.";
const statusLabels = { ready: "Aktif", warming: "Bekleniyor", no_data: "Veri bekliyor", paused: "Duraklatıldı", error: "Hata" };

function activePage() {
  const page = location.hash.slice(1);
  return Object.hasOwn(labels, page) ? page : "portfoy";
}

function marketPage(page) {
  return page === "bealod" || page === "etre";
}

async function json(path) {
  const response = await fetch(path, { signal: AbortSignal.timeout(8000) });
  if (!response.ok) throw new Error(response.status);
  return response.json();
}

function researchNode(tag, content, style) {
  const node = document.createElement(tag);
  node.textContent = content;
  if (style) node.className = style;
  return node;
}

function renderResearch(page) {
  const panel = byId("research-area");
  const resource = resources.get(page);
  byId("updated").textContent = resource?.data ? "Son okuma · " + timestamp(resource.checked) : "—";
  byId("status").textContent = resource?.error ? "Veri yenilenemedi" : resource?.data ? "" : "Yükleniyor";
  byId("status").dataset.state = resource?.error ? "error" : "ready";
  if (!resource?.data) {
    panel.replaceChildren(researchNode("p", resource?.error ? "Veri kaynağına ulaşılamadı." : "Veriler yükleniyor.", "empty"));
    return;
  }
  if (page === "haberler") {
    const { items, sources } = resource.data;
    const sourceList = researchNode("p", sources.map(s => `${s.name} · ${s.status}`).join("  /  "), "research-note");
    const list = researchNode("section", "", "card news-list");
    for (const item of items) {
      const article = document.createElement("article");
      const link = researchNode("a", item.title);
      link.href = item.url;
      link.rel = "noopener noreferrer";
      link.target = "_blank";
      article.append(link, researchNode("small", `${item.source} · ${timestamp(item.published)}`, "news-meta"));
      list.append(article);
    }
    if (!items.length) list.append(researchNode("p", "Son yedi güne ait haber bulunamadı.", "empty"));
    panel.replaceChildren(sourceList, list);
  } else {
    const { stages, stats } = resource.data;
    const summary = researchNode("p",
      `Arşivlenen BEALOD kararları · ${number(stats.decisions, 0)}   /   Kapanan paper işlemleri · ${number(stats.paper_closes, 0)}`,
      "research-note");
    const grid = researchNode("div", "", "research-grid");
    for (const stage of stages) {
      const card = researchNode("article", "", "card");
      card.append(researchNode("p", stage.version, "caption"), researchNode("h2", stage.name),
        researchNode("p", stage.status, "state"), researchNode("p", stage.detail));
      grid.append(card);
    }
    panel.replaceChildren(summary, grid);
  }
}

async function loadResearch(page, elapsed = 25000) {
  const prior = resources.get(page);
  if (prior?.pending || Date.now() - (prior?.checked ?? 0) * 1000 < elapsed) return;
  resources.set(page, { ...prior, pending: true });
  const checked = Math.floor(Date.now() / 1000);
  try {
    const data = await json(page === "haberler" ? "/api/news" : "/api/ai");
    resources.set(page, { data, checked });
  } catch {
    resources.set(page, { data: prior?.data, checked, error: true });
  }
  if (activePage() === page) renderResearch(page);
}

function instruments(data) {
  const quoted = data.market.watch.filter(item => item.price != null);
  const ordered = [...data.positions, ...data.fills, ...quoted, ...data.market.watch, ...(data.decisions ?? []), ...(data.counterfactuals ?? [])];
  return new Map(ordered.filter(item => item.asset).map(item => [item.asset, item.symbol]));
}

function renderMarketStrip() {
  for (const engine of ["freqai", "kaiser", "bist", "nasdaq"]) {
    const report = v7.data?.markets?.[engine];
    const status = byId(engine + "-strip-state");
    const state = v7.failed ? "STALE" : report?.status ?? "UNKNOWN";
    status.dataset.state = ["RUNNING", "TRAINING", "DOWNLOADING"].includes(state) ? "ready" : "error";
    status.textContent = state;
    status.title = report?.data_status ?? "";
  }
}

function setWatchOpen(open) {
  byId("watch-panel").classList.toggle("is-open", open);
  const button = byId("watch-toggle");
  button.setAttribute("aria-expanded", String(open));
  button.textContent = open ? "İzlemeyi gizle" : "İzleme";
}

function renderWatchlist(engine, data) {
  const search = byId("watch-search").value.trim().toLocaleLowerCase("tr");
  const entries = new Map(data.market.watch.map(item => [item.asset, item]));
  for (const position of data.positions) {
    if (!entries.has(position.asset)) entries.set(position.asset, position);
  }
  const results = [...entries.values()].filter(item =>
    !search || item.symbol.toLocaleLowerCase("tr").includes(search) || item.asset.toLowerCase().includes(search)
  );
  byId("watch-count").textContent = search ? `${results.length} / ${entries.size}` : number(entries.size, 0);
  const list = byId("watchlist");
  const fingerprint = JSON.stringify([engine, selected[engine],
    results.map(item => [item.asset, item.symbol, item.price])]);
  if (list.dataset.snapshot === fingerprint) return;
  const scroll = list.scrollTop;
  const focused = list.contains(document.activeElement) ? document.activeElement.dataset.asset : null;
  list.dataset.snapshot = fingerprint;
  list.replaceChildren(...results.map(item => {
    const button = researchNode("button", "", "watch-entry");
    button.type = "button";
    button.dataset.asset = item.asset;
    button.title = item.asset;
    button.setAttribute("aria-pressed", String(item.asset === selected[engine]));
    button.append(researchNode("strong", item.symbol), researchNode("span", number(item.price, engine === "etre" ? 4 : 9)));
    button.addEventListener("click", () => {
      const mobileWatch = getComputedStyle(byId("watch-toggle")).display !== "none";
      if (mobileWatch) setWatchOpen(false);
      selectInstrument(engine, item.asset, mobileWatch);
    });
    return button;
  }));
  if (!results.length) {
    list.append(researchNode("p", search ? "Eşleşen varlık bulunamadı." : "İzleme listesi için veri bekleniyor.", "empty"));
  }
  list.scrollTop = scroll;
  if (focused) [...list.children].find(item => item.dataset.asset === focused)?.focus({ preventScroll: true });
}

function renderQuote(engine, data, assets) {
  const asset = selected[engine];
  const quote = data.market.watch.find(item => item.asset === asset);
  const symbol = byId("market-symbol");
  symbol.textContent = assets.get(asset) ?? "";
  symbol.hidden = !asset;
  const money = (value) => value == null ? "—" : number(value, engine === "etre" ? 6 : 12) + " " + labels[engine].currency;
  const values = engine === "etre" ? [
    ["Orta fiyat", money(quote?.price)],
    ["Alış", money(quote?.bid)],
    ["Satış", money(quote?.ask)],
    ["ETRE yönü", direction(quote?.signal)],
    ["Son kotasyon", timestamp(quote?.source_at ?? quote?.observed)],
  ] : [
    ["Doğrulanmış fiyat", money(quote?.price)],
    ["5 dk değişim", quote?.change == null ? "—" : percent(quote.change / 100)],
    ["5 dk hacim", money(quote?.volume)],
    ["Likidite", money(quote?.liquidity)],
    ["Büyük işlem (alış / satış)", quote?.trade_activity ? `${quote.trade_activity.large_buys} / ${quote.trade_activity.large_sells}` : "—"],
    ["Fiyat kontrolü", quote?.data_status ?? "—"],
  ];
  byId("instrument-quote").replaceChildren(...values.map(([key, value]) => {
    const stat = document.createElement("div");
    stat.append(researchNode("dt", key), researchNode("dd", value));
    return stat;
  }));
}

function renderInstrument(engine, data) {
  const assets = instruments(data);
  if (!assets.has(selected[engine])) selected[engine] = assets.keys().next().value;
  const control = byId("instrument-select");
  if (control.dataset.engine !== engine || control.options.length !== assets.size ||
      Array.from(control.options).some(option => assets.get(option.value) !== option.textContent)) {
    control.replaceChildren(...Array.from(assets, ([asset, name]) => new Option(name, asset)));
    control.dataset.engine = engine;
  }
  control.disabled = !assets.size;
  if (selected[engine]) control.value = selected[engine];
  const key = engine + "/" + selected[engine];
  if (displayedInstrument !== key) {
    displayedInstrument = key;
    byId("fill-detail").textContent = fillHint;
  }
  byId("chart-currency").textContent = labels[engine].currency;
  renderMarketStrip();
  renderQuote(engine, data, assets);
  renderWatchlist(engine, data);
  const entry = resources.get(key);
  drawPriceChart(entry?.data, chartPeriod, number, labels[engine].currency);
  if (entry?.error) byId("price-empty").textContent = "Grafik kaynağına ulaşılamadı.";
  if (selected[engine]) loadPrice(engine, selected[engine], key);
}

async function loadPrice(engine, asset, key) {
  const prior = resources.get(key);
  if (priceRequests.has(key) || Date.now() - (prior?.checked ?? 0) < 9500) return;
  priceRequests.add(key);
  try {
    const params = new URLSearchParams({ engine, asset });
    resources.set(key, { data: await json("/api/chart?" + params), checked: Date.now() });
  } catch {
    resources.set(key, { ...prior, error: true, checked: Date.now() });
  } finally {
    priceRequests.delete(key);
    if (activePage() === engine && selected[engine] === asset && dataset) renderInstrument(engine, dataset[engine]);
  }
}

function selectInstrument(engine, asset, scroll) {
  selected[engine] = asset;
  renderInstrument(engine, dataset[engine]);
  if (scroll) {
    byId("instrument-card").scrollIntoView({ block: "start", behavior: "instant" });
    byId("instrument-title").focus({ preventScroll: true });
  }
}

function listRisk(risk) {
  const values = [
    ["İşlem başına teminat", percent(risk.trade_fraction)],
    ["Toplam teminat sınırı", percent(risk.exposure_fraction)],
    ["Günlük zarar sınırı (UTC)", percent(risk.daily_loss_fraction)],
    ["Açık pozisyon sınırı", risk.max_positions],
    ["Zarar durdur", percent(risk.stop)],
  ];
  if (risk.leverage > 1) values.push(["Simüle kaldıraç", risk.leverage + "×"]);
  if (risk.target) values.push(["Kâr al", percent(risk.target)]);
  return values.map(([term, value]) => {
    const row = document.createElement("div");
    const dt = document.createElement("dt");
    const dd = document.createElement("dd");
    dt.textContent = term;
    dd.textContent = value;
    row.append(dt, dd);
    return row;
  });
}

function drawChart(history) {
  const canvas = byId("chart");
  const empty = byId("chart-empty");
  canvas.hidden = history.length < 2;
  empty.hidden = !canvas.hidden;
  if (canvas.hidden) return;
  const width = canvas.clientWidth;
  const height = canvas.clientHeight;
  const scale = window.devicePixelRatio || 1;
  canvas.width = Math.round(width * scale);
  canvas.height = Math.round(height * scale);
  const ctx = canvas.getContext("2d");
  ctx.scale(scale, scale);
  const values = history.map((point) => Number(point.value));
  const start = history[0].bucket;
  const span = history.at(-1).bucket - start;
  const min = Math.min(...values);
  const max = Math.max(...values);
  const top = 16;
  const bottom = height - 27;
  const left = 18;
  const right = width - 76;
  const x = (point) => left + (point.bucket - start) / span * (right - left);
  const y = (value) => min === max ? (top + bottom) / 2 :
    bottom - (value - min) / (max - min) * (bottom - top);
  ctx.strokeStyle = "#62e6be";
  ctx.lineWidth = 2;
  ctx.beginPath();
  history.forEach((point, i) => {
    if (!i || point.bucket - history[i - 1].bucket > 300) ctx.moveTo(x(point), y(values[i]));
    else ctx.lineTo(x(point), y(values[i]));
    ctx.fillStyle = "#62e6be";
    ctx.fillRect(x(point) - 1, y(values[i]) - 1, 2, 2);
  });
  ctx.stroke();
  ctx.fillStyle = "#9caec3";
  ctx.font = "11px system-ui";
  ctx.fillText(number(min), right + 9, y(min) + 4);
  if (max !== min) ctx.fillText(number(max), right + 9, y(max) + 4);
  const hour = (ts) => new Date(ts * 1000).toLocaleTimeString("tr-TR", { hour: "2-digit", minute: "2-digit" });
  ctx.fillText(hour(start), left, height - 6);
  ctx.textAlign = "right";
  ctx.fillText(hour(history.at(-1).bucket), right, height - 6);
}

function tableData(engine, data) {
  if (table === "positions") return {
    headers: ["Varlık", "Yön", "Giriş", "Çıkış değeri / birim", "Teminat", "Açılış"],
    rows: data.positions.map((r) => [r.symbol, direction(r.direction), number(r.entry, 12),
      number(r.mark, 12), number(r.margin), timestamp(r.opened)]),
    assets: data.positions.map((r) => r.asset), assetColumn: 0,
    empty: "Açık paper pozisyonu bulunmuyor.",
  };
  if (table === "fills") return {
    headers: ["Zaman", "Varlık", "İşlem", "Yön", "Dolum", "Ücret", "Net K/Z", "Gerekçe"],
    rows: data.fills.map((r) => [timestamp(r.ts), r.symbol, r.action, direction(r.direction),
      number(r.price, 12), number(r.fee), number(r.pnl), r.reason]),
    assets: data.fills.map((r) => r.asset), assetColumn: 1,
    empty: "Henüz paper işlem kaydı oluşmadı.",
  };
  if (table === "decisions" && engine === "bealod") {
    const decisions = data.decisions ?? [];
    return {
      headers: ["Zaman", "Varlık", "Havuz evresi", "Strateji puanı", "Strateji gerekçesi", "Giriş riski", "Paper sonucu"],
      rows: decisions.map((r) => [timestamp(r.decision_at), r.symbol, r.strategy?.phase ?? "—",
        number(r.strategy?.score, 1), r.strategy?.reason ?? r.data_status ?? "—", r.risk_status ?? "—", r.paper_status ?? "—"]),
      assets: decisions.map((r) => r.asset), assetColumn: 1,
      empty: "Henüz strateji kararı kaydedilmedi.",
    };
  }
  if (table === "counterfactuals" && engine === "bealod") {
    const samples = data.counterfactuals ?? [];
    return {
      headers: ["Varlık", "Ret gerekçesi", "Ufuk", "Başlangıç zamanı", "Başlangıç USD",
        "Sonraki gözlem", "Sonraki USD", "Fiyat değişimi", "Durum"],
      rows: samples.map(r => [
        r.symbol, r.reason, (r.due - r.started) / 60 + " dk", timestamp(r.started),
        number(r.basis, 12), timestamp(r.evaluated), number(r.later_price, 12),
        r.change_pct == null ? "—" : percent(r.change_pct / 100), r.status,
      ]),
      assets: samples.map(r => r.asset), assetColumn: 0,
      empty: "Henüz doğrulanmış fiyatla reddedilen aday kaydı yok.",
    };
  }
  if (engine === "etre") return {
    headers: ["Kontrat", "Alış", "Satış", "ETRE yönü", "Son gözlem"],
    rows: data.market.watch.map((r) => [r.symbol, number(r.bid, 8), number(r.ask, 8),
      direction(r.signal), timestamp(r.observed)]),
    assets: data.market.watch.map((r) => r.asset), assetColumn: 0,
    empty: "Binance USDⓈ-M fiyatı bekleniyor.",
  };
  return {
    headers: ["Varlık", "Doğrulanmış USD", "Fiyat kontrolü", "Giriş riski", "İşlem zamanı",
      "Keşif", "Havuz evresi", "Strateji puanı", "Strateji gerekçesi", "DEX gözlemi (USD)", "5 dk değişim", "5 dk hacim", "Likidite", "Sinyal", "Mint", "Kurucu arşivi", "Bonding curve",
      "Büyük işlem A/S", "Aynı slot alıcıları", "İlk 90 sn alıcıları", "V3 Gözlem adayları"],
    rows: data.market.watch.map((r) => [r.symbol, number(r.price, 12), r.data_status ?? "—",
      r.risk_status ?? "—", timestamp(r.source_at),
      r.discovery?.kind === "migrate" ? "Graduation" : r.discovery?.kind === "create" ? "Pump.fun keşfi" : "—",
      r.strategy?.phase ?? "—", number(r.strategy?.score, 1), r.strategy?.reason ?? "—",
      number(r.dex_price, 12),
      r.change == null ? "—" : percent(r.change / 100), number(r.volume),
      number(r.liquidity), direction(r.signal), r.asset,
      r.discovery?.creator_history
        ? `${r.discovery.creator.slice(0, 8)}… · ${r.discovery.creator_history.observed_launches} token · ${r.discovery.creator_history.observed_graduations} geçiş`
        : "—",
      r.discovery?.curve_sample
        ? r.discovery.curve_sample.complete ? "Tamamlandı"
          : `Kalan ham miktar · ${BigInt(r.discovery.curve_sample.remaining_token_raw).toLocaleString("tr-TR")}`
        : "—",
      r.trade_activity ? `${r.trade_activity.large_buys} / ${r.trade_activity.large_sells}` : "—",
      number(r.trade_activity?.largest_same_slot_buyers, 0),
      number(r.trade_activity?.early_buyers, 0),
      r.adaptive_shadow?.mode === "SHADOW_ONLY"
        ? (Object.entries(r.adaptive_shadow.strategies ?? {})
            .filter(([, result]) => result?.eligible === true)
            .map(([name]) => name).join(", ") || (r.adaptive_shadow.status === "INVALID_DATA" ? "Geçersiz veri" : "Uygun aday yok"))
        : "—"]),
    assets: data.market.watch.map((r) => r.asset), assetColumn: 0,
    empty: "Solana’da kullanılabilir aday bulunamadı.",
  };
}

function makeTable({ headers, rows, empty, assets = [], assetColumn }, engine) {
  if (!rows.length) {
    const message = document.createElement("p");
    message.className = "empty";
    message.textContent = empty;
    return message;
  }
  const view = document.createElement("table");
  const head = view.createTHead().insertRow();
  for (const label of headers) {
    const cell = document.createElement("th");
    cell.scope = "col";
    cell.textContent = label;
    head.append(cell);
  }
  const body = view.createTBody();
  for (const [index, row] of rows.entries()) {
    const tr = body.insertRow();
    for (const [column, value] of row.entries()) {
      const cell = tr.insertCell();
      const asset = assets[index];
      if (column === assetColumn && asset) {
        const button = researchNode("button", value, "instrument-link");
        button.type = "button";
        button.dataset.asset = asset;
        button.setAttribute("aria-label", `${value} fiyat grafiğini aç`);
        button.addEventListener("click", () => selectInstrument(engine, asset, true));
        cell.append(button);
      } else {
        cell.textContent = value;
      }
    }
  }
  return view;
}

function render() {
  const engine = activePage();
  const { title, market, currency } = labels[engine];
  byId("title").textContent = title;
  byId("market").textContent = market;
  if (displayedPage !== engine) {
    displayedPage = engine;
    byId("watch-search").value = "";
    setWatchOpen(false);
  }
  for (const link of document.querySelectorAll("[data-page]")) {
    if (link.dataset.page === engine) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  }
  const marketView = marketPage(engine);
  renderMarketStrip();
  byId("trading-area").hidden = !marketView;
  byId("research-area").hidden = marketView;
  byId("workspace").dataset.market = marketView ? engine : "research";
  byId("watch-toggle").hidden = !marketView;
  if (!marketView) {
    byId("market-symbol").hidden = true;
    if (isV7Page(engine)) {
      byId("status").textContent = v7.failed ? "Veri yenilenemedi" : v7.data ? "" : "Yükleniyor";
      byId("status").dataset.state = v7.failed ? "error" : "ready";
      byId("updated").textContent = "";
      renderV7(byId("research-area"), engine, v7, legacy);
    } else {
      renderResearch(engine);
      loadResearch(engine);
    }
    return;
  }
  if (!dataset) return;
  if (engine !== "bealod" && bealodTables.has(table)) table = "watch";
  for (const button of document.querySelectorAll("[data-table]")) {
    button.hidden = engine !== "bealod" && bealodTables.has(button.dataset.table);
    button.setAttribute("aria-pressed", String(button.dataset.table === table));
  }
  const data = dataset[engine];
  byId("status").textContent = data.market.detail;
  byId("status").dataset.state = data.market.status;
  const updated = timestamp(data.market.updated);
  const stream = data.discovery ? " / PumpPortal · " + data.discovery.status : "";
  byId("updated").textContent = (data.market.updated ? "Son tarama · " + updated : updated) + stream;
  const money = (value) => value == null ? "—" : number(value) + " " + currency;
  byId("account-currency").textContent = currency;
  byId("equity").textContent = money(data.equity);
  byId("cash").textContent = money(data.account.cash);
  byId("pnl").textContent = money(data.account.realized);
  byId("pnl").className = Math.sign(Number(data.account.realized)) === -1 ? "negative" :
    Number(data.account.realized) > 0 ? "positive" : "";
  byId("position-count").textContent = data.positions.length + " / " + data.risk.max_positions;
  byId("risk-values").replaceChildren(...listRisk(data.risk));
  const tableArea = byId("table-area");
  const scrollLeft = tableArea.scrollLeft;
  const focused = tableArea.contains(document.activeElement) ? document.activeElement.dataset.asset : null;
  tableArea.replaceChildren(makeTable(tableData(engine, data), engine));
  tableArea.scrollLeft = scrollLeft;
  if (focused) {
    Array.from(tableArea.querySelectorAll("[data-asset]"))
      .find(node => node.dataset.asset === focused)?.focus({ preventScroll: true });
  }
  renderInstrument(engine, data);
  drawChart(data.history);
}

async function refreshV7() {
  try {
    v7 = { data: await json("/api/v7/dashboard") };
  } catch {
    v7 = { ...v7, failed: true };
  } finally {
    renderMarketStrip();
    if (isV7Page(activePage())) render();
    setTimeout(refreshV7, 10000);
  }
}

async function refreshLegacy() {
  try {
    legacy = await json("/api/v7/legacy");
  } catch {
    legacy = undefined;
  } finally {
    if (activePage() === "portfoy") render();
    setTimeout(refreshLegacy, 30000);
  }
}

async function refresh() {
  try {
    if (!marketPage(activePage())) return;
    dataset = await json("/api/dashboard");
    byId("notice").hidden = true;
    render();
  } catch {
    byId("notice").textContent = "Terminale ulaşılamadı. Görünen bilgiler güncel olmayabilir.";
    byId("notice").hidden = false;
  } finally {
    setTimeout(refresh, 10000);
  }
}

for (const button of document.querySelectorAll("[data-table]")) {
  button.addEventListener("click", () => {
    if (table !== button.dataset.table) byId("table-area").scrollLeft = 0;
    table = button.dataset.table;
    for (const item of document.querySelectorAll("[data-table]")) {
      item.setAttribute("aria-pressed", String(item === button));
    }
    render();
  });
}
window.addEventListener("hashchange", () => {
  byId("notice").hidden = true;
  render();
});
byId("instrument-select").addEventListener("change", (event) => selectInstrument(activePage(), event.target.value, false));
byId("watch-toggle").addEventListener("click", () => {
  setWatchOpen(byId("watch-toggle").getAttribute("aria-expanded") !== "true");
});
byId("watch-search").addEventListener("input", () => {
  const engine = activePage();
  if (dataset && marketPage(engine)) renderWatchlist(engine, dataset[engine]);
});
for (const button of document.querySelectorAll("[data-period]")) {
  button.addEventListener("click", () => {
    chartPeriod = Number(button.dataset.period);
    for (const period of document.querySelectorAll("[data-period]")) {
      period.setAttribute("aria-pressed", String(period === button));
    }
    const engine = activePage();
    if (dataset && marketPage(engine)) renderInstrument(engine, dataset[engine]);
  });
}
window.addEventListener("resize", () => {
  const engine = activePage();
  if (!dataset || !marketPage(engine)) return;
  drawChart(dataset[engine].history);
  renderInstrument(engine, dataset[engine]);
});
render();
refresh();
refreshV7();
refreshLegacy();
if ("serviceWorker" in navigator) {
  navigator.serviceWorker.register("/sw.js").catch(() => {});
}
