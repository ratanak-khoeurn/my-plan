// REST API client for My-plane backend

const BASE = "";

async function request(path, options = {}) {
  const start = performance.now();
  const headers = { Accept: "application/json", ...(options.headers || {}) };
  if (options.body !== undefined && typeof options.body !== "string") {
    headers["Content-Type"] = "application/json";
    options.body = JSON.stringify(options.body);
  }

  const res = await fetch(`${BASE}${path}`, { ...options, headers });
  const elapsedMs = Math.round(performance.now() - start);
  const text = await res.text();
  let data = null;
  try {
    data = text ? JSON.parse(text) : null;
  } catch {
    data = { raw: text };
  }

  if (!res.ok) {
    const msg = data?.error?.message || `HTTP ${res.status} error`;
    const err = new Error(msg);
    err.status = res.status;
    err.payload = data;
    throw err;
  }

  return { data, status: res.status, elapsedMs };
}

export const api = {
  raw: request,

  async health() {
    const { data, elapsedMs } = await request("/api/health");
    return { ...data, latencyMs: elapsedMs };
  },

  async listItems(params = {}) {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== "") qs.set(k, String(v));
    });
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    const { data } = await request(`/api/items${suffix}`);
    return data.items || [];
  },

  async getItem(id) {
    const { data } = await request(`/api/items/${encodeURIComponent(id)}`);
    return data;
  },

  async createItem(payload) {
    const { data } = await request("/api/items", { method: "POST", body: payload });
    return data;
  },

  async updateItem(id, payload) {
    const { data } = await request(`/api/items/${encodeURIComponent(id)}`, {
      method: "PATCH",
      body: payload,
    });
    return data;
  },

  async updatePosition(id, pos_x, pos_y, bring_to_front = true) {
    const { data } = await request(`/api/items/${encodeURIComponent(id)}/position`, {
      method: "PATCH",
      body: { pos_x, pos_y, bring_to_front },
    });
    return data;
  },

  async autoArrange(columns = 3) {
    const { data } = await request("/api/items/auto-arrange", {
      method: "POST",
      body: { columns },
    });
    return data.items || [];
  },

  async duplicateItem(id) {
    const { data } = await request(`/api/items/${encodeURIComponent(id)}/duplicate`, {
      method: "POST",
      body: {},
    });
    return data;
  },

  async deleteItem(id) {
    const { data } = await request(`/api/items/${encodeURIComponent(id)}`, {
      method: "DELETE",
    });
    return data;
  },

  async addChecklistEntry(itemId, text) {
    const { data } = await request(`/api/items/${encodeURIComponent(itemId)}/checklist`, {
      method: "POST",
      body: { text, done: false },
    });
    return data;
  },

  async updateChecklistEntry(itemId, entryId, payload) {
    const { data } = await request(
      `/api/items/${encodeURIComponent(itemId)}/checklist/${encodeURIComponent(entryId)}`,
      { method: "PATCH", body: payload }
    );
    return data;
  },

  async deleteChecklistEntry(itemId, entryId) {
    const { data } = await request(
      `/api/items/${encodeURIComponent(itemId)}/checklist/${encodeURIComponent(entryId)}`,
      { method: "DELETE" }
    );
    return data;
  },

  async adjustCounter(itemId, payload) {
    const { data } = await request(`/api/items/${encodeURIComponent(itemId)}/counter`, {
      method: "POST",
      body: payload,
    });
    return data;
  },

  async listTags() {
    const { data } = await request("/api/tags");
    return data.tags || [];
  },

  async getStats() {
    const { data } = await request("/api/stats");
    return data;
  },

  async getSettings() {
    const { data } = await request("/api/settings");
    return data;
  },

  async updateSettings(payload) {
    const { data } = await request("/api/settings", { method: "PATCH", body: payload });
    return data;
  },

  async exportWorkspace() {
    const { data } = await request("/api/export");
    return data;
  },

  async importWorkspace(payload) {
    const { data } = await request("/api/import", { method: "POST", body: payload });
    return data;
  },

  async listDailyTasks(params = {}) {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== "") qs.set(k, String(v));
    });
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    const { data } = await request(`/api/daily-tasks${suffix}`);
    return data;
  },

  async createDailyTask(payload) {
    const { data } = await request("/api/daily-tasks", { method: "POST", body: payload });
    return data;
  },

  async updateDailyTask(id, payload) {
    const { data } = await request(`/api/daily-tasks/${encodeURIComponent(id)}`, {
      method: "PATCH",
      body: payload,
    });
    return data;
  },

  async toggleDailyTask(id, date, done) {
    const body = done !== undefined ? { date, done } : { date };
    const { data } = await request(`/api/daily-tasks/${encodeURIComponent(id)}/toggle`, {
      method: "POST",
      body,
    });
    return data;
  },

  async deleteDailyTask(id) {
    const { data } = await request(`/api/daily-tasks/${encodeURIComponent(id)}`, {
      method: "DELETE",
    });
    return data;
  },

  async resetDailyDay(date) {
    const { data } = await request("/api/daily-tasks/reset-day", {
      method: "POST",
      body: { date },
    });
    return data;
  },
};
