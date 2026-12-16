const API_BASE = "http://127.0.0.1:8000";

const state = {
  sessions: [],
  bookings: [],
  subjectsLoaded: false,
  selectedSession: null,
};

// DOM references
const apiStatus = document.getElementById("api-status");
const refreshAllBtn = document.getElementById("refresh-all-btn");
const feedbackBanner = document.getElementById("feedback-banner");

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
const bookingsLoading = document.getElementById("bookings-loading");
const bookingsError = document.getElementById("bookings-error");
const bookingsErrorMsg = document.getElementById("bookings-error-msg");
const retryBookingsBtn = document.getElementById("retry-bookings-btn");
const bookingsEmpty = document.getElementById("bookings-empty");
const bookingsList = document.getElementById("bookings-list");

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

function showBanner(message, type = "success") {
  feedbackBanner.textContent = message;
  feedbackBanner.className = `banner ${type === "error" ? "banner-error" : "banner-success"}`;
  feedbackBanner.classList.remove("hidden");
}

function hideBanner() {
  feedbackBanner.classList.add("hidden");
}

function setApiPill(statusType, text) {
  apiStatus.textContent = text;
  apiStatus.className = `pill pill-${statusType}`;
}

async function checkHealth() {
  setApiPill("loading", "Checking API...");
  try {
    const res = await fetch(`${API_BASE}/health`);
    if (!res.ok) throw new Error("API health check failed");
    setApiPill("ok", "API Connected");
  } catch {
    setApiPill("error", "API Offline");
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
    const res = await fetch(`${API_BASE}/sessions${queryStr}`);
    if (!res.ok) {
      const errData = await res.json().catch(() => null);
      throw new Error(extractApiError(errData, `Server returned ${res.status}`));
    }

    const sessions = await res.json();
    state.sessions = sessions;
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
    sessionsErrorMsg.textContent = `Could not reach StudySwap API (${err.message}). Make sure uvicorn is running on port 8000.`;
    sessionsError.classList.remove("hidden");
    setApiPill("error", "API Offline");
  }
}

function renderSessions(sessions) {
  sessionsGrid.innerHTML = sessions
    .map((s) => {
      const isFull = s.seats_left <= 0;
      const badgeClass = isFull ? "pill-full" : s.seats_left === 1 ? "pill-warn" : "pill-ok";
      const badgeLabel = isFull ? "Full (0 left)" : `${s.seats_left} seat${s.seats_left > 1 ? "s" : ""} left`;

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

function openBookingForm(sessionId) {
  const session = state.sessions.find((s) => s.id === Number(sessionId));
  if (!session) return;

  state.selectedSession = session;
  bookingSessionIdInput.value = session.id;
  selectedSessionInfo.textContent = `${session.title} (${session.subject}) — ${session.seats_left} seat(s) left`;
  bookingFormError.classList.add("hidden");
  bookingPanel.classList.remove("hidden");
  bookingPanel.scrollIntoView({ behavior: "smooth", block: "nearest" });
  studentNameInput.focus();
}

function closeBookingForm() {
  bookingPanel.classList.add("hidden");
  bookingForm.reset();
  bookingFormError.classList.add("hidden");
  state.selectedSession = null;
}

async function handleBookingSubmit(event) {
  event.preventDefault();
  bookingFormError.classList.add("hidden");
  hideBanner();

  const sessionId = Number(bookingSessionIdInput.value);
  const studentName = studentNameInput.value.trim();
  const studentEmail = studentEmailInput.value.trim();

  if (studentName.length < 2) {
    bookingFormError.textContent = "Please enter a valid student name (at least 2 characters).";
    bookingFormError.classList.remove("hidden");
    return;
  }

  if (!studentEmail || !studentEmail.includes("@")) {
    bookingFormError.textContent = "Please enter a valid student email address.";
    bookingFormError.classList.remove("hidden");
    return;
  }

  confirmBookingBtn.disabled = true;
  confirmBookingBtn.textContent = "Booking...";

  try {
    const res = await fetch(`${API_BASE}/bookings`, {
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
      throw new Error(extractApiError(data, "Booking failed. Please check details."));
    }

    const bookedTitle = state.selectedSession ? state.selectedSession.title : `Session #${sessionId}`;
    closeBookingForm();
    showBanner(`Booked "${bookedTitle}" for ${data.student_name} (Booking #${data.id}). Capacity updated!`, "success");
    await Promise.all([loadSessions(), loadBookings()]);
  } catch (err) {
    bookingFormError.textContent = err.message;
    bookingFormError.classList.remove("hidden");
  } finally {
    confirmBookingBtn.disabled = false;
    confirmBookingBtn.textContent = "Confirm Booking";
  }
}

async function loadBookings() {
  bookingsLoading.classList.remove("hidden");
  bookingsError.classList.add("hidden");
  bookingsEmpty.classList.add("hidden");
  bookingsList.innerHTML = "";
  bookingCountText.textContent = "Loading bookings...";

  const params = new URLSearchParams();
  if (bookingEmailFilter.value.trim()) {
    params.set("student_email", bookingEmailFilter.value.trim());
  }
  const queryStr = params.toString() ? `?${params.toString()}` : "";

  try {
    const res = await fetch(`${API_BASE}/bookings${queryStr}`);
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
    .map(
      (b) => `
      <div class="booking-row">
        <div class="booking-info">
          <h3>#${b.id} — ${escapeHtml(b.session_title)}</h3>
          <p class="booking-meta">
            <strong>${escapeHtml(b.student_name)}</strong> (${escapeHtml(b.student_email)}) • ${escapeHtml(b.session_time)}
          </p>
        </div>
        <button
          type="button"
          class="btn btn-danger cancel-booking-btn"
          data-booking-id="${b.id}"
          data-session-title="${escapeHtml(b.session_title)}"
        >
          Cancel Booking
        </button>
      </div>
    `
    )
    .join("");
}

async function handleCancelBooking(bookingId, sessionTitle, buttonEl) {
  hideBanner();
  buttonEl.disabled = true;
  buttonEl.textContent = "Cancelling...";

  try {
    const res = await fetch(`${API_BASE}/bookings/${bookingId}`, {
      method: "DELETE",
    });

    const data = await res.json().catch(() => null);
    if (!res.ok) {
      throw new Error(extractApiError(data, "Could not cancel booking."));
    }

    showBanner(`Booking #${bookingId} for "${sessionTitle}" cancelled. Seat released!`, "success");
    await Promise.all([loadSessions(), loadBookings()]);
  } catch (err) {
    showBanner(`Cancel failed: ${err.message}`, "error");
    buttonEl.disabled = false;
    buttonEl.textContent = "Cancel Booking";
  }
}

// Event Listeners
refreshAllBtn.addEventListener("click", async () => {
  hideBanner();
  await checkHealth();
  await Promise.all([loadSessions(), loadBookings()]);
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
  openBookingForm(btn.dataset.sessionId);
});

bookingForm.addEventListener("submit", handleBookingSubmit);
closeBookingBtn.addEventListener("click", closeBookingForm);
cancelFormBtn.addEventListener("click", closeBookingForm);

bookingFilterForm.addEventListener("submit", (e) => {
  e.preventDefault();
  loadBookings();
});

clearBookingFilterBtn.addEventListener("click", () => {
  bookingEmailFilter.value = "";
  loadBookings();
});

retryBookingsBtn.addEventListener("click", () => loadBookings());

bookingsList.addEventListener("click", (e) => {
  const btn = e.target.closest(".cancel-booking-btn");
  if (!btn) return;
  handleCancelBooking(btn.dataset.bookingId, btn.dataset.sessionTitle, btn);
});

// Initial Boot
async function init() {
  await checkHealth();
  await Promise.all([loadSessions(), loadBookings()]);
}

init();