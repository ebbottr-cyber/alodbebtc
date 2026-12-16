const byId = (id) => document.getElementById(id);
const labels = {
  bealod: { title: "BEALOD", market: "SOLANA · MEME COIN", currency: "USD" },
  etre: { title: "ETRE", market: "BINANCE · USDⓈ-M FUTURES", currency: "USDT" },
};
const number = (value, digits = 2) => value == null ? "—" :
  new Intl.NumberFormat("tr-TR", { maximumFractionDigits: digits }).format(Number(value));
const percent = (value) => value == null ? "—" : "%" + number(value * 100, 1);
const timestamp = (ts) => ts ? new Date(ts * 1000).toLocaleString("tr-TR") : "—";
const direction = (side) => ({ long: "Long", short: "Short", flat: "Nötr" })[side] ?? "—";
let dataset;
let table = "watch";

function activeEngine() {
  return location.hash === "#etre" ? "etre" : "bealod";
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
    empty: "Açık paper pozisyonu bulunmuyor.",
  };
  if (table === "fills") return {
    headers: ["Zaman", "Varlık", "İşlem", "Yön", "Dolum", "Ücret", "Net K/Z", "Gerekçe"],
    rows: data.fills.map((r) => [timestamp(r.ts), r.symbol, r.action, direction(r.direction),
      number(r.price, 12), number(r.fee), number(r.pnl), r.reason]),
    empty: "Henüz paper işlem kaydı oluşmadı.",
  };
  if (engine === "etre") return {
    headers: ["Kontrat", "Alış", "Satış", "ETRE yönü", "Son gözlem"],
    rows: data.market.watch.map((r) => [r.symbol, number(r.bid, 8), number(r.ask, 8),
      direction(r.signal), timestamp(r.observed)]),
    empty: "Binance USDⓈ-M fiyatı bekleniyor.",
  };
  return {
    headers: ["Varlık", "Doğrulanmış USD", "Fiyat kontrolü", "Giriş riski", "İşlem zamanı",
      "DEX gözlemi (USD)", "5 dk değişim", "5 dk hacim", "Likidite", "Sinyal", "Mint"],
    rows: data.market.watch.map((r) => [r.symbol, number(r.price, 12), r.data_status ?? "—",
      r.risk_status ?? "—", timestamp(r.source_at), number(r.dex_price, 12),
      r.change == null ? "—" : percent(r.change / 100), number(r.volume),
      number(r.liquidity), direction(r.signal), r.asset]),
    empty: "Solana’da kullanılabilir aday bulunamadı.",
  };
}

function makeTable({ headers, rows, empty }) {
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
  for (const row of rows) {
    const tr = body.insertRow();
    for (const value of row) tr.insertCell().textContent = value;
  }
  return view;
}

function render() {
  const engine = activeEngine();
  const { title, market, currency } = labels[engine];
  byId("title").textContent = title;
  byId("top-engine").textContent = title;
  byId("market").textContent = market;
  for (const link of document.querySelectorAll("[data-engine]")) {
    if (link.dataset.engine === engine) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  }
  if (!dataset) return;
  const data = dataset[engine];
  byId("status").textContent = data.market.detail;
  byId("status").dataset.state = data.market.status;
  const updated = timestamp(data.market.updated);
  byId("updated").textContent = data.market.updated ? "Son tarama · " + updated : updated;
  const money = (value) => value == null ? "—" : number(value) + " " + currency;
  byId("equity").textContent = money(data.equity);
  byId("cash").textContent = money(data.account.cash);
  byId("pnl").textContent = money(data.account.realized);
  byId("pnl").className = Math.sign(Number(data.account.realized)) === -1 ? "negative" :
    Number(data.account.realized) > 0 ? "positive" : "";
  byId("position-count").textContent = data.positions.length + " / " + data.risk.max_positions;
  byId("risk-values").replaceChildren(...listRisk(data.risk));
  byId("table-area").replaceChildren(makeTable(tableData(engine, data)));
  drawChart(data.history);
}

async function refresh() {
  try {
    const response = await fetch("/api/dashboard", { signal: AbortSignal.timeout(8000) });
    if (!response.ok) throw new Error(response.status);
    dataset = await response.json();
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
    table = button.dataset.table;
    for (const item of document.querySelectorAll("[data-table]")) {
      item.setAttribute("aria-pressed", String(item === button));
    }
    render();
  });
}
window.addEventListener("hashchange", render);
window.addEventListener("resize", () => dataset && drawChart(dataset[activeEngine()].history));
render();
refresh();
