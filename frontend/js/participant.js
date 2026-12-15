const apiBase = (window.API_BASE_URL || "").replace(/\/$/, "");
const params = new URLSearchParams(window.location.search);
const token = params.get("token");

const byId = id => document.getElementById(id);

async function loadParticipant() {
  if (!token) throw new Error("The private link is missing its access token.");
  if (!apiBase) throw new Error("The API address has not been configured yet. Deployment is still pending.");

  const response = await fetch(`${apiBase}/participant/${encodeURIComponent(token)}`, {
    cache: "no-store"
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.error || "Unable to load your exchange.");

  byId("your-name").textContent = data.your_name;
  byId("event-name").textContent = data.event_name;
  byId("budget").textContent = data.budget;
  byId("exchange-date").textContent = data.exchange_date;
  byId("wishlist").value = data.wishlist || "";

  if (data.your_recipient) {
    byId("recipient-name").textContent = data.your_recipient.name;
    byId("recipient-wishlist").textContent =
      data.your_recipient.wishlist
        ? `Their gift preferences: ${data.your_recipient.wishlist}`
        : "They have not added gift preferences yet.";
  } else {
    byId("recipient-name").textContent = "Your draw is not ready yet";
    byId("recipient-wishlist").textContent = "Check back after the organiser generates the assignments.";
  }

  byId("loading").classList.add("hidden");
  byId("participant-content").classList.remove("hidden");
}

byId("save-wishlist").addEventListener("click", async () => {
  byId("save-message").textContent = "";
  try {
    const response = await fetch(`${apiBase}/participant/${encodeURIComponent(token)}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ wishlist: byId("wishlist").value })
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.error || "Could not save your preferences.");
    byId("save-message").textContent = data.message || "Preferences saved.";
  } catch (error) {
    byId("save-message").textContent = error.message;
  }
});

loadParticipant().catch(error => {
  byId("loading").classList.add("hidden");
  byId("error-message").textContent = error.message;
  byId("error-message").classList.remove("hidden");
});
