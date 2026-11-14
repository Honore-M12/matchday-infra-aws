"use strict";

/*
 * Front de la billetterie : une page, 4 écrans, sans framework.
 *   #/              liste des matchs
 *   #/match/<id>    plan du stade
 *   #/pay/<id>      paiement simulé (id = réservation)
 *   #/ticket/<code> billet
 * Le front ne parle qu'à l'API ; il ne touche jamais la base de données.
 */

const API = window.API_BASE || "";

// Acheteurs du jeu de données de test (ids 2 à 6 ; l'id 1 est l'administrateur).
const TEST_USERS = [
  { id: 2, name: "Utilisateur 1" },
  { id: 3, name: "Utilisateur 2" },
  { id: 4, name: "Utilisateur 3" },
  { id: 5, name: "Utilisateur 4" },
  { id: 6, name: "Utilisateur 5" },
];

const view = document.getElementById("view");
let timers = [];   // minuteries de l'écran courant, nettoyées à chaque changement d'écran
let renderId = 0;  // évite qu'une réponse tardive écrase l'écran affiché entre-temps

// ---------- Outils ----------

function clearTimers() {
  timers.forEach((t) => clearInterval(t));
  timers = [];
}

// Construit un élément DOM. Les textes passent par append()/textContent :
// ce que renvoie l'API n'est jamais interprété comme du HTML.
function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (value === false || value == null) continue;
    if (key === "class") node.className = value;
    else if (key === "text") node.textContent = value;
    else if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else node.setAttribute(key, value === true ? "" : value);
  }
  for (const child of children) if (child != null) node.append(child);
  return node;
}

const fmtDate = (iso) =>
  new Date(iso).toLocaleString("fr-FR", { dateStyle: "full", timeStyle: "short" });
const fmtPrice = (p) => `${Number(p).toLocaleString("fr-FR")} MAD`;
const STATUS_FR = { free: "libre", reserved: "réservée", sold: "vendue" };

const errorBox = (message) => el("p", { class: "msg error", role: "alert", text: message });
const backLink = (href, label) => el("a", { class: "back", href, text: label });

function getUserId() {
  return Number(sessionStorage.getItem("userId")) || TEST_USERS[0].id;
}

async function api(path, options = {}) {
  const response = await fetch(API + path, {
    headers: { "content-type": "application/json" },
    ...options,
  });
  let body = null;
  try {
    body = await response.json();
  } catch (_) { /* réponse sans corps JSON */ }
  if (!response.ok) {
    const detail = body && typeof body.detail === "string" ? body.detail : "requête refusée";
    const error = new Error(detail);
    error.status = response.status;
    throw error;
  }
  return body;
}

// ---------- Écran 1 : liste des matchs ----------

async function showMatches(token) {
  view.replaceChildren(el("h2", { text: "Prochains matchs" }), el("p", { class: "muted", text: "Chargement..." }));
  const matches = await api("/matches");
  if (token !== renderId) return;

  const cards = el("div", { class: "cards" });
  for (const m of matches) {
    const action = m.sale_open
      ? el("a", { class: "btn", href: `#/match/${m.id}`, text: "Choisir une place" })
      : el("span", { class: "btn disabled", text: "Vente non ouverte" });
    cards.append(
      el("article", { class: "card" },
        el("h3", { text: `${m.home_team} - ${m.away_team}` }),
        el("p", { class: "muted", text: `${m.stadium} · ${fmtDate(m.kickoff_at)}` }),
        el("p", { text: m.sale_open ? `${m.free_seats} places libres sur ${m.total_seats}` : "Les places ne sont pas encore en vente." }),
        action,
      ),
    );
  }
  view.replaceChildren(el("h2", { text: "Prochains matchs" }), cards);
}

// ---------- Écran 2 : plan du stade ----------

async function showSeats(matchId, token) {
  const message = el("div", { class: "msg-slot" });
  const grid = el("div", { class: "sections" });
  const title = el("h2", { text: "Plan du stade" });
  const legend = el("p", { class: "legend" },
    el("span", { class: "key free", text: "libre" }),
    el("span", { class: "key reserved", text: "réservée" }),
    el("span", { class: "key sold", text: "vendue" }),
  );
  view.replaceChildren(backLink("#/", "← Retour aux matchs"), title, legend, message, grid);

  let currentMatch = null;

  async function load() {
    const [matches, data] = await Promise.all([api("/matches"), api(`/matches/${matchId}/seats`)]);
    if (token !== renderId) return;
    currentMatch = matches.find((m) => m.id === matchId) || { id: matchId };
    if (currentMatch.home_team) {
      title.textContent = `${currentMatch.home_team} - ${currentMatch.away_team}`;
    }
    draw(data.seats);
  }

  function draw(seats) {
    const bySection = {};
    for (const seat of seats) (bySection[seat.section] ||= []).push(seat);

    const blocks = [];
    for (const [name, list] of Object.entries(bySection)) {
      const columns = Math.max(...list.map((s) => s.seat_number));
      const seatGrid = el("div", { class: "seat-grid", style: `grid-template-columns: repeat(${columns}, 1fr)` });
      for (const seat of list) {
        const label = `Section ${seat.section}, rangée ${seat.row_number}, place ${seat.seat_number}, ${STATUS_FR[seat.status]}`;
        seatGrid.append(
          el("button", {
            type: "button",
            class: `seat ${seat.status}`,
            text: String(seat.seat_number),
            title: label,
            "aria-label": label,
            disabled: seat.status !== "free",
            onclick: () => reserve(seat),
          }),
        );
      }
      blocks.push(
        el("section", { class: "section" },
          el("h3", { text: `Section ${name} · ${fmtPrice(list[0].price_mad)}` }),
          seatGrid,
        ),
      );
    }
    grid.replaceChildren(...blocks);
  }

  async function reserve(seat) {
    try {
      const reservation = await api("/reservations", {
        method: "POST",
        body: JSON.stringify({ seat_id: seat.id, user_id: getUserId() }),
      });
      sessionStorage.setItem(
        `reservation:${reservation.id}`,
        JSON.stringify({ reservation, seat, match: currentMatch }),
      );
      location.hash = `#/pay/${reservation.id}`;
    } catch (error) {
      message.replaceChildren(errorBox(`Impossible de réserver : ${error.message}.`));
      load().catch(() => {});
    }
  }

  await load();
  // Rafraîchissement régulier : on voit les places se prendre en direct.
  timers.push(setInterval(() => load().catch(() => {}), 5000));
}

// ---------- Écran 3 : paiement simulé ----------

async function showPayment(reservationId) {
  const raw = sessionStorage.getItem(`reservation:${reservationId}`);
  if (!raw) {
    view.replaceChildren(
      el("h2", { text: "Paiement" }),
      errorBox("Réservation introuvable dans cette session."),
      backLink("#/", "← Retour aux matchs"),
    );
    return;
  }
  const { reservation, seat, match } = JSON.parse(raw);
  const expiresAt = new Date(reservation.expires_at).getTime();

  const timer = el("strong", { class: "timer" });
  const message = el("div", { class: "msg-slot" });
  const payButton = el("button", { type: "button", class: "btn", text: `Payer ${fmtPrice(seat.price_mad)} (simulé)` });

  // Le compte à rebours est indicatif : c'est le serveur qui décide (réponse 410).
  function tick() {
    const left = Math.max(0, Math.round((expiresAt - Date.now()) / 1000));
    timer.textContent = `${Math.floor(left / 60)}:${String(left % 60).padStart(2, "0")}`;
    if (left === 0) {
      payButton.disabled = true;
      message.replaceChildren(errorBox("Réservation expirée : la place est de nouveau disponible."));
    }
  }

  payButton.addEventListener("click", async () => {
    payButton.disabled = true;
    try {
      const ticket = await api(`/reservations/${reservationId}/confirm`, { method: "POST" });
      sessionStorage.removeItem(`reservation:${reservationId}`);
      location.hash = `#/ticket/${ticket.code}`;
    } catch (error) {
      message.replaceChildren(errorBox(`Paiement impossible : ${error.message}.`));
      if (error.status !== 410 && error.status !== 409) payButton.disabled = false;
    }
  });

  view.replaceChildren(
    backLink(match && match.id ? `#/match/${match.id}` : "#/", "← Retour au plan"),
    el("h2", { text: "Paiement" }),
    el("article", { class: "card" },
      el("h3", { text: match && match.home_team ? `${match.home_team} - ${match.away_team}` : "Match" }),
      el("p", { text: `Section ${seat.section}, rangée ${seat.row_number}, place ${seat.seat_number}` }),
      el("p", { text: `Prix : ${fmtPrice(seat.price_mad)}` }),
      el("p", {}, "Temps restant pour payer : ", timer),
      payButton,
    ),
    message,
  );
  tick();
  timers.push(setInterval(tick, 1000));
}

// ---------- Écran 4 : billet ----------

async function showTicket(code, token) {
  view.replaceChildren(el("h2", { text: "Votre billet" }), el("p", { class: "muted", text: "Chargement..." }));
  const t = await api(`/tickets/${encodeURIComponent(code)}`);
  if (token !== renderId) return;
  view.replaceChildren(
    el("h2", { text: "Votre billet" }),
    el("article", { class: "card ticket" },
      el("h3", { text: `${t.home_team} - ${t.away_team}` }),
      el("p", { class: "muted", text: `${t.stadium} · ${fmtDate(t.kickoff_at)}` }),
      el("p", { text: `Section ${t.section}, rangée ${t.row_number}, place ${t.seat_number}` }),
      el("p", { text: `Titulaire : ${t.full_name}` }),
      el("p", { text: `Prix : ${fmtPrice(t.price_mad)}` }),
      el("p", { class: "code", text: t.code }),
    ),
    backLink("#/", "← Retour aux matchs"),
  );
}

// ---------- Routage ----------

async function route() {
  clearTimers();
  const token = ++renderId;
  const hash = location.hash || "#/";
  let found;
  try {
    if ((found = hash.match(/^#\/match\/(\d+)$/))) await showSeats(Number(found[1]), token);
    else if ((found = hash.match(/^#\/pay\/(\d+)$/))) await showPayment(Number(found[1]));
    else if ((found = hash.match(/^#\/ticket\/([A-Za-z0-9-]+)$/))) await showTicket(found[1], token);
    else await showMatches(token);
  } catch (error) {
    if (token !== renderId) return;
    view.replaceChildren(
      el("h2", { text: "Erreur" }),
      errorBox(error.status ? `${error.message}.` : "Impossible de joindre l'API."),
      backLink("#/", "← Retour aux matchs"),
    );
  }
}

function initHeader() {
  const select = document.getElementById("user-select");
  for (const user of TEST_USERS) select.append(el("option", { value: String(user.id), text: user.name }));
  select.value = String(getUserId());
  select.addEventListener("change", () => sessionStorage.setItem("userId", select.value));
}

initHeader();
window.addEventListener("hashchange", route);
route();
