// All Notes / Pinned / Archive Grid & List View

import { createCardElement } from "../card.js";

export function renderNotesView(container, state, handlers) {
  container.innerHTML = "";

  if (!state.items.length) {
    const empty = document.createElement("div");
    empty.className = "empty-state";
    const msg =
      state.view === "archived"
        ? "No archived cards yet. Archive cards to keep your active plane tidy."
        : state.view === "pinned"
          ? "Pin important cards so they stay one click away."
          : "No cards match your current filters. Try clearing search or create a new card.";
    empty.innerHTML = `
      <div class="empty-state__icon">${state.view === "archived" ? "📦" : "✦"}</div>
      <h3>Nothing here yet</h3>
      <p>${msg}</p>
    `;
    container.appendChild(empty);
    return;
  }

  const grid = document.createElement("div");
  grid.className = `notes-grid ${state.layoutMode === "list" ? "is-list" : ""}`.trim();

  for (const item of state.items) {
    grid.appendChild(createCardElement(item, handlers));
  }

  container.appendChild(grid);
}
