// plane Canvas — spatial draggable dot-grid board with snap-to-grid, zoom, double-click create & auto-arrange

import { createCardElement } from "../card.js";

const GRID_STEP = 20;

export function renderplaneView(container, state, handlers) {
  container.innerHTML = "";

  const viewport = document.createElement("div");
  viewport.className = "plane-viewport";

  const stage = document.createElement("div");
  stage.className = "plane-stage";
  stage.style.transform = `scale(${state.canvasZoom || 1})`;

  if (!state.items.length) {
    const empty = document.createElement("div");
    empty.className = "empty-state";
    empty.style.paddingTop = "110px";
    empty.innerHTML = `
      <div class="empty-state__icon">✈</div>
      <h3>Your plane Canvas is clear</h3>
      <p>Double-click anywhere on the dot grid or click <strong>Create</strong> to drop your first note, checklist, snippet, or tracker.</p>
    `;
    stage.appendChild(empty);
  }

  let maxRight = 1280;
  let maxBottom = 760;
  let topZ = state.items.reduce((acc, it) => Math.max(acc, it.z_index || 1), 1);

  for (const item of state.items) {
    const card = createCardElement(item, handlers, "plane-card");
    const x = Number(item.pos_x ?? 40);
    const y = Number(item.pos_y ?? 36);
    card.style.left = `${x}px`;
    card.style.top = `${y}px`;
    card.style.zIndex = String(item.z_index || 1);

    maxRight = Math.max(maxRight, x + 460);
    maxBottom = Math.max(maxBottom, y + 420);

    // Smooth pointer-based dragging with optional snap-to-grid
    card.addEventListener("pointerdown", (e) => {
      if (e.button !== 0) return;
      if (e.target.closest("button, input, textarea, select, a, label.check-row, .snippet-box, .tracker-widget, .mini-tag")) {
        return;
      }

      const zoom = state.canvasZoom || 1;
      const startPointerX = e.clientX;
      const startPointerY = e.clientY;
      const startX = parseFloat(card.style.left) || 0;
      const startY = parseFloat(card.style.top) || 0;
      let moved = false;

      const onMove = (ev) => {
        const dx = (ev.clientX - startPointerX) / zoom;
        const dy = (ev.clientY - startPointerY) / zoom;
        if (!moved && Math.hypot(dx, dy) < 5) return;
        if (!moved) {
          moved = true;
          topZ += 1;
          card.style.zIndex = String(topZ);
          card.classList.add("is-dragging");
        }
        let nextX = Math.max(12, startX + dx);
        let nextY = Math.max(12, startY + dy);
        if (state.settings.snap_to_grid) {
          nextX = Math.round(nextX / GRID_STEP) * GRID_STEP;
          nextY = Math.round(nextY / GRID_STEP) * GRID_STEP;
        }
        card.style.left = `${nextX}px`;
        card.style.top = `${nextY}px`;
      };

      const onUp = () => {
        window.removeEventListener("pointermove", onMove);
        window.removeEventListener("pointerup", onUp);
        if (moved) {
          card.classList.remove("is-dragging");
          const finalX = parseFloat(card.style.left) || 0;
          const finalY = parseFloat(card.style.top) || 0;
          item.pos_x = finalX;
          item.pos_y = finalY;
          item.z_index = topZ;
          handlers.onMovePosition(item, finalX, finalY);
        }
      };

      window.addEventListener("pointermove", onMove);
      window.addEventListener("pointerup", onUp);
    });

    stage.appendChild(card);
  }

  stage.style.minWidth = `${maxRight}px`;
  stage.style.minHeight = `${maxBottom}px`;

  // Double-click empty canvas to drop a new card right there
  stage.addEventListener("dblclick", (e) => {
    if (e.target.closest(".card")) return;
    const rect = stage.getBoundingClientRect();
    const zoom = state.canvasZoom || 1;
    let x = Math.max(16, (e.clientX - rect.left) / zoom - 150);
    let y = Math.max(16, (e.clientY - rect.top) / zoom - 32);
    if (state.settings.snap_to_grid) {
      x = Math.round(x / GRID_STEP) * GRID_STEP;
      y = Math.round(y / GRID_STEP) * GRID_STEP;
    }
    handlers.onCreateAt("note", x, y);
  });

  viewport.appendChild(stage);

  const hint = document.createElement("div");
  hint.className = "plane-hint";
  hint.textContent = "Drag cards freely • Double-click empty space to drop a note • Click status badge to advance";
  viewport.appendChild(hint);

  container.appendChild(viewport);
}
