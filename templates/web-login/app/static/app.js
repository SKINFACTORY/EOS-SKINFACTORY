"use strict";

const form = document.getElementById("auth");
const sessionBox = document.getElementById("session");
const who = document.getElementById("who");
const message = document.getElementById("message");

async function call(path, method, body) {
  const response = await fetch(path, {
    method,
    headers: body ? { "Content-Type": "application/json" } : {},
    body: body ? JSON.stringify(body) : undefined,
    credentials: "same-origin",
  });
  const data = response.status === 204 ? null : await response.json().catch(() => null);
  return { ok: response.ok, status: response.status, data };
}

function show(username) {
  form.hidden = Boolean(username);
  sessionBox.hidden = !username;
  who.textContent = username || "";
}

async function refresh() {
  const result = await call("/api/me", "GET");
  show(result.ok ? result.data.username : null);
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const action = event.submitter.dataset.action;
  const values = Object.fromEntries(new FormData(form));
  message.textContent = "";
  if (action === "register") {
    const created = await call("/api/register", "POST", values);
    if (!created.ok) {
      message.textContent = created.status === 409 ? "Usuario no disponible." : "Datos no válidos.";
      return;
    }
  }
  const login = await call("/api/login", "POST", values);
  if (!login.ok) {
    message.textContent = login.status === 429 ? "Demasiados intentos. Espera unos minutos." : "Credenciales incorrectas.";
    return;
  }
  form.reset();
  show(login.data.username);
});

document.getElementById("logout").addEventListener("click", async () => {
  await call("/api/logout", "POST");
  show(null);
});

refresh();
