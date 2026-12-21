const marketNames = {
  freqai: "FREQAI · Binance Futures", kaiser: "KAISER · Solana Meme",
  bist: "BIST", nasdaq: "NASDAQ",
};
const accounts = {
  equity: "Toplam portföy", cash: "Kullanılabilir bakiye", realized: "Gerçekleşen K/Z",
  unrealized: "Gerçekleşmemiş K/Z", daily_pnl: "Günlük K/Z", weekly_pnl: "Haftalık K/Z",
  monthly_pnl: "Aylık K/Z", open_positions: "Açık pozisyon", trade_count: "İşlem sayısı",
  win_rate: "Kazanma oranı", scanned_assets: "Taranan varlık",
};
const models = {
  connection: "AI bağlantısı", active_model: "Aktif model", active_version: "Aktif sürüm",
  shadow_model: "Shadow model", shadow_version: "Shadow sürüm", training_state: "Eğitim",
  training_pct: "Eğitim ilerlemesi", training_rows: "Eğitim veri miktarı", last_train_at: "Son eğitim",
  next_train_at: "Sonraki eğitim", ram_bytes: "Model belleği", validation_metric: "Performans metriği",
  validation_value: "Performans", academy_status: "Akademi bağlantısı",
};

function node(tag, value, style) {
  const element = document.createElement(tag);
  if (value != null) element.textContent = value;
  if (style) element.className = style;
  return element;
}

const number = (value) => value == null ? "—" :
  new Intl.NumberFormat("tr-TR", { maximumFractionDigits: 4 }).format(value);
const stamp = (value) => value == null ? "—" : new Date(value * 1000).toLocaleString("tr-TR");
const ram = (value) => value == null ? "—" : number(value / 1048576) + " MiB";

function describe(fields) {
  const list = node("dl", null, "metrics");
  for (const [label, value] of fields) {
    const row = node("div");
    row.append(node("dt", label), node("dd", value ?? "—"));
    list.append(row);
  }
  return list;
}

function chart(history) {
  const points = (history ?? []).filter((point, index, rows) => point.bucket !== rows[index - 1]?.bucket);
  if (points.length < 2) return node("p", "Grafik için iki özsermaye kaydı gerekir.", "empty");
  const canvas = node("canvas", null, "v7-chart");
  canvas.setAttribute("role", "img");
  canvas.width = 720;
  canvas.height = 126;
  const values = points.map(point => point.value);
  const min = Math.min(...values);
  const max = Math.max(...values);
  const elapsed = points.at(-1).bucket - points[0].bucket;
  canvas.setAttribute("aria-label", `Özsermaye geçmişi, ${stamp(points[0].bucket)} – ${stamp(points.at(-1).bucket)}, ${number(min)} – ${number(max)}`);
  const context = canvas.getContext("2d");
  context.strokeStyle = "#62e6be";
  context.lineWidth = 2;
  context.beginPath();
  points.forEach((point, index) => {
    const x = 12 + 696 * (point.bucket - points[0].bucket) / elapsed;
    const y = max === min ? 63 : 112 - 98 * (point.value - min) / (max - min);
    if (index === 0) context.moveTo(x, y);
    else context.lineTo(x, y);
  });
  context.stroke();
  return canvas;
}

function table(title, headers, rows, empty) {
  const section = node("section", null, "card v7-section");
  section.append(node("h2", title));
  if (!rows.length) {
    section.append(node("p", empty, "empty"));
    return section;
  }
  const wrap = node("div", null, "table-area");
  const view = node("table");
  const head = view.createTHead().insertRow();
  for (const label of headers) {
    const header = node("th", label);
    header.scope = "col";
    head.append(header);
  }
  const body = view.createTBody();
  for (const values of rows) {
    const row = body.insertRow();
    for (const value of values) row.append(node("td", value ?? "—"));
  }
  wrap.append(view);
  section.append(wrap);
  return section;
}

function accountCard(id, data, failed, detail) {
  const card = node("article", null, "card v7-section");
  const name = node("a", marketNames[id]);
  name.href = "#" + id;
  const title = node("h2");
  title.append(name);
  const status = node("p", failed ? "STALE · Panel bağlantısı" : data?.status ?? "UNKNOWN", "state");
  status.setAttribute("role", "status");
  const age = data?.data_at == null ? "—" : number(Math.max(0, Math.floor(Date.now() / 1000) - data.data_at)) + " sn";
  const account = data?.account ?? {};
  const fields = Object.entries(accounts).map(([key, label]) => {
    const value = account[key];
    if (value == null && key === "open_positions" && data?.database_status === "READY") {
      return [label, number(data.positions.length)];
    }
    if (value == null) return [label, "—"];
    if (key === "win_rate") return [label, "%" + number(value * 100)];
    if (key.endsWith("positions") || key.endsWith("count") || key === "scanned_assets") return [label, number(value)];
    return [label, [number(value), data.currency].filter(Boolean).join(" ")];
  });
  const freshness = failed && data?.data_at ? "STALE" : data?.data_status ?? "UNAVAILABLE";
  fields.push(["Veri tazeliği", freshness + " · " + age],
              ["AI eğitimi", data?.ai?.training_state ?? (data?.status === "TRAINING" ? "TRAINING" : "—")],
              ["Açık pozisyon limiti", data?.max_positions == null ? "—" :
                `${data.max_positions}${!failed && data.limit_verified ? "" : " · doğrulanmadı"}`]);
  if (detail) fields.push(["Motor belleği", ram(data?.rss_bytes)], ["Son heartbeat", stamp(data?.heartbeat_at)]);
  card.append(title, status, describe(fields), chart(data?.history));
  return card;
}

function academyCard(data) {
  const card = node("section", null, "card v7-section");
  card.append(node("h2", "AI ve Akademi"));
  const ai = data?.ai ?? {};
  const fields = Object.entries(models).map(([key, label]) => {
    const value = ai[key];
    if (key.endsWith("_at")) return [label, stamp(value)];
    if (key === "ram_bytes") return [label, ram(value)];
    if (key === "training_pct") return [label, value == null ? "—" : "%" + number(value)];
    return [label, value];
  });
  const progress = data?.training;
  if (progress) fields.push(
    ["Modeli doğrulanan pariteler", progress.trained_pairs + " / " + progress.configured_pairs],
    ["Model kapsamı", "%" + number(progress.coverage_pct)],
    ["Etkin çevrim", progress.cycle_pct == null ? "—" : "%" + number(progress.cycle_pct)],
    ["Eğitilen parite", progress.active_pair],
    ["Son model kaydı", stamp(progress.last_model_at)],
  );
  const research = data?.research;
  if (research) {
    fields.push(["Shadow araştırma durumu", research.status], ["Shadow araştırma sürümü", research.version],
                ["Shadow model verisi", research.rows], ["Shadow eğitimi", stamp(research.trained_at)]);
    for (const candidate of research.candidates ?? []) {
      fields.push([candidate.model, `Dengeli doğruluk ${number(candidate.balanced_accuracy)} · Net ortalama ${number(candidate.net_mean)}`]);
    }
  }
  card.append(describe(fields));
  return card;
}

export function isV7Page(page) {
  return page === "portfoy" || Object.hasOwn(marketNames, page);
}

export function renderV7(panel, page, resources, legacy) {
  const markets = resources.data?.markets ?? {};
  if (page === "portfoy") {
    const grid = node("div", null, "research-grid v7-grid");
    for (const id of Object.keys(marketNames)) grid.append(accountCard(id, markets[id], resources.failed));
    const transition = node("section", null, "card v7-section");
    transition.append(node("h2", "ETRE ve BEALOD geçişi"), describe([
      ["ETRE açık pozisyon", number(legacy?.etre?.open_positions)],
      ["BEALOD açık pozisyon", number(legacy?.bealod?.open_positions)],
    ]));
    panel.replaceChildren(grid, transition);
    return;
  }
  const data = markets[page];
  panel.replaceChildren(
    accountCard(page, data, resources.failed, true),
    academyCard(data),
    table("Model sinyalleri", ["Varlık", "Sinyal", "Gözlem", "Skor"],
      (resources.failed ? [] : data?.signals ?? []).filter(row => row.expires_at > Date.now() / 1000)
        .map(row => [row.asset, row.signal, stamp(row.observed_at), number(row.score)]),
      "Geçerlilik süresi içinde model sinyali bulunmuyor."),
    table("Shadow sinyalleri", ["Varlık", "Sinyal", "Gözlem", "Skor"],
      (resources.failed ? [] : data?.shadow_signals ?? []).filter(row => row.expires_at > Date.now() / 1000)
        .map(row => [row.asset, row.signal, stamp(row.observed_at), number(row.score)]),
      "Geçerlilik süresi içinde shadow sinyali bulunmuyor."),
    table("Açık pozisyonlar", ["Varlık", "Yön", "Giriş", "Teminat", "K/Z"],
      (data?.positions ?? []).map(row => [row.asset, row.side, number(row.entry), number(row.stake), number(row.pnl)]),
      "Gösterilecek açık pozisyon kaydı yok."),
    table("İşlem geçmişi", ["Varlık", "Zaman", "K/Z"],
      (data?.trades ?? []).map(row => [row.asset, typeof row.timestamp === "number" ? stamp(row.timestamp) : row.timestamp, number(row.pnl)]),
      "Gösterilecek işlem kaydı yok."),
  );
}
