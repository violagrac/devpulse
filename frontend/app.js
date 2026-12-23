const form = document.getElementById("task-form");
const formError = document.getElementById("form-error");
const taskList = document.getElementById("task-list");
const emptyState = document.getElementById("empty-state");
const searchInput = document.getElementById("search");
const filterStatus = document.getElementById("filter-status");
const filterPriority = document.getElementById("filter-priority");

async function api(path, options = {}) {
  const res = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  const data = await res.json();
  if (!res.ok) {
    throw new Error(data.error || `Request failed (${res.status})`);
  }
  return data;
}

function escapeHtml(str) {
  return String(str)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

async function refreshStats() {
  const stats = await api("/api/stats");
  document.getElementById("stat-total").textContent = stats.total;
  document.getElementById("stat-open").textContent = stats.open;
  document.getElementById("stat-progress").textContent = stats.in_progress;
  document.getElementById("stat-done").textContent = stats.done;
}

async function refreshTasks() {
  const params = new URLSearchParams();
  if (filterStatus.value) params.set("status", filterStatus.value);
  if (filterPriority.value) params.set("priority", filterPriority.value);
  if (searchInput.value.trim()) params.set("q", searchInput.value.trim());

  const query = params.toString() ? `?${params.toString()}` : "";
  const { tasks } = await api(`/api/tasks${query}`);

  taskList.innerHTML = "";
  emptyState.hidden = tasks.length > 0;

  for (const task of tasks) {
    const li = document.createElement("li");
    li.className = "task-item";
    li.innerHTML = `
      <div>
        <p class="task-title">${escapeHtml(task.title)}</p>
        ${task.description ? `<p class="task-desc">${escapeHtml(task.description)}</p>` : ""}
        <div class="badges">
          <span class="badge ${escapeHtml(task.priority)}">${escapeHtml(task.priority)}</span>
          <span class="badge">#${task.id}</span>
        </div>
      </div>
      <div class="task-actions">
        <select aria-label="Change status for ${escapeHtml(task.title)}">
          <option value="open" ${task.status === "open" ? "selected" : ""}>Open</option>
          <option value="in_progress" ${task.status === "in_progress" ? "selected" : ""}>In Progress</option>
          <option value="done" ${task.status === "done" ? "selected" : ""}>Done</option>
        </select>
        <button type="button" class="btn-delete">Delete</button>
      </div>
    `;

    li.querySelector("select").addEventListener("change", async (e) => {
      await api(`/api/tasks/${task.id}`, {
        method: "PATCH",
        body: JSON.stringify({ status: e.target.value }),
      });
      await Promise.all([refreshTasks(), refreshStats()]);
    });

    li.querySelector(".btn-delete").addEventListener("click", async () => {
      await api(`/api/tasks/${task.id}`, { method: "DELETE" });
      await Promise.all([refreshTasks(), refreshStats()]);
    });

    taskList.appendChild(li);
  }
}

form.addEventListener("submit", async (e) => {
  e.preventDefault();
  formError.textContent = "";

  const payload = {
    title: document.getElementById("title").value,
    description: document.getElementById("description").value,
    priority: document.getElementById("priority").value,
    status: document.getElementById("status").value,
  };

  try {
    await api("/api/tasks", { method: "POST", body: JSON.stringify(payload) });
    form.reset();
    await Promise.all([refreshTasks(), refreshStats()]);
  } catch (err) {
    formError.textContent = err.message;
  }
});

let searchTimer;
searchInput.addEventListener("input", () => {
  clearTimeout(searchTimer);
  searchTimer = setTimeout(refreshTasks, 150);
});
filterStatus.addEventListener("change", refreshTasks);
filterPriority.addEventListener("change", refreshTasks);

Promise.all([refreshTasks(), refreshStats()]);
