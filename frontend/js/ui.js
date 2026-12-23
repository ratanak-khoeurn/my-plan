// Lightweight toast notifications, icons, and workspace helpers

const toastStack = () => document.getElementById("toastStack");

export function showToast(message, type = "info", durationMs = 2800) {
  const stack = toastStack();
  if (!stack) return;
  const el = document.createElement("div");
  el.className = `toast toast--${type}`;
  el.textContent = message;
  stack.appendChild(el);
  setTimeout(() => {
    el.style.opacity = "0";
    el.style.transform = "translateY(8px)";
    el.style.transition = "opacity 180ms ease, transform 180ms ease";
    setTimeout(() => el.remove(), 200);
  }, durationMs);
}

export const STATUS_LABELS = {
  todo: "planened",
  in_progress: "In Flight",
  done: "Landed",
};

export const TYPE_LABELS = {
  note: "Note",
  checklist: "Checklist",
  snippet: "Snippet",
  tracker: "Tracker",
};

export async function copyToClipboard(text, label = "Copied to clipboard") {
  try {
    await navigator.clipboard.writeText(text);
    showToast(label, "success", 1800);
  } catch {
    const area = document.createElement("textarea");
    area.value = text;
    document.body.appendChild(area);
    area.select();
    document.execCommand("copy");
    area.remove();
    showToast(label, "success", 1800);
  }
}

export function downloadFile(filename, content, mime = "application/json") {
  const blob = new Blob([content], { type: mime });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

export function itemToMarkdown(item) {
  const lines = [`# ${item.title}`, ""];
  if (item.tags?.length) lines.push(`Tags: ${item.tags.map((t) => `#${t}`).join(" ")}`, "");
  if (item.content) lines.push(item.content, "");
  if (item.checklist?.length) {
    for (const c of item.checklist) {
      lines.push(`- [${c.done ? "x" : " "}] ${c.text}`);
    }
    lines.push("");
  }
  if (item.item_type === "tracker") {
    lines.push(`Progress: ${item.counter_value} / ${item.counter_target} ${item.counter_unit}`, "");
  }
  return lines.join("\n");
}
