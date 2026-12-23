// Flight Board (Kanban) — Drag cards between planened / In Flight / Landed columns

import { createCardElement } from "../card.js";

const COLUMNS = [
  { key: "todo", title: "planened", hint: "Ready for takeoff" },
  { key: "in_progress", title: "In Flight", hint: "Currently active" },
  { key: "done", title: "Landed", hint: "Completed" },
];

export function renderBoardView(container, state, handlers) {
  container.innerHTML = "";

  const board = document.createElement("div");
  board.className = "kanban-board";

  for (const col of COLUMNS) {
    const colItems = state.items.filter((it) => it.status === col.key);
    const colEl = document.createElement("section");
    colEl.className = "kanban-col";
    colEl.dataset.status = col.key;

    colEl.innerHTML = `
      <header class="kanban-col__header">
        <div class="kanban-col__title">
          <span class="kanban-col__dot kanban-col__dot--${col.key}"></span>
          <span>${col.title}</span>
          <span class="nav-badge">${colItems.length}</span>
        </div>
        <button type="button" class="icon-btn icon-btn--xs" data-col-add="${col.key}" title="Add card to ${col.title}">
          <svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"><path d="M12 5v14M5 12h14"/></svg>
        </button>
      </header>
      <div class="kanban-col__cards"></div>
    `;

    colEl.querySelector("[data-col-add]").addEventListener("click", () => {
      handlers.onCreateWithStatus(col.key);
    });

    const listEl = colEl.querySelector(".kanban-col__cards");

    for (const item of colItems) {
      const card = createCardElement(item, handlers, "kanban-card");
      card.draggable = true;
      card.addEventListener("dragstart", (e) => {
        card.classList.add("is-dragging");
        e.dataTransfer.effectAllowed = "move";
        e.dataTransfer.setData("text/plain", item.id);
      });
      card.addEventListener("dragend", () => {
        card.classList.remove("is-dragging");
        board.querySelectorAll(".kanban-col").forEach((c) => c.classList.remove("is-drag-over"));
      });
      listEl.appendChild(card);
    }

    colEl.addEventListener("dragover", (e) => {
      e.preventDefault();
      e.dataTransfer.dropEffect = "move";
      colEl.classList.add("is-drag-over");
    });

    colEl.addEventListener("dragleave", (e) => {
      if (!colEl.contains(e.relatedTarget)) {
        colEl.classList.remove("is-drag-over");
      }
    });

    colEl.addEventListener("drop", (e) => {
      e.preventDefault();
      colEl.classList.remove("is-drag-over");
      const draggedId = e.dataTransfer.getData("text/plain");
      const item = state.items.find((it) => it.id === draggedId);
      if (item && item.status !== col.key) {
        handlers.onMoveStatus(item, col.key);
      }
    });

    board.appendChild(colEl);
  }

  container.appendChild(board);
}
