// Main application controller for My-plane

import { api } from "./api.js";
import { escapeHtml, renderMarkdown } from "./markdown.js";
import { downloadFile, showToast } from "./ui.js";
import { renderApiLabView } from "./views/apiLab.js";
import { renderBoardView } from "./views/board.js";
import { renderDailyView } from "./views/daily.js";
import { renderNotesView } from "./views/notes.js";
import { renderplaneView } from "./views/plane.js";

const VIEW_META = {
  plane: {
    title: "plane Canvas",
    subtitle: "Drag cards anywhere, double-click empty space to drop a note — synced live to SQLite.",
  },
  daily: {
    title: "Daily Tasks",
    subtitle: "Build daily momentum with recurring habits, scheduled tasks, streaks & 7-day history.",
  },
  notes: {
    title: "All Notes",
    subtitle: "Browse, filter, edit, and run quick actions across every card in your workspace.",
  },
  board: {
    title: "Flight Board",
    subtitle: "Drag and drop cards between planened, In Flight, and Landed.",
  },
  pinned: {
    title: "Pinned Cards",
    subtitle: "Your highest-signal notes and checklists kept front and center.",
  },
  archived: {
    title: "Archive",
    subtitle: "Tucked-away cards you can restore or remove permanently at any time.",
  },
  api: {
    title: "Backend API Explorer",
    subtitle: "Inspect live REST endpoints, send real requests to Python + SQLite, and copy cURL snippets.",
  },
};

const state = {
  view: "plane",
  items: [],
  tags: [],
  stats: null,
  settings: { plane_name: "My-plane", theme: "dark", snap_to_grid: true },
  filters: { q: "", type: "", tag: "", sort: "updated" },
  layoutMode: "grid",
  canvasZoom: 1,
  editingItem: null,
  editingChecklist: [],
  pendingCoords: null,
  selectedColor: "sky",
  daily: null,
  dailyDate: "",
  dailyFilter: { category: "", status: "" },
  editingDaily: null,
};

const $ = (id) => document.getElementById(id);

function applyTheme(theme) {
  const clean = theme === "light" ? "light" : "dark";
  document.documentElement.setAttribute("data-theme", clean);
  $("themeToggleLabel").textContent = clean === "dark" ? "Light" : "Dark";
  state.settings.theme = clean;
  localStorage.setItem("my-plane-theme", clean);
}

async function checkHealth() {
  const pill = $("apiStatusBtn");
  const text = $("apiStatusText");
  try {
    const info = await api.health();
    pill.classList.remove("is-offline");
    text.textContent = `API Live • ${info.latencyMs}ms`;
  } catch {
    pill.classList.add("is-offline");
    text.textContent = "API Offline";
  }
}

async function loadWorkspaceData() {
  const params = {
    q: state.filters.q || undefined,
    type: state.filters.type || undefined,
    tag: state.filters.tag || undefined,
    sort: state.view === "plane" ? "canvas" : state.filters.sort,
  };

  if (state.view === "archived") {
    params.archived = "true";
  } else if (state.view === "pinned") {
    params.archived = "false";
    params.pinned = "true";
  } else {
    params.archived = "false";
  }

  try {
    const [items, tags, stats, daily] = await Promise.all([
      api.listItems(params),
      api.listTags(),
      api.getStats(),
      api.listDailyTasks({
        date: state.dailyDate || undefined,
        category: state.dailyFilter.category || undefined,
        status: state.dailyFilter.status || undefined,
      }),
    ]);
    state.items = items;
    state.tags = tags;
    state.stats = stats;
    state.daily = daily;
    if (!state.dailyDate && daily?.date) state.dailyDate = daily.date;
    updateChrome();
    renderCurrentView();
  } catch (err) {
    showToast(`Failed to sync with backend: ${err.message}`, "error");
  }
}

function updateChrome() {
  const meta = VIEW_META[state.view] || VIEW_META.plane;
  $("viewTitle").textContent = meta.title;
  $("viewSubtitle").textContent = meta.subtitle;
  $("brandTitle").textContent = state.settings.plane_name || "My-plane";

  document.querySelectorAll(".nav-item").forEach((btn) => {
    btn.classList.toggle("is-active", btn.dataset.view === state.view);
  });

  const isApi = state.view === "api";
  const isDaily = state.view === "daily";
  $("filterRibbon").classList.toggle("hidden", isApi || isDaily);
  $("statsStrip").classList.toggle("hidden", isApi || isDaily);

  // Sync sidebar counters & stats strip
  if (state.stats) {
    $("countAll").textContent = state.stats.total;
    $("countActive").textContent = state.stats.by_status?.in_progress || 0;
    $("countPinned").textContent = state.stats.pinned;
    $("countArchived").textContent = state.stats.archived;
    if (state.stats.daily_today) {
      const d = state.stats.daily_today;
      $("countDaily").textContent = `${d.done}/${d.total}`;
      $("sidebarDailyPct").textContent = `${d.pct}%`;
      $("sidebarDailyBar").style.width = `${d.pct}%`;
      $("sidebarDailyMeta").textContent = `${d.done}/${d.total} daily tasks`;
      $("sidebarStreak").textContent = `🔥 ${d.streak_days}d`;
    }

    $("statTotal").textContent = state.stats.total;
    $("statInFlight").textContent = state.stats.by_status?.in_progress || 0;
    $("statDone").textContent = state.stats.by_status?.done || 0;
    $("statTags").textContent = state.stats.tags_count;

    const pct = state.stats.checklist?.total
      ? state.stats.checklist.pct
      : state.stats.completion_pct;
    $("sidebarCompletionPct").textContent = `${pct}%`;
    $("sidebarCompletionBar").style.width = `${pct}%`;
    $("sidebarChecklistMeta").textContent = `${state.stats.checklist?.done || 0}/${state.stats.checklist?.total || 0} checklist tasks done`;
  }

  // Render tags list
  const tagBox = $("sidebarTags");
  tagBox.innerHTML = "";
  $("tagsCountLabel").textContent = String(state.tags.length);
  $("clearTagFilter").classList.toggle("hidden", !state.filters.tag);
  if (!state.tags.length) {
    tagBox.innerHTML = `<span style="font-size:12px;color:var(--text-muted);padding:2px 4px">No tags yet</span>`;
  } else {
    for (const entry of state.tags) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = `tag-pill ${state.filters.tag === entry.tag ? "is-active" : ""}`;
      btn.innerHTML = `#${escapeHtml(entry.tag)} <small>${entry.count}</small>`;
      btn.addEventListener("click", () => {
        state.filters.tag = state.filters.tag === entry.tag ? "" : entry.tag;
        loadWorkspaceData();
      });
      tagBox.appendChild(btn);
    }
  }

  // Render view-specific toolbar controls
  renderViewToolbar();
}

function renderViewToolbar() {
  const bar = $("viewToolbar");
  bar.innerHTML = "";

  if (state.view === "plane") {
    const snapBtn = document.createElement("button");
    snapBtn.type = "button";
    snapBtn.className = `toolbar-btn ${state.settings.snap_to_grid ? "is-active" : ""}`;
    snapBtn.textContent = state.settings.snap_to_grid ? "Snap: On" : "Snap: Off";
    snapBtn.addEventListener("click", async () => {
      const next = !state.settings.snap_to_grid;
      state.settings.snap_to_grid = next;
      await api.updateSettings({ snap_to_grid: next });
      renderViewToolbar();
      showToast(next ? "Snap-to-grid enabled" : "Freeform positioning enabled", "info", 1600);
    });

    const arrangeBtn = document.createElement("button");
    arrangeBtn.type = "button";
    arrangeBtn.className = "toolbar-btn";
    arrangeBtn.textContent = "Auto-Arrange";
    arrangeBtn.addEventListener("click", async () => {
      await api.autoArrange(3);
      await loadWorkspaceData();
      showToast("plane Canvas neatly arranged!", "success");
    });

    const zoomOut = document.createElement("button");
    zoomOut.type = "button";
    zoomOut.className = "toolbar-btn";
    zoomOut.textContent = "−";
    zoomOut.title = "Zoom out";
    zoomOut.addEventListener("click", () => {
      state.canvasZoom = Math.max(0.65, Math.round((state.canvasZoom - 0.1) * 10) / 10);
      renderCurrentView();
      renderViewToolbar();
    });

    const zoomLabel = document.createElement("button");
    zoomLabel.type = "button";
    zoomLabel.className = "toolbar-btn";
    zoomLabel.textContent = `${Math.round(state.canvasZoom * 100)}%`;
    zoomLabel.title = "Reset zoom";
    zoomLabel.addEventListener("click", () => {
      state.canvasZoom = 1;
      renderCurrentView();
      renderViewToolbar();
    });

    const zoomIn = document.createElement("button");
    zoomIn.type = "button";
    zoomIn.className = "toolbar-btn";
    zoomIn.textContent = "+";
    zoomIn.title = "Zoom in";
    zoomIn.addEventListener("click", () => {
      state.canvasZoom = Math.min(1.3, Math.round((state.canvasZoom + 0.1) * 10) / 10);
      renderCurrentView();
      renderViewToolbar();
    });

    bar.append(snapBtn, arrangeBtn, zoomOut, zoomLabel, zoomIn);
  } else if (state.view === "notes" || state.view === "pinned" || state.view === "archived") {
    const sortSel = document.createElement("select");
    sortSel.className = "toolbar-select";
    sortSel.setAttribute("aria-label", "Sort cards");
    sortSel.innerHTML = `
      <option value="updated" ${state.filters.sort === "updated" ? "selected" : ""}>Recently Updated</option>
      <option value="created" ${state.filters.sort === "created" ? "selected" : ""}>Newest Created</option>
      <option value="priority" ${state.filters.sort === "priority" ? "selected" : ""}>Priority</option>
      <option value="title" ${state.filters.sort === "title" ? "selected" : ""}>Title A–Z</option>
    `;
    sortSel.addEventListener("change", () => {
      state.filters.sort = sortSel.value;
      loadWorkspaceData();
    });

    const layoutBtn = document.createElement("button");
    layoutBtn.type = "button";
    layoutBtn.className = "toolbar-btn";
    layoutBtn.textContent = state.layoutMode === "grid" ? "List View" : "Grid View";
    layoutBtn.addEventListener("click", () => {
      state.layoutMode = state.layoutMode === "grid" ? "list" : "grid";
      renderCurrentView();
      renderViewToolbar();
    });

    bar.append(sortSel, layoutBtn);
  }
}

const cardHandlers = {
  onEdit: (item) => openEditor(item),
  onPin: async (item) => {
    await api.updateItem(item.id, { pinned: !item.pinned });
    await loadWorkspaceData();
    showToast(item.pinned ? "Card unpinned" : "Card pinned", "success", 1600);
  },
  onDuplicate: async (item) => {
    await api.duplicateItem(item.id);
    await loadWorkspaceData();
    showToast("Card duplicated", "success", 1800);
  },
  onArchive: async (item) => {
    await api.updateItem(item.id, { archived: !item.archived });
    await loadWorkspaceData();
    showToast(item.archived ? "Card restored" : "Card archived", "info", 2000);
  },
  onDelete: async (item) => {
    if (!confirm(`Delete "${item.title}" permanently?`)) return;
    await api.deleteItem(item.id);
    await loadWorkspaceData();
    showToast("Card deleted", "info", 2000);
  },
  onCycleStatus: async (item) => {
    const order = ["todo", "in_progress", "done"];
    const next = order[(order.indexOf(item.status) + 1) % order.length];
    await api.updateItem(item.id, { status: next });
    await loadWorkspaceData();
    const label = next === "done" ? "Landed" : next === "in_progress" ? "In Flight" : "planened";
    showToast(`Moved to ${label}`, "success", 1600);
  },
  onMoveStatus: async (item, status) => {
    await api.updateItem(item.id, { status });
    await loadWorkspaceData();
  },
  onMovePosition: async (item, x, y) => {
    try {
      await api.updatePosition(item.id, x, y, true);
    } catch (err) {
      showToast(`Could not save position: ${err.message}`, "error");
    }
  },
  onToggleChecklist: async (item, entry, done) => {
    await api.updateChecklistEntry(item.id, entry.id, { done });
    await loadWorkspaceData();
  },
  onAddChecklist: async (item, text) => {
    await api.addChecklistEntry(item.id, text);
    await loadWorkspaceData();
    showToast("Checklist task added", "success", 1500);
  },
  onCounter: async (item, payload) => {
    await api.adjustCounter(item.id, payload);
    await loadWorkspaceData();
  },
  onTagClick: (tag) => {
    state.filters.tag = state.filters.tag === tag ? "" : tag;
    loadWorkspaceData();
  },
  onCreateAt: (type, pos_x, pos_y) => openEditor(null, { type, pos_x, pos_y }),
  onCreateWithStatus: (status) => openEditor(null, { type: "note", status }),
};

const dailyHandlers = {
  onDateChange: async (newDate) => {
    state.dailyDate = newDate;
    await loadWorkspaceData();
  },
  onFilterChange: async (patch) => {
    state.dailyFilter = { ...state.dailyFilter, ...patch };
    await loadWorkspaceData();
  },
  onCreate: async (payload) => {
    try {
      await api.createDailyTask(payload);
      await loadWorkspaceData();
      showToast("Daily task added!", "success", 1800);
    } catch (err) {
      showToast(err.message, "error");
    }
  },
  onToggle: async (task, date) => {
    try {
      const updated = await api.toggleDailyTask(task.id, date);
      await loadWorkspaceData();
      if (updated.done && state.daily?.summary?.pct === 100 && state.daily?.summary?.total > 0) {
        showToast("All daily tasks completed — awesome flight!", "success", 3200);
      }
    } catch (err) {
      showToast(err.message, "error");
    }
  },
  onEdit: (task) => openDailyModal(task),
  onDelete: async (task) => {
    if (!confirm(`Delete daily task "${task.title}"?`)) return;
    await api.deleteDailyTask(task.id);
    await loadWorkspaceData();
    showToast("Daily task deleted", "info", 1800);
  },
  onResetDay: async (date) => {
    if (!confirm(`Reset all completed tasks for ${date}?`)) return;
    await api.resetDailyDay(date);
    await loadWorkspaceData();
    showToast(`Reset tasks for ${date}`, "info", 1800);
  },
};

function openDailyModal(task) {
  state.editingDaily = task;
  $("dailyTitle").value = task.title || "";
  $("dailyDesc").value = task.description || "";
  $("dailyTime").value = task.time_slot || "";
  $("dailyCategory").value = task.category || "general";
  $("dailyPriority").value = task.priority || "medium";
  $("dailyColor").value = task.color || "sky";
  $("dailyRepeat").checked = Boolean(task.repeat_daily);
  $("dailyModal").showModal();
  setTimeout(() => $("dailyTitle").focus(), 40);
}

function renderCurrentView() {
  const container = $("viewContainer");
  if (state.view === "plane") {
    renderplaneView(container, state, cardHandlers);
  } else if (state.view === "daily") {
    renderDailyView(container, state, dailyHandlers);
  } else if (state.view === "board") {
    renderBoardView(container, state, cardHandlers);
  } else if (state.view === "api") {
    renderApiLabView(container, state, loadWorkspaceData);
  } else {
    renderNotesView(container, state, cardHandlers);
  }
}

function switchView(view) {
  state.view = view;
  window.location.hash = view;
  document.getElementById("appShell").classList.remove("is-sidebar-open");
  loadWorkspaceData();
}

// ========== EDITOR MODAL ==========
function syncEditorTypeFields() {
  const type = $("fieldType").value;
  $("snippetFields").classList.toggle("hidden", type !== "snippet");
  $("trackerFields").classList.toggle("hidden", type !== "tracker");
  $("checklistFields").classList.toggle("hidden", type !== "checklist");
  $("contentLabel").textContent =
    type === "snippet" ? "Code / Command" : "Content (Markdown supported)";
  $("fieldContent").style.fontFamily = type === "snippet" ? "var(--font-mono)" : "var(--font-sans)";
}

function renderChecklistEditor() {
  const wrap = $("checklistEditorList");
  wrap.innerHTML = "";
  state.editingChecklist.forEach((entry, idx) => {
    const row = document.createElement("div");
    row.className = "checklist-editor__row";
    row.innerHTML = `
      <input type="checkbox" ${entry.done ? "checked" : ""} aria-label="Completed" />
      <input type="text" value="${escapeHtml(entry.text)}" />
      <button type="button" class="icon-btn icon-btn--xs icon-btn--danger" title="Remove">✕</button>
    `;
    row.querySelector('input[type="checkbox"]').addEventListener("change", (e) => {
      state.editingChecklist[idx].done = e.target.checked;
    });
    row.querySelector('input[type="text"]').addEventListener("input", (e) => {
      state.editingChecklist[idx].text = e.target.value;
    });
    row.querySelector("button").addEventListener("click", () => {
      state.editingChecklist.splice(idx, 1);
      renderChecklistEditor();
    });
    wrap.appendChild(row);
  });
}

function setEditorColor(color) {
  state.selectedColor = color;
  document.querySelectorAll("#colorPicker .swatch").forEach((sw) => {
    sw.classList.toggle("is-active", sw.dataset.color === color);
  });
}

function setEditorTab(tab) {
  const preview = tab === "preview";
  document.querySelectorAll("#editorTabGroup .segmented__btn").forEach((b) => {
    b.classList.toggle("is-active", b.dataset.editorTab === tab);
  });
  $("fieldContent").classList.toggle("hidden", preview);
  $("contentPreview").classList.toggle("hidden", !preview);
  if (preview) {
    const raw = $("fieldContent").value;
    $("contentPreview").innerHTML =
      $("fieldType").value === "snippet"
        ? `<pre style="margin:0;overflow:auto"><code>${escapeHtml(raw)}</code></pre>`
        : renderMarkdown(raw) || `<span style="color:var(--text-muted)">Nothing to preview yet...</span>`;
  }
}

function openEditor(item = null, defaults = {}) {
  state.editingItem = item;
  state.pendingCoords =
    defaults.pos_x !== undefined ? { pos_x: defaults.pos_x, pos_y: defaults.pos_y } : null;

  $("editorModalEyebrow").textContent = item ? "Edit Card" : "New Card";
  $("editorModalTitle").textContent = item ? item.title : "Create on My-plane";
  $("saveEditorBtn").textContent = item ? "Save Changes" : "Create Card";
  $("editorDeleteBtn").classList.toggle("hidden", !item);

  $("fieldTitle").value = item?.title || "";
  $("fieldType").value = item?.item_type || defaults.type || "note";
  $("fieldStatus").value = item?.status || defaults.status || "todo";
  $("fieldPriority").value = item?.priority || "medium";
  $("fieldDueDate").value = item?.due_date || "";
  $("fieldContent").value = item?.content || "";
  $("fieldLanguage").value = item?.language || "bash";
  $("fieldCounterValue").value = item?.counter_value ?? 0;
  $("fieldCounterTarget").value = item?.counter_target ?? 10;
  $("fieldCounterUnit").value = item?.counter_unit || "pts";
  $("fieldTags").value = item?.tags?.join(", ") || "";
  $("fieldPinned").checked = Boolean(item?.pinned);

  const colorMap = { note: "sky", checklist: "indigo", snippet: "emerald", tracker: "amber" };
  setEditorColor(item?.color || colorMap[$("fieldType").value] || "sky");
  state.editingChecklist = item?.checklist ? item.checklist.map((c) => ({ ...c })) : [];

  syncEditorTypeFields();
  renderChecklistEditor();
  setEditorTab("write");

  $("editorModal").showModal();
  setTimeout(() => $("fieldTitle").focus(), 40);
}

// ========== COMMAND PALETTE ==========
function openCommandPalette() {
  const modal = $("commandModal");
  const input = $("commandInput");
  input.value = "";
  renderCommandItems("");
  modal.showModal();
  setTimeout(() => input.focus(), 30);
}

function renderCommandItems(query) {
  const q = query.trim().toLowerCase();
  const actions = [
    { label: "New Note Card", hint: "Action", run: () => openEditor(null, { type: "note" }) },
    { label: "New Checklist", hint: "Action", run: () => openEditor(null, { type: "checklist" }) },
    { label: "New Code Snippet", hint: "Action", run: () => openEditor(null, { type: "snippet" }) },
    { label: "New Action Tracker", hint: "Action", run: () => openEditor(null, { type: "tracker" }) },
    { label: "Go to plane Canvas", hint: "View", run: () => switchView("plane") },
    { label: "Go to Daily Tasks", hint: "View", run: () => switchView("daily") },
    { label: "Go to All Notes", hint: "View", run: () => switchView("notes") },
    { label: "Go to Flight Board (Kanban)", hint: "View", run: () => switchView("board") },
    { label: "Go to Backend API Explorer", hint: "View", run: () => switchView("api") },
    { label: "Auto-Arrange plane Canvas", hint: "Action", run: async () => { await api.autoArrange(3); await loadWorkspaceData(); showToast("Canvas arranged!", "success"); } },
    { label: "Toggle Dark / Light Theme", hint: "Preference", run: toggleTheme },
    ...state.items.map((it) => ({
      label: it.title,
      hint: `Card • ${it.item_type}`,
      run: () => openEditor(it),
    })),
  ];

  const matched = q ? actions.filter((a) => a.label.toLowerCase().includes(q) || a.hint.toLowerCase().includes(q)) : actions;
  const list = $("commandList");
  list.innerHTML = "";
  if (!matched.length) {
    list.innerHTML = `<div style="padding:18px;text-align:center;color:var(--text-muted)">No matching commands or cards</div>`;
    return;
  }
  matched.slice(0, 14).forEach((entry) => {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "palette__item";
    btn.innerHTML = `<span>${escapeHtml(entry.label)}</span><small>${escapeHtml(entry.hint)}</small>`;
    btn.addEventListener("click", () => {
      $("commandModal").close();
      entry.run();
    });
    list.appendChild(btn);
  });
}

async function toggleTheme() {
  const next = state.settings.theme === "dark" ? "light" : "dark";
  applyTheme(next);
  try {
    await api.updateSettings({ theme: next });
  } catch {
    // Theme still applied locally
  }
}

// ========== WIRE EVENTS & BOOT ==========
function bindEvents() {
  document.querySelectorAll(".nav-item").forEach((btn) => {
    btn.addEventListener("click", () => switchView(btn.dataset.view));
  });
  document.querySelector(".brand__link").addEventListener("click", (e) => {
    e.preventDefault();
    switchView("plane");
  });

  // Mobile sidebar drawer & desktop collapsible rail
  $("openSidebarBtn").addEventListener("click", () => $("appShell").classList.add("is-sidebar-open"));
  $("closeSidebarBtn").addEventListener("click", () => $("appShell").classList.remove("is-sidebar-open"));
  $("sidebarScrim").addEventListener("click", () => $("appShell").classList.remove("is-sidebar-open"));

  const toggleSidebarCollapse = () => {
    const collapsed = $("appShell").classList.toggle("is-sidebar-collapsed");
    $("collapseSidebarBtn").setAttribute("aria-expanded", String(!collapsed));
    $("collapseSidebarBtn").title = collapsed ? "Expand sidebar ([)" : "Collapse sidebar ([)";
    localStorage.setItem("my-plane-sidebar-collapsed", collapsed ? "1" : "0");
  };
  $("collapseSidebarBtn").addEventListener("click", toggleSidebarCollapse);

  // Double-click workspace brand title to rename dynamically
  $("brandTitle").addEventListener("dblclick", async (e) => {
    e.preventDefault();
    e.stopPropagation();
    const current = state.settings.plane_name || "My-plane";
    const next = prompt("Rename your workspace:", current)?.trim();
    if (!next || next === current) return;
    try {
      const updated = await api.updateSettings({ plane_name: next });
      state.settings = { ...state.settings, ...updated };
      $("brandTitle").textContent = updated.plane_name;
      showToast(`Renamed to "${updated.plane_name}"`, "success", 1800);
    } catch (err) {
      showToast(err.message, "error");
    }
  });

  // Collapsible tags accordion
  $("toggleTagsBtn").addEventListener("click", () => {
    const collapsed = $("tagsGroup").classList.toggle("is-collapsed");
    $("toggleTagsBtn").setAttribute("aria-expanded", String(!collapsed));
    localStorage.setItem("my-plane-tags-collapsed", collapsed ? "1" : "0");
  });

  // Footer flight deck widget jumps straight to Daily Tasks
  $("progressWidget").addEventListener("click", () => switchView("daily"));

  // Create triggers
  $("sidebarNewBtn").addEventListener("click", () => openEditor(null, { type: "note" }));
  $("topbarNewBtn").addEventListener("click", () => openEditor(null, { type: "note" }));

  const menuBtn = $("quickCreateMenuBtn");
  const menu = $("quickCreateMenu");
  menuBtn.addEventListener("click", (e) => {
    e.stopPropagation();
    const hidden = menu.classList.toggle("hidden");
    menuBtn.setAttribute("aria-expanded", String(!hidden));
  });
  menu.querySelectorAll("[data-create-type]").forEach((btn) => {
    btn.addEventListener("click", () => {
      menu.classList.add("hidden");
      menuBtn.setAttribute("aria-expanded", "false");
      openEditor(null, { type: btn.dataset.createType });
    });
  });
  document.addEventListener("click", () => {
    menu.classList.add("hidden");
    menuBtn.setAttribute("aria-expanded", "false");
  });

  // Search (debounced)
  let searchTimer = null;
  $("searchInput").addEventListener("input", (e) => {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(() => {
      state.filters.q = e.target.value.trim();
      loadWorkspaceData();
    }, 180);
  });

  // Type filter pills
  document.querySelectorAll("#typeFilterGroup .segmented__btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll("#typeFilterGroup .segmented__btn").forEach((b) => b.classList.remove("is-active"));
      btn.classList.add("is-active");
      state.filters.type = btn.dataset.type || "";
      loadWorkspaceData();
    });
  });

  $("clearTagFilter").addEventListener("click", () => {
    state.filters.tag = "";
    loadWorkspaceData();
  });

  $("themeToggleBtn").addEventListener("click", toggleTheme);
  $("cmdPaletteBtn").addEventListener("click", openCommandPalette);
  $("apiStatusBtn").addEventListener("click", () => switchView("api"));

  // Export & Import JSON
  $("exportBtn").addEventListener("click", async () => {
    try {
      const data = await api.exportWorkspace();
      downloadFile(`my-plane-backup-${new Date().toISOString().slice(0, 10)}.json`, JSON.stringify(data, null, 2));
      showToast("Workspace exported as JSON", "success");
    } catch (err) {
      showToast(`Export failed: ${err.message}`, "error");
    }
  });

  $("importBtn").addEventListener("click", () => $("importFileInput").click());
  $("importFileInput").addEventListener("change", async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      const parsed = JSON.parse(await file.text());
      const res = await api.importWorkspace(parsed);
      await loadWorkspaceData();
      showToast(`Imported ${res.imported} card(s)!`, "success");
    } catch (err) {
      showToast(`Import failed: ${err.message}`, "error");
    } finally {
      e.target.value = "";
    }
  });

  // Editor modal controls
  $("closeEditorBtn").addEventListener("click", () => $("editorModal").close());
  $("cancelEditorBtn").addEventListener("click", () => $("editorModal").close());
  $("fieldType").addEventListener("change", syncEditorTypeFields);
  document.querySelectorAll("#colorPicker .swatch").forEach((sw) => {
    sw.addEventListener("click", () => setEditorColor(sw.dataset.color));
  });
  document.querySelectorAll("#editorTabGroup .segmented__btn").forEach((b) => {
    b.addEventListener("click", () => setEditorTab(b.dataset.editorTab));
  });

  const addModalChecklist = () => {
    const inp = $("newChecklistInput");
    const text = inp.value.trim();
    if (!text) return;
    state.editingChecklist.push({ text, done: false });
    inp.value = "";
    renderChecklistEditor();
  };
  $("addChecklistRowBtn").addEventListener("click", addModalChecklist);
  $("newChecklistInput").addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
      e.preventDefault();
      addModalChecklist();
    }
  });

  $("editorDeleteBtn").addEventListener("click", async () => {
    if (!state.editingItem) return;
    if (!confirm(`Delete "${state.editingItem.title}" permanently?`)) return;
    await api.deleteItem(state.editingItem.id);
    $("editorModal").close();
    await loadWorkspaceData();
    showToast("Card deleted", "info");
  });

  $("editorForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const title = $("fieldTitle").value.trim();
    if (!title) return;

    const payload = {
      title,
      content: $("fieldContent").value,
      item_type: $("fieldType").value,
      status: $("fieldStatus").value,
      priority: $("fieldPriority").value,
      due_date: $("fieldDueDate").value || null,
      color: state.selectedColor,
      tags: $("fieldTags").value,
      pinned: $("fieldPinned").checked,
      language: $("fieldLanguage").value,
      counter_value: Number($("fieldCounterValue").value || 0),
      counter_target: Math.max(1, Number($("fieldCounterTarget").value || 10)),
      counter_unit: $("fieldCounterUnit").value.trim() || "pts",
    };

    if (payload.item_type === "checklist") {
      payload.checklist = state.editingChecklist.filter((c) => c.text.trim());
    }
    if (!state.editingItem && state.pendingCoords) {
      payload.pos_x = state.pendingCoords.pos_x;
      payload.pos_y = state.pendingCoords.pos_y;
    }

    try {
      if (state.editingItem) {
        await api.updateItem(state.editingItem.id, payload);
        showToast("Changes saved!", "success", 1800);
      } else {
        await api.createItem(payload);
        showToast("Card created on My-plane!", "success", 2000);
      }
      $("editorModal").close();
      await loadWorkspaceData();
    } catch (err) {
      showToast(err.message, "error");
    }
  });

  // Daily task modal controls
  $("closeDailyBtn").addEventListener("click", () => $("dailyModal").close());
  $("cancelDailyBtn").addEventListener("click", () => $("dailyModal").close());
  $("dailyDeleteBtn").addEventListener("click", async () => {
    if (!state.editingDaily) return;
    if (!confirm(`Delete daily task "${state.editingDaily.title}"?`)) return;
    await api.deleteDailyTask(state.editingDaily.id);
    $("dailyModal").close();
    await loadWorkspaceData();
    showToast("Daily task deleted", "info", 1800);
  });
  $("dailyForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    if (!state.editingDaily) return;
    const title = $("dailyTitle").value.trim();
    if (!title) return;
    try {
      await api.updateDailyTask(state.editingDaily.id, {
        title,
        description: $("dailyDesc").value.trim(),
        time_slot: $("dailyTime").value || null,
        category: $("dailyCategory").value,
        priority: $("dailyPriority").value,
        color: $("dailyColor").value,
        repeat_daily: $("dailyRepeat").checked,
        date: state.dailyDate || undefined,
      });
      $("dailyModal").close();
      await loadWorkspaceData();
      showToast("Daily task updated!", "success", 1800);
    } catch (err) {
      showToast(err.message, "error");
    }
  });

  // Command palette input
  $("commandInput").addEventListener("input", (e) => renderCommandItems(e.target.value));
  $("commandModal").addEventListener("click", (e) => {
    if (e.target === $("commandModal")) $("commandModal").close();
  });

  // Global keyboard shortcuts
  document.addEventListener("keydown", (e) => {
    const typing = ["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement?.tagName);
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
      e.preventDefault();
      openCommandPalette();
      return;
    }
    if (typing) return;
    if (e.key === "/") {
      e.preventDefault();
      $("searchInput").focus();
    } else if (e.key.toLowerCase() === "n") {
      e.preventDefault();
      openEditor(null, { type: "note" });
    } else if (e.key === "[") {
      e.preventDefault();
      $("collapseSidebarBtn").click();
    }
  });
}

async function init() {
  if (window.location.protocol === "file:") {
    const container = $("viewContainer");
    if (container) {
      container.innerHTML = `
        <div class="empty-state">
          <div class="empty-state__icon">✈</div>
          <h3>Start the My-plane server</h3>
          <p>This app uses a live Python + SQLite backend API. Double-click <strong>start.bat</strong> (or run <strong>.\\start.ps1 -OpenBrowser</strong>), then open <strong>http://127.0.0.1:8765</strong>.</p>
        </div>
      `;
    }
    return;
  }

  const localTheme = localStorage.getItem("my-plane-theme");
  if (localTheme) applyTheme(localTheme);
  if (localStorage.getItem("my-plane-sidebar-collapsed") === "1") {
    $("appShell").classList.add("is-sidebar-collapsed");
    $("collapseSidebarBtn").setAttribute("aria-expanded", "false");
    $("collapseSidebarBtn").title = "Expand sidebar ([)";
  }
  if (localStorage.getItem("my-plane-tags-collapsed") === "1") {
    $("tagsGroup").classList.add("is-collapsed");
    $("toggleTagsBtn").setAttribute("aria-expanded", "false");
  }

  const hash = window.location.hash.replace("#", "");
  if (VIEW_META[hash]) state.view = hash;

  bindEvents();
  checkHealth();
  setInterval(checkHealth, 30_000);

  try {
    const settings = await api.getSettings();
    state.settings = { ...state.settings, ...settings };
    if (!localTheme && settings.theme) applyTheme(settings.theme);
  } catch {
    // Fallback gracefully to defaults
  }

  await loadWorkspaceData();
}

init();
