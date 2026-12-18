const API_BASE = "http://127.0.0.1:8000";
const CANCEL_TOKENS_KEY = "studyswap_cancel_tokens";
const REQUEST_TIMEOUT_MS = 8000;

const state = {
  sessions: [],
  bookings: [],
  subjectsLoaded: false,
  selectedSession: null,
  lastBookTrigger: null,
  activeTokenTrigger: null,
  isBooking: false,
};

// DOM references
const apiStatus = document.getElementById("api-status");
const refreshAllBtn = document.getElementById("refresh-all-btn");
const feedbackBanner = document.getElementById("feedback-banner");
const feedbackText = document.getElementById("feedback-text");
const dismissBannerBtn = document.getElementById("dismiss-banner-btn");

// Sessions DOM
const filterForm = document.getElementById("filter-form");
const searchInput = document.getElementById("search-input");
const subjectFilter = document.getElementById("subject-filter");
const clearFilterBtn = document.getElementById("clear-filter-btn");
const sessionCountText = document.getElementById("session-count-text");
const sessionsLoading = document.getElementById("sessions-loading");
const sessionsError = document.getElementById("sessions-error");
const sessionsErrorMsg = document.getElementById("sessions-error-msg");
const retrySessionsBtn = document.getElementById("retry-sessions-btn");
const sessionsEmpty = document.getElementById("sessions-empty");
const resetEmptyBtn = document.getElementById("reset-empty-btn");
const sessionsGrid = document.getElementById("sessions-grid");

// Booking form DOM
const bookingPanel = document.getElementById("booking-panel");
const selectedSessionInfo = document.getElementById("selected-session-info");
const bookingForm = document.getElementById("booking-form");
const bookingSessionIdInput = document.getElementById("booking-session-id");
const studentNameInput = document.getElementById("student-name");
const studentEmailInput = document.getElementById("student-email");
const bookingFormError = document.getElementById("booking-form-error");
const confirmBookingBtn = document.getElementById("confirm-booking-btn");
const closeBookingBtn = document.getElementById("close-booking-btn");
const cancelFormBtn = document.getElementById("cancel-form-btn");

// Bookings list DOM
const bookingFilterForm = document.getElementById("booking-filter-form");
const bookingEmailFilter = document.getElementById("booking-email-filter");
const clearBookingFilterBtn = document.getElementById("clear-booking-filter-btn");
const bookingCountText = document.getElementById("booking-count-text");
const bookingsPrompt = document.getElementById("bookings-prompt");
const bookingsLoading = document.getElementById("bookings-loading");
const bookingsError = document.getElementById("bookings-error");
const bookingsErrorMsg = document.getElementById("bookings-error-msg");
const retryBookingsBtn = document.getElementById("retry-bookings-btn");
const bookingsEmpty = document.getElementById("bookings-empty");
const bookingsList = document.getElementById("bookings-list");

// Local storage helpers for booking cancel tokens (never printed in UI)
function readCancelTokens() {
  try {
    const raw = localStorage.getItem(CANCEL_TOKENS_KEY);
    if (!raw) return {};
    const parsed = JSON.parse(raw);
    return parsed && typeof parsed === "object" ? parsed : {};
  } catch {
    return {};
  }
}

function saveCancelToken(bookingId, token) {
  if (!bookingId || !token) return;
  try {
    const tokens = readCancelTokens();
    tokens[String(bookingId)] = token;
    localStorage.setItem(CANCEL_TOKENS_KEY, JSON.stringify(tokens));
  } catch {
    // Ignore storage quota errors in restricted browsing modes
  }
}

function getCancelToken(bookingId) {
  const tokens = readCancelTokens();
  return tokens[String(bookingId)] || "";
}

function deleteCancelToken(bookingId) {
  try {
    const tokens = readCancelTokens();
    delete tokens[String(bookingId)];
    localStorage.setItem(CANCEL_TOKENS_KEY, JSON.stringify(tokens));
  } catch {
    // Ignore storage errors
  }
}

function escapeHtml(text) {
  const div = document.createElement("div");
  div.textContent = String(text ?? "");
  return div.innerHTML;
}

function extractApiError(data, fallback) {
  if (!data) return fallback;
  if (typeof data.detail === "string") return data.detail;
  if (Array.isArray(data.detail) && data.detail.length > 0) {
    return data.detail.map((err) => err.msg || "Invalid input").join("; ");
  }
  return fallback;
}

async function fetchWithTimeout(url, options = {}) {
  const controller = new AbortController();
  const timeoutId = setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS);
  try {
    return await fetch(url, { ...options, signal: controller.signal });
  } catch (err) {
    if (err.name === "AbortError") {
      throw new Error("Request timed out. Make sure the backend server is running on port 8000.");
    }
    throw err;
  } finally {
    clearTimeout(timeoutId);
  }
}

function showBanner(message, type = "success", moveFocus = false) {
  feedbackText.textContent = message;
  feedbackBanner.className = `banner ${type === "error" ? "banner-error" : "banner-success"}`;
  feedbackBanner.classList.remove("hidden");
  if (moveFocus) {
    feedbackBanner.focus();
  }
}

function hideBanner() {
  feedbackBanner.classList.add("hidden");
  feedbackText.textContent = "";
}

function setApiPill(statusType, text) {
  apiStatus.textContent = text;
  apiStatus.className = `pill pill-${statusType}`;
}

function showFormError(message, invalidField = null) {
  studentNameInput.removeAttribute("aria-invalid");
  studentEmailInput.removeAttribute("aria-invalid");
  bookingFormError.textContent = message;
  bookingFormError.classList.remove("hidden");
  if (invalidField) {
    invalidField.setAttribute("aria-invalid", "true");
    invalidField.focus();
  }
}

function clearFormError() {
  studentNameInput.removeAttribute("aria-invalid");
  studentEmailInput.removeAttribute("aria-invalid");
  bookingFormError.classList.add("hidden");
  bookingFormError.textContent = "";
}

async function checkHealth() {
  setApiPill("loading", "Checking API...");
  try {
    const res = await fetchWithTimeout(`${API_BASE}/health`);
    if (!res.ok) throw new Error(`Health check returned ${res.status}`);
    setApiPill("ok", "API Connected");
    return true;
  } catch {
    setApiPill("error", "API Offline");
    return false;
  }
}

function populateSubjectOptions(sessions) {
  if (state.subjectsLoaded) return;
  const subjects = [...new Set(sessions.map((s) => s.subject).filter(Boolean))].sort();
  subjects.forEach((subject) => {
    const opt = document.createElement("option");
    opt.value = subject;
    opt.textContent = subject;
    subjectFilter.appendChild(opt);
  });
  state.subjectsLoaded = true;
}

async function loadSessions() {
  sessionsLoading.classList.remove("hidden");
  sessionsError.classList.add("hidden");
  sessionsEmpty.classList.add("hidden");
  sessionsGrid.innerHTML = "";
  sessionCountText.textContent = "Loading sessions...";

  const params = new URLSearchParams();
  if (subjectFilter.value.trim()) params.set("subject", subjectFilter.value.trim());
  if (searchInput.value.trim()) params.set("q", searchInput.value.trim());
  const queryStr = params.toString() ? `?${params.toString()}` : "";

  try {
    const res = await fetchWithTimeout(`${API_BASE}/sessions${queryStr}`);
    if (!res.ok) {
      const errData = await res.json().catch(() => null);
      throw new Error(extractApiError(errData, `Server returned ${res.status}`));
    }

    const sessions = await res.json();
    state.sessions = sessions;
    setApiPill("ok", "API Connected");
    if (!queryStr) populateSubjectOptions(sessions);

    sessionsLoading.classList.add("hidden");

    if (sessions.length === 0) {
      sessionCountText.textContent = "0 sessions found";
      sessionsEmpty.classList.remove("hidden");
      return;
    }

    sessionCountText.textContent = `Showing ${sessions.length} study session${sessions.length > 1 ? "s" : ""}`;
    renderSessions(sessions);
  } catch (err) {
    sessionsLoading.classList.add("hidden");
    sessionCountText.textContent = "Failed to load sessions";
    sessionsErrorMsg.textContent = `Could not reach StudySwap API (${err.message}). Make sure Uvicorn is running on port 8000.`;
    sessionsError.classList.remove("hidden");
    setApiPill("error", "API Offline");
  }
}

function renderSessions(sessions) {
  sessionsGrid.innerHTML = sessions
    .map((s) => {
      const isFull = s.seats_left <= 0;
      const badgeClass = isFull ? "pill-full" : s.seats_left === 1 ? "pill-warn" : "pill-ok";
      const badgeLabel = isFull
        ? "Full (0 left)"
        : `${s.seats_left} seat${s.seats_left > 1 ? "s" : ""} left`;

      return `
        <article class="session-card">
          <div>
            <div class="session-card-top">
              <span class="subject-tag">${escapeHtml(s.subject)}</span>
              <span class="pill ${badgeClass}">${badgeLabel}</span>
            </div>
            <h3>${escapeHtml(s.title)}</h3>
          </div>

          <ul class="meta-list">
            <li><strong>Mentor:</strong> ${escapeHtml(s.mentor_name)}</li>
            <li><strong>Time:</strong> ${escapeHtml(s.session_time)}</li>
            <li><strong>Location:</strong> ${escapeHtml(s.location)}</li>
          </ul>

          <div class="session-card-footer">
            <span class="capacity-text">${s.booked_count} / ${s.capacity} booked</span>
            <button
              type="button"
              class="btn btn-primary book-trigger-btn"
              data-session-id="${s.id}"
              ${isFull ? "disabled" : ""}
            >
              ${isFull ? "Session Full" : "Book Seat"}
            </button>
          </div>
        </article>
      `;
    })
    .join("");
}

function openBookingForm(sessionId, triggerEl = null) {
  const session = state.sessions.find((s) => s.id === Number(sessionId));
  if (!session) return;

  state.selectedSession = session;
  state.lastBookTrigger = triggerEl;
  bookingSessionIdInput.value = session.id;
  selectedSessionInfo.textContent = `${session.title} (${session.subject}) — ${session.seats_left} seat(s) left`;
  clearFormError();
  bookingPanel.classList.remove("hidden");
  bookingPanel.scrollIntoView({ behavior: "smooth", block: "nearest" });
  studentNameInput.focus();
}

function closeBookingForm(restoreFocus = true) {
  const prevTrigger = state.lastBookTrigger;
  bookingPanel.classList.add("hidden");
  bookingForm.reset();
  clearFormError();
  state.selectedSession = null;
  state.lastBookTrigger = null;
  if (restoreFocus && prevTrigger && document.contains(prevTrigger) && !prevTrigger.disabled) {
    prevTrigger.focus();
  }
}

async function handleBookingSubmit(event) {
  event.preventDefault();
  if (state.isBooking) return;

  clearFormError();
  hideBanner();

  const sessionId = Number(bookingSessionIdInput.value);
  const studentName = studentNameInput.value.trim();
  const studentEmail = studentEmailInput.value.trim().toLowerCase();

  if (studentName.length < 2) {
    showFormError("Please enter a valid student name (at least 2 characters).", studentNameInput);
    return;
  }

  if (!studentEmail || !/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(studentEmail)) {
    showFormError("Please enter a valid student email address.", studentEmailInput);
    return;
  }

  state.isBooking = true;
  confirmBookingBtn.disabled = true;
  confirmBookingBtn.textContent = "Booking...";

  try {
    const res = await fetchWithTimeout(`${API_BASE}/bookings`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        session_id: sessionId,
        student_name: studentName,
        student_email: studentEmail,
      }),
    });

    const data = await res.json().catch(() => null);
    if (!res.ok) {
      throw new Error(extractApiError(data, `Booking failed (${res.status}). Please check your details.`));
    }

    if (data.cancel_token) {
      saveCancelToken(data.id, data.cancel_token);
    }

    const bookedTitle = state.selectedSession ? state.selectedSession.title : `Session #${sessionId}`;
    bookingEmailFilter.value = studentEmail;
    closeBookingForm(false);
    showBanner(
      `Booked "${bookedTitle}" (Booking #${data.id}). Your cancel key is saved locally in this browser.`,
      "success",
      true
    );
    await Promise.all([loadSessions(), loadBookings()]);
  } catch (err) {
    showFormError(err.message);
  } finally {
    state.isBooking = false;
    confirmBookingBtn.disabled = false;
    confirmBookingBtn.textContent = "Confirm Booking";
  }
}

function showBookingsPrompt(message = null) {
  bookingsLoading.classList.add("hidden");
  bookingsError.classList.add("hidden");
  bookingsEmpty.classList.add("hidden");
  bookingsList.innerHTML = "";
  bookingCountText.textContent = "Enter your email to view bookings";
  if (message) {
    bookingsPrompt.querySelector("p").textContent = message;
  } else {
    bookingsPrompt.querySelector("p").textContent =
      "For privacy, bookings are only shown for the student email you look up above. Emails are returned masked.";
  }
  bookingsPrompt.classList.remove("hidden");
}

async function loadBookings() {
  const email = bookingEmailFilter.value.trim().toLowerCase();
  if (!email) {
    showBookingsPrompt();
    return;
  }

  if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email)) {
    bookingsPrompt.classList.add("hidden");
    bookingsLoading.classList.add("hidden");
    bookingsEmpty.classList.add("hidden");
    bookingsList.innerHTML = "";
    bookingCountText.textContent = "Invalid email filter";
    bookingsErrorMsg.textContent = "Please enter a valid student email address to look up your bookings.";
    bookingsError.classList.remove("hidden");
    bookingEmailFilter.focus();
    return;
  }

  bookingsPrompt.classList.add("hidden");
  bookingsLoading.classList.remove("hidden");
  bookingsError.classList.add("hidden");
  bookingsEmpty.classList.add("hidden");
  bookingsList.innerHTML = "";
  bookingCountText.textContent = "Loading bookings...";

  const params = new URLSearchParams({ student_email: email });

  try {
    const res = await fetchWithTimeout(`${API_BASE}/bookings?${params.toString()}`);
    if (!res.ok) {
      const errData = await res.json().catch(() => null);
      throw new Error(extractApiError(errData, `Server returned ${res.status}`));
    }

    const bookings = await res.json();
    state.bookings = bookings;
    bookingsLoading.classList.add("hidden");

    if (bookings.length === 0) {
      bookingCountText.textContent = "0 active bookings";
      bookingsEmpty.classList.remove("hidden");
      return;
    }

    bookingCountText.textContent = `${bookings.length} active booking${bookings.length > 1 ? "s" : ""}`;
    renderBookings(bookings);
  } catch (err) {
    bookingsLoading.classList.add("hidden");
    bookingCountText.textContent = "Failed to load bookings";
    bookingsErrorMsg.textContent = `Could not fetch bookings (${err.message}).`;
    bookingsError.classList.remove("hidden");
  }
}

function renderBookings(bookings) {
  bookingsList.innerHTML = bookings
    .map((b) => {
      const hasToken = Boolean(getCancelToken(b.id));
      const noteText = hasToken
        ? "Cancel key saved in this browser."
        : "No cancel key saved in this browser (enter token to cancel).";

      return `
        <div class="booking-row" data-booking-row-id="${b.id}">
          <div class="booking-row-main">
            <div class="booking-info">
              <h3>#${b.id} — ${escapeHtml(b.session_title)}</h3>
              <p class="booking-meta">
                <strong>${escapeHtml(b.student_name)}</strong> (${escapeHtml(b.student_email)}) &bull; ${escapeHtml(b.session_time)}
              </p>
              <p class="booking-token-note">${noteText}</p>
            </div>
            <div class="booking-actions">
              ${
                hasToken
                  ? `
                    <button
                      type="button"
                      class="btn btn-secondary copy-token-btn"
                      data-booking-id="${b.id}"
                    >
                      Copy Key
                    </button>
                    <button
                      type="button"
                      class="btn btn-danger cancel-booking-btn"
                      data-booking-id="${b.id}"
                      data-session-title="${escapeHtml(b.session_title)}"
                    >
                      Cancel Booking
                    </button>
                  `
                  : `
                    <button
                      type="button"
                      class="btn btn-danger toggle-token-box-btn"
                      data-booking-id="${b.id}"
                      aria-expanded="false"
                    >
                      Cancel with Token
                    </button>
                  `
              }
            </div>
          </div>

          ${
            hasToken
              ? ""
              : `
                <form class="token-cancel-box hidden" data-booking-id="${b.id}" data-session-title="${escapeHtml(b.session_title)}">
                  <input
                    type="password"
                    class="manual-token-input"
                    placeholder="Paste cancel token..."
                    aria-label="Cancel token for booking ${b.id}"
                    autocomplete="off"
                  />
                  <button type="submit" class="btn btn-danger">Confirm Cancel</button>
                  <button type="button" class="btn btn-ghost close-token-box-btn">Close</button>
                </form>
              `
          }
        </div>
      `;
    })
    .join("");
}

function closeAllTokenBoxes(restoreFocus = false) {
  let closedAny = false;
  bookingsList.querySelectorAll(".token-cancel-box:not(.hidden)").forEach((box) => {
    box.classList.add("hidden");
    const row = box.closest(".booking-row");
    const toggleBtn = row ? row.querySelector(".toggle-token-box-btn") : null;
    if (toggleBtn) toggleBtn.setAttribute("aria-expanded", "false");
    closedAny = true;
  });
  if (closedAny && restoreFocus && state.activeTokenTrigger && document.contains(state.activeTokenTrigger)) {
    state.activeTokenTrigger.focus();
  }
  state.activeTokenTrigger = null;
}

async function cancelBookingRequest(bookingId, sessionTitle, token, buttonEl) {
  if (!buttonEl || buttonEl.dataset.busy === "true") return;
  hideBanner();

  const originalText = buttonEl.textContent;
  buttonEl.dataset.busy = "true";
  buttonEl.disabled = true;
  buttonEl.textContent = "Cancelling...";

  try {
    const headers = {};
    if (token) headers["X-Cancel-Token"] = token;

    const res = await fetchWithTimeout(`${API_BASE}/bookings/${bookingId}`, {
      method: "DELETE",
      headers,
    });

    const data = await res.json().catch(() => null);
    if (!res.ok) {
      throw new Error(extractApiError(data, `Could not cancel booking (${res.status}).`));
    }

    deleteCancelToken(bookingId);
    showBanner(`Booking #${bookingId} for "${sessionTitle}" cancelled. Seat released!`, "success", true);
    await Promise.all([loadSessions(), loadBookings()]);
  } catch (err) {
    showBanner(`Cancel failed: ${err.message}`, "error", true);
    if (document.contains(buttonEl)) {
      buttonEl.dataset.busy = "false";
      buttonEl.disabled = false;
      buttonEl.textContent = originalText;
    }
  }
}

// Event Listeners
dismissBannerBtn.addEventListener("click", hideBanner);

refreshAllBtn.addEventListener("click", async () => {
  hideBanner();
  await checkHealth();
  await Promise.all([loadSessions(), bookingEmailFilter.value.trim() ? loadBookings() : Promise.resolve()]);
});

filterForm.addEventListener("submit", (e) => {
  e.preventDefault();
  loadSessions();
});

subjectFilter.addEventListener("change", () => loadSessions());

clearFilterBtn.addEventListener("click", () => {
  searchInput.value = "";
  subjectFilter.value = "";
  loadSessions();
});

resetEmptyBtn.addEventListener("click", () => {
  searchInput.value = "";
  subjectFilter.value = "";
  loadSessions();
});

retrySessionsBtn.addEventListener("click", async () => {
  await checkHealth();
  await loadSessions();
});

sessionsGrid.addEventListener("click", (e) => {
  const btn = e.target.closest(".book-trigger-btn");
  if (!btn) return;
  openBookingForm(btn.dataset.sessionId, btn);
});

bookingForm.addEventListener("submit", handleBookingSubmit);
closeBookingBtn.addEventListener("click", () => closeBookingForm(true));
cancelFormBtn.addEventListener("click", () => closeBookingForm(true));

bookingFilterForm.addEventListener("submit", (e) => {
  e.preventDefault();
  if (!bookingEmailFilter.value.trim()) {
    showBookingsPrompt("Enter your student email above to look up your bookings.");
    bookingEmailFilter.focus();
    return;
  }
  loadBookings();
});

clearBookingFilterBtn.addEventListener("click", () => {
  bookingEmailFilter.value = "";
  showBookingsPrompt();
  bookingEmailFilter.focus();
});

retryBookingsBtn.addEventListener("click", () => loadBookings());

bookingsList.addEventListener("click", async (e) => {
  const copyBtn = e.target.closest(".copy-token-btn");
  if (copyBtn) {
    const token = getCancelToken(copyBtn.dataset.bookingId);
    if (!token) return;
    try {
      await navigator.clipboard.writeText(token);
      showBanner(`Cancel key copied for booking #${copyBtn.dataset.bookingId} (not displayed here for privacy).`, "success");
    } catch {
      showBanner("Clipboard blocked by browser. Cancel directly with the Cancel Booking button.", "error");
    }
    return;
  }

  const cancelBtn = e.target.closest(".cancel-booking-btn");
  if (cancelBtn) {
    const id = cancelBtn.dataset.bookingId;
    const token = getCancelToken(id);
    await cancelBookingRequest(id, cancelBtn.dataset.sessionTitle, token, cancelBtn);
    return;
  }

  const toggleBtn = e.target.closest(".toggle-token-box-btn");
  if (toggleBtn) {
    const row = toggleBtn.closest(".booking-row");
    const box = row ? row.querySelector(".token-cancel-box") : null;
    if (!box) return;
    const willOpen = box.classList.contains("hidden");
    closeAllTokenBoxes(false);
    if (willOpen) {
      box.classList.remove("hidden");
      toggleBtn.setAttribute("aria-expanded", "true");
      state.activeTokenTrigger = toggleBtn;
      const input = box.querySelector(".manual-token-input");
      if (input) input.focus();
    }
    return;
  }

  const closeBoxBtn = e.target.closest(".close-token-box-btn");
  if (closeBoxBtn) {
    closeAllTokenBoxes(true);
  }
});

bookingsList.addEventListener("submit", async (e) => {
  const form = e.target.closest(".token-cancel-box");
  if (!form) return;
  e.preventDefault();
  const input = form.querySelector(".manual-token-input");
  const submitBtn = form.querySelector("button[type='submit']");
  const token = input ? input.value.trim() : "";
  await cancelBookingRequest(form.dataset.bookingId, form.dataset.sessionTitle, token, submitBtn);
});

// Keyboard Escape closes open booking panel or inline cancel-token box
document.addEventListener("keydown", (e) => {
  if (e.key !== "Escape") return;
  if (!bookingPanel.classList.contains("hidden")) {
    closeBookingForm(true);
  } else {
    closeAllTokenBoxes(true);
  }
});

// Initial Boot
async function init() {
  showBookingsPrompt();
  await checkHealth();
  await loadSessions();
}

init();