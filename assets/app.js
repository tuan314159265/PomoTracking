const BASE = location.origin;
var range = "today";
var tl = null;
var calDate = new Date();
var calMode = "month";
var calWeekStart = null;
var calTooltip = null;
var autoInt = null;
var _prevPomoMode = "idle";
var _lastPomoFlTime = 0;

var AC = {firefox:"#e45", kitty:"#4d4", foot:"#4d4", nvim:"#9f7", neovim:"#9f7", code:"#58a", obsidian:"#87f", spotify:"#1d9", "org.kde.dolphin":"#fa5", discord:"#58d", chromium:"#f80", afk:"#555", default:"#444"};
var PAL = ["#c084fc","#60a5fa","#4ade80","#fb923c","#f87171","#34d399","#fbbf24","#818cf8","#38bdf8","#e879f9"];

function hashC(s) {
  if (!s) return "#444";
  var h = 0;
  for (var i = 0; i < s.length; i++) { h = s.charCodeAt(i) + ((h << 5) - h); }
  return PAL[Math.abs(h) % PAL.length];
}

function ac(a) {
  var key = (a || "").toLowerCase();
  if (AC[key]) return AC[key];
  return AC["default"];
}

function fmtSecs(s) {
  if (s < 60) return Math.round(s) + "s";
  if (s < 3600) return Math.round(s/60) + "m";
  var h = Math.floor(s / 3600);
  var m = Math.round((s % 3600) / 60);
  return m > 0 ? h + "h " + m + "m" : h + "h";
}

function mkChart(id, cfg) {
  var old = Chart.getChart(id);
  if (old) old.destroy();
  return new Chart(document.getElementById(id), cfg);
}

function renderStats(s, afkSeconds, a) {
  /* Card 1: Active Time — total tracked + afk + app count */
  var totalSecs = s.total_seconds || 0;
  var h = Math.floor(totalSecs / 3600);
  var m = Math.round((totalSecs % 3600) / 60);
  var timeStr = h > 0 ? (h + "h " + (m > 0 ? m + "m" : "")) : (m + "m");
  document.getElementById("s-time").textContent = timeStr.trim() || "—";
  var afkStr = fmtSecs(afkSeconds || 0);
  var appCount = s.top_apps ? s.top_apps.length : 0;
  document.getElementById("s-time-hint").textContent = "afk " + afkStr + "  ·  " + appCount + " apps";

  /* Card 2: Activity — switch count + rate + productivity */
  document.getElementById("s-activity").textContent = s.switch_count || "—";
  var rate = a && a.switch_rate_per_hour ? a.switch_rate_per_hour + "/hr" : "";
  var prod = a && a.categories ? a.categories.productive || 0 : 0;
  var dist = a && a.categories ? a.categories.distracting || 0 : 0;
  document.getElementById("s-activity-hint").textContent =
    (rate ? rate + "  ·  " : "") + prod + "p / " + dist + "d";

  /* Card 3: Top App — biggest app + duration */
  var top = s.top_apps ? s.top_apps[0] : null;
  if (top) {
    document.getElementById("s-topapp").textContent = top.app;
    document.getElementById("s-topapp").style.color = ac(top.app);
    document.getElementById("s-topapp-hint").textContent = fmtSecs(top.seconds);
  } else {
    document.getElementById("s-topapp").textContent = "—";
    document.getElementById("s-topapp").style.color = "";
    document.getElementById("s-topapp-hint").textContent = "";
  }
}

function renderAppTable(tbId, apps, colorFn) {
  var max = 1;
  for (var i = 0; i < apps.length; i++) {
    if (apps[i].seconds > max) max = apps[i].seconds;
  }
  var html = "";
  if (apps.length === 0) {
    html = "<tr><td class=\"empty-frame\" colspan=\"3\">—</td></tr>";
  } else {
    for (var i = 0; i < apps.length; i++) {
      var item = apps[i];
      var label = item.app || item.page;
      var c = colorFn(label);
      var w = item.seconds > 0 ? Math.max(2, Math.round(item.seconds / max * 100)) : 0;
      html += "<tr class=\"app-row\">";
      html += "<td class=\"app-name\" style=\"color:" + c + "\">" + label + "</td>";
      html += "<td class=\"app-bar-wrap\"><div class=\"app-bar-fill\" style=\"width:" + w + "%;background:" + c + "\"></div></td>";
      html += "<td class=\"app-time\">" + fmtSecs(item.seconds) + "</td>";
      html += "</tr>";
    }
  }
  document.getElementById(tbId).innerHTML = html;
}

function normTitle(t) {
  if (!t) return "?";
  return t.replace(/^\(\d+\)\s*/g, "").replace(/ - Mozilla Firefox$/g, "").replace(/ - Google Chrome$/g, "").replace(/ - Chromium$/g, "");
}

function renderTimeline(evs) {
  if (!evs.length) return;
  var el = document.getElementById("viz");

  // Merge overlapping items cung app de tranh overlap (bo qua AFK)
  var merged = [];
  var sorted = evs.slice().sort(function(a,b) { return a.timestamp.localeCompare(b.timestamp); });
  for (var i = 0; i < sorted.length; i++) {
    var cur = sorted[i];
    if (cur.data.app === "AFK") {
      merged.push(cur);
      continue;
    }
    if (merged.length > 0) {
      var last = merged[merged.length - 1];
      var curStart = new Date(cur.timestamp).getTime();
      var lastEnd = new Date(last.timestamp).getTime() + last.duration * 1000;
      if (cur.data.app === last.data.app && cur.data.title === last.data.title && curStart - lastEnd < 12000) {
        last.duration = (curStart + cur.duration * 1000 - new Date(last.timestamp).getTime()) / 1000;
        continue;
      }
    }
    merged.push(cur);
  }

  var appSet = {};
  for (var i = 0; i < merged.length; i++) { appSet[merged[i].data.app] = true; }
  var apps = Object.keys(appSet).sort(function(a,b) {
    if (a === "AFK") return 1;
    if (b === "AFK") return -1;
    return a.localeCompare(b);
  });
  var groups = [];
  for (var i = 0; i < apps.length; i++) { groups.push({id: apps[i], content: apps[i]}); }
  var items = [];
  for (var i = 0; i < merged.length; i++) {
    var e = merged[i];
    var st = new Date(e.timestamp);
    var en = new Date(st.getTime() + e.duration * 1000);
    var t = normTitle(e.data.title);
    var isAfk = e.data.app === "AFK";
    var content = isAfk ? "AFK" : ((t.length > 26) ? t.slice(0, 26) + "..." : t);
    var durLabel = e.duration >= 3600 ? Math.round(e.duration/3600)+"h "+Math.round((e.duration%3600)/60)+"m" : Math.round(e.duration/60)+"m";
    var title = isAfk ? "AFK . " + durLabel : e.data.app + " . " + t + "\\n" + durLabel;
    var opacity   = isAfk ? 0.35 : (e.duration < 120 ? 0.48 : 1);
    var itemColor = isAfk ? "#888" : "#fff";
    var itemBg    = isAfk ? "#334" : ac(e.data.app);
    var itemBorder = isAfk ? "1px dashed #666" : "none";
    items.push({
      id: i,
      group: e.data.app,
      content: content,
      title: title,
      start: st,
      end: en,
      style: "background:" + itemBg + ";opacity:" + opacity + ";border:" + itemBorder + ";color:" + itemColor
    });
  }
  document.getElementById("tl-meta").textContent = merged.length + " events . " + apps.length + " apps";
  if (tl) {
    tl.setData({groups: groups, items: items});
    return;
  }
  tl = new vis.Timeline(el, items, groups, {
    stack: false,
    zoomMin: 60000,
    zoomMax: 86400000000,
    margin: {item: 4, axis: 3},
    orientation: "top",
    horizontalScroll: true,
    preferZoom: true,
    tooltip: {followMouse: true, overflowMethod: "flip", delay: 0}
  });
}

function heatBg(intensity) {
  if (intensity <= 0) return "";
  var r = Math.round(12 + intensity * 167);
  var g = Math.round(15 + intensity * 139);
  var b = Math.round(30 + intensity * 250);
  return "rgb(" + r + "," + g + "," + b + ")";
}

function calTitle() {
  var months = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"];
  if (calMode === "month") {
    return months[calDate.getMonth()] + " " + calDate.getFullYear();
  }
  if (calWeekStart) {
    var end = new Date(calWeekStart);
    end.setDate(end.getDate() + 6);
    return calWeekStart.getDate() + " " + months[calWeekStart.getMonth()] + " - " + end.getDate() + " " + months[end.getMonth()];
  }
  return "---";
}

function calFl() {
  var y = calDate.getFullYear();
  var m = calDate.getMonth();
  var start, end;
  if (calMode === "month") {
    start = y + "-" + String(m + 1).padStart(2, "0") + "-01";
    var last = new Date(y, m + 1, 0).getDate();
    end = y + "-" + String(m + 1).padStart(2, "0") + "-" + String(last).padStart(2, "0") + "T23:59:59";
  } else {
    var d = new Date(calDate);
    var day = d.getDay();
    var diff = d.getDate() - day + (day === 0 ? -6 : 1);
    d.setDate(diff);
    calWeekStart = new Date(d);
    start = d.toISOString().slice(0, 10);
    d.setDate(d.getDate() + 6);
    end = d.toISOString().slice(0, 10) + "T23:59:59";
  }
  document.getElementById("cal-title").textContent = calTitle();
  fetch(BASE + "/api/events?since=" + start + "&until=" + end).then(function(r) { return r.json(); }).then(function(evs) {
    var clean = [];
    for (var i = 0; i < evs.length; i++) {
      if (evs[i].duration > 0 && (!evs[i].data || evs[i].data.app !== "AFK")) clean.push(evs[i]);
    }
    loadCalendar(clean);
    document.getElementById("dy-meta").textContent = clean.length + " events";
  }).catch(function() {});
}

function loadCalendar(evs) {
  var dayTotals = {};
  for (var i = 0; i < evs.length; i++) {
    var dt = evs[i].timestamp.slice(0, 10);
    if (!dayTotals[dt]) dayTotals[dt] = 0;
    dayTotals[dt] += evs[i].duration;
  }
  var vals = [];
  for (var k in dayTotals) vals.push(dayTotals[k]);
  var maxSec = vals.length ? Math.max.apply(null, vals) : 1;
  var el = document.getElementById("viz-dy");
  if (calMode === "month") renderMonthGrid(el, dayTotals, maxSec);
  else renderWeekGrid(el, dayTotals, maxSec);
  wireTooltip(el);
}

function renderMonthGrid(container, dayTotals, maxSec) {
  var y = calDate.getFullYear();
  var m = calDate.getMonth();
  var mStr = String(m + 1).padStart(2, "0");
  var firstDOW = new Date(y, m, 1).getDay();
  var daysIn = new Date(y, m + 1, 0).getDate();
  var startCol = (firstDOW + 6) % 7;
  var dow = ["T2", "T3", "T4", "T5", "T6", "T7", "CN"];
  var today = new Date().toISOString().slice(0, 10);
  var html = '<div class="cal-grid">';
  for (var d = 0; d < 7; d++) html += '<div class="cal-col-head">' + dow[d] + "</div>";
  for (var i = 0; i < startCol; i++) html += '<div class="cal-cell cal-cell-empty">&nbsp;</div>';
  var prevMonth = new Date(y, m, 0);
  for (var day = 1; day <= daysIn; day++) {
    var dateStr = y + "-" + mStr + "-" + String(day).padStart(2, "0");
    var sec = dayTotals[dateStr] || 0;
    var active = sec > 0;
    var intensity = active ? Math.min(1, sec / (maxSec * 0.6)) : 0;
    var bg = active ? heatBg(intensity) : "";
    var cls = "cal-cell";
    if (active) cls += " cal-cell-active";
    if (dateStr === today) cls += " cal-cell-today";
    html += '<div class="' + cls + '" style="' + (bg ? "background:" + bg : "") + '" data-date="' + dateStr + '" data-seconds="' + sec + '">';
    html += '<span class="cal-day-num">' + day + "</span>";
    if (active) html += '<span class="cal-cell-label">' + fmtSecs(sec) + "</span>";
    html += "</div>";
  }
  // Fill remaining cells
  var totalCells = startCol + daysIn;
  var remaining = (7 - totalCells % 7) % 7;
  for (var i = 0; i < remaining; i++) html += '<div class="cal-cell cal-cell-empty">&nbsp;</div>';
  html += "</div>";
  container.innerHTML = html;
}

function renderWeekGrid(container, dayTotals, maxSec) {
  if (!calWeekStart) return;
  var dow = ["T2", "T3", "T4", "T5", "T6", "T7", "CN"];
  var today = new Date().toISOString().slice(0, 10);
  var html = '<div class="cal-grid">';
  for (var d = 0; d < 7; d++) html += '<div class="cal-col-head">' + dow[d] + "</div>";
  for (var i = 0; i < 7; i++) {
    var d = new Date(calWeekStart);
    d.setDate(d.getDate() + i);
    var dateStr = d.toISOString().slice(0, 10);
    var dayNum = d.getDate();
    var sec = dayTotals[dateStr] || 0;
    var active = sec > 0;
    var intensity = active ? Math.min(1, sec / (maxSec * 0.6)) : 0;
    var bg = active ? heatBg(intensity) : "";
    var cls = "cal-cell";
    if (active) cls += " cal-cell-active";
    if (dateStr === today) cls += " cal-cell-today";
    if (d.getMonth() !== calDate.getMonth()) cls += " cal-cell-other";
    html += '<div class="' + cls + '" style="' + (bg ? "background:" + bg : "") + '" data-date="' + dateStr + '" data-seconds="' + sec + '">';
    html += '<span class="cal-day-num">' + dayNum + "</span>";
    if (active) html += '<span class="cal-cell-label">' + fmtSecs(sec) + "</span>";
    html += "</div>";
  }
  html += "</div>";
  container.innerHTML = html;
}

function ensureTooltip() {
  if (!calTooltip) {
    calTooltip = document.createElement("div");
    calTooltip.className = "cal-tooltip";
    calTooltip.style.display = "none";
    document.body.appendChild(calTooltip);
  }
}

function wireTooltip(container) {
  ensureTooltip();
  container.onmouseover = function(e) {
    var cell = e.target.closest ? e.target.closest(".cal-cell-active") : null;
    if (!cell || !cell.dataset) { calTooltip.style.display = "none"; return; }
    calTooltip.textContent = cell.dataset.date + "  ·  " + fmtSecs(parseInt(cell.dataset.seconds) || 0);
    calTooltip.style.display = "block";
  };
  container.onmousemove = function(e) {
    if (calTooltip.style.display === "block") {
      calTooltip.style.left = Math.min(e.pageX + 14, window.innerWidth - 180) + "px";
      calTooltip.style.top = Math.min(e.pageY - 12, window.innerHeight - 40) + "px";
    }
  };
  container.onmouseleave = function() { calTooltip.style.display = "none"; };
}

function calNav(dir) {
  if (calMode === "month") {
    calDate.setMonth(calDate.getMonth() + dir);
  } else {
    calDate.setDate(calDate.getDate() + 7 * dir);
  }
  calFl();
}

function calGoToday() {
  calDate = new Date();
  calFl();
}

function calSetMode(mode) {
  calMode = mode;
  document.querySelectorAll("#cal-mode-toggle .bsb").forEach(function(b) { b.classList.remove("on"); });
  var btn = document.querySelector('#cal-mode-toggle .bsb[data-cal-mode="' + mode + '"]');
  if (btn) btn.classList.add("on");
  calDate = new Date();
  calFl();
}

function renderCharts(sum) {
  var sApps = sum.top_apps || [];
  var lA = sApps.map(function(x) { return x.app; });
  var dA = sApps.map(function(x) { return +(x.seconds / 60).toFixed(1); });
  var cA = lA.map(function(a) { return ac(a); });
  mkChart("pcAll", {
    type: "doughnut",
    data: {labels: lA, datasets: [{data: dA, backgroundColor: cA, borderWidth: 0, hoverOffset: 4}]},
    options: {
      responsive: true, maintainAspectRatio: false, cutout: "70%",
      plugins: {legend: {position: "right", labels: {color: "#aaa", font: {size: 10, family: "inherit"}, boxWidth: 7, padding: 10}}}
    }
  });

  // Browser chart
  var topWebs = sum.top_websites || [];
  var lW = topWebs.map(function(x) { return (x.page || "").length > 28 ? (x.page || "").slice(0, 28) + "..." : (x.page || "?"); });
  var dW = topWebs.map(function(x) { return +(x.seconds / 60).toFixed(1); });
  var cW = lW.map(function(l) { return hashC(l); });
  if (lW.length) {
    mkChart("pcBrowser", {
      type: "doughnut",
      data: {labels: lW, datasets: [{data: dW, backgroundColor: cW, borderWidth: 0, hoverOffset: 4}]},
      options: {
        responsive: true, maintainAspectRatio: false, cutout: "70%",
        plugins: {legend: {position: "right", labels: {color: "#aaa", font: {size: 9, family: "inherit"}, boxWidth: 7, padding: 8}}}
      }
    });
  }

  renderAppTable("app-table", sApps, ac);
  renderAppTable("web-table", topWebs.map(function(x) { return {page: x.page, seconds: x.seconds}; }), hashC);
}

function renderTrend(evs) {
  var dt = {};
  for (var i = 0; i < evs.length; i++) {
    var d = evs[i].timestamp.slice(0, 10);
    if (!dt[d]) dt[d] = 0;
    dt[d] += evs[i].duration;
  }
  var dates = Object.keys(dt).sort();
  var hrs = dates.map(function(d) { return +((dt[d] / 3600).toFixed(2)); });
  mkChart("trendChart", {
    type: "line",
    data: {
      labels: dates,
      datasets: [{
        data: hrs,
        borderColor: "#c084fc",
        backgroundColor: "rgba(192, 132, 252, 0.08)",
        fill: true,
        tension: 0.4,
        pointRadius: 3,
        pointBackgroundColor: "#c084fc",
        pointBorderColor: "#1a1a1c",
        pointBorderWidth: 2
      }]
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: {
        legend: {display: false},
        title: {display: true, text: "Hours by day", color: "#888", font: {size: 10, family: "inherit"}}
      },
      scales: {
        x: {ticks: {color: "#666", font: {size: 9, family: "inherit"}}, grid: {color: "#222"}},
        y: {ticks: {color: "#666", font: {size: 9, family: "inherit"}}, grid: {color: "#222"}, beginAtZero: true}
      }
    }
  });
}

function renderAnalysis(a) {
  if (!a) return;
  // Flow state table
  var html = "";
  if (a.flow_states && a.flow_states.length) {
    for (var i = 0; i < a.flow_states.length; i++) {
      var fs = a.flow_states[i];
      html += "<tr class=\"app-row\"><td class=\"app-name\" style=\"color:" + ac(fs.app) + "\">" + fs.app + "</td><td class=\"app-bar-wrap\"><div class=\"app-bar-fill\" style=\"width:" + Math.min(100, fs.duration_min/2) + "%;background:#4ade80\"></div></td><td class=\"app-time\" style=\"color:#4ade80\">" + fs.duration_min + "min</td></tr>";
    }
  } else {
    html = "<tr><td class=\"empty-frame\" colspan=\"3\">no flow states found</td></tr>";
  }
  document.getElementById("flow-table").innerHTML = html;

  // Hourly chart
  if (a.hourly && a.hourly.length) {
    var labels = a.hourly.map(function(h) { return h.hour + ":00"; });
    var data = a.hourly.map(function(h) { return h.minutes; });
    mkChart("hourlyChart", {
      type: "bar",
      data: {labels: labels, datasets: [{label: "min", data: data, backgroundColor: "#818cf8", borderRadius: 2}]},
      options: {
        responsive: true, maintainAspectRatio: false,
        plugins: {legend: {display: false}},
        scales: {
          x: {ticks: {color: "#666", font: {size: 8, family: "inherit"}}, grid: {color: "#181818"}},
          y: {ticks: {color: "#666", font: {size: 8, family: "inherit"}}, grid: {color: "#181818"}, beginAtZero: true}
        }
      }
    });
  }
}

async function fl() {
  try {
    var evs = await fetch(BASE + "/api/events?range=" + range).then(function(r) { return r.json(); });
    var sum = await fetch(BASE + "/api/summary?range=" + range + "&top=15").then(function(r) { return r.json(); });
    var analysis = await fetch(BASE + "/api/analysis?range=" + range).then(function(r) { return r.json(); });
    var clean = [];
    var afkTotal = 0;
    for (var i = 0; i < evs.length; i++) {
      if (evs[i].duration > 0) {
        if (evs[i].data && evs[i].data.app === "AFK") {
          afkTotal += evs[i].duration;
        }
        clean.push({
          timestamp: evs[i].timestamp,
          duration: evs[i].duration,
          data: {
            app: evs[i].data.app || "?",
            title: evs[i].data.app === "AFK" ? "Away From Keyboard" : normTitle(evs[i].data.title || "")
          }
        });
      }
    }
    renderStats(sum, afkTotal, analysis);
    renderAnalysis(analysis);
    renderTimeline(clean);
    renderCharts(sum);
    if (range !== "today") {
      renderTrend(evs);
      renderAppTable("wk-app-table", sum.top_apps, ac);
    }
  } catch(e) {
    console.error(e);
  }
}

function sr(btn) {
  var btns = document.querySelectorAll(".bsb");
  for (var i = 0; i < btns.length; i++) { btns[i].classList.remove("on"); }
  btn.classList.add("on");
  range = btn.dataset.range;
  fl();
}

function gv(btn, v) {
  var navs = document.querySelectorAll(".rn");
  for (var i = 0; i < navs.length; i++) { navs[i].classList.remove("on"); }
  btn.classList.add("on");
  var views = document.querySelectorAll(".view");
  for (var i = 0; i < views.length; i++) { views[i].classList.remove("on"); }
  document.getElementById("v-" + v).classList.add("on");
  var labels = {tl: "timeline", dy: "days", an: "analysis", wk: "week / month", pm: "pomodoro", st: "settings"};
  document.getElementById("pg-label").textContent = labels[v];
  if (v === "wk" && range === "today") {
    var bsbs = document.querySelectorAll(".bsb");
    for (var i = 0; i < bsbs.length; i++) { bsbs[i].classList.remove("on"); }
    document.querySelector(".bsb[data-range=\"week\"]").classList.add("on");
    range = "week";
    fl();
  }
  if (v === "tl" && tl) {
    setTimeout(function() { tl.redraw(); }, 30);
  }
  if (v === "dy") {
    calFl();
  }
  if (v === "pm") { loadPomoHistory(); tickClock(); if (!pmClockInterval) { pmClockInterval = setInterval(tickClock, 1000); } }
  if (v === "st") { loadSettings(); loadNotes(); }
}

function loadPomoStatus() {
  fetch(BASE + "/api/pomo/status").then(r=>r.json()).then(d=>{
    var el = document.getElementById("pm-status");
    if (d.status === "running") {
      el.textContent = d.mode + " " + d.elapsed_seconds + "s / " + (d.target_minutes||"inf") + "min";
      el.style.color = "#c084fc";
    } else {
      el.textContent = "idle";
      el.style.color = "#555";
    }
  }).catch(function(){});
}

function loadPomoHistory() {
  fetch(BASE + "/api/pomo/log").then(r=>r.json()).then(function(sessions){
    var countEl = document.getElementById("pm-history-count");
    if (countEl) countEl.textContent = sessions.length ? "(" + sessions.length + ")" : "";
    var html = "";
    if (!sessions.length) { html = "<tr><td class=\"empty-frame\" colspan=\"4\">no data</td></tr>"; }
    else {
      for (var i = 0; i < sessions.length; i++) {
        var s = sessions[i];
        var start = (s.start_time || "").slice(11,16);
        var end = (s.end_time || "..").slice(11,16);
        var tags = s.tags ? JSON.parse(s.tags).join(", ") : "";
        html += "<tr class=\"app-row\">";
        html += "<td class=\"app-name\" style=\"flex:0 0 40px\">#" + s.id + "</td>";
        html += "<td style=\"flex:0 0 60px;color:#888;font-size:11px\">" + start + " - " + end + "</td>";
        html += "<td style=\"flex:0 0 60px;color:#888;font-size:11px\">" + (s.target_minutes||"inf") + "min</td>";
        html += "<td style=\"color:" + (s.status==="completed"?"#4ade80":s.status==="running"?"#c084fc":"#f87171") + ";font-size:11px\">" + s.status + "</td>";
        html += "<td style=\"color:#555;font-size:11px\">" + tags + "</td>";
        html += "</tr>";
      }
    }
    document.getElementById("pm-history").innerHTML = html;
  }).catch(function(){});
}

var pmClockInterval = null;
var pmSettingsOpen = false;

function togglePmSettings() {
  pmSettingsOpen = !pmSettingsOpen;
  document.getElementById("pm-settings").style.display = pmSettingsOpen ? "flex" : "none";
  document.getElementById("pm-gear").classList.toggle("on", pmSettingsOpen);
}

function pmSetDefault(v) {
  // place holder — will wire to backend later
}

function drawClock(elapsed, total, phase) {
  var canvas = document.getElementById("pm-clock");
  if (!canvas) return;
  var ctx = canvas.getContext("2d");
  var cx = 70, cy = 70, r = 58;
  ctx.clearRect(0, 0, 140, 140);

  // Background ring
  ctx.beginPath();
  ctx.arc(cx, cy, r, 0, Math.PI * 2);
  ctx.strokeStyle = "#222";
  ctx.lineWidth = 6;
  ctx.stroke();

  // Progress ring
  var progress = total > 0 ? elapsed / total : 0;
  var endAngle = -Math.PI / 2 + Math.PI * 2 * Math.min(progress, 1);
  ctx.beginPath();
  ctx.arc(cx, cy, r, -Math.PI / 2, endAngle);
  ctx.strokeStyle = phase === "running" ? "#c084fc" : phase === "break" ? "#14b8a6" : phase === "warn" ? "#f87171" : "#333";
  ctx.lineWidth = 6;
  ctx.lineCap = "round";
  ctx.stroke();

  // Update time text
  var remaining = Math.max(0, total - elapsed);
  var mins = Math.floor(remaining / 60);
  var secs = Math.floor(remaining % 60);
  document.getElementById("pm-time").textContent =
    (mins < 10 ? "0" : "") + mins + ":" + (secs < 10 ? "0" : "") + secs;
  document.getElementById("pm-state").textContent = phase;
  document.getElementById("pm-state").style.color = phase === "running" ? "#c084fc" : phase === "break" ? "#14b8a6" : phase === "warn" ? "#f87171" : "#555";
  // Update header status
  var fl = document.getElementById("pm-fl-status");
  if (fl) {
    fl.textContent = phase === "running" ? "running" : phase === "break" ? "break" : phase === "warn" ? "ending soon" : "idle";
    fl.className = "float-pm-status" + (phase !== "idle" ? " active" : "");
  }
}

function tickClock() {
  fetch(BASE + "/api/pomo/status").then(function(r){ return r.json(); }).then(function(s){
    if (s.status === "running" && s.target_minutes) {
      drawClock(s.elapsed_seconds, s.target_minutes * 60, "running");
      document.getElementById("pm-time").style.color = "#e0e0e0";
      if (s.remaining_seconds <= 60) { drawClock(s.elapsed_seconds, s.target_minutes * 60, "warn"); }
    } else if (s.break && s.break.remaining_seconds > 0) {
      drawClock(s.break.elapsed_seconds, s.break.break_minutes * 60, "break");
      document.getElementById("pm-time").style.color = "#14b8a6";
    } else {
      drawClock(0, 1, "idle");
    }
    // Auto-refresh: track state transition + refresh dashboard
    var currentMode = "idle";
    if (s.status === "running") currentMode = "running";
    else if (s.break && s.break.remaining_seconds > 0) currentMode = "break";
    // State transition => refresh immediately
    if (currentMode !== _prevPomoMode) {
      _prevPomoMode = currentMode;
      fl();
    }
    // Every 5s during active pomo => refresh
    if (currentMode !== "idle") {
      var now = Date.now();
      if (now - _lastPomoFlTime > 5000) {
        _lastPomoFlTime = now;
        fl();
      }
    }
  }).catch(function(){});
}

function pmStart() {
  var mins = parseInt(document.getElementById("pm-minutes").value) || 25;
  fetch(BASE + "/api/pomo/start?minutes=" + mins).then(function(r){ return r.json(); }).then(function(d){
    if (d.error) { document.getElementById("pm-fl-status").textContent = d.error; return; }
    document.getElementById("pm-fl-status").textContent = "running " + mins + "min";
    document.getElementById("pm-fl-status").className = "float-pm-status active";
    loadPomoHistory();
    tickClock();
    if (!pmClockInterval) { pmClockInterval = setInterval(tickClock, 1000); }
  }).catch(function(){});
}

function pmStop() {
  fetch(BASE + "/api/pomo/stop").then(function(r){ return r.json(); }).then(function(d){
    document.getElementById("pm-fl-status").textContent = d.error || "stopped";
    document.getElementById("pm-fl-status").className = "float-pm-status";
    loadPomoHistory();
    tickClock();
  }).catch(function(){});
}

function loadNotes() {
  fetch(BASE + "/api/pomo/notes").then(r=>r.json()).then(function(notes){
    var html = "";
    for (var i = 0; i < notes.length; i++) {
      var n = notes[i];
      var ts = (n.timestamp || "").slice(11,19);
      var sess = n.session_id ? " #" + n.session_id : "";
      html += "<div style=\"padding:3px 0;border-bottom:1px solid #181818\">";
      html += "<span style=\"color:#555\">" + ts + "</span>";
      html += "<span style=\"color:#2a2a2a\">" + sess + "</span> ";
      html += "<span>" + n.note + "</span></div>";
    }
    document.getElementById("st-notes").innerHTML = html || "<div style=\"color:#333\">no notes</div>";
  }).catch(function(){});
}

function addNote() {
  var input = document.getElementById("st-note-input");
  var text = input.value.trim();
  if (!text) return;
  fetch(BASE + "/api/pomo/note?text=" + encodeURIComponent(text)).then(function(){
    input.value = "";
    loadNotes();
  }).catch(function(){});
}

function loadSettings() {
  fetch(BASE + "/api/afk").then(r=>r.json()).then(function(afks){
    var html = "";
    if (afks.length) {
      for (var i = 0; i < afks.length; i++) {
        var a = afks[i];
        var start = (a.start_time || "").slice(11,19);
        var end = a.end_time ? a.end_time.slice(11,19) : "...";
        var dur = a.duration ? Math.round(a.duration/60) + "min" : "?";
        html += "<div style=\"padding:2px 0\"><span style=\"color:#555\">" + start + "</span> -> <span style=\"color:#555\">" + end + "</span> <span style=\"color:#888\">" + dur + "</span></div>";
      }
    } else {
      html = "<div style=\"color:#333\">no afk today</div>";
    }
    document.getElementById("st-afk-log").innerHTML = html;
  }).catch(function(){});

  fetch(BASE + "/api/pomo/categories").then(r=>r.json()).then(function(cfg){
    var pa = document.getElementById("st-prod-apps");
    var pk = document.getElementById("st-prod-kw");
    var da = document.getElementById("st-dist-apps");
    var dk = document.getElementById("st-dist-kw");
    if (cfg.productive) {
      pa.textContent = (cfg.productive.apps||[]).join(", ") || "(none)";
      pk.textContent = (cfg.productive.title_keywords||[]).join(", ") || "(none)";
    }
    if (cfg.distracting) {
      da.textContent = (cfg.distracting.apps||[]).join(", ") || "(none)";
      dk.textContent = (cfg.distracting.title_keywords||[]).join(", ") || "(none)";
    }
    document.getElementById("st-msg").textContent = "loaded";
    document.getElementById("st-msg").style.color = "#4ade80";
  }).catch(function(e){
    document.getElementById("st-msg").textContent = "error: " + e;
    document.getElementById("st-msg").style.color = "#f87171";
  });
  // reload categorizer
  fetch(BASE + "/api/pomo/reload-categorizer").catch(function(){});
  // tracker stats
  fetch(BASE + "/api/events?range=today").then(r=>r.json()).then(function(d){
    document.getElementById("st-events").textContent = d.length;
  }).catch(function(){});
  // afk live status
  fetch(BASE + "/api/afk/status").then(r=>r.json()).then(function(d){
    document.getElementById("st-afk").textContent = d.is_afk ? "AFK (" + d.afk_timeout + "s)" : "active";
    document.getElementById("st-afk").style.color = d.is_afk ? "#f87171" : "#4ade80";
  }).catch(function(){});
}

function ta() {
  var b = document.getElementById("ab");
  if (autoInt) {
    clearInterval(autoInt);
    autoInt = null;
    b.textContent = "auto off";
    b.classList.remove("on");
  } else {
    autoInt = setInterval(fl, 30000);
    b.textContent = "auto on";
    b.classList.add("on");
  }
}

function toggleTheme() {
  var root = document.documentElement;
  var cur = root.getAttribute("data-theme") || "dark";
  var next = cur === "dark" ? "light" : "dark";
  root.setAttribute("data-theme", next);
  document.getElementById("theme-btn").textContent = next === "dark" ? "light" : "dark";
  localStorage.setItem("pomo-theme", next);
}

// Init theme from localStorage
(function() {
  var saved = localStorage.getItem("pomo-theme");
  if (saved === "light") {
    document.documentElement.setAttribute("data-theme", "light");
    document.getElementById("theme-btn").textContent = "dark";
  }
})();

fl();
autoInt = setInterval(fl, 30000);
document.getElementById("ab").classList.add("on");
document.getElementById("ab").textContent = "auto on";