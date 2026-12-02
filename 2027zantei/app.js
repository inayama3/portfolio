(() => {
  "use strict";

  const DAYS = [["mon", "月"], ["tue", "火"], ["wed", "水"], ["thu", "木"], ["fri", "金"]];
  const LABELS = ["出講可能", "仮押さえ", "予定あり", "確定"];

  const cal = document.getElementById("cal");
  const tabsEl = document.querySelector(".tabs");
  const updatedEl = document.getElementById("updated");

  let data = null;
  let current = null;

  const pad = (n) => String(n).padStart(2, "0");
  const fmt = (min) => `${Math.floor(min / 60)}:${pad(min % 60)}`;

  function todayJST() {
    return new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Tokyo" }).format(new Date());
  }

  // 2027年10月〜2028年3月の間は後期、それ以外は前期を最初に開く
  function defaultTerm() {
    const t = todayJST();
    return t >= "2027-10-01" && t <= "2028-03-31" ? "kouki" : "zenki";
  }

  // "0003333200..." → [{lv, from, to}] （連続する同じ状態をまとめる）
  function runs(str) {
    const out = [];
    for (let i = 0; i < str.length; i++) {
      const lv = Number(str[i]) || 0;
      const last = out[out.length - 1];
      if (last && last.lv === lv) last.to = i + 1;
      else out.push({ lv, from: i, to: i + 1 });
    }
    return out;
  }

  function el(tag, cls, text) {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text != null) e.textContent = text;
    return e;
  }

  function renderTabs() {
    tabsEl.textContent = "";
    for (const t of data.terms) {
      const b = el("button", "tab");
      b.type = "button";
      b.setAttribute("role", "tab");
      b.dataset.id = t.id;
      b.append(t.name, el("small", null, t.period));
      b.addEventListener("click", () => select(t.id, true));
      tabsEl.append(b);
    }
  }

  function render() {
    const term = data.terms.find((t) => t.id === current) || data.terms[0];
    const [h, m] = (data.day_start || "09:00").split(":").map(Number);
    const start = h * 60 + m;
    const step = data.slot_minutes || 30;
    const n = data.slots || 19;

    for (const b of tabsEl.children) {
      const on = b.dataset.id === term.id;
      b.setAttribute("aria-selected", on);
      b.tabIndex = on ? 0 : -1;
    }

    const grid = el("div", "grid");
    grid.setAttribute("role", "tabpanel");
    grid.setAttribute("aria-label", `${term.name}（${term.period}）`);

    const head = el("div", "head");
    head.append(el("div"));
    for (const [, ja] of DAYS) {
      const d = el("div", "dow");
      d.append(el("b", null, ja), "曜日");
      head.append(d);
    }

    const body = el("div", "body");
    const times = el("div", "times");
    times.setAttribute("aria-hidden", "true");
    for (let i = 0; i <= n; i += 2) {
      const s = el("span", null, fmt(start + i * step));
      s.style.top = `calc(var(--row) * ${i})`;
      times.append(s);
    }
    if (n % 2) {
      const s = el("span", null, fmt(start + n * step));
      s.style.top = `calc(var(--row) * ${n})`;
      times.append(s);
    }
    body.append(times);

    for (const [key, ja] of DAYS) {
      const col = el("div", "col");
      const slots = (term.slots[key] || "").padEnd(n, "0").slice(0, n);
      for (const r of runs(slots)) {
        const from = fmt(start + r.from * step);
        const to = fmt(start + r.to * step);
        const blk = el("div", `blk lv${r.lv}${r.to - r.from === 1 ? " short" : ""}`);
        blk.style.top = `calc(var(--row) * ${r.from} + 1px)`;
        blk.style.height = `calc(var(--row) * ${r.to - r.from} - 3px)`;
        blk.setAttribute("role", "img");
        blk.setAttribute("aria-label", `${ja}曜日 ${from}〜${to} ${LABELS[r.lv]}`);
        blk.title = `${ja}曜日 ${from}〜${to}　${LABELS[r.lv]}`;
        const time = el("span", "time");
        time.append(el("span", null, from), el("span", null, `–${to}`));
        blk.append(el("span", "lbl", LABELS[r.lv]), time);
        col.append(blk);
      }
      body.append(col);
    }

    grid.append(head, body);
    cal.replaceChildren(grid);
  }

  function select(id, user) {
    if (!data.terms.some((t) => t.id === id)) id = data.terms[0].id;
    current = id;
    if (user) history.replaceState(null, "", `#${id}`);
    render();
  }

  function showUpdated() {
    if (!data.updated) return;
    const d = new Date(data.updated);
    if (isNaN(d)) return;
    const s = new Intl.DateTimeFormat("ja-JP", {
      timeZone: "Asia/Tokyo", year: "numeric", month: "numeric", day: "numeric",
      hour: "2-digit", minute: "2-digit",
    }).format(d);
    updatedEl.textContent = `最終更新：${s}`;
  }

  tabsEl.addEventListener("keydown", (e) => {
    if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
    const ids = data.terms.map((t) => t.id);
    const i = ids.indexOf(current) + (e.key === "ArrowRight" ? 1 : -1);
    const next = ids[(i + ids.length) % ids.length];
    select(next, true);
    tabsEl.querySelector(`[data-id="${next}"]`).focus();
  });

  window.addEventListener("hashchange", () => {
    if (data) select(location.hash.slice(1), false);
  });

  fetch("data.json", { cache: "no-cache" })
    .then((r) => {
      if (!r.ok) throw new Error(r.status);
      return r.json();
    })
    .then((json) => {
      if (!Array.isArray(json.terms) || !json.terms.length) throw new Error("empty");
      data = json;
      renderTabs();
      showUpdated();
      select(location.hash.slice(1) || defaultTerm(), false);
    })
    .catch(() => {
      cal.replaceChildren(el("p", "msg err", "スケジュールを読み込めませんでした。時間をおいて再度お開きください。"));
    });
})();
