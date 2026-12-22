const content = document.getElementById("quant-content");
const status = document.getElementById("status");
const markets = {etre:"ETRE", bealod:"BEALOD", bist:"BIST", nasdaq:"NASDAQ", nyse:"NYSE", xetra:"XETRA"};
const pages = {overview:"Merkezi Portföy", market:"Canlı Piyasa Merkezi", analysis:"Quant Analiz", liquidity:"Likidite Merkezi",
  whales:"Solana Whale Radar", backtest:"Strateji Laboratuvarı · Backtest", analyst:"ALODBE Quant Analyst",
  models:"Model Yönetimi", sources:"Veri Yönetimi"};
const labels = {UNAVAILABLE:"N/A", RECORDED:"Kayıtlı", FRESH:"Güncel", STALE:"Bayat", UNKNOWN:"Doğrulanmadı",
  LEDGER_OBSERVED:"Defter kaydı var", RUNNING:"Çalışıyor", HOLD:"HOLD", MIXED:"Karma",
  RSI:"RSI", DOWN:"Düşüş", UP:"Yükseliş", RANGE:"Yatay",
  ema_12:"EMA 12", ema_26:"EMA 26", rsi_14:"RSI 14", atr_14:"ATR 14", vwap_20:"VWAP 20",
  macd:"MACD", macd_signal:"MACD sinyali", regime:"Rejim", last:"Son kapanış", momentum_20:"Momentum 20",
  volatility_per_bar:"Mum başına volatilite", anomaly_z:"Getiri anomali Z", CORRELATION:"Korelasyon",
  equity:"Özsermaye", daily_pnl:"Günlük K/Z", currency:"Para birimi", amount:"Tutar", pnl:"PnL", data_status:"Veri durumu",
  market:"Piyasa", maximum:"Pozisyon limiti", open_positions:"Açık pozisyon", observation:"Gözlem",
  spread:"Spread", price:"Fiyat", base_volume:"Baz hacim", funding:"Funding", open_interest:"Open interest",
  buyer_notional:"Alıcı notional", seller_notional:"Satıcı notional", count:"Örneklem", asset:"Varlık",
  train_end:"Eğitim sonu", test_start:"Test başlangıcı", test_end:"Test sonu", net_return:"Net getiri", drawdown:"Drawdown",
  changes:"İşlem yönü değişimleri", aligned_returns:"Ortak getiri örnekleri", correlation:"Korelasyon",
  balance:"Token bakiyesi", cluster:"Bağlantı kümesi", peers:"Komşu sayısı", id:"Cüzdan",
  recorded:"Kayıtlı geçmiş", automatic_promotion:"Otomatik terfi", fee:"Komisyon", slippage:"Kayma",
  left:"Piyasa A", right:"Piyasa B", type:"Olay", first_at:"İlk kayıt", last_at:"Son kayıt"};
const esc = value => String(value ?? "N/A").replace(/[&<>"']/g,c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"})[c]);
const number = new Intl.NumberFormat("tr-TR",{maximumFractionDigits:6});
const short = new Intl.NumberFormat("tr-TR",{maximumFractionDigits:2});
const date = new Intl.DateTimeFormat("tr-TR",{dateStyle:"short",timeStyle:"short",timeZone:"Europe/Istanbul"});
const finite = value => typeof value === "number" && Number.isFinite(value);
const percentFields = new Set(["fee","slippage","net_return","drawdown","momentum_20","volatility_per_bar","funding"]);
const timeFields = /(?:^time$|^at$|^start$|^end$|_at$|test_start$|test_end$|train_end$)/;
function value(v,key="") {
  if (v == null) return "N/A";
  if (timeFields.test(key) && finite(v)) {
    const time = new Date(v*1000);
    return Number.isNaN(time.getTime()) ? "N/A" : date.format(time);
  }
  if (typeof v === "boolean") return v ? "Evet" : "Hayır";
  if (percentFields.has(key) && finite(v)) return "%" + short.format(v*100);
  if (finite(v)) return number.format(v);
  if (Array.isArray(v)) return v.every(i => typeof i !== "object") ? v.join(" / ") : "N/A";
  if (typeof v === "object") return "N/A";
  return Object.hasOwn(labels,v) ? labels[v] : Object.hasOwn(markets,v) ? markets[v] : v;
}
const cash = (v,unit) => finite(v) ? short.format(v) + (unit ? " " + unit : "") : "N/A";
const label = key => Object.hasOwn(labels,key) ? labels[key] : key.replaceAll("_"," ");
const empty = (message="Veri yok (N/A).") => `<p class="empty">${esc(message)}</p>`;
const chart = key => `<div class="quant-chart" id="${key}" role="img" aria-label="Quant grafik alanı"></div>`;
const metric = (name,v) => `<div class="metric-box"><span class="muted">${esc(name)}</span><strong>${esc(v)}</strong></div>`;
const properties = (obj, keys=Object.keys(obj || {})) => `<div class="metric-grid">${keys.map(key =>
  metric(label(key),value(obj?.[key],key))).join("")}</div>`;
const section = (name,inner) => `<section class="surface quant-section"><div class="section-heading"><h2>${esc(name)}</h2></div>${inner}</section>`;
function table(rows, keys) {
  if (!rows?.length) return empty();
  keys ||= [...new Set(rows.flatMap(row => Object.keys(row)))].slice(0,15);
  return `<div class="table-wrap quant-table" tabindex="0"><table><thead><tr>${keys.map(key =>
    `<th scope="col">${esc(label(key))}</th>`).join("")}</tr></thead><tbody>${rows.map(row =>
    `<tr>${keys.map(key => `<td>${esc(value(row[key],key))}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`;
}
const freshness = result => `<p class="quant-help">${esc(result.source)} · ${esc(value(result.data_status))}
  ${result.observed_at ? " · " + esc(value(result.observed_at,"at")) : ""}</p>`;

const libraries = new Map();
function loadLibrary(file, global) {
  if (window[global]) return Promise.resolve(window[global]);
  if (!libraries.has(file)) {
    libraries.set(file, new Promise((resolve,reject) => {
      const script = document.createElement("script");
      script.src = "/quant/vendor/" + file;
      script.onload = () => window[global] ? resolve(window[global]) : reject(new Error("Grafik başlatılamadı."));
      script.onerror = () => reject(new Error("Grafik kitaplığı yüklenemedi."));
      document.head.append(script);
    }));
  }
  return libraries.get(file);
}
let cleanups = [];
function resetCharts() {
  for (const dispose of cleanups.splice(0)) dispose();
}
function lineFallback(node, series) {
  if (series.length < 2) {
    node.innerHTML = empty("Grafik için yeterli kayıt yok.");
    return;
  }
  const maximum = Math.max(...series.map(p=>p.value));
  const minimum = Math.min(...series.map(p=>p.value));
  const coordinates = series.map((point,index) =>
    (10+index/(series.length-1)*580).toFixed(2) + "," + (130-(point.value-minimum)/(maximum-minimum||1)*110).toFixed(2));
  node.innerHTML = `<svg viewBox="0 0 600 150" preserveAspectRatio="none"><polyline points="${coordinates.join(" ")}" fill="none" stroke="#2563eb" stroke-width="2" vector-effect="non-scaling-stroke"/></svg>`;
}
async function lightGraph(node, points, candles, positions=[], markers=[]) {
  if (!points.length) { node.innerHTML = empty(); return; }
  try {
    const library = await loadLibrary("lightweight.js","LightweightCharts");
    if (!node.isConnected) return;
    const graph = library.createChart(node,{autoSize:true,height:300,layout:{background:{color:"#ffffff"},textColor:"#111111"},
      grid:{vertLines:{color:"#edf2f8"},horzLines:{color:"#edf2f8"}},
      timeScale:{timeVisible:true,borderColor:"#dbe5f4"},rightPriceScale:{borderColor:"#dbe5f4"}});
    cleanups.push(() => graph.remove());
    const primary = candles ? graph.addSeries(library.CandlestickSeries,{
      upColor:"#16864b",downColor:"#b91c1c",borderVisible:false,wickUpColor:"#16864b",wickDownColor:"#b91c1c"
    }) : graph.addSeries(library.LineSeries,{color:"#2563eb",lineWidth:2});
    primary.setData(points);
    if (markers.length) library.createSeriesMarkers(primary,markers.map(m=>({
      time:m.time,position:m.side === "BUY" ? "belowBar" : "aboveBar",shape:m.side === "BUY" ? "arrowUp" : "arrowDown",
      color:m.side === "BUY" ? "#16864b" : "#b91c1c",text:m.side,
    })));
    for (const position of positions) for (const [name,color] of [["entry","#2563eb"],["stop","#b91c1c"],["target","#16864b"]]) {
      if (finite(position[name])) primary.createPriceLine({price:position[name],color,lineWidth:1,
        lineStyle:library.LineStyle.Dashed,title:{entry:"PAPER Giriş",stop:"PAPER Stop",target:"PAPER Hedef"}[name]});
    }
    graph.timeScale().fitContent();
  } catch {
    if (node.isConnected) lineFallback(node,candles ? points.map(p=>({time:p.time,value:p.close})) : points);
  }
}
async function echart(node, options) {
  try {
    const library = await loadLibrary("echarts.js","echarts");
    if (!node.isConnected) return;
    const graph = library.init(node,null,{renderer:"canvas"});
    cleanups.push(() => graph.dispose());
    graph.setOption(options);
    const observer = new ResizeObserver(() => graph.resize());
    observer.observe(node);
    cleanups.push(() => observer.disconnect());
  } catch {
    if (node.isConnected) node.innerHTML = empty("Grafik kitaplığı yüklenemedi. Kayıtlar tabloda gösteriliyor.");
  }
}
function marketPicker() {
  return `<label>Piyasa<select name="market">${Object.entries(markets).map(([key,title]) =>
    `<option value="${key}"${key===market?" selected":""}>${title}</option>`).join("")}</select></label>`;
}
function overview(data) {
  const totals = data.portfolio || {};
  const cards = data.markets.map(item => `<article class="surface">
    <div class="section-heading"><h2>${esc(item.name)}</h2><span class="pill">${esc(value(item.state))}</span></div>
    <p class="hint">${esc(item.exchange)} · ${esc(item.currency)}</p><p class="quant-value">${esc(cash(item.equity,item.currency))}</p>
    <div class="statline"><span>Veri durumu</span><b>${esc(value(item.data_status))}</b></div>
    <div class="statline"><span>Açık pozisyon / limit</span><b>${esc(value(item.open_positions))} / ${esc(value(item.maximum))}</b></div>
    <div class="statline"><span>Son gözlem</span><b>${esc(value(item.observed_at,"at"))}</b></div>
    <a class="outline quant-card-link" data-open-market="${esc(item.market)}" href="#market">Grafiği aç</a>
  </article>`).join("");
  return section("Altı piyasa portföyü · USD",`<div class="metric-grid">${metric("Özsermaye",cash(totals.equity,"USD"))}
    ${metric("Açık pozisyon",value(totals.open_positions))}</div>
    <p class="quant-help">Birleşik özsermaye altı güncel defter ve geçerli para birimi dönüşümlerini gerektirir.</p>`) +
    '<section class="quant-section"><div class="section-heading"><h2>Altı Piyasa Motoru</h2></div><div class="quant-grid">' +
    cards + "</div></section>" +
    section("Manuel PAPER Al/Sat",`<button class="outline" disabled>Manuel PAPER</button>
    <p class="quant-help">Bu panelde doğrulanmış manuel PAPER işlem rotası yok.</p>`);
}
function analysis(data, correlation) {
  return section("Piyasa göstergeleri",data ? properties(data.metrics) +
    `<p class="quant-help">${data.contiguous_bars} ardışık kapalı mum · ${esc(data.asset)}</p>` : empty()) +
    section("Getiri korelasyonu",correlation?.data ? chart("correlation-chart") +
    table(correlation.data,["left","right","correlation","aligned_returns"]) : empty());
}
function liquid(data) {
  const flow = data?.flow, book = data?.book;
  return section("Emir defteri derinliği",book ? properties(book,["price","base_volume","spread","funding","open_interest"]) +
    chart("depth-chart") + `<p class="quant-help">${esc(book.provider)} · Sunucu zamanı ${esc(value(book.exchange_at,"at"))}</p>
    <div class="detail-grid">${table(book.bids.map(([price,quantity])=>({price,quantity})))}
    ${table(book.asks.map(([price,quantity])=>({price,quantity})))}</div>` : empty("Güncel bir order book kaynağı bağlı değil.")) +
    section("Tarihsel emir akışı",flow ? properties(flow,["kind","count","buyer_notional","seller_notional","start","end"]) +
    chart("tick-chart") : empty());
}

function renderGraphs(sectionName, data, extra) {
  const mount = key => document.getElementById(key);
  if (sectionName === "market" && data) {
    lightGraph(mount("market-chart"),data.candles,true,data.paper_positions || [],data.paper_markers || []);
    if (data.volume_profile.length) echart(mount("volume-chart"),{
      animation:false,grid:{left:85,right:35,top:20,bottom:35},tooltip:{trigger:"axis",renderMode:"richText"},
      xAxis:{type:"value"},yAxis:{type:"category",data:data.volume_profile.map(p=>number.format(p.price))},
      series:[{type:"bar",data:data.volume_profile.map(p=>p.volume),itemStyle:{color:"#2563eb"}}]});
  }
  if (sectionName === "analysis" && extra?.data) {
    const keys = Object.keys(markets);
    echart(mount("correlation-chart"),{animation:false,grid:{left:70,right:25,top:12,bottom:62},
      xAxis:{type:"category",data:keys.map(k=>markets[k])},yAxis:{type:"category",data:keys.map(k=>markets[k])},
      visualMap:{min:-1,max:1,orient:"horizontal",left:"center",bottom:2,inRange:{color:["#b91c1c","#f8fafc","#2563eb"]}},
      tooltip:{renderMode:"richText"},
      series:[{type:"heatmap",data:extra.data.filter(r=>finite(r.correlation)).map(r=>
        [keys.indexOf(r.left),keys.indexOf(r.right),Number(r.correlation.toFixed(3))])}]});
  }
  if (sectionName === "liquidity" && data?.book) {
    const accum = levels => {
      let subtotal = 0;
      return levels.map(([price,qty])=>[price,subtotal+=qty]).sort((a,b)=>a[0]-b[0]);
    };
    echart(mount("depth-chart"),{animation:false,grid:{left:65,right:25,top:15,bottom:35},
      tooltip:{trigger:"axis",renderMode:"richText"},xAxis:{type:"value",scale:true},yAxis:{type:"value"},
      series:[{name:"Alış",type:"line",step:"end",data:accum(data.book.bids),color:"#166534",areaStyle:{}},
        {name:"Satış",type:"line",step:"start",data:accum(data.book.asks),color:"#b91c1c",areaStyle:{}}]});
  }
  if (sectionName === "liquidity" && data?.flow) {
    echart(mount("tick-chart"),{animation:false,grid:{left:65,right:25,top:15,bottom:35},
      tooltip:{trigger:"axis",renderMode:"richText"},xAxis:{type:"time"},yAxis:{type:"value",scale:true},
      series:[{type:"line",showSymbol:false,data:data.flow.ticks.map(p=>[p.time*1000,p.price]),color:"#2563eb"}]});
  }
  if (sectionName === "backtest" && data) {
    lightGraph(mount("backtest-chart"),data.folds.flatMap(f=>f.equity),false,[],data.folds.flatMap(f=>f.markers));
  }
}

async function renderWhales(data) {
  const node = document.getElementById("whale-graph");
  document.getElementById("open-3d").disabled = true;
  try {
    const factory = await loadLibrary("force-graph.js","ForceGraph3D");
    if (!node.isConnected) return;
    const graph = new factory(node,{controlType:"orbit"})
      .width(node.clientWidth).height(Math.max(300,node.clientHeight))
      .backgroundColor("#f8fbff").nodeAutoColorBy("cluster")
      .nodeLabel(wallet=>esc(wallet.id))
      .showNavInfo(false).graphData(structuredClone({nodes:data.nodes,links:data.links}));
    const observer = new ResizeObserver(() => graph.width(node.clientWidth));
    observer.observe(node);
    cleanups.push(() => {observer.disconnect(); graph.pauseAnimation(); graph._destructor?.();});
  } catch {
    if (node.isConnected) node.innerHTML = empty("3B görünüm kullanılamıyor. Cüzdan ve transfer kayıtları aşağıdaki tabloda.");
  }
}
const choose = new Set(["market","analysis","liquidity","backtest"]);
const suggestions = ["Portföyüm bugün neden zarar etti?","En başarılı stratejim hangisi?","Hangi piyasa motoru iyi çalışıyor?",
  "Binance pozisyonlarının risk durumu nedir?","BEALOD neden işlem açmıyor?","Hangi modelin yeniden eğitilmesi gerekiyor?",
  "Son 24 saatte hangi hatalar oluştu?"];
let market = "etre", question = "", fees = "5", slippage = "3", current = null;
function markup(name, result, extra) {
  const data = result.data;
  let html;
  if (name === "overview") html = overview(data);
  if (name === "market") html = data ? section(`${data.asset} · ${data.interval_seconds / 60} dk`,chart("market-chart") +
      '<p class="quant-help"><a href="https://www.tradingview.com/lightweight-charts/" rel="noopener noreferrer">TradingView Lightweight Charts™</a></p>') +
      section("Kapanış seviyesine göre yaklaşık hacim profili",data.volume_profile.length ?
      chart("volume-chart") + table(data.volume_profile) : empty()) : section("Canlı Piyasa",empty("Doğrulanmış OHLCV verisi yok."));
  if (name === "analysis") html = analysis(data,extra);
  if (name === "liquidity") html = liquid(data);
  if (name === "whales") html = section("Solana Whale Radar · SHADOW",data ?
    `<p class="quant-help">Mint ${esc(data.mint)} · ${data.transfer_count} tekil transfer. Kümeler gözlenen bağlantılara dayanır.</p>
      <button id="open-3d" class="outline quant-action">3B ağı aç</button>${chart("whale-graph")}` +
    table(data.nodes,["id","balance","cluster","peers"]) + table(data.links) : empty("Doğrulanmış Solana transfer kaydı yok."));
  if (name === "backtest") html = section("Walk-forward · Araştırma",data ? properties(data,["net_return","drawdown","fee","slippage"]) +
    chart("backtest-chart") + table(data.folds,["train_end","test_start","test_end","ema","net_return","drawdown","changes"]) :
    empty(result.data_status==="HOLD" ? "RAM eşiği, Akademi kilidi veya mevcut araştırma nedeniyle bekliyor." :
      "Kesintisiz mum verisi gerekir. Walk-forward için en az 120 mum gerekli."));
  if (name === "analyst") html = section("ALODBE Quant Analyst",`<form class="controls quant-controls" id="quant-question">
    <label>Sorunuz <input type="search" name="q" maxlength="250" value="${esc(question)}" required></label>
    <button class="outline quant-action">Kayıtlarda ara</button></form>
    <div class="controls">${suggestions.map((item,index)=>`<button class="outline" data-question="${index}">${esc(item)}</button>`).join("")}</div>
    <p class="quant-help">${esc(data?.answer)}</p>${data?.rows?.length ? table(data.rows) : ""}`);
  if (name === "models") html = section("Model kayıtları",table(data?.registry)) +
    section("Eğitim ve doğrulama",table(data?.training) + '<p class="quant-help">Otomatik model terfisi kapalı.</p>');
  if (name === "sources") html = section("Kaynaklar",properties(data || {})) +
    section("OpenBB temel ve makro araştırması",table(data?.fundamentals));
  const controls = choose.has(name) ? `<form class="controls quant-controls" id="quant-filter">${marketPicker()}
    ${name==="backtest" ? `<label>Komisyon (bp)<input name="fee" type="number" min="0" max="499" step=".001" value="${esc(fees)}"></label>
      <label>Kayma (bp)<input name="slippage" type="number" min="0" max="499" step=".001" value="${esc(slippage)}"></label>` : ""}
    <button class="outline quant-action">${name==="backtest"?"Araştır":"Göster"}</button></form>` : "";
  return controls + freshness(result) + (html || empty());
}
async function request(sectionName, params, signal) {
  const result = await fetch("/api/quant/"+sectionName+"?"+params,{cache:"no-store",signal});
  if (!result.ok) throw new Error("Quant kaynağı okunamadı.");
  return result.json();
}
async function load() {
  current?.abort();
  resetCharts();
  const control = new AbortController();
  current = control;
  const key = location.hash.slice(1);
  const page = Object.hasOwn(pages,key) ? key : "overview";
  const timeout = setTimeout(()=>control.abort("timeout"),15000);
  content.setAttribute("aria-busy","true");
  content.innerHTML = '<div class="skeleton" aria-hidden="true"></div>';
  for (const link of document.querySelectorAll(".quant-nav a")) {
    if (link.getAttribute("href")==="#"+page) link.setAttribute("aria-current","page");
    else link.removeAttribute("aria-current");
  }
  try {
    const params = new URLSearchParams({market,q:question,fee:fees,slippage});
    const [result,extra] = await Promise.all([request(page,params,control.signal),
      page==="analysis" ? request("correlation",params,control.signal) : null]);
    if (current !== control) return;
    content.innerHTML = markup(page,result,extra);
    renderGraphs(page,result.data,extra);
    document.getElementById("open-3d")?.addEventListener("click",()=>renderWhales(result.data),{once:true});
    status.textContent = pages[page] + " güncellendi.";
    if (!matchMedia("(prefers-reduced-motion: reduce)").matches) {
      loadLibrary("motion.js","Motion").then(motion=>{
        if (current===control) motion.animate(content,{opacity:[.65,1]},{duration:.18});
      }).catch(()=>{});
    }
  } catch (error) {
    if (current === control) content.innerHTML = section("Kaynak okunamadı",empty(
      error === "timeout" ? "İstek zaman aşımına uğradı." : (error.message || "İstek başarısız.")) +
      '<button class="outline" id="quant-retry">Yeniden dene</button>');
  } finally {
    clearTimeout(timeout);
    if (current===control) content.setAttribute("aria-busy","false");
  }
}
content.addEventListener("submit",event=>{
  event.preventDefault();
  const fields = new FormData(event.target);
  if (fields.has("q")) question = String(fields.get("q"));
  if (fields.has("market")) market = String(fields.get("market"));
  if (fields.has("fee")) fees = String(fields.get("fee"));
  if (fields.has("slippage")) slippage = String(fields.get("slippage"));
  load();
});
content.addEventListener("click",event=>{
  const card = event.target.closest("[data-open-market]");
  if (card) market = card.dataset.openMarket;
  const suggestion = event.target.closest("[data-question]");
  if (suggestion) { question = suggestions[Number(suggestion.dataset.question)]; load(); }
  if (event.target.closest("#quant-retry")) load();
});
window.addEventListener("hashchange",load);
window.addEventListener("pagehide",resetCharts);
if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js?v=7.2").catch(()=>{});
load();
