const paths = {
  overview:"m3 10 9-7 9 7v10H3z m6 10v-6h6v6", portfolio:"M3 6h16a2 2 0 0 1 2 2v11H3z M3 6V4l14-2v4 M16 11h5v4h-5z",
  freqai:"m12 2 4 4-4 4-4-4z m0 12 4 4-4 4-4-4z m-6-6 4 4-4 4-4-4z m12 0 4 4-4 4-4-4z",
  kaiser:"M7 4h14l-4 4H3z M3 10h14l4 4H7z M7 16h14l-4 4H3z",
  bist:"M3 9h18L12 3z M4 20h16 M6 10v7 M10 10v7 M14 10v7 M18 10v7", nasdaq:"M4 20V8h4v12 m2 0V3h4v17 m2 0V10h4v10",
  positions:"M4 5h16v14H4z m0 5h16 m-11 0v9 m6-9v9", trades:"M4 12a8 8 0 1 1 2 5 M4 7v5h5 m3-5v5l3 2",
  academy:"m2 9 10-5 10 5-10 5z m4 2v5l6 3 6-3v-5 m4-2v7", training:"M9 3h6 m-5 0v6l-6 9a2 2 0 0 0 2 3h12a2 2 0 0 0 2-3l-6-9V3 M8 14h8",
  learning:"M3 12h4l3-6 4 12 3-6h4", optimization:"M4 5h16 M4 12h16 M4 19h16 M8 3v4 m8 3v4 m-5 3v4",
  backtests:"M3 19h18 M5 15l5-5 4 2 6-7 M16 5h4v4", data:"M4 7c0-5 16-5 16 0s-16 5-16 0z m0 0v10c0 5 16 5 16 0V7 M4 12c0 5 16 5 16 0",
  risk:"m12 3 8 3v6c0 4-3 7-8 9-5-2-8-5-8-9V6z m-3 9 2 2 4-4", system:"M4 4h16v12H4z m8 12v4 m-4 0h8",
  services:"M4 5h16v5H4z m0 9h16v5H4z m3-12h2 m-2 9h2", events:"M5 17h14l-2-4V9a5 5 0 0 0-10 0v4z m5 3h4",
  reports:"M6 3h8l4 4v14H6z m8-18v5h4 M9 12h6 m-6 4h6", settings:"M12 4v3 m0 10v3 M4 12h3 m10 0h3 M6 6l2 2 m8 8 2 2 M6 18l2-2 m8-8 2-2 M8 12a4 4 0 1 0 8 0 4 4 0 0 0-8 0z",
  archive:"M4 4h16v4H4z m2 4v12h12V8 m-8 5h4", panel:"M3 5h18v14H3z m6-14v14", menu:"M4 6h16 M4 12h16 M4 18h16",
  clock:"M12 3a9 9 0 1 0 0 18 9 9 0 1 0 0-18z m0 4v5l4 2", refresh:"M20 8a8 8 0 1 0 0 8 M20 3v5h-5",
  arrow:"M4 12h15 m-6-6 6 6-6 6", info:"M12 3a9 9 0 1 0 0 18 9 9 0 1 0 0-18z m0 8v5 m0-8h.01",
  grid:"M3 3h7v7H3z m11 0h7v7h-7z M3 14h7v7H3z m11 0h7v7h-7z",
  target:"M12 3a9 9 0 1 0 0 18 9 9 0 1 0 0-18z m0 5a4 4 0 1 0 0 8 4 4 0 1 0 0-8z",
};
paths.bell = paths.events;
const icon = name => `<svg class="icon" aria-hidden="true" viewBox="0 0 24 24"><path d="${paths[name] || paths.data}"/></svg>`;
const groups = [
  ["Terminal", {overview:"Genel Bakış", portfolio:"Portföy Merkezi", positions:"Açık Pozisyonlar", trades:"İşlem Geçmişi"}],
  ["Piyasalar", {freqai:"Binance — FREQAI", kaiser:"Solana — KAISER", bist:"BIST", nasdaq:"NASDAQ"}],
  ["Araştırma", {academy:"Merkezi AI Akademi", training:"Model Eğitim Merkezi", learning:"Sürekli Öğrenme",
    optimization:"Strateji Laboratuvarı", backtests:"Backtest Merkezi", data:"Veri Merkezi"}],
  ["Operasyon", {risk:"Risk Yönetimi", system:"VPS Kaynakları", services:"Sistem Servisleri", events:"Bildirimler",
    reports:"Raporlar", settings:"Ayarlar"}],
];
const labels = Object.assign({}, ...groups.map(([, items]) => items));
const marketInfo = {
  freqai:["FREQAI","Binance Futures","USDT"], kaiser:["KAISER","Solana Meme Coin","USD"],
  bist:["BIST","Auto Paper","TRY"], nasdaq:["NASDAQ","Auto Paper","USD"],
};
const words = {
  RUNNING:"Çalışıyor", TRAINING:"Eğitimde", DOWNLOADING:"Veri alıyor", WAITING:"Bekliyor", STOPPED:"Durdu",
  OFFLINE:"Çevrimdışı", UNKNOWN:"Doğrulanmadı", STALE:"Güncel değil", FRESH:"Güncel", UNAVAILABLE:"Veri yok",
  "RAM HOLD":"RAM bekliyor", ERROR:"Hata", COMPLETED:"Tamamlandı", FAILED:"Başarısız", HOLD:"HOLD",
  INSUFFICIENT_DATA:"Veri yetersiz", PENDING_VALIDATION:"Doğrulama bekliyor", PENDING_RESOURCES:"Kaynak bekliyor",
  PENDING_LOCK:"Kilit bekliyor", PROMOTION_REJECTED:"Terfi reddedildi", SHADOW_REVIEW:"Araştırma incelemesi",
  PRESENT:"Kilit dosyası mevcut", Ready:"Hazır", Running:"Çalışıyor", Disabled:"Devre dışı", Queued:"Kuyrukta",
  LONG:"Long", SHORT:"Short", WAIT:"Bekle", INVALID:"Geçersiz", classification:"Sınıflandırma", regression:"Regresyon",
  POSITION_LIMIT:"Pozisyon limiti aşıldı", STALE_SOURCE:"Veri güncel değil", ENGINE_UNAVAILABLE:"Motor bağlantı hatası",
  PAPER_TRADE:"Paper işlem kaydı", RAM_LIMIT:"RAM eşiği", DISK_LIMIT:"Disk eşiği", LOCK_PRESENT:"Akademi kilit dosyası",
  collection:"Veri toplama", features:"Özellik üretimi", labeling:"Etiketleme", data_validation:"Veri doğrulama",
  training:"Model eğitimi", backtest:"Backtest", optimization:"Optimizasyon", validation:"Model doğrulama",
  registry:"Model kaydı", reporting:"Raporlama",
};
const fields = {
  equity:"Özsermaye", starting_capital:"Başlangıç sermayesi", cash:"Nakit", available_capital:"Kullanılabilir sermaye",
  used_capital:"Kullanılan sermaye", realized:"Gerçekleşen PnL", unrealized:"Gerçekleşmemiş PnL", daily_pnl:"Günlük K/Z",
  weekly_pnl:"Haftalık K/Z", monthly_pnl:"Aylık K/Z", total_pnl:"Toplam K/Z", commission:"Komisyon", slippage:"Kayma",
  market:"Piyasa", asset:"Varlık", side:"Yön", strategy:"Strateji", entry:"Giriş", exit:"Çıkış", stake:"Teminat",
  pnl:"PnL", currency:"Para birimi", timestamp:"Zaman", data_status:"Veri durumu", mark:"Mark fiyatı",
  liquidation:"Likidasyon", leverage:"Kaldıraç", stop_loss:"Stop-loss", funding:"Fonlama", reason:"Neden",
  name:"Ad", state:"Durum", source:"Kaynak", observed_at:"Gözlem zamanı", age_seconds:"Yaş", usd_per_unit:"Birim başına USD",
  rows:"Veri seti", train_rows:"Eğitim", test_rows:"Test", trained_at:"Eğitim zamanı", sample_count:"Kayıt",
  model:"Model", model_type:"Model türü", version:"Sürüm", accuracy:"Accuracy", baseline:"Baseline", auc:"ROC AUC",
  approved_labels:"Onaylı etiket", stage:"Aşama", validation:"Doğrulama", first_at:"İlk görülme", last_at:"Son görülme",
  type:"Olay", next_run:"Sonraki çalışma", last_run:"Son çalışma", last_result:"Sonuç kodu",
  max_positions:"Etkin limit", target_positions:"Hedef limit", open_positions:"Açık pozisyon", over_limit:"Limit aşıldı",
  exposure:"Maruziyet", daily_loss_limit:"Günlük zarar limiti", max_drawdown:"Maksimum düşüş",
};
const initialStages = ["collection","features","labeling","data_validation","training","backtest","optimization","validation","registry","reporting"];
const currencies = ["USD","USDT","TRY"];
const number = new Intl.NumberFormat("tr-TR",{maximumFractionDigits:2});
const tiny = new Intl.NumberFormat("tr-TR",{maximumFractionDigits:8});
const stampFormatter = new Intl.DateTimeFormat("tr-TR",{dateStyle:"short",timeStyle:"short",timeZone:"Europe/Istanbul"});
const clock = new Intl.DateTimeFormat("tr-TR",{hour:"2-digit",minute:"2-digit",second:"2-digit",timeZone:"Europe/Istanbul"});
const esc = value => String(value ?? "—").replace(/[&<>"']/g, char => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"})[char]);
const finite = value => typeof value === "number" && Number.isFinite(value);
const fmt = value => finite(value) ? number.format(value) : "—";
const amount = (value, unit) => finite(value) ? fmt(value) + (currencies.includes(unit) ? " " + unit : "") : "—";
const percent = value => finite(value) ? new Intl.NumberFormat("tr-TR",{style:"percent",maximumFractionDigits:2}).format(value) : "—";
const word = value => words[value] || value || "—";
const timeLabel = value => {
  if (!value) return "—";
  const date = new Date(finite(value) ? value * 1000 : value);
  return Number.isFinite(date.getTime()) ? stampFormatter.format(date) : String(value);
};
const val = (input, key) => {
  if (input == null) return "—";
  if (key === "market") return marketInfo[input]?.[0] || input;
  if (key === "at" || key === "time" || /(?:_at|timestamp|_run)$/.test(key)) return timeLabel(input);
  if (typeof input === "boolean") return input ? "Evet" : "Hayır";
  if (finite(input) && ["accuracy","baseline","precision","recall","f1"].includes(key)) return percent(input);
  return finite(input) ? tiny.format(input) : word(input);
};
const tone = value => value > 0 ? "positive" : value < 0 ? "negative" : "";
const pill = (name, style = "") => `<span class="pill ${style}"><i></i>${esc(name)}</span>`;
const marketStatus = value => pill(word(value || "UNKNOWN"), ["RUNNING","TRAINING"].includes(value) ? "good" :
  ["ERROR","OFFLINE"].includes(value) ? "bad" : ["STALE","WAITING","RAM HOLD","DOWNLOADING"].includes(value) ? "warn" : "");
const heading = (name, shape, action = "") => `<div class="surface-header"><h2>${icon(shape)}${name}</h2>${action}</div>`;
const link = (key, label) => `<a class="text-link" href="#${key}">${label} ${icon("arrow")}</a>`;
const outline = (key, label) => `<a class="outline" href="#${key}">${label} ${icon("arrow")}</a>`;
const empty = label => `<p class="empty">${label || "Veri yok"}</p>`;
const line = (name, value, style = "") => `<div class="statline"><span>${name}</span><b class="${style}">${esc(value)}</b></div>`;
const metric = (label, value) => `<div class="metric-box"><span class="muted">${label}</span><strong>${esc(value)}</strong></div>`;

const content = document.querySelector("#content");
const demo = document.body.hasAttribute("data-demo");
const apiBase = demo ? "/demo/api/v7/" : "/api/v7/";
const sidebar = document.querySelector("#sidebar");
document.querySelector("#navigation").innerHTML = groups.map(([name, pages]) =>
  `<div class="nav-group">${name}</div>` + Object.entries(pages).map(([key, label]) =>
    `<a href="#${key}" data-page="${key}" title="${label}">${icon(key)}<span>${label}</span></a>`).join("")).join("");
document.querySelector("#bottom").innerHTML = [["overview","Özet"],["portfolio","Portföy"],["positions","Pozisyonlar"],["academy","Akademi"]]
  .map(([key, label]) => `<a href="#${key}" data-page="${key}">${icon(key)}${label}</a>`).join("");
document.querySelectorAll("[data-icon]").forEach(el => { el.innerHTML = icon(el.dataset.icon); });
const mobile = matchMedia("(max-width: 820px)");
const toggle = document.querySelector("#open-menu");
const overlay = document.querySelector("#overlay");
function menu(open) {
  sidebar.classList.toggle("open", open);
  sidebar.inert = mobile.matches && !open;
  overlay.hidden = !open;
  toggle.setAttribute("aria-expanded", String(open));
}
menu(false);
mobile.addEventListener("change", () => menu(false));
toggle.addEventListener("click", () => {
  menu(!sidebar.classList.contains("open"));
  if (sidebar.classList.contains("open")) sidebar.querySelector(".brand").focus();
});
overlay.addEventListener("click", () => { menu(false); toggle.focus(); });
document.addEventListener("keydown", event => {
  if (event.key === "Escape" && sidebar.classList.contains("open")) { menu(false); toggle.focus(); }
});
const collapse = document.querySelector("#collapse");
function collapseMenu(collapsed) {
  document.body.classList.toggle("collapsed", collapsed);
  collapse.setAttribute("aria-expanded", String(!collapsed));
  collapse.setAttribute("aria-label", collapsed ? "Yan menüyü genişlet" : "Yan menüyü daralt");
}
collapseMenu(localStorage.getItem("navy-collapsed") === "1");
collapse.addEventListener("click", () => {
  const next = !document.body.classList.contains("collapsed");
  collapseMenu(next);
  localStorage.setItem("navy-collapsed", next ? "1" : "0");
});
const displayClock = () => { document.querySelector("#clock").textContent = clock.format(new Date()); };
displayClock();
setInterval(displayClock, 1000);

const timeframes = {"1G":1,"7G":7,"30G":30,"90G":90,"YTD":0,"Tümü":Infinity};
let frame = "30G";
let period = 1;
let page = 1;
let query = new URLSearchParams();
let asset = "";
let section = "";
let loaded = null;
let active = null;

function chart(series, spark = false) {
  const points = series.filter(pt => finite(pt.value) && finite(pt.bucket ?? pt.at)).slice(-600);
  if (points.length < 2) return spark ? '<div class="spark"><p>Performans geçmişi yok</p></div>' :
    `<div class="chart"><p class="chart-empty">${icon("backtests")}Grafik için yeterli doğrulanmış geçmiş yok.</p></div>`;
  const lo = Math.min(...points.map(pt => pt.value)), hi = Math.max(...points.map(pt => pt.value));
  const first = points[0].bucket ?? points[0].at, last = points.at(-1).bucket ?? points.at(-1).at;
  const x = pt => last === first ? 0 : 3 + 594 * ((pt.bucket ?? pt.at) - first) / (last - first);
  const y = pt => hi === lo ? 75 : 142 - 133 * (pt.value - lo) / (hi - lo);
  const coordinates = points.map(pt => `${x(pt).toFixed(2)},${y(pt).toFixed(2)}`).join(" ");
  return `<div class="${spark ? "spark" : "chart"}"${spark ? "" : ' tabindex="0" aria-label="Özsermaye grafiği, noktalar için ok tuşlarını kullanın"'}>
    <svg class="plot" viewBox="0 0 600 150" preserveAspectRatio="none" role="img" aria-label="Kayıtlı zaman serisi">
      <polygon fill="#2563eb1d" points="${x(points[0])},150 ${coordinates} ${x(points.at(-1))},150"/>
      <polyline fill="none" stroke="#2563eb" stroke-width="2" vector-effect="non-scaling-stroke" points="${coordinates}"/>
      ${spark ? "" : points.map(pt => `<circle cx="${x(pt)}" cy="${y(pt)}" r="3" fill="#2563eb" opacity="0" data-detail="${esc(timeLabel(pt.bucket ?? pt.at) + " · " + fmt(pt.value))}"/>`).join("")}
    </svg>${spark ? "" : "<output hidden></output>"}
  </div>`;
}
function interactiveCharts() {
  for (const node of content.querySelectorAll(".chart:has(output)")) {
    const dots = [...node.querySelectorAll("circle")];
    const output = node.querySelector("output");
    let selected = -1;
    function select(index) {
      dots[selected]?.setAttribute("opacity", 0);
      selected = index;
      output.hidden = index < 0;
      if (index < 0) return;
      dots[index].setAttribute("opacity", 1);
      output.textContent = dots[index].dataset.detail;
    }
    node.addEventListener("pointermove", event => {
      const bounds = node.getBoundingClientRect();
      const x = (event.clientX - bounds.left) / bounds.width * 600;
      const index = dots.reduce((nearest, dot, i) =>
        Math.abs(Number(dot.getAttribute("cx")) - x) < Math.abs(Number(dots[nearest].getAttribute("cx")) - x) ? i : nearest, 0);
      select(index);
    });
    node.addEventListener("pointerleave", () => select(-1));
    node.addEventListener("keydown", event => {
      if (!["ArrowLeft","ArrowRight"].includes(event.key)) return;
      event.preventDefault();
      select(Math.min(dots.length - 1, Math.max(0, selected + (event.key === "ArrowLeft" ? -1 : 1))));
    });
  }
}

function hero(title, subtitle, updated = null) {
  return `<div class="hero"><div><p class="eyebrow">ALODBEBTC V7</p><h1>${title}</h1><p class="subtitle">${subtitle}</p></div>
    <div class="hero-status">${pill("Paper Trading","paper")}${pill("Gerçek emirler kapalı")}
    ${updated ? pill("Güncelleme · " + timeLabel(updated)) : ""}</div></div>`;
}
function engine(name, item = {}) {
  const [code, label, unit] = marketInfo[name];
  const account = item.account || {};
  const fx = item.currency_verified ? unit : item.currency;
  const data = item.data_status === "STALE" ? "Geçmiş görüntü" : word(item.data_status || "UNAVAILABLE");
  const open = account.open_positions;
  const cap = item.max_positions;
  const signalCount = account.buy_signals ?? (item.signals?.length ? item.signals.filter(row => row.signal === "LONG").length : null);
  const sellCount = account.sell_signals ?? (item.signals?.length ? item.signals.filter(row => row.signal === "SHORT").length : null);
  return `<article class="engine" data-market="${name}">
    <div class="engine-header"><div class="engine-ident"><span class="market-mark">${icon(name)}</span><div><h3>${code}</h3><p>${label} · ${unit}</p></div></div>${marketStatus(item.status)}</div>
    <div class="engine-balance"><div><span class="hint">Portföy değeri</span><strong>${amount(account.equity,fx)}</strong></div>
      <div><span class="hint">Günlük K/Z</span><b class="${tone(account.daily_pnl)}">${amount(account.daily_pnl,fx)}</b></div></div>
    <div class="engine-stats">
      ${line("Başlangıç",amount(account.starting_capital,fx))}${line("Kullanılabilir",amount(account.available_capital,fx))}
      ${line("Gerçekleşen",amount(account.realized,fx),tone(account.realized))}${line("Açık PnL",amount(account.unrealized,fx),tone(account.unrealized))}
      ${line("Tarama",fmt(account.scanned_assets))}${line("Kazanma oranı",percent(account.win_rate))}
      ${line("Toplam K/Z",amount(account.total_pnl,fx),tone(account.total_pnl))}${line("Alım / satım",fmt(signalCount) + " / " + fmt(sellCount))}
    </div>
    <div class="capacity"><p>Pozisyon kapasitesi <b>${fmt(open)} / ${fmt(cap)}</b></p><div class="track">
      ${finite(open) && cap > 0 ? `<progress max="${cap}" value="${Math.max(0,open)}" aria-label="Pozisyon kapasitesi"></progress>` : ""}</div></div>
    <div class="engine-meta">
      ${line("Otomatik paper",item.automation == null ? "—" : item.automation ? "Açık" : "Kapalı")}
      ${line("Aktif stratejiler",item.strategies?.join(", ") || "—")}
      ${line("AI modeli",item.training ? fmt(item.training.trained_pairs) + "/" + fmt(item.training.configured_pairs) + " kayıt" : word(item.ai?.training_state))}
      ${line("Son eğitim",timeLabel(item.training?.last_model_at ?? item.ai?.last_train_at))}
      ${line("Son işlem",timeLabel(item.last_trade_at ?? item.trades?.[0]?.timestamp))}
      ${line("Veri güncellemesi",item.data_at ? timeLabel(item.data_at) + " · " + data : data)}
    </div>
    ${chart(item.history || [],true)}
    <div class="engine-foot">${link("academy","AI Akademi")}${outline(name,"Ayrıntılar")}</div>
  </article>`;
}
function flow(academy, markets = {}, expanded = false) {
  const workflow = academy?.data?.workflow ?? initialStages.map(stage => ({stage}));
  return `<section class="surface">${heading("Merkezi AI Akademi V5","academy",expanded ? "" : link("academy","Akademi"))}
    <div class="flow-sources">${Object.keys(marketInfo).map(name => `<a href="#${name}"><b>${marketInfo[name][0]}</b>
      <small>${esc(word(markets[name]?.ai?.academy_status || markets[name]?.data_status || "UNAVAILABLE"))}</small></a>`).join("")}</div>
    <div class="flow-join">Merkezi araştırma ve doğrulama</div>
    <div class="flow-list ${expanded ? "wide" : ""}">${workflow.map(row =>
      `<div class="flow-step"><b>${esc(word(row.stage))}</b><small>${esc(word(row.state || "UNAVAILABLE"))}</small></div>`).join("")}</div>
  </section>`;
}
function chartPanel(history, overview = false) {
  const now = Date.now();
  const start = frame === "YTD" ? Date.UTC(new Date(now).getUTCFullYear(),0,1) : now - timeframes[frame] * 86400000;
  const series = history.filter(pt => pt.bucket * 1000 >= start);
  return `<section class="surface">${heading(overview ? "Portföy Performansı" : "Özsermaye geçmişi","backtests",
    `<div class="filters" aria-label="Grafik zaman aralığı">${Object.keys(timeframes).map(label =>
      `<button type="button" data-frame="${label}" aria-pressed="${frame === label}">${label}</button>`).join("")}</div>`)}
    ${chart(series)}<p class="chart-note">USD · Ortak kayıt zamanları ve doğrulanmış kurlar</p></section>`;
}
function overview(result) {
  const info = result.data, portfolio = info.portfolio, totals = portfolio.totals;
  const unavailable = result.data_status === "UNAVAILABLE";
  const tiles = [
    ["portfolio","Toplam portföy",amount(totals.equity,"USD"),"USD cinsinden"],["backtests","Günlük K/Z",amount(totals.daily_pnl,"USD"),"Bugün"],
    ["trades","Gerçekleşen PnL",amount(totals.realized,"USD"),"Kapanan işlemler"],["learning","Gerçekleşmemiş PnL",amount(totals.unrealized,"USD"),"Açık pozisyonlar"],
    ["positions","Açık pozisyon",fmt(portfolio.open_positions),"Dört piyasa"],["data","Toplam işlem",fmt(portfolio.trade_count),"Dört piyasa"],
    ["target","Kazanma oranı",percent(portfolio.win_rate),"Kapanan işlemler"],["academy","AI Akademi",info.academy.observed_at ? "Kayıt var" : "—","Merkezi AI Akademi V5"],
  ];
  return hero("Navy Control Center","Paper işlem, portföy ve merkezi model araştırması.",result.observed_at) +
    (unavailable ? `<div class="banner">${icon("info")}Güncel piyasa verisi yok. Sonuçlar kaynak bağlantısı doğrulandığında gösterilir.</div>` : "") +
    `<div class="kpis">${tiles.map(([symbol,label,value,detail]) => `<article class="kpi">${icon(symbol)}<span class="muted">${label}</span><strong>${esc(value)}</strong><span class="muted">${detail}</span></article>`).join("")}</div>
    <section class="section"><div class="section-heading"><h2>${icon("grid")}MARKET ENGINES</h2><span>Piyasa Motorları Kontrol Merkezi</span></div>
      <div class="engines">${Object.keys(marketInfo).map(name => engine(name,info.markets[name])).join("")}</div></section>
    <div class="section main-grid">${chartPanel(portfolio.history,true)}${flow(info.academy,info.markets)}</div>
    <div class="lower-grid">
      <section class="surface">${heading("Risk Yönetimi","risk",link("risk","Ayrıntılar"))}
        ${line("Doğrulanmış kapasite",fmt(info.risk.verified_capacity))}${line("Hedef kapasite",fmt(info.risk.target_capacity))}
        ${line("Gerçek emirler","Kapalı")}</section>
      <section class="surface">${heading("VPS Kaynakları","system",link("system","Ayrıntılar"))}
        ${line("CPU",finite(info.system?.cpu_percent) ? fmt(info.system.cpu_percent) + "%" : "—")}
        ${line("RAM",finite(info.system?.ram_percent) ? fmt(info.system.ram_percent) + "%" : "—")}
        ${line("Boş disk",bytes(info.system?.disk_free))}</section>
      <section class="surface">${heading("Son sistem olayları","events",link("events","Tümü"))}
        ${info.events.length ? info.events.map(row => line(word(row.type),timeLabel(row.last_at))).join("") : empty("Olay kaydı yok.")}</section>
    </div>`;
}

function dataTable(rows, keys = null) {
  if (!rows?.length) return empty();
  const columns = keys || [...new Set(rows.flatMap(row => Object.keys(row)))].slice(0,35);
  return `<div class="table-wrap" tabindex="0" aria-label="Veri tablosu"><table><thead><tr>${columns.map(key =>
    `<th scope="col">${esc(fields[key] || key.replaceAll("_"," "))}</th>`).join("")}</tr></thead>
    <tbody>${rows.map(row => `<tr>${columns.map(key => `<td>${esc(val(row[key],key))}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`;
}
function sourceNote(result) {
  return `<p class="chart-note">${esc(result.source || "")}${result.observed_at ? " · " + esc(timeLabel(result.observed_at)) : ""}
    ${result.data_status === "STALE" ? " · Güncel değil" : ""}</p>`;
}
function portfolioView(result) {
  const data = result.data;
  const metrics = Object.entries(data.totals).map(([key,value]) => metric(fields[key],amount(value,"USD")));
  const rateRows = Object.entries(data.rates).map(([currency,quote]) => ({currency,...quote}));
  const allocation = Object.entries(data.allocation).map(([market, account]) => ({market, ...account}));
  return hero("Portföy Merkezi","Dört piyasanın özsermayesi, nakdi ve işlem sonuçları.") +
    `<div class="section surface">${heading("USD portföy özeti","portfolio")}
      ${data.totals.equity == null ? '<p class="hint">Birleşik özsermaye için dört güncel piyasa kaydı ve geçerli kurlar gerekir.</p>' : ""}
      <div class="metric-grid">${metrics.join("")}${metric("Maksimum düşüş · kayıtlı dönem",percent(data.drawdown))}
      ${metric("Kazanma oranı",percent(data.win_rate))}</div></div>
    <div class="section">${chartPanel(data.history)}</div><div class="detail-grid">
      <section class="surface">${heading("Kur ve tazelik","refresh")}${dataTable(rateRows,["currency","usd_per_unit","source","at","age_seconds"])}</section>
      <section class="surface">${heading("Piyasa dağılımı · USD","grid")}${dataTable(allocation,["market","equity","cash","realized","unrealized"])}</section></div>`;
}
function candleChart(rows) {
  const candles = rows.filter(row => [row.time,row.open,row.high,row.low,row.close].every(finite) &&
    row.low <= Math.min(row.open,row.close) && row.high >= Math.max(row.open,row.close))
    .sort((a,b) => a.time - b.time).slice(-120);
  if (candles.length < 2) return "";
  const high = Math.max(...candles.map(row => row.high)), low = Math.min(...candles.map(row => row.low));
  const y = price => high === low ? 74 : 142 - (price - low) / (high - low) * 133;
  const width = 560 / candles.length;
  const bars = candles.map((row,index) => {
    const x = 20 + width * (index + .5), color = row.close >= row.open ? "#166534" : "#b91c1c";
    const title = esc(timeLabel(row.time) + " · " + fmt(row.open) + " / " + fmt(row.high) + " / " + fmt(row.low) + " / " + fmt(row.close));
    return `<g><title>${title}</title><line x1="${x}" x2="${x}" y1="${y(row.high)}" y2="${y(row.low)}" stroke="${color}"/>
      <rect x="${x - width / 3}" y="${Math.min(y(row.open),y(row.close))}" width="${width * 2 / 3}"
        height="${Math.max(1,Math.abs(y(row.open) - y(row.close)))}" fill="${color}"/></g>`;
  }).join("");
  return `<div class="chart"><svg class="plot" viewBox="0 0 600 150" preserveAspectRatio="none" role="img"
    aria-label="Kapanmış mumlar, OHLC">${bars}</svg></div>`;
}
function quotesView(result) {
  const rows = result?.data || [];
  const assets = [...new Set(rows.map(row => row.asset).filter(Boolean))].sort();
  const selected = asset || (assets.length === 1 ? assets[0] : "");
  const shown = selected ? rows.filter(row => row.asset === selected) : rows;
  const points = shown.filter(row => selected && finite(row.time) && finite(row.close))
    .map(row => ({bucket:row.time,value:row.close})).sort((a,b) => a.bucket - b.bucket);
  return `<section class="surface section">${heading("Piyasa verileri","backtests")}
    ${assets.length ? `<div class="controls"><label>Varlık <select id="market-asset"><option value="">Tümü</option>${assets.map(name =>
      `<option value="${esc(name)}"${selected === name ? " selected" : ""}>${esc(name)}</option>`).join("")}</select></label></div>` : ""}
    ${candleChart(shown) || (points.length ? chart(points) : "")}${dataTable(shown.slice(-100))}${sourceNote(result || {})}</section>`;
}
function marketView(name, result) {
  const info = result.data;
  return hero(marketInfo[name][0] + " — " + marketInfo[name][1],"Piyasa verisi, paper işlemler ve model kayıtları.",result.observed_at) +
    `<div class="main-grid section">${engine(name,info)}<section class="surface">${heading("Paper özsermaye","portfolio")}
      ${chart(info.history || [])}${sourceNote(result)}</section></div>
    ${quotesView(result.quotes)}
    <div class="detail-grid section"><section class="surface">${heading("Açık pozisyonlar","positions",link("positions","Merkez"))}
      ${dataTable(info.positions)}</section><section class="surface">${heading("İşlem geçmişi","trades",link("trades","Merkez"))}
      ${dataTable(info.trades)}</section></div><div class="detail-grid">
    <section class="surface">${heading("Geçerli sinyaller","learning")}${dataTable(info.signals)}</section>
    <section class="surface">${heading("Model araştırması","training",link("training","Eğitim merkezi"))}
      ${dataTable(info.training?.pairs || info.research?.candidates || (Object.keys(info.ai || {}).length ? [info.ai] : []))}
      ${info.historical_research ? '<p class="chart-note">Kullanıcı tarafından bildirilen tarihsel KAISER araştırması</p>' +
        dataTable([info.historical_research],["train_rows","test_rows","accuracy","auc","baseline","validation"]) : ""}
      <p class="chart-note">Otomatik model terfisi kapalı.</p></section></div>`;
}
const tableKeys = {
  positions:["market","asset","side","strategy","entry","mark","stake","pnl","currency","timestamp","data_status"],
  trades:["market","asset","side","strategy","pnl","currency","timestamp","commission","slippage","reason","data_status"],
  events:["type","market","first_at","last_at"], services:["name","state","last_run","last_result","next_run"],
};
function controls() {
  const option = (value,label,key) => `<option value="${value}"${query.get(key) === value ? " selected" : ""}>${label}</option>`;
  return `<form id="search" class="controls">
    <input type="search" name="q" aria-label="Varlık ara" placeholder="Varlık ara" value="${esc(query.get("q") || "")}">
    <select name="market" aria-label="Piyasa"><option value="">Tüm piyasalar</option>${Object.entries(marketInfo).map(([key,[name]]) => option(key,name,"market")).join("")}</select>
    <select name="side" aria-label="Yön"><option value="">Tüm yönler</option>${option("LONG","Long","side")}${option("SHORT","Short","side")}</select>
    <select name="pnl" aria-label="Kâr veya zarar"><option value="">Tüm sonuçlar</option>${option("profit","Kâr","pnl")}${option("loss","Zarar","pnl")}</select>
    <input name="strategy" aria-label="Strateji" placeholder="Strateji" value="${esc(query.get("strategy") || "")}">
    <input name="days" type="number" min="1" max="3650" aria-label="Son gün sayısı" placeholder="Son gün sayısı" value="${esc(query.get("days") || "")}">
    <button class="outline" type="submit">Filtrele</button></form>`;
}
function pagination(result) {
  if (!result || result.sample_count <= result.limit) return "";
  return `<div class="pagination"><button class="outline" data-page-index="${page - 1}" ${page <= 1 ? "disabled" : ""}>Önceki</button>
    <span class="hint">Sayfa ${page} / ${Math.ceil(result.sample_count / result.limit)}</span>
    <button class="outline" data-page-index="${page + 1}" ${page * result.limit >= result.sample_count ? "disabled" : ""}>Sonraki</button></div>`;
}
const bytes = value => finite(value) ? fmt(value / (1024 ** 3)) + " GB" : "—";
function generic(result, extra) {
  const data = result.data;
  const title = labels[section];
  let inner;
  switch (section) {
    case "positions": case "trades":
      inner = controls() + dataTable(data?.rows,tableKeys[section]) + pagination(data);
      break;
    case "events":
      inner = dataTable(data?.rows,tableKeys.events) + pagination(data);
      break;
    case "academy":
      return hero("Merkezi AI Akademi V5","Veri akışı, eğitim ve model değerlendirmesi.") +
        `<div class="section">${flow(result,{},true)}</div><div class="detail-grid"><section class="surface">${heading("Aşama kayıtları","training")}
          ${dataTable(data.records)}${sourceNote(result)}</section><section class="surface">${heading("Paylaşımlı AI kilidi","risk")}
          ${line("Dosya durumu",word(data.shared_lock.status))}${line("Son değişiklik",timeLabel(data.shared_lock.modified_at))}
          ${line("Otomatik terfi","Kapalı")}</section></div>`;
    case "risk":
      inner = `<div class="metric-grid">${metric("Teorik hedef",fmt(data.target_capacity))}
        ${metric("Doğrulanmış kapasite",fmt(data.verified_capacity))}${metric("Gerçek emirler","Kapalı")}</div>
        ${dataTable(data.markets)}<div class="section"></div>${dataTable(result.research?.data)}`;
      break;
    case "system":
      inner = `<div class="metric-grid">${metric("İşletim sistemi",data.system || "—")}${metric("Python",data.python || "—")}
        ${metric("CPU",finite(data.cpu_percent) ? fmt(data.cpu_percent) + "%" : "—")}${metric("Mantıksal CPU",fmt(data.logical_cpus))}
        ${metric("Toplam RAM",bytes(data.ram_total))}${metric("Kullanılan RAM",bytes(data.ram_used))}
        ${metric("Kullanılabilir RAM",bytes(data.ram_available))}${metric("Boş disk",bytes(data.disk_free))}
        ${metric("Disk kapasitesi",bytes(data.disk_total))}${metric("Akademi kilidi",word(data.shared_lock.status))}</div>
        ${chart(data.ram_history || [])}`;
      break;
    case "reports":
      inner = `<div class="controls filters">${[[1,"Günlük"],[7,"Haftalık"],[30,"Aylık"]].map(([days,label]) =>
        `<button data-period="${days}" aria-pressed="${days === period}">${label}</button>`).join("")}
        <a class="outline" href="${apiBase}reports?days=${period}&amp;format=csv">CSV indir</a>
        <a class="outline" href="${apiBase}reports?days=${period}&amp;format=json">JSON indir</a></div>
        <div class="metric-grid">${metric("Dönem K/Z",amount(data.period_pnl,"USD"))}</div>
        ${dataTable(data.trades.rows,tableKeys.trades)}`;
      break;
    case "settings":
      inner = `<div class="metric-grid">${metric("İşlem modu","Paper Trading")}${metric("Gerçek emirler","Kapalı")}
        ${metric("Model terfisi","Kapalı")}${metric("Saat dilimi","Europe/Istanbul")}</div>
        ${demo ? "" : '<a class="outline" href="/legacy">ETRE / BEALOD Arşivi</a>'}`;
      break;
    default:
      inner = dataTable(data,tableKeys[section]);
  }
  return hero(title,section === "reports" ? "Motorların raporladığı dönem PnL’leri ve son işlem örneklemi." : "Paper trading ve araştırma kaynakları.") +
    `<section class="surface section">${heading(title,section)}${inner}${sourceNote(result)}</section>` +
    (extra ? `<section class="surface">${heading("Model kayıtları","academy")}${dataTable(extra.data)}${sourceNote(extra)}</section>` : "");
}

function render(payload) {
  if (section === "overview") content.innerHTML = overview(payload[0]);
  else if (section === "portfolio") content.innerHTML = portfolioView(payload[0]);
  else if (marketInfo[section]) content.innerHTML = marketView(section,payload[0]);
  else content.innerHTML = generic(payload[0],payload[1]);
  interactiveCharts();
}
function setConnection(ok) {
  const node = document.querySelector("#connection");
  node.classList.toggle("ok",ok);
  node.lastElementChild.textContent = ok ? "Panel bağlı" : "Bağlantı kesildi";
}
async function api(path, signal) {
  const response = await fetch(apiBase + path,{cache:"no-store",signal});
  if (!response.ok) throw new Error(response.status === 401 ? "Kimlik doğrulama gerekli." : "Panel verisi alınamadı.");
  return response.json();
}
async function load() {
  active?.abort();
  const controller = new AbortController();
  active = controller;
  const timeout = setTimeout(() => controller.abort("timeout"),10000);
  content.setAttribute("aria-busy","true");
  const params = new URLSearchParams(query);
  params.set("page",page);
  const route = marketInfo[section] ? "markets/" + section : section;
  try {
    const result = section === "settings" ? [{}] : await Promise.all([
      api(route + "?" + (section === "reports" ? `days=${period}` : params),controller.signal),
      ...(section === "training" ? [api("models",controller.signal)] : []),
    ]);
    if (active !== controller) return;
    loaded = result;
    setConnection(true);
    render(result);
    document.querySelector("#announcement").textContent = "Panel güncellendi.";
  } catch (error) {
    if (active !== controller) return;
    loaded = null;
    setConnection(false);
    content.innerHTML = hero(labels[section],"Panel bağlantısını kontrol edin.") +
      `<div class="banner error" role="alert">${icon("info")}${esc(typeof error === "string" ? "İstek zaman aşımına uğradı." : error.message)}
      <button class="outline" data-retry>Yeniden dene</button></div>`;
  } finally {
    clearTimeout(timeout);
    if (active === controller) content.setAttribute("aria-busy","false");
  }
}
function navigate() {
  const name = location.hash.slice(1).split("?")[0];
  if (name === "main") return;
  section = Object.hasOwn(labels,name) ? name : "overview";
  page = 1; query = new URLSearchParams(); asset = ""; loaded = null;
  document.querySelectorAll("[data-page]").forEach(node => {
    if (node.dataset.page === section) node.setAttribute("aria-current","page");
    else node.removeAttribute("aria-current");
  });
  menu(false);
  window.scrollTo(0,0);
  content.innerHTML = hero(labels[section],"Kaynaklar okunuyor.") +
    '<div class="engines" aria-hidden="true">' + '<div class="skeleton"></div>'.repeat(4) + '</div>';
  load();
}
content.addEventListener("click",event => {
  const button = event.target.closest("button");
  if (!button) return;
  if (button.dataset.frame && loaded) {
    frame = button.dataset.frame;
    render(loaded);
    [...content.querySelectorAll("[data-frame]")].find(node => node.dataset.frame === frame)?.focus();
  }
  if (button.dataset.period) { period = Number(button.dataset.period); load(); }
  if (button.dataset.pageIndex) { page = Number(button.dataset.pageIndex); load(); }
  if ("retry" in button.dataset) load();
});
content.addEventListener("change",event => {
  if (event.target.id === "market-asset" && loaded) {
    asset = event.target.value;
    render(loaded);
    content.querySelector("#market-asset")?.focus();
  }
});
content.addEventListener("submit",event => {
  if (event.target.id !== "search") return;
  event.preventDefault();
  query = new URLSearchParams(new FormData(event.target));
  page = 1;
  load();
});
document.querySelector("#refresh").addEventListener("click",load);
window.addEventListener("hashchange",navigate);
navigate();
setInterval(() => {
  if (!document.hidden && !content.contains(document.activeElement)) load();
},mobile.matches ? 60000 : 30000);
if (!demo && "serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js?v=7.2").catch(() => {});
