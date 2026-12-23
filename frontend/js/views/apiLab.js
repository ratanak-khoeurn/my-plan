// Interactive Backend REST API Explorer — test live endpoints & copy cURL snippets

import { api } from "../api.js";
import { copyToClipboard } from "../ui.js";

const ENDPOINTS = [
  { method: "GET", path: "/api/health", desc: "Check backend API health, version, uptime, and route catalog." },
  { method: "GET", path: "/api/items", desc: "List active items. Supports ?q=, ?type=, ?status=, ?tag=, ?pinned=, ?archived=all." },
  {
    method: "POST",
    path: "/api/items",
    desc: "Create a new note, checklist, snippet, or tracker card in SQLite.",
    sampleBody: {
      title: "API Test Card",
      content: "Created live from **API Explorer**!",
      item_type: "note",
      status: "todo",
      priority: "medium",
      color: "emerald",
      tags: ["api", "demo"],
    },
  },
  {
    method: "PATCH",
    path: "/api/items/{id}",
    desc: "Partially update any card fields (replace {id} with an existing card ID).",
    sampleBody: { status: "in_progress", pinned: true },
  },
  {
    method: "PATCH",
    path: "/api/items/{id}/position",
    desc: "Persist spatial canvas drag coordinates (pos_x, pos_y).",
    sampleBody: { pos_x: 120, pos_y: 120, bring_to_front: true },
  },
  {
    method: "POST",
    path: "/api/items/auto-arrange",
    desc: "Re-align all active cards cleanly into a grid on the plane Canvas.",
    sampleBody: { columns: 3 },
  },
  {
    method: "POST",
    path: "/api/items/{id}/counter",
    desc: "Increment, decrement, set, or reset a tracker card counter.",
    sampleBody: { delta: 1 },
  },
  {
    method: "POST",
    path: "/api/items/{id}/checklist",
    desc: "Add a new interactive checklist entry to an existing card.",
    sampleBody: { text: "Verify REST API persistence" },
  },
  { method: "DELETE", path: "/api/items/{id}", desc: "Permanently delete a card by ID." },
  { method: "GET", path: "/api/daily-tasks", desc: "List recurring and date-specific daily tasks with streak & 7-day history." },
  {
    method: "POST",
    path: "/api/daily-tasks",
    desc: "Create a recurring daily habit or one-off task for a specific date.",
    sampleBody: {
      title: "Morning Walk (20 min)",
      category: "health",
      priority: "medium",
      time_slot: "07:30",
      repeat_daily: true,
    },
  },
  {
    method: "POST",
    path: "/api/daily-tasks/reset-day",
    desc: "Uncheck all daily task completions for a given date.",
    sampleBody: {},
  },
  { method: "GET", path: "/api/tags", desc: "Aggregate all active tags with card counts." },
  { method: "GET", path: "/api/stats", desc: "Dashboard metrics, status breakdown, checklist progress & activity log." },
  { method: "GET", path: "/api/settings", desc: "Read persisted workspace settings." },
  {
    method: "PATCH",
    path: "/api/settings",
    desc: "Update workspace settings (plane_name, theme, snap_to_grid).",
    sampleBody: { snap_to_grid: true },
  },
  { method: "GET", path: "/api/export", desc: "Export entire workspace as portable JSON." },
];

let selectedIdx = 0;

export function renderApiLabView(container, state, onDataMutated) {
  container.innerHTML = "";

  const lab = document.createElement("div");
  lab.className = "api-lab";

  const list = document.createElement("div");
  list.className = "api-list";

  const runner = document.createElement("div");
  runner.className = "api-runner";

  const buildUrl = (tpl) => {
    const firstId = state.items[0]?.id || "replace-with-item-id";
    return tpl.replace("{id}", firstId);
  };

  const renderRunner = () => {
    const ep = ENDPOINTS[selectedIdx];
    const hasBody = ep.method === "POST" || ep.method === "PATCH";
    const initialUrl = buildUrl(ep.path);

    runner.innerHTML = `
      <div class="api-runner__head">
        <span class="method-badge method-badge--${ep.method}">${ep.method}</span>
        <input class="api-runner__url" id="apiUrlInput" type="text" value="${initialUrl}" aria-label="Request URL" />
        <button type="button" class="btn btn--secondary btn--sm" id="copyCurlBtn">Copy cURL</button>
        <button type="button" class="btn btn--primary btn--sm" id="sendApiBtn">Send Request</button>
      </div>
      <p class="api-runner__desc">${ep.desc}</p>
      ${
        hasBody
          ? `<div class="field">
               <label for="apiBodyInput">JSON Request Body</label>
               <textarea class="api-textarea" id="apiBodyInput">${JSON.stringify(ep.sampleBody || {}, null, 2)}</textarea>
             </div>`
          : ""
      }
      <div class="api-meta-row">
        <strong>Live Response</strong>
        <span id="apiResponseMeta">Ready — click Send Request</span>
      </div>
      <pre class="api-code" id="apiResponseOutput">{\n  "hint": "Click 'Send Request' to execute this call against your live My-plane backend."\n}</pre>
    `;

    runner.querySelector("#copyCurlBtn").addEventListener("click", () => {
      const url = `${window.location.origin}${runner.querySelector("#apiUrlInput").value.trim()}`;
      const bodyEl = runner.querySelector("#apiBodyInput");
      let curl = `curl -X ${ep.method} "${url}"`;
      if (bodyEl) {
        const singleLine = bodyEl.value.replace(/\s+/g, " ").trim();
        curl += ` -H "Content-Type: application/json" -d '${singleLine}'`;
      }
      copyToClipboard(curl, "cURL command copied!");
    });

    runner.querySelector("#sendApiBtn").addEventListener("click", async () => {
      const url = runner.querySelector("#apiUrlInput").value.trim();
      const meta = runner.querySelector("#apiResponseMeta");
      const out = runner.querySelector("#apiResponseOutput");
      const bodyEl = runner.querySelector("#apiBodyInput");

      let opts = { method: ep.method };
      if (bodyEl) {
        try {
          opts.body = JSON.parse(bodyEl.value || "{}");
        } catch (err) {
          meta.textContent = "Invalid JSON payload";
          out.textContent = String(err);
          return;
        }
      }

      meta.textContent = "Sending...";
      try {
        const res = await api.raw(url, opts);
        meta.textContent = `HTTP ${res.status} • ${res.elapsedMs} ms`;
        out.textContent = JSON.stringify(res.data, null, 2);
        if (ep.method !== "GET" && onDataMutated) {
          await onDataMutated();
        }
      } catch (err) {
        meta.textContent = `HTTP ${err.status || "ERR"}`;
        out.textContent = JSON.stringify(err.payload || { error: err.message }, null, 2);
      }
    });
  };

  ENDPOINTS.forEach((ep, idx) => {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = `api-endpoint ${idx === selectedIdx ? "is-active" : ""}`;
    btn.innerHTML = `<span class="method-badge method-badge--${ep.method}">${ep.method}</span><code>${ep.path}</code>`;
    btn.addEventListener("click", () => {
      selectedIdx = idx;
      list.querySelectorAll(".api-endpoint").forEach((el, i) => el.classList.toggle("is-active", i === idx));
      renderRunner();
    });
    list.appendChild(btn);
  });

  renderRunner();
  lab.appendChild(list);
  lab.appendChild(runner);
  container.appendChild(lab);
}
