"use strict";

const $ = (id) => document.getElementById(id);
const statuses = { open: "Abierta", in_progress: "En curso", closed: "Cerrada" };
const priorities = { low: "Baja", medium: "Media", high: "Alta" };
const formatter = new Intl.DateTimeFormat("es", { dateStyle: "medium", timeStyle: "short" });

let incidents = [];
let users = [];
let active = null;
let selection = 0;

async function api(path, method = "GET", data) {
  const options = { method };
  if (data !== undefined) {
    options.headers = { "Content-Type": "application/json" };
    options.body = JSON.stringify(data);
  }
  const response = await fetch("/api" + path, options);
  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    throw new Error(typeof error.detail === "string" ? error.detail : "No se pudo completar la operación.");
  }
  return response.status === 204 ? null : response.json();
}

function notice(message, error = false) {
  $("notice").textContent = message;
  $("notice").dataset.error = String(error);
  $("notice").hidden = !message;
}

function renderList() {
  const list = $("incident-list");
  list.replaceChildren();
  $("incident-count").textContent = String(incidents.length);
  $("list-message").hidden = incidents.length > 0;
  $("list-message").textContent = "Todavía no hay incidencias.";
  for (const incident of incidents) {
    const row = list.appendChild(document.createElement("li"));
    const button = row.appendChild(document.createElement("button"));
    button.type = "button";
    button.className = "incident-row";
    button.setAttribute("aria-pressed", String(active?.id === incident.id));
    const title = button.appendChild(document.createElement("span"));
    title.className = "row-title";
    title.textContent = incident.title;
    const metadata = button.appendChild(document.createElement("span"));
    metadata.className = "meta";
    metadata.append("#" + incident.id);
    const status = metadata.appendChild(document.createElement("span"));
    status.className = "badge";
    status.dataset.status = incident.status;
    status.textContent = statuses[incident.status];
    button.addEventListener("click", () => {
      notice("");
      loadIncident(incident.id);
    });
  }
}

function renderIncident() {
  $("incident-id").textContent = "#" + active.id;
  $("incident-title").textContent = active.title;
  $("incident-description").textContent = active.description;
  $("incident-priority").textContent = "Prioridad " + priorities[active.priority].toLowerCase();
  $("status").value = active.status;
  $("detail-message").hidden = true;
  $("incident-detail").hidden = false;
}

function renderComments(comments) {
  const list = $("comment-list");
  list.replaceChildren();
  $("comment-message").textContent = comments.length ? "" : "Sin comentarios.";
  for (const comment of comments) {
    const row = list.appendChild(document.createElement("li"));
    const meta = row.appendChild(document.createElement("div"));
    meta.className = "meta";
    const author = users.find((user) => user.id === comment.user_id);
    meta.textContent = (author?.name ?? "Usuario " + comment.user_id)
      + " · " + formatter.format(new Date(comment.created_at));
    const message = row.appendChild(document.createElement("p"));
    message.textContent = comment.comment;
  }
}

async function loadIncident(id) {
  const current = ++selection;
  active = null;
  $("incident-detail").hidden = true;
  $("detail-message").hidden = false;
  $("detail-message").textContent = "Cargando incidencia…";
  try {
    const [incident, comments] = await Promise.all([
      api("/incidents/" + id),
      api("/incidents/" + id + "/comments"),
    ]);
    if (current !== selection) return;
    active = incident;
    $("comment").value = "";
    renderList();
    renderIncident();
    renderComments(comments);
  } catch (error) {
    if (current === selection) $("detail-message").textContent = error.message;
  }
}

async function loadUsers() {
  try {
    users = await api("/users");
    const options = users.map((user) => new Option(user.name, String(user.id)));
    $("author").replaceChildren(...(options.length ? options : [new Option("Sin autores disponibles", "")]));
  } catch {
    $("author").replaceChildren(new Option("No se pudieron cargar los autores", ""));
  }
  $("author").disabled = users.length === 0;
  $("send-comment").disabled = users.length === 0;
}

async function loadList() {
  try {
    incidents = await api("/incidents");
    renderList();
    if (incidents.length) await loadIncident(incidents[0].id);
  } catch (error) {
    $("list-message").textContent = error.message;
  }
}

$("open-create").addEventListener("click", () => {
  $("create-error").hidden = true;
  $("create-dialog").showModal();
});
$("cancel-create").addEventListener("click", () => $("create-dialog").close());

$("create-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const values = new FormData(event.currentTarget);
  const title = values.get("title").trim();
  const description = values.get("description").trim();
  const submit = event.submitter;
  $("create-error").hidden = true;
  submit.disabled = true;
  try {
    if (!title || !description) throw new Error("Escribe un título y una descripción.");
    const incident = await api("/incidents", "POST", { title, description, priority: values.get("priority") });
    incidents.unshift(incident);
    $("create-form").reset();
    $("create-dialog").close();
    await loadIncident(incident.id);
    notice("Incidencia creada.");
  } catch (error) {
    $("create-error").textContent = error.message;
    $("create-error").hidden = false;
  } finally {
    submit.disabled = false;
  }
});

$("status-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  if (!active) return;
  const { id, title, description, priority } = active;
  const submit = event.submitter;
  submit.disabled = true;
  try {
    const updated = await api("/incidents/" + id, "PUT", {
      title, description, priority, status: $("status").value,
    });
    incidents = incidents.map((incident) => incident.id === id ? updated : incident);
    if (active?.id === id) {
      active = updated;
      renderIncident();
    }
    renderList();
    notice("Estado actualizado.");
  } catch (error) {
    notice(error.message, true);
  } finally {
    submit.disabled = false;
  }
});

$("comment-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  if (!active) return;
  const id = active.id;
  const user_id = Number($("author").value);
  const comment = $("comment").value.trim();
  if (!user_id || !comment) {
    notice("Selecciona un autor y escribe un comentario.", true);
    return;
  }
  const submit = event.submitter;
  submit.disabled = true;
  try {
    await api("/incidents/" + id + "/comments", "POST", { user_id, comment });
    const comments = await api("/incidents/" + id + "/comments");
    if (active?.id === id) {
      $("comment").value = "";
      renderComments(comments);
    }
    notice("Comentario añadido.");
  } catch (error) {
    notice(error.message, true);
  } finally {
    submit.disabled = false;
  }
});

loadUsers().then(loadList);
