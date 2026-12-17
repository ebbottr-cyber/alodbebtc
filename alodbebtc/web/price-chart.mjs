const chartTime = (stamp) => new Date(stamp * 1000).toLocaleString("tr-TR", {
  day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit",
});

export function chartRange(data, period, now) {
  const start = now - period;
  const within = (point) => start <= point.ts && point.ts <= now;
  const points = data.points.filter(within);
  const fills = data.fills.filter(within);
  const values = [...points, ...fills].map((point) => Number(point.price));
  if (!values.length) return null;
  const low = Math.min(...values);
  const high = Math.max(...values);
  const pad = high === low ? high * .025 : (high - low) * .1;
  const first = Math.min(points[0]?.ts ?? Infinity, fills[0]?.ts ?? Infinity);
  const last = Math.max(points.at(-1)?.ts ?? 0, fills.at(-1)?.ts ?? 0);
  // Fit the observed time span. Pad a single observation so its marker is centered.
  const from = Math.max(start, first - 30);
  const to = Math.max(from + 1, Math.min(now, last + 30));
  return { points, fills, low: Math.max(0, low - pad), high: high + pad, from, to };
}

export function drawPriceChart(data, period, format, currency) {
  const canvas = document.querySelector("#price-chart");
  const markers = document.querySelector("#price-markers");
  const empty = document.querySelector("#price-empty");
  const detail = document.querySelector("#fill-detail");
  const range = data && chartRange(data, period, Math.floor(Date.now() / 1000));
  const focused = markers.contains(document.activeElement) ? document.activeElement.dataset.fill : null;
  markers.replaceChildren();
  canvas.hidden = !range;
  empty.hidden = Boolean(range);
  if (!range) {
    empty.textContent = data ? "Seçilen dönemde fiyat veya paper işlem kaydı yok." : "Fiyat verisi bekleniyor.";
    return;
  }

  const { points, fills, low, high, from, to } = range;
  const width = canvas.clientWidth;
  const height = canvas.clientHeight;
  const scale = window.devicePixelRatio || 1;
  canvas.width = Math.round(width * scale);
  canvas.height = Math.round(height * scale);
  const ctx = canvas.getContext("2d");
  ctx.scale(scale, scale);
  const left = 28;
  const right = Math.max(left + 1, width - 90);
  const top = 26;
  const bottom = height - 32;
  const x = (stamp) => left + (stamp - from) / (to - from) * (right - left);
  const y = (value) => bottom - (Number(value) - low) / (high - low) * (bottom - top);

  const axisDigits = Math.min(12, Math.max(2, 1 - Math.floor(Math.log10((high - low) / 4))));
  ctx.font = "11px system-ui";
  ctx.fillStyle = "#a8bad0";
  ctx.strokeStyle = "#25394d";
  for (let n = 0; n <= 4; n++) {
    const value = high - (high - low) * n / 4;
    const level = y(value);
    ctx.beginPath();
    ctx.moveTo(left, level);
    ctx.lineTo(right, level);
    ctx.stroke();
    ctx.fillText(format(value, axisDigits), right + 8, level + 4, width - right - 10);
  }
  ctx.fillText(chartTime(from), left, height - 9);
  ctx.textAlign = "right";
  ctx.fillText(chartTime(to), right, height - 9);
  ctx.textAlign = "left";

  const accent = getComputedStyle(canvas).getPropertyValue("--terminal-accent").trim();
  ctx.strokeStyle = accent;
  ctx.fillStyle = accent;
  ctx.lineWidth = 1.75;
  ctx.beginPath();
  for (const [index, point] of points.entries()) {
    const previous = points[index - 1];
    const px = x(point.ts);
    const py = y(point.price);
    if (!previous || point.ts - previous.ts > data.gap || point.pair !== previous.pair) {
      ctx.moveTo(px, py);
      ctx.fillRect(px - 1, py - 1, 2, 2);
    } else {
      ctx.lineTo(px, py);
    }
  }
  ctx.stroke();
  for (const [index, fill] of fills.entries()) {
    const marker = document.createElement("button");
    const position = fill.direction === "long" ? "LONG" : "SHORT";
    const description = `${position} · ${fill.action} · ${format(fill.price, 12)} ${currency} · ${chartTime(fill.ts)}`;
    marker.type = "button";
    marker.className = `price-marker ${fill.direction}`;
    marker.dataset.fill = `${fill.ts}/${fill.price}/${index}`;
    marker.dataset.action = fill.action;
    marker.style.left = `${x(fill.ts)}px`;
    marker.style.top = `${y(fill.price)}px`;
    marker.title = description;
    marker.setAttribute("aria-label", description);
    const label = document.createElement("span");
    label.textContent = position;
    marker.append(label);
    marker.addEventListener("click", () => { detail.textContent = description; });
    markers.append(marker);
    if (marker.dataset.fill === focused) marker.focus({ preventScroll: true });
  }
}
