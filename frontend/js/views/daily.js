// Daily Tasks view — recurring & scheduled daily checklist with streaks, date switcher, and 7-day momentum

import { escapeHtml } from "../markdown.js";

const CATEGORIES = [
  { key: "", label: "All" },
  { key: "work", label: "Work" },
  { key: "health", label: "Health" },
  { key: "learning", label: "Learning" },
  { key: "personal", label: "Personal" },
  { key: "general", label: "General" },
];

const CATEGORY_COLORS = {
  work: "sky",
  health: "emerald",
  learning: "amber",
  personal: "rose",
  general: "indigo",
};

function todayIso() {
  const now = new Date();
  const y = now.getFullYear();
  const m = String(now.getMonth() + 1).padStart(2, "0");
  const d = String(now.getDate()).padStart(2, "0");
  return `${y}-${m}-${d}`;
}

function shiftDate(iso, deltaDays) {
  const [y, m, d] = iso.split("-").map(Number);
  const dt = new Date(y, m - 1, d);
  dt.setDate(dt.getDate() + deltaDays);
  return `${dt.getFullYear()}-${String(dt.getMonth() + 1).padStart(2, "0")}-${String(dt.getDate()).padStart(2, "0")}`;
}

function formatReadableDate(iso) {
  const today = todayIso();
  if (iso === today) return "Today";
  if (iso === shiftDate(today, -1)) return "Yesterday";
  if (iso === shiftDate(today, 1)) return "Tomorrow";
  const [y, m, d] = iso.split("-").map(Number);
  return new Date(y, m - 1, d).toLocaleDateString(undefined, {
    weekday: "short",
    month: "short",
    day: "numeric",
  });
}

export function renderDailyView(container, state, handlers) {
  container.innerHTML = "";
  const data = state.daily || {
    date: todayIso(),
    tasks: [],
    summary: { total: 0, done: 0, remaining: 0, pct: 0, streak_days: 0 },
    week: [],
  };

  const { date, tasks, summary, week } = data;
  const radius = 32;
  const circ = 2 * Math.PI * radius;
  const dashOffset = circ - (circ * Math.min(100, summary.pct || 0)) / 100;

  const wrap = document.createElement("div");
  wrap.className = "daily-page";

  // 1. Hero summary + date controls + 7-day momentum strip
  const hero = document.createElement("section");
  hero.className = "daily-hero";
  hero.innerHTML = `
    <div class="daily-hero__left">
      <div class="daily-ring" aria-label="${summary.pct}% complete">
        <svg viewBox="0 0 80 80" width="80" height="80">
          <defs>
            <linearGradient id="dailyRingGrad" x1="0%" y1="0%" x2="100%" y2="100%">
              <stop offset="0%" stop-color="#38bdf8"/>
              <stop offset="55%" stop-color="#818cf8"/>
              <stop offset="100%" stop-color="#34d399"/>
            </linearGradient>
          </defs>
          <circle cx="40" cy="40" r="${radius}" class="daily-ring__track"/>
          <circle cx="40" cy="40" r="${radius}" class="daily-ring__fill"
            style="stroke-dasharray:${circ};stroke-dashoffset:${dashOffset}" />
        </svg>
        <div class="daily-ring__label">
          <strong>${summary.pct}%</strong>
        </div>
      </div>
      <div class="daily-hero__meta">
        <div class="daily-date-bar">
          <button type="button" class="icon-btn icon-btn--xs" data-shift="-1" title="Previous day" aria-label="Previous day">
            <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"><path d="m15 18-6-6 6-6"/></svg>
          </button>
          <strong class="daily-date-title">${escapeHtml(formatReadableDate(date))}</strong>
          <button type="button" class="icon-btn icon-btn--xs" data-shift="1" title="Next day" aria-label="Next day">
            <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"><path d="m9 18 6-6-6-6"/></svg>
          </button>
          <input type="date" class="daily-date-input" value="${escapeHtml(date)}" aria-label="Select date" />
          ${date !== todayIso() ? `<button type="button" class="toolbar-btn" data-today="1">Today</button>` : ""}
        </div>
        <div class="daily-hero__stats">
          <span><strong>${summary.done}/${summary.total}</strong> completed</span>
          <span>•</span>
          <span><strong>${summary.remaining}</strong> remaining</span>
          <span>•</span>
          <span class="streak-chip">🔥 ${summary.streak_days}-day streak</span>
        </div>
      </div>
    </div>

    <div class="daily-week" aria-label="7-day completion momentum">
      ${week
        .map(
          (day) => `
          <button type="button" class="week-pill ${day.date === date ? "is-active" : ""} ${day.pct === 100 && day.total > 0 ? "is-full" : ""}" data-date="${escapeHtml(day.date)}" title="${escapeHtml(day.date)}: ${day.done}/${day.total} (${day.pct}%)">
            <span class="week-pill__label">${escapeHtml(day.label)}</span>
            <span class="week-pill__bar"><span style="height:${day.total ? Math.max(8, day.pct) : 0}%"></span></span>
            <span class="week-pill__num">${day.day_num}</span>
          </button>
        `
        )
        .join("")}
    </div>
  `;

  hero.querySelectorAll("[data-shift]").forEach((btn) => {
    btn.addEventListener("click", () => handlers.onDateChange(shiftDate(date, Number(btn.dataset.shift))));
  });
  hero.querySelector(".daily-date-input").addEventListener("change", (e) => {
    if (e.target.value) handlers.onDateChange(e.target.value);
  });
  const todayBtn = hero.querySelector("[data-today]");
  if (todayBtn) todayBtn.addEventListener("click", () => handlers.onDateChange(todayIso()));
  hero.querySelectorAll(".week-pill").forEach((pill) => {
    pill.addEventListener("click", () => handlers.onDateChange(pill.dataset.date));
  });
  wrap.appendChild(hero);

  // 2. Quick-Add Daily Task bar
  const addBar = document.createElement("form");
  addBar.className = "daily-add-bar";
  addBar.innerHTML = `
    <input type="text" class="daily-add-bar__title" name="title" maxlength="160" placeholder="Add a daily task (e.g., Ship feature, Go for a walk, Review notes)..." required autocomplete="off" />
    <input type="time" class="daily-add-bar__time" name="time_slot" aria-label="Time slot" title="Optional scheduled time" />
    <select class="daily-add-bar__select" name="category" aria-label="Category">
      <option value="work">Work</option>
      <option value="health">Health</option>
      <option value="learning">Learning</option>
      <option value="personal">Personal</option>
      <option value="general" selected>General</option>
    </select>
    <select class="daily-add-bar__select" name="priority" aria-label="Priority">
      <option value="low">Low</option>
      <option value="medium" selected>Medium</option>
      <option value="high">High</option>
    </select>
    <label class="daily-repeat-toggle" title="Repeat every day automatically">
      <input type="checkbox" name="repeat_daily" checked />
      <span>Daily</span>
    </label>
    <button type="submit" class="btn btn--primary btn--sm">
      <svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"><path d="M12 5v14M5 12h14"/></svg>
      <span>Add Task</span>
    </button>
  `;
  addBar.addEventListener("submit", (e) => {
    e.preventDefault();
    const fd = new FormData(addBar);
    const title = String(fd.get("title") || "").trim();
    if (!title) return;
    const category = String(fd.get("category") || "general");
    handlers.onCreate({
      title,
      time_slot: String(fd.get("time_slot") || "") || null,
      category,
      priority: String(fd.get("priority") || "medium"),
      color: CATEGORY_COLORS[category] || "sky",
      repeat_daily: addBar.querySelector('[name="repeat_daily"]').checked,
      date,
    });
    addBar.querySelector('[name="title"]').value = "";
    addBar.querySelector('[name="time_slot"]').value = "";
  });
  wrap.appendChild(addBar);

  // 3. Filter controls
  const controls = document.createElement("div");
  controls.className = "daily-controls";
  controls.innerHTML = `
    <div class="daily-cat-group">
      ${CATEGORIES.map(
        (c) => `<button type="button" class="tag-pill ${state.dailyFilter.category === c.key ? "is-active" : ""}" data-cat="${c.key}">${c.label}</button>`
      ).join("")}
    </div>
    <div class="daily-controls__right">
      <div class="segmented segmented--sm">
        <button type="button" class="segmented__btn ${state.dailyFilter.status === "" ? "is-active" : ""}" data-st="">All</button>
        <button type="button" class="segmented__btn ${state.dailyFilter.status === "todo" ? "is-active" : ""}" data-st="todo">Pending</button>
        <button type="button" class="segmented__btn ${state.dailyFilter.status === "done" ? "is-active" : ""}" data-st="done">Done</button>
      </div>
      <button type="button" class="toolbar-btn" id="resetDayBtn" title="Uncheck all tasks for this date">Reset Day</button>
    </div>
  `;
  controls.querySelectorAll("[data-cat]").forEach((btn) => {
    btn.addEventListener("click", () => handlers.onFilterChange({ category: btn.dataset.cat }));
  });
  controls.querySelectorAll("[data-st]").forEach((btn) => {
    btn.addEventListener("click", () => handlers.onFilterChange({ status: btn.dataset.st }));
  });
  controls.querySelector("#resetDayBtn").addEventListener("click", () => handlers.onResetDay(date));
  wrap.appendChild(controls);

  // 4. Task List
  if (!tasks.length) {
    const empty = document.createElement("div");
    empty.className = "empty-state";
    empty.innerHTML = `
      <div class="empty-state__icon">✓</div>
      <h3>${state.dailyFilter.category || state.dailyFilter.status ? "No matching tasks" : "All clear for " + escapeHtml(formatReadableDate(date))}</h3>
      <p>Use the quick-add bar above to schedule a recurring daily habit or a one-off task for this date.</p>
    `;
    wrap.appendChild(empty);
  } else {
    const list = document.createElement("div");
    list.className = "daily-list";
    for (const task of tasks) {
      const row = document.createElement("article");
      row.className = `daily-row card--${task.color || "sky"} ${task.done ? "is-done" : ""}`;
      row.innerHTML = `
        <button type="button" class="daily-check ${task.done ? "is-checked" : ""}" aria-label="${task.done ? "Mark incomplete" : "Mark complete"}">
          <svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><path d="M20 6 9 17l-5-5"/></svg>
        </button>
        <div class="daily-row__content">
          <div class="daily-row__head">
            <span class="daily-row__title">${escapeHtml(task.title)}</span>
            <div class="daily-row__badges">
              ${task.time_slot ? `<span class="badge badge--time">${escapeHtml(task.time_slot)}</span>` : ""}
              <span class="badge badge--cat-${escapeHtml(task.category)}">${escapeHtml(task.category)}</span>
              ${task.priority === "high" ? `<span class="badge badge--priority-high">High</span>` : ""}
              ${task.repeat_daily ? `<span class="badge">↻ Daily</span>` : `<span class="badge badge--due">Once</span>`}
              ${task.streak > 0 ? `<span class="badge badge--streak">🔥 ${task.streak}d</span>` : ""}
            </div>
          </div>
          ${task.description ? `<p class="daily-row__desc">${escapeHtml(task.description)}</p>` : ""}
        </div>
        <div class="daily-row__actions">
          <button type="button" class="icon-btn icon-btn--xs" data-act="edit" title="Edit task">
            <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 20h9M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4Z"/></svg>
          </button>
          <button type="button" class="icon-btn icon-btn--xs icon-btn--danger" data-act="delete" title="Delete task">
            <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 6h18M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6M10 11v6M14 11v6M9 6V4a1 1 0 0 1 1-1h4a1 1 0 0 1 1 1v2"/></svg>
          </button>
        </div>
      `;

      row.querySelector(".daily-check").addEventListener("click", () => handlers.onToggle(task, date));
      row.querySelector('[data-act="edit"]').addEventListener("click", () => handlers.onEdit(task, date));
      row.querySelector('[data-act="delete"]').addEventListener("click", () => handlers.onDelete(task));
      list.appendChild(row);
    }
    wrap.appendChild(list);
  }

  container.appendChild(wrap);
}
