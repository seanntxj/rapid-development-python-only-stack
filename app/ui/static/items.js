// Dumb UI: every action calls /ui/api/* and reloads. The server does the work.
const status = document.getElementById("status");

async function call(method, path, body) {
  const response = await fetch(`/ui/api${path}`, {
    method,
    headers: { "X-UI-Request": "1", ...(body ? { "Content-Type": "application/json" } : {}) },
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    throw new Error(typeof error.detail === "string" ? error.detail : `Request failed (HTTP ${response.status}).`);
  }
}

async function run(message, action) {
  status.textContent = message;
  try {
    await action();
    location.reload();
  } catch (error) {
    status.textContent = error.message;
  }
}

document.getElementById("item-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const form = new FormData(event.target);
  run("Saving…", () => call("POST", "/items", { title: form.get("title"), body: form.get("body") }));
});

document.addEventListener("click", (event) => {
  const button = event.target.closest("button[data-action]");
  if (!button) return;
  const id = button.closest("[data-id]").dataset.id;
  if (button.dataset.action === "summarize") run("Summarizing…", () => call("POST", `/items/${id}/summarize`));
  if (button.dataset.action === "delete" && confirm("Delete this item?")) run("Deleting…", () => call("DELETE", `/items/${id}`));
});
