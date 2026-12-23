// Shared interactive card builder used by plane Canvas, Notes Grid, and Flight Board

import { escapeHtml, renderMarkdown, timeAgo } from "./markdown.js";
import { STATUS_LABELS, TYPE_LABELS, copyToClipboard, downloadFile, itemToMarkdown } from "./ui.js";

export function createCardElement(item, handlers, extraClass = "") {
  const card = document.createElement("article");
  card.className = `card card--${item.color || "sky"} ${extraClass}`.trim();
  card.dataset.id = item.id;

  const statusLabel = STATUS_LABELS[item.status] || "planened";
  const typeLabel = TYPE_LABELS[item.item_type] || "Note";

  const dueHtml = item.due_date
    ? `<span class="badge badge--due" title="Due date">${escapeHtml(item.due_date)}</span>`
    : "";
  const priorityHtml =
    item.priority === "high" ? `<span class="badge badge--priority-high">High</span>` : "";

  card.innerHTML = `
    <div class="card__top">
      <div class="card__badges">
        <span class="badge">${escapeHtml(typeLabel)}</span>
        <span class="badge badge--status-${escapeHtml(item.status)}" data-action="cycle-status" title="Click to cycle status">${escapeHtml(statusLabel)}</span>
        ${priorityHtml}
        ${dueHtml}
      </div>
      <div class="card__quick-actions">
        <button class="icon-btn icon-btn--xs ${item.pinned ? "is-active" : ""}" data-action="pin" title="${item.pinned ? "Unpin" : "Pin"}">
          <svg viewBox="0 0 24 24" width="14" height="14" fill="${item.pinned ? "currentColor" : "none"}" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 17v5M9 10.76a2 2 0 0 1-1.11 1.79l-1.78.9A2 2 0 0 0 5 15.24V17h14v-1.76a2 2 0 0 0-1.11-1.79l-1.78-.9A2 2 0 0 1 15 10.76V6h1a2 2 0 0 0 0-4H8a2 2 0 0 0 0 4h1z"/></svg>
        </button>
        <button class="icon-btn icon-btn--xs" data-action="duplicate" title="Duplicate">
          <svg viewBox="0 0 24 24" width="13.5" height="13.5" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="9" y="9" width="13" height="13" rx="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/></svg>
        </button>
        <button class="icon-btn icon-btn--xs" data-action="export-md" title="Download Markdown">
          <svg viewBox="0 0 24 24" width="13.5" height="13.5" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4M7 10l5 5 5-5M12 15V3"/></svg>
        </button>
        <button class="icon-btn icon-btn--xs" data-action="archive" title="${item.archived ? "Restore from archive" : "Archive"}">
          <svg viewBox="0 0 24 24" width="13.5" height="13.5" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="2" y="4" width="20" height="5" rx="1"/><path d="M4 9v9a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9M10 13h4"/></svg>
        </button>
        <button class="icon-btn icon-btn--xs icon-btn--danger" data-action="delete" title="Delete permanently">
          <svg viewBox="0 0 24 24" width="13.5" height="13.5" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 6h18M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6M10 11v6M14 11v6M9 6V4a1 1 0 0 1 1-1h4a1 1 0 0 1 1 1v2"/></svg>
        </button>
      </div>
    </div>
    <h3 class="card__title" data-action="edit">${escapeHtml(item.title)}</h3>
    <div class="card__dynamic-slot"></div>
    <div class="card__footer">
      <div class="card__tags">
        ${(item.tags || []).map((t) => `<span class="mini-tag" data-tag="${escapeHtml(t)}">#${escapeHtml(t)}</span>`).join("")}
      </div>
      <span class="card__time">${escapeHtml(timeAgo(item.updated_at))}</span>
    </div>
  `;

  // Populate dynamic content slot depending on card type
  const slot = card.querySelector(".card__dynamic-slot");

  if (item.item_type === "snippet") {
    const box = document.createElement("div");
    box.className = "snippet-box";
    box.innerHTML = `
      <div class="snippet-box__bar">
        <span>${escapeHtml(item.language || "code")}</span>
        <button type="button" class="snippet-box__copy">Copy</button>
      </div>
      <pre><code>${escapeHtml(item.content || "")}</code></pre>
    `;
    box.querySelector(".snippet-box__copy").addEventListener("click", (e) => {
      e.stopPropagation();
      copyToClipboard(item.content || "", "Snippet copied!");
    });
    slot.appendChild(box);
  } else {
    if (item.content && item.content.trim()) {
      const body = document.createElement("div");
      body.className = "card__body";
      body.innerHTML = renderMarkdown(item.content);
      slot.appendChild(body);
    }

    if (item.item_type === "checklist" || (item.checklist && item.checklist.length > 0)) {
      const entries = item.checklist || [];
      const doneCount = entries.filter((c) => c.done).length;
      const pct = entries.length ? Math.round((doneCount / entries.length) * 100) : 0;

      const clWrap = document.createElement("div");
      clWrap.className = "card-checklist";
      clWrap.innerHTML = `
        <div class="card-checklist__progress">
          <div class="progress-bar"><div class="progress-bar__fill" style="width:${pct}%"></div></div>
          <span>${doneCount}/${entries.length}</span>
        </div>
      `;

      for (const entry of entries) {
        const row = document.createElement("label");
        row.className = `check-row ${entry.done ? "is-done" : ""}`;
        row.innerHTML = `
          <input type="checkbox" ${entry.done ? "checked" : ""} />
          <span>${escapeHtml(entry.text)}</span>
        `;
        row.addEventListener("pointerdown", (e) => e.stopPropagation());
        row.querySelector("input").addEventListener("change", (e) => {
          e.stopPropagation();
          handlers.onToggleChecklist(item, entry, e.target.checked);
        });
        clWrap.appendChild(row);
      }

      // Quick inline checklist add input
      const addForm = document.createElement("form");
      addForm.className = "inline-add-check";
      addForm.innerHTML = `<input type="text" placeholder="+ Add task & press Enter" aria-label="Add checklist item" />`;
      addForm.addEventListener("pointerdown", (e) => e.stopPropagation());
      addForm.addEventListener("submit", (e) => {
        e.preventDefault();
        const input = addForm.querySelector("input");
        const text = input.value.trim();
        if (!text) return;
        input.value = "";
        handlers.onAddChecklist(item, text);
      });
      clWrap.appendChild(addForm);
      slot.appendChild(clWrap);
    }

    if (item.item_type === "tracker") {
      const val = Number(item.counter_value || 0);
      const target = Math.max(1, Number(item.counter_target || 10));
      const pct = Math.min(100, Math.round((val / target) * 100));
      const widget = document.createElement("div");
      widget.className = "tracker-widget";
      widget.innerHTML = `
        <div class="tracker-widget__main">
          <div class="tracker-widget__val">
            <strong>${val}</strong>
            <span>/ ${target} ${escapeHtml(item.counter_unit || "pts")}</span>
          </div>
          <div class="tracker-widget__controls">
            <button type="button" class="tracker-btn" data-delta="-1" title="Decrease by 1">−1</button>
            <button type="button" class="tracker-btn tracker-btn--primary" data-delta="1" title="Increase by 1">+1</button>
            <button type="button" class="tracker-btn" data-reset="1" title="Reset counter">↺</button>
          </div>
        </div>
        <div class="progress-bar"><div class="progress-bar__fill" style="width:${pct}%"></div></div>
      `;
      widget.addEventListener("pointerdown", (e) => e.stopPropagation());
      widget.querySelectorAll(".tracker-btn").forEach((btn) => {
        btn.addEventListener("click", (e) => {
          e.stopPropagation();
          if (btn.dataset.reset) {
            handlers.onCounter(item, { reset: true });
          } else {
            handlers.onCounter(item, { delta: Number(btn.dataset.delta) });
          }
        });
      });
      slot.appendChild(widget);
    }
  }

  // Bind card action buttons cleanly
  card.querySelectorAll("[data-action]").forEach((el) => {
    const act = el.dataset.action;
    el.addEventListener("pointerdown", (e) => {
      if (act !== "edit") e.stopPropagation();
    });
    el.addEventListener("click", (e) => {
      e.stopPropagation();
      if (act === "edit") handlers.onEdit(item);
      else if (act === "pin") handlers.onPin(item);
      else if (act === "duplicate") handlers.onDuplicate(item);
      else if (act === "archive") handlers.onArchive(item);
      else if (act === "delete") handlers.onDelete(item);
      else if (act === "cycle-status") handlers.onCycleStatus(item);
      else if (act === "export-md") {
        const slug = item.title.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "") || "note";
        downloadFile(`${slug}.md`, itemToMarkdown(item), "text/markdown");
      }
    });
  });

  // Make status badge look clickable
  const statusBadge = card.querySelector('[data-action="cycle-status"]');
  if (statusBadge) statusBadge.style.cursor = "pointer";

  card.querySelectorAll("[data-tag]").forEach((el) => {
    el.addEventListener("pointerdown", (e) => e.stopPropagation());
    el.addEventListener("click", (e) => {
      e.stopPropagation();
      handlers.onTagClick(el.dataset.tag);
    });
  });

  return card;
}
