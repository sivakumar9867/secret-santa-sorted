const apiBase = (window.API_BASE_URL || "").replace(/\/$/, "");
let currentEvent = null;
let participantCount = 0;

const byId = id => document.getElementById(id);
const show = (id, message) => {
  const element = byId(id);
  element.classList.remove("hidden");
  if (message !== undefined) element.textContent = message;
};
const hide = id => byId(id).classList.add("hidden");

async function api(path, options = {}) {
  if (!apiBase) throw new Error("The API address has not been configured yet. Deployment is still pending.");
  const response = await fetch(`${apiBase}${path}`, {
    ...options,
    headers: { "Content-Type": "application/json", ...(options.headers || {}) }
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.error || "The request could not be completed.");
  return data;
}

function displayError(target, error) {
  const element = byId(target);
  element.textContent = error.message;
  element.classList.remove("hidden");
  element.classList.add("error");
}

function addParticipantRow(participant, link) {
  const row = document.createElement("div");
  row.className = "participant-item";
  const name = document.createElement("strong");
  name.textContent = participant.name;
  const email = document.createElement("small");
  email.textContent = participant.email || "No email provided";
  const linkText = document.createElement("code");
  linkText.textContent = link;
  const copy = document.createElement("button");
  copy.className = "copy-button";
  copy.type = "button";
  copy.textContent = "Copy private link";
  copy.addEventListener("click", async () => {
    await navigator.clipboard.writeText(link);
    copy.textContent = "Copied";
  });
  row.append(name, email, linkText, copy);
  byId("participant-list").appendChild(row);
}

byId("create-form").addEventListener("submit", async event => {
  event.preventDefault();
  hide("event-result");
  try {
    const data = await api("/events", {
      method: "POST",
      body: JSON.stringify({
        event_name: byId("event-name").value.trim(),
        organizer_name: byId("organizer-name").value.trim(),
        budget: byId("budget").value,
        exchange_date: byId("exchange-date").value
      })
    });
    currentEvent = { id: data.event_id, token: data.organizer_token };
    const result = byId("event-result");
    result.replaceChildren();
    const message = document.createElement("p");
    message.textContent = "Exchange created. Save this organiser token now; it will not be shown again.";
    const token = document.createElement("code");
    token.textContent = data.organizer_token;
    const copy = document.createElement("button");
    copy.className = "copy-button";
    copy.type = "button";
    copy.textContent = "Copy organiser token";
    copy.addEventListener("click", async () => {
      await navigator.clipboard.writeText(data.organizer_token);
      copy.textContent = "Copied";
    });
    const eventId = document.createElement("small");
    eventId.textContent = `Event ID: ${data.event_id}`;
    result.append(message, token, copy, eventId);
    result.classList.remove("hidden");
    byId("manage-section").classList.remove("hidden");
    byId("create-form").querySelector("button").disabled = true;
  } catch (error) { displayError("event-result", error); }
});

byId("participant-form").addEventListener("submit", async event => {
  event.preventDefault();
  if (!currentEvent) return;
  hide("participant-result");
  try {
    const data = await api(`/events/${currentEvent.id}/participants`, {
      method: "POST",
      headers: { "X-Organizer-Token": currentEvent.token },
      body: JSON.stringify({
        name: byId("participant-name").value.trim(),
        email: byId("participant-email").value.trim()
      })
    });
    addParticipantRow(data.participant, data.private_link);
    participantCount++;
    byId("participant-form").reset();
    show("participant-result", `${data.participant.name} was added. Copy and save their private link.`);
  } catch (error) { displayError("participant-result", error); }
});

byId("assign-button").addEventListener("click", async () => {
  if (!currentEvent) return;
  if (participantCount < 2) {
    show("assign-result", "Add at least two participants before generating assignments.");
    return;
  }
  if (!confirm("Generate assignments now? This cannot be undone.")) return;
  byId("assign-button").disabled = true;
  try {
    const data = await api(`/events/${currentEvent.id}/assign`, {
      method: "POST",
      headers: { "X-Organizer-Token": currentEvent.token },
      body: JSON.stringify({})
    });
    show("assign-result", data.message);
    byId("event-status").textContent = "ASSIGNED";
    byId("participant-form").querySelector("button").disabled = true;
  } catch (error) {
    displayError("assign-result", error);
    byId("assign-button").disabled = false;
  }
});
