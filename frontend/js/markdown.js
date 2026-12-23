// Safe HTML escaping and lightweight Markdown renderer (zero external deps, XSS-safe)

export function escapeHtml(str) {
  return String(str ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function formatInline(rawLine) {
  let line = escapeHtml(rawLine);

  // Inline code first
  line = line.replace(/`([^`]+)`/g, "<code>$1</code>");
  // Safe links (http/https only)
  line = line.replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g, '<a href="$2" target="_blank" rel="noopener noreferrer">$1</a>');
  // Bold + italic
  line = line.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
  line = line.replace(/\*([^*]+)\*/g, "<em>$1</em>");
  line = line.replace(/~~([^~]+)~~/g, "<del>$1</del>");
  return line;
}

export function renderMarkdown(source) {
  if (!source || !String(source).trim()) return "";
  const lines = String(source).replace(/\r\n/g, "\n").split("\n");
  const out = [];
  let inUl = false;
  let inOl = false;

  const closeLists = () => {
    if (inUl) {
      out.push("</ul>");
      inUl = false;
    }
    if (inOl) {
      out.push("</ol>");
      inOl = false;
    }
  };

  for (const raw of lines) {
    const trimmed = raw.trim();
    if (!trimmed) {
      closeLists();
      continue;
    }
    if (trimmed.startsWith("### ")) {
      closeLists();
      out.push(`<p><strong>${formatInline(trimmed.slice(4))}</strong></p>`);
    } else if (trimmed.startsWith("## ") || trimmed.startsWith("# ")) {
      closeLists();
      out.push(`<p><strong>${formatInline(trimmed.replace(/^#+\s+/, ""))}</strong></p>`);
    } else if (trimmed.startsWith("> ")) {
      closeLists();
      out.push(`<blockquote>${formatInline(trimmed.slice(2))}</blockquote>`);
    } else if (/^[-*]\s+/.test(trimmed)) {
      if (inOl) { out.push("</ol>"); inOl = false; }
      if (!inUl) { out.push("<ul>"); inUl = true; }
      out.push(`<li>${formatInline(trimmed.replace(/^[-*]\s+/, ""))}</li>`);
    } else if (/^\d+\.\s+/.test(trimmed)) {
      if (inUl) { out.push("</ul>"); inUl = false; }
      if (!inOl) { out.push("<ol>"); inOl = true; }
      out.push(`<li>${formatInline(trimmed.replace(/^\d+\.\s+/, ""))}</li>`);
    } else {
      closeLists();
      out.push(`<p>${formatInline(trimmed)}</p>`);
    }
  }

  closeLists();
  return out.join("");
}

export function timeAgo(iso) {
  if (!iso) return "";
  const diffSec = Math.max(0, Math.floor((Date.now() - new Date(iso).getTime()) / 1000));
  if (diffSec < 45) return "just now";
  const mins = Math.floor(diffSec / 60);
  if (mins < 60) return `${mins}m ago`;
  const hrs = Math.floor(mins / 60);
  if (hrs < 24) return `${hrs}h ago`;
  const days = Math.floor(hrs / 24);
  if (days < 7) return `${days}d ago`;
  return new Date(iso).toLocaleDateString(undefined, { month: "short", day: "numeric" });
}
