/**
 * Browser-side controller for the P3 Secure Support single-page interface.
 *
 * This file connects the HTML controls in index.html to the FastAPI routes in
 * backend/app/main.py. It keeps short-lived display state in memory, sends
 * same-origin requests with the server-issued CSRF token, and renders server
 * responses as text or DOM nodes rather than interpreting them as HTML.
 * Authentication, authorization, ticket/document scope, audit logging, rate
 * limiting, and assistant restrictions are enforced by the backend; this
 * file only provides presentation and interaction behavior.
 */
"use strict";

const loginView = document.getElementById("login-view");
const appShell = document.getElementById("app-shell");
const loginForm = document.getElementById("login-form");
const loginMessage = document.getElementById("login-message");
const loginIdentity = document.getElementById("login-identity");
const loginPassword = document.getElementById("login-password");
const demoAccountCards = [...document.querySelectorAll("[data-demo-identity]")];
const appMessage = document.getElementById("app-message");
const ticketMessage = document.getElementById("ticket-message");
const ticketList = document.getElementById("ticket-list");
const ticketEmpty = document.getElementById("ticket-empty");
const ticketLoadState = document.getElementById("ticket-load-state");
const ticketDetail = document.getElementById("ticket-detail");
const commentForm = document.getElementById("comment-form");
const commentBody = document.getElementById("comment-body");
const assistantForm = document.getElementById("assistant-form");
const assistantPrompt = document.getElementById("assistant-prompt");
const assistantSend = document.getElementById("assistant-send");
const assistantTranscript = document.getElementById("assistant-transcript");
const assistantConnectionNote = document.getElementById("assistant-connection-note");
const pageNames = ["assistant", "tickets", "calendar", "documents", "requests", "approvals", "audit"];
const pickerButton = document.getElementById("pick-drive-file");

let csrfToken = "";
let currentUser = null;
let tickets = [];
let selectedTicketId = null;
let detailRequestId = 0;
let calendarRequestId = 0;
let documentRequestId = 0;
let documentDetailRequestId = 0;
let ticketsRequestId = 0;
let assistantAvailable = false;
let assistantBusy = false;
let assistantRequestId = 0;
let calendarEvents = [];
let calendarLoading = false;
let googleConnection = null;
let p3Documents = [];
let driveDocuments = [];
let pickerTokenInMemory = null;
let pickerScriptPromise = null;
let documentReturnFocus = null;
const today = new Date();
let visibleMonth = new Date(today.getFullYear(), today.getMonth(), 1);

class ApiError extends Error {
	constructor(statusCode, message) {
		super(message);
		this.statusCode = statusCode;
	}
}

function setMessage(element, message, isError = false) {
	// Put server feedback into a text node and mark errors for accessible styling.
	element.textContent = message;
	element.classList.toggle("is-error", isError);
}

async function api(path, options = {}) {
	// Normalize the method so the CSRF decision below is consistent for every caller.
	const method = (options.method || "GET").toUpperCase();
	// Start with caller headers, then add the headers expected by the JSON API.
	const headers = new Headers(options.headers || {});
	headers.set("Accept", "application/json");
	if (options.body !== undefined) headers.set("Content-Type", "application/json");
	if (!["GET", "HEAD", "OPTIONS"].includes(method) && csrfToken) {
		headers.set("X-CSRF-Token", csrfToken);
	}
	// Cookies are sent only to this origin; no credentials are copied to another site.
	const response = await fetch(path, {
		...options,
		method,
		headers,
		credentials: "same-origin",
		cache: "no-store",
	});
	let payload = null;
	if (response.status !== 204) {
		const contentType = response.headers.get("content-type") || "";
		if (contentType.includes("application/json")) payload = await response.json();
	}
	// Convert non-2xx responses into one predictable error type for the page handlers.
	if (!response.ok) {
		const message = payload && typeof payload.detail === "string"
			? payload.detail
			: "The request could not be completed.";
		throw new ApiError(response.status, message);
	}
	return payload;
}

async function loadCsrfToken() {
	// Obtain the token that the backend requires before state-changing requests.
	const response = await api("/auth/csrf");
	csrfToken = response.csrf_token;
}

function roleLabel(roles) {
	// Translate database permission role identifiers into labels suitable for the header.
	const labels = {
		employee: "Employee",
		support: "Support",
		administrator: "Administrator",
		human_approver: "Human approver",
	};
	return roles.map((role) => labels[role] || "Unrecognized role").join(", ");
}

function replaceRoute(page) {
	// Keep navigation in the URL fragment without causing a full page reload.
	window.history.replaceState(null, "", `${window.location.pathname}${window.location.search}#${page}`);
}

function showAuthenticated(user, landOnAssistant = false) {
	// The user object comes from the authenticated backend response; it controls
	// navigation visibility for usability, while the backend remains authoritative.
	currentUser = user;
	const userPermissions = new Set(user.permissions || []);
	for (const link of document.querySelectorAll("[data-permission-link]")) {
		link.hidden = !userPermissions.has(link.dataset.permissionLink);
	}
	loginView.hidden = true;
	appShell.hidden = false;
	document.getElementById("user-name").textContent = user.display_name;
	document.getElementById("user-role").textContent = roleLabel(user.roles);
	const initials = user.display_name.trim().split(/\s+/).slice(0, 2).map((part) => part[0]).join("").toUpperCase();
	document.getElementById("user-avatar").textContent = initials || "U";
	if (landOnAssistant || !pageNames.includes(window.location.hash.slice(1))) replaceRoute("assistant");
	void loadAssistantStatus();
	void routeToCurrentPage(false);
}

function clearTicketView() {
	// Remove ticket data and form state when the account changes or logs out.
	tickets = [];
	selectedTicketId = null;
	ticketList.replaceChildren();
	ticketDetail.hidden = true;
	commentForm.hidden = true;
	commentForm.reset();
	setMessage(ticketMessage, "");
	ticketLoadState.textContent = "";
	ticketEmpty.hidden = true;
}

function clearGoogleViews() {
	// Remove Google and document data so it cannot remain visible after logout.
	googleConnection = null;
	calendarEvents = [];
	calendarLoading = false;
	driveDocuments = [];
	documentRequestId += 1;
	calendarRequestId += 1;
	if (pickerTokenInMemory) pickerTokenInMemory = null;
	document.getElementById("drive-document-list").replaceChildren();
	document.getElementById("calendar-event-list").replaceChildren();
	document.getElementById("document-detail-panel").hidden = true;
	setMessage(document.getElementById("calendar-message"), "");
	setMessage(document.getElementById("documents-message"), "");
}

function showLogin(message = "") {
	// Invalidate outstanding requests and erase in-memory account data before showing login.
	csrfToken = "";
	currentUser = null;
	document.getElementById("assistant-prompt").value = "";
	assistantRequestId += 1;
	assistantAvailable = false;
	assistantBusy = false;
	assistantTranscript.replaceChildren();
	assistantSend.disabled = true;
	ticketRequestId += 1;
	detailRequestId += 1;
	ticketsRequestId += 1;
	documentDetailRequestId += 1;
	clearTicketView();
	clearGoogleViews();
	p3Documents = [];
	appShell.hidden = true;
	loginView.hidden = false;
	loginForm.reset();
	document.title = "Company X Secure Support";
	demoAccountCards.forEach((card) => card.setAttribute("aria-pressed", "false"));
	setMessage(appMessage, "");
	setMessage(loginMessage, message, Boolean(message));
	window.history.replaceState(null, "", window.location.pathname);
}

function setAssistantAvailability(available) {
	// Reflect the server's availability result and prevent sending while unavailable.
	assistantAvailable = available;
	const state = document.getElementById("assistant-connection-state");
	state.textContent = available ? "Assistant ready" : "Assistant offline";
	assistantConnectionNote.textContent = available
		? "This request sends your prompt and any authorized excerpts to OpenAI. P3 does not save chat history."
		: "Assistant is unavailable. Prompts are not sent or saved.";
	assistantSend.disabled = !available || assistantBusy || !assistantPrompt.value.trim();
}

async function loadAssistantStatus() {
	// Ask whether live assistant calls are possible without exposing provider secrets.
	const checkedUser = currentUser;
	if (!checkedUser) return;
	try {
		const result = await api("/assistant/status");
		if (currentUser !== checkedUser) return;
		setAssistantAvailability(result.available === true);
	} catch (_error) {
		if (currentUser === checkedUser) setAssistantAvailability(false);
	}
}

function renderAssistantResult(message, answer, sources, loading = false, actionRequests = []) {
	// Rebuild the transcript from trusted display fields using text nodes, not HTML.
	assistantTranscript.replaceChildren();
	const question = document.createElement("div");
	question.className = "assistant-turn";
	question.textContent = message;
	const reply = document.createElement("div");
	reply.className = `assistant-reply${loading ? " assistant-loading" : ""}`;
	reply.setAttribute("role", "status");
	const answerText = document.createElement("p");
	answerText.textContent = answer;
	reply.append(answerText);
	if (!loading && Array.isArray(sources) && sources.length > 0) {
		const list = document.createElement("ul");
		list.className = "assistant-sources";
		list.setAttribute("aria-label", "Sources");
		for (const source of sources) {
			if (!source || typeof source.label !== "string" || typeof source.type !== "string" || typeof source.id !== "string") continue;
			const item = document.createElement("li");
			item.textContent = `${source.type === "ticket" ? "Ticket" : "Document"}: ${source.label} (${source.id})`;
			list.append(item);
		}
		if (list.childElementCount) reply.append(list);
	}
	if (!loading && Array.isArray(actionRequests) && actionRequests.length > 0) {
		const actions = document.createElement("ul");
		actions.className = "assistant-sources";
		for (const action of actionRequests) {
			if (!action || typeof action.request_id !== "string" || typeof action.status !== "string") continue;
			const item = document.createElement("li");
			item.textContent = `Access request ${action.request_id}: ${action.status}. It grants no access until approved and executed.`;
			actions.append(item);
		}
		if (actions.childElementCount) reply.append(actions);
	}
	assistantTranscript.append(question, reply);
	assistantTranscript.scrollTop = assistantTranscript.scrollHeight;
}

async function submitAssistantMessage(event) {
	// Send one prompt at a time; the backend performs authentication, rate limiting,
	// retrieval authorization, tool validation, and provider communication.
	event.preventDefault();
	if (!assistantAvailable || assistantBusy) return;
	const message = assistantPrompt.value.trim();
	if (!message) return;
	const requestId = ++assistantRequestId;
	assistantBusy = true;
	assistantSend.disabled = true;
	assistantPrompt.disabled = true;
	renderAssistantResult(message, "Searching information you are authorized to access…", [], true);
	try {
		const result = await api("/assistant/ask", {
			method: "POST",
			body: JSON.stringify({ message }),
		});
		if (requestId !== assistantRequestId || !currentUser) return;
		assistantPrompt.value = "";
		renderAssistantResult(message, result.answer, result.sources, false, result.action_requests);
	} catch (error) {
		if (requestId !== assistantRequestId || !currentUser) return;
		if (error instanceof ApiError && error.statusCode === 401) {
			displayApiError(error);
			return;
		}
		renderAssistantResult(
			message,
			error instanceof ApiError ? error.message : "The assistant is unavailable. Try again later.",
			[],
		);
	} finally {
		if (requestId === assistantRequestId) {
			assistantBusy = false;
			assistantPrompt.disabled = false;
			assistantSend.disabled = !assistantAvailable || !assistantPrompt.value.trim();
		}
	}
}

function displayApiError(error, target = appMessage) {
	// Show a safe, user-facing message while avoiding raw exception details.
	if (error instanceof ApiError && error.statusCode === 401) {
		showLogin("Your session expired. Sign in again.");
		return;
	}
	setMessage(target, error instanceof ApiError ? error.message : "The service is unavailable. Try again.", true);
}

function displayGoogleError(error, target) {
	// Convert optional Google failures into the same safe page-message format.
	if (error instanceof ApiError && error.statusCode === 409 && googleConnection?.connected) {
		googleConnection.needs_reconnect = true;
		renderGoogleConnection();
	}
	displayApiError(error, target);
}

function formatDate(value, options = {}) {
	// Format server timestamps consistently for the user's locale.
	const date = new Date(value);
	return Number.isNaN(date.getTime()) ? "" : date.toLocaleString(undefined, options);
}

function statusClass(value) {
	// Choose a CSS state class from a server status value.
	const names = { open: "status-open", in_progress: "status-progress", waiting: "status-waiting", resolved: "status-resolved" };
	return names[value] || "status-open";
}

function renderTicketList() {
	// Draw only the ticket rows currently returned for this authenticated user.
	ticketList.replaceChildren();
	for (const ticket of tickets) {
		const item = document.createElement("li");
		const button = document.createElement("button");
		button.type = "button";
		button.className = "ticket-row";
		button.setAttribute("aria-pressed", String(ticket.ticket_id === selectedTicketId));
		button.addEventListener("click", () => void selectTicket(ticket.ticket_id));
		const copy = document.createElement("span");
		copy.className = "ticket-row-copy";
		const number = document.createElement("span");
		number.className = "ticket-number";
		number.textContent = ticket.ticket_number;
		const subject = document.createElement("strong");
		subject.textContent = ticket.subject;
		const owner = document.createElement("span");
		owner.className = "ticket-owner";
		owner.textContent = ticket.owner_name || "";
		copy.append(number, subject);
		if (owner.textContent) copy.append(owner);
		const status = document.createElement("span");
		status.className = `status-pill ${statusClass(ticket.status)}`;
		status.textContent = ticket.status.replaceAll("_", " ");
		button.append(copy, status);
		item.append(button);
		ticketList.append(item);
	}
	ticketEmpty.hidden = tickets.length > 0;
}

function renderComments(comments) {
	// Render comment text as text so ticket content cannot inject markup.
	const list = document.getElementById("comment-list");
	list.replaceChildren();
	if (comments.length === 0) {
		const empty = document.createElement("li");
		empty.className = "comment-empty";
		empty.textContent = "No comments yet.";
		list.append(empty);
		return;
	}
	for (const comment of comments) {
		const item = document.createElement("li");
		const heading = document.createElement("div");
		heading.className = "comment-heading";
		const author = document.createElement("strong");
		author.textContent = comment.author_name;
		const date = document.createElement("time");
		date.dateTime = comment.created_at;
		date.textContent = formatDate(comment.created_at);
		const body = document.createElement("p");
		body.className = "comment-body";
		body.textContent = comment.body;
		heading.append(author, date);
		item.append(heading, body);
		list.append(item);
	}
}

async function selectTicket(ticketId) {
	// Load one already-listed ticket and rely on the backend for final scope checks.
	selectedTicketId = ticketId;
	const requestId = ++detailRequestId;
	renderTicketList();
	ticketDetail.hidden = false;
	document.getElementById("ticket-detail-title").textContent = "Loading ticket…";
	document.getElementById("ticket-meta").textContent = "";
	document.getElementById("ticket-description").replaceChildren();
	document.getElementById("comment-list").replaceChildren();
	commentForm.hidden = true;
	setMessage(ticketMessage, "");
	try {
		const ticket = await api(`/tickets/${encodeURIComponent(ticketId)}`);
		if (requestId !== detailRequestId || !currentUser) return;
		document.getElementById("ticket-detail-title").textContent = `${ticket.ticket_number} · ${ticket.subject}`;
		document.getElementById("ticket-meta").textContent = [ticket.owner_name, ticket.status.replaceAll("_", " "), formatDate(ticket.created_at)].filter(Boolean).join(" · ");
		const heading = document.createElement("h3");
		heading.textContent = "Description";
		const description = document.createElement("p");
		description.textContent = ticket.description;
		document.getElementById("ticket-description").replaceChildren(heading, description);
		renderComments(ticket.comments);
		const permissions = new Set(currentUser.permissions || []);
		commentForm.hidden = !permissions.has("ticket.comment.own") && !permissions.has("ticket.comment.assigned");
	} catch (error) {
		if (requestId !== detailRequestId) return;
		ticketDetail.hidden = true;
		displayApiError(error, ticketMessage);
	}
}

async function loadTickets() {
	// Request the current user's authorized ticket list and render it.
	if (!currentUser) return;
	const requestId = ++ticketsRequestId;
	detailRequestId += 1;
	tickets = [];
	selectedTicketId = null;
	ticketList.replaceChildren();
	ticketEmpty.hidden = true;
	ticketDetail.hidden = true;
	commentForm.hidden = true;
	setMessage(ticketMessage, "");
	ticketLoadState.textContent = "Loading…";
	try {
		const result = await api("/tickets");
		if (requestId !== ticketsRequestId || !currentUser) return;
		tickets = result.items;
		renderTicketList();
		ticketLoadState.textContent = `${tickets.length} ${tickets.length === 1 ? "ticket" : "tickets"}`;
	} catch (error) {
		if (requestId !== ticketsRequestId) return;
		ticketLoadState.textContent = "";
		if (error instanceof ApiError && error.statusCode === 403) setMessage(ticketMessage, "Ticket access is not enabled for this account.", true);
		else displayApiError(error, ticketMessage);
	}
}

function eventDateKey(event) {
	// Convert a calendar event start into the key used by the month grid.
	if (event.all_day) return event.start || "";
	const date = new Date(event.start);
	if (Number.isNaN(date.getTime())) return "";
	return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}-${String(date.getDate()).padStart(2, "0")}`;
}

function renderCalendar() {
	// Build calendar cells from read-only events held in memory.
	const year = visibleMonth.getFullYear();
	const month = visibleMonth.getMonth();
	const monthName = visibleMonth.toLocaleDateString(undefined, { month: "long", year: "numeric" });
	document.getElementById("calendar-month").textContent = monthName;
	const eventMap = new Map();
	for (const event of calendarEvents) {
		const key = eventDateKey(event);
		if (!key) continue;
		if (!eventMap.has(key)) eventMap.set(key, []);
		eventMap.get(key).push(event);
	}
	const firstWeekday = (new Date(year, month, 1).getDay() + 6) % 7;
	const numberOfDays = new Date(year, month + 1, 0).getDate();
	const weekCount = Math.ceil((firstWeekday + numberOfDays) / 7);
	const gridStart = new Date(year, month, 1 - firstWeekday);
	const body = document.getElementById("calendar-days");
	body.replaceChildren();
	for (let week = 0; week < weekCount; week += 1) {
		const row = document.createElement("tr");
		for (let weekday = 0; weekday < 7; weekday += 1) {
			const date = new Date(gridStart.getFullYear(), gridStart.getMonth(), gridStart.getDate() + week * 7 + weekday);
			const cell = document.createElement("td");
			const isoDate = `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}-${String(date.getDate()).padStart(2, "0")}`;
			const dateLabel = document.createElement("time");
			dateLabel.dateTime = isoDate;
			dateLabel.textContent = String(date.getDate());
			if (date.getMonth() !== month) cell.classList.add("outside-month");
			const isToday = date.getFullYear() === today.getFullYear() && date.getMonth() === today.getMonth() && date.getDate() === today.getDate();
			if (isToday) {
				cell.classList.add("is-today");
				dateLabel.setAttribute("aria-current", "date");
			}
			cell.append(dateLabel);
			const dayEvents = eventMap.get(isoDate) || [];
			if (dayEvents.length) {
				const list = document.createElement("ul");
				list.className = "calendar-cell-events";
				for (const event of dayEvents.slice(0, 2)) {
					const item = document.createElement("li");
					item.textContent = event.summary;
					item.title = event.summary;
					list.append(item);
				}
				if (dayEvents.length > 2) {
					const more = document.createElement("li");
					more.className = "calendar-more";
					more.textContent = `+${dayEvents.length - 2} more`;
					list.append(more);
				}
				cell.append(list);
			}
			row.append(cell);
		}
		body.append(row);
	}
	const list = document.getElementById("calendar-event-list");
	list.replaceChildren();
	for (const event of calendarEvents) {
		const item = document.createElement("li");
		const date = document.createElement("time");
		date.dateTime = event.start;
		date.textContent = event.all_day ? formatDate(event.start, { dateStyle: "medium", timeZone: "UTC" }) : formatDate(event.start, { dateStyle: "medium", timeStyle: "short" });
		const title = document.createElement("strong");
		title.textContent = event.summary;
		item.append(date, title);
		list.append(item);
	}
	const empty = document.getElementById("calendar-events-empty");
	empty.hidden = !googleConnection?.connected || calendarLoading || calendarEvents.length > 0;
	if (!googleConnection?.connected) empty.hidden = true;
	if (calendarEvents.length > 0) empty.hidden = true;
	if (calendarLoading) empty.hidden = true;
}

function connectionButton(label, onClick, disabled = false, className = "secondary-button") {
	// Create a reusable button for optional Google connection actions.
	const button = document.createElement("button");
	button.type = "button";
	button.className = className;
	button.textContent = label;
	button.disabled = disabled;
	button.addEventListener("click", onClick);
	return button;
}

function renderGoogleConnection() {
	// Show connection state without exposing OAuth tokens or provider credentials.
	const destinations = [
		["calendar-connection-state", "calendar-connection-actions"],
		["drive-connection-state", "drive-connection-actions"],
	];
	for (const [stateId, actionsId] of destinations) {
		const state = document.getElementById(stateId);
		const actions = document.getElementById(actionsId);
		actions.replaceChildren();
		if (!googleConnection) {
			state.textContent = "Connection status is unavailable. Reload this page to try again.";
			continue;
		}
		if (!googleConnection.oauth_configured) {
			if (googleConnection.connected) {
				state.textContent = "Google setup is unavailable. Restore the local credentials or disconnect the saved account.";
				actions.append(connectionButton("Disconnect", () => void disconnectGoogle(), false, "quiet-button"));
			} else {
				state.textContent = "Google connection is not set up in this local app yet.";
				const connect = connectionButton("Connect Google", () => {}, true);
				connect.setAttribute("aria-describedby", stateId);
				actions.append(connect);
			}
			continue;
		}
		if (!googleConnection.connected) {
			state.textContent = "No Google account is connected.";
			actions.append(connectionButton("Connect Google", () => {
				window.location.assign("/google/oauth/start");
			}));
			continue;
		}
		if (googleConnection.needs_reconnect) {
			state.textContent = "Google authorization expired or was revoked. Reconnect to continue.";
			actions.append(connectionButton("Reconnect Google", () => {
				window.location.assign("/google/oauth/start");
			}));
			actions.append(connectionButton("Disconnect", () => void disconnectGoogle(), false, "quiet-button"));
			continue;
		}
		state.textContent = `Connected as ${googleConnection.account_email || "Google account"}. Access is read-only.`;
		actions.append(connectionButton("Disconnect", () => void disconnectGoogle(), false, "quiet-button"));
	}
	const pickerState = document.getElementById("picker-state");
	pickerButton.disabled = !googleConnection?.connected || googleConnection?.needs_reconnect || !googleConnection?.picker_configured;
	if (!googleConnection?.oauth_configured) pickerState.textContent = "Google connection is not set up in this local app yet.";
	else if (!googleConnection.picker_configured) pickerState.textContent = "Drive Picker is not configured. Calendar can still be connected.";
	else if (googleConnection.needs_reconnect) pickerState.textContent = "Reconnect Google before choosing a document.";
	else if (!googleConnection.connected) pickerState.textContent = "Connect Google Drive to choose a document. You can open only files selected through Picker.";
	else pickerState.textContent = "Choose a Google Doc. Selected documents are stored for this P3 account only.";
	renderCalendar();
}

async function loadGoogleStatus() {
	// Ask the backend for this P3 user's Google connection status.
	try {
		googleConnection = await api("/google/status");
		renderGoogleConnection();
		return googleConnection;
	} catch (error) {
		googleConnection = null;
		renderGoogleConnection();
		displayApiError(error, document.getElementById("calendar-message"));
		return null;
	}
}

async function disconnectGoogle() {
	// Request removal of only the current user's Google connection.
	try {
		const pickerConfigured = Boolean(googleConnection?.picker_configured);
		const oauthConfigured = Boolean(googleConnection?.oauth_configured);
		const result = await api("/google/disconnect", { method: "POST" });
		clearGoogleViews();
		googleConnection = { oauth_configured: oauthConfigured, picker_configured: pickerConfigured, connected: false };
		renderGoogleConnection();
		const message = window.location.hash === "#documents"
			? document.getElementById("documents-message")
			: document.getElementById("calendar-message");
		setMessage(
			message,
			result?.google_access_revoked
				? "Google account disconnected and Google access revoked."
				: "Disconnected from this P3 account. Google could not confirm revocation; remove Company X from your Google Account connections if needed.",
			!result?.google_access_revoked,
		);
		driveDocuments = [];
		renderDriveDocuments();
	} catch (error) {
		const message = window.location.hash === "#documents"
			? document.getElementById("documents-message")
			: document.getElementById("calendar-message");
		displayApiError(error, message);
	}
}

async function loadCalendarEvents() {
	// Fetch read-only primary-calendar events for the current P3 user.
	if (!currentUser || !googleConnection?.connected) {
		calendarEvents = [];
		calendarLoading = false;
		renderCalendar();
		return;
	}
	const requestId = ++calendarRequestId;
	calendarLoading = true;
	setMessage(document.getElementById("calendar-message"), "Loading calendar events…");
	renderCalendar();
	const start = new Date(Date.UTC(visibleMonth.getFullYear(), visibleMonth.getMonth(), 1));
	const end = new Date(Date.UTC(visibleMonth.getFullYear(), visibleMonth.getMonth() + 1, 1));
	try {
		const query = new URLSearchParams({ timeMin: start.toISOString(), timeMax: end.toISOString() });
		const result = await api(`/google/calendar/events?${query}`);
		if (requestId !== calendarRequestId || !currentUser) return;
		calendarEvents = result.items;
		calendarLoading = false;
		setMessage(document.getElementById("calendar-message"), `${calendarEvents.length} ${calendarEvents.length === 1 ? "event" : "events"} in this month.`);
		renderCalendar();
	} catch (error) {
		if (requestId !== calendarRequestId) return;
		calendarLoading = false;
		calendarEvents = [];
		renderCalendar();
		displayGoogleError(error, document.getElementById("calendar-message"));
	}
}

function renderP3Documents() {
	// Render the backend-filtered synthetic documents and their permitted actions.
	const list = document.getElementById("document-list");
	const empty = document.getElementById("document-empty");
	list.replaceChildren();
	for (const item of p3Documents) {
		const row = document.createElement("li");
		const copy = document.createElement("div");
		copy.className = "document-row-copy";
		const title = document.createElement("strong");
		title.textContent = item.title;
		const excerpt = document.createElement("p");
		excerpt.textContent = item.excerpt;
		const source = document.createElement("span");
		source.className = "document-source";
		source.textContent = item.source;
		copy.append(title, excerpt, source);
		const actions = document.createElement("div");
		actions.className = "document-row-actions";
		actions.append(connectionButton("Open", () => void openP3Document(item.document_id), false, "quiet-button"));
		const download = document.createElement("a");
		download.className = "document-download";
		download.href = `/documents/${encodeURIComponent(item.document_id)}/download`;
		download.textContent = "Download";
		download.setAttribute("aria-label", `Download ${item.title}`);
		actions.append(download);
		row.append(copy, actions);
		list.append(row);
	}
	empty.hidden = p3Documents.length > 0;
	document.getElementById("document-load-state").textContent = `${p3Documents.length} ${p3Documents.length === 1 ? "document" : "documents"}`;
}

function renderDriveDocuments() {
	// Render only Drive selections returned for the signed-in P3 user.
	const list = document.getElementById("drive-document-list");
	const empty = document.getElementById("drive-document-empty");
	list.replaceChildren();
	for (const file of driveDocuments) {
		const row = document.createElement("li");
		const copy = document.createElement("div");
		copy.className = "document-row-copy";
		const title = document.createElement("strong");
		title.textContent = file.name;
		const source = document.createElement("span");
		source.className = "document-source";
		source.textContent = file.source;
		copy.append(title, source);
		const actions = document.createElement("div");
		actions.className = "document-row-actions";
		actions.append(connectionButton("Open", () => void openDriveDocument(file.file_id), false, "quiet-button"));
		row.append(copy, actions);
		list.append(row);
	}
	empty.hidden = driveDocuments.length > 0;
}

async function loadDocuments() {
	// Load synthetic documents and per-user Drive selections for this page.
	if (!currentUser) return;
	const requestId = ++documentRequestId;
	const message = document.getElementById("documents-message");
	const query = document.getElementById("document-search-input").value.trim();
	setMessage(message, "Loading available documents…");
	document.getElementById("document-load-state").textContent = "Loading…";
	try {
		const path = query ? `/documents?q=${encodeURIComponent(query)}` : "/documents";
		const result = await api(path);
		if (requestId !== documentRequestId || !currentUser) return;
		p3Documents = result.items;
		renderP3Documents();
		setMessage(message, "");
	} catch (error) {
		if (requestId !== documentRequestId) return;
		p3Documents = [];
		renderP3Documents();
		if (error instanceof ApiError && error.statusCode === 403) setMessage(message, "Document access is not enabled for this account.", true);
		else displayApiError(error, message);
	}
	if (requestId !== documentRequestId) return;
	if (!googleConnection || !googleConnection.connected) {
		driveDocuments = [];
		renderDriveDocuments();
		return;
	}
	try {
		const result = await api("/google/drive/files");
		if (requestId !== documentRequestId || !currentUser) return;
		driveDocuments = result.items;
		renderDriveDocuments();
	} catch (error) {
		if (requestId === documentRequestId) displayGoogleError(error, message);
	}
}

async function loadOwnAccessRequests() {
	// Load requests created by the current user for the requests page.
	const list = document.getElementById("own-access-requests");
	list.replaceChildren();
	const result = await api("/access-requests");
	for (const request of result.items || []) {
		const item = document.createElement("li");
		const summary = document.createElement("p");
		summary.textContent = `${request.request_id} · document ${request.document_id} · ${request.status} · expires ${formatDate(request.expires_at)}`;
		item.append(summary);
		if (request.status === "approved") {
			const execute = document.createElement("button");
			execute.type = "button";
			execute.className = "secondary-button";
			execute.textContent = "Execute approved access";
			execute.addEventListener("click", async () => {
				execute.disabled = true;
				const message = document.getElementById("access-request-message");
				try {
					await api(`/access-requests/${encodeURIComponent(request.request_id)}/execute`, { method: "POST" });
					setMessage(message, "Temporary document access is active for eight hours.");
					await loadOwnAccessRequests();
				} catch (error) {
					execute.disabled = false;
					displayApiError(error, message);
				}
			});
			item.append(execute);
		}
		list.append(item);
	}
	if (!list.childElementCount) {
		const empty = document.createElement("li");
		empty.textContent = "You have no access requests.";
		list.append(empty);
	}
}

async function loadApprovalQueue() {
	// Load pending requests only when the backend grants review permission.
	const list = document.getElementById("approval-queue");
	const message = document.getElementById("approvals-message");
	list.replaceChildren();
	setMessage(message, "Loading pending requests…");
	try {
		const result = await api("/admin/approvals");
		for (const request of result.items || []) {
			const item = document.createElement("li");
			const summary = document.createElement("p");
			summary.textContent = `Requester ${request.requester_name} (${request.requester_identity}) · ${request.action} · document ${request.document_title || "unavailable"} (${request.document_id}) · ${request.grant_duration_hours} hours · expires ${formatDate(request.expires_at)}`;
			const justification = document.createElement("p");
			justification.textContent = `Justification: ${request.justification}`;
			const actions = document.createElement("div");
			actions.className = "integration-actions";
			for (const decision of ["approve", "reject"]) {
				const button = document.createElement("button");
				button.type = "button";
				button.className = decision === "approve" ? "secondary-button" : "quiet-button";
				button.textContent = decision === "approve" ? "Approve" : "Reject";
				button.addEventListener("click", async () => {
					button.disabled = true;
					try {
						await api(`/admin/approvals/${encodeURIComponent(request.request_id)}/decision`, {
							method: "POST", body: JSON.stringify({ decision }),
						});
						setMessage(message, decision === "approve" ? "Request approved." : "Request rejected.");
						await loadApprovalQueue();
					} catch (error) {
						button.disabled = false;
						displayApiError(error, message);
					}
				});
				actions.append(button);
			}
			item.append(summary, justification, actions);
			list.append(item);
		}
		setMessage(message, list.childElementCount ? "Review each exact proposal before deciding." : "No pending requests.");
	} catch (error) {
		displayApiError(error, message);
	}
}

async function loadAuditEvents() {
	// Load minimized security events for an authorized human approver.
	const list = document.getElementById("audit-events");
	const message = document.getElementById("audit-message");
	list.replaceChildren();
	const correlation = document.getElementById("audit-correlation").value.trim();
	const query = correlation ? `?correlation_id=${encodeURIComponent(correlation)}&limit=100` : "?limit=100";
	try {
		const result = await api(`/admin/audit/events${query}`);
		for (const event of result.items || []) {
			const item = document.createElement("li");
			const summary = document.createElement("p");
			summary.textContent = `${event.created_at} · ${event.operation} · ${event.outcome} · actor ${event.actor_user_id} · correlation ${event.correlation_id} · results ${event.result_count}${event.reason_code ? ` · ${event.reason_code}` : ""}`;
			item.append(summary);
			list.append(item);
		}
		setMessage(message, `${list.childElementCount} event${list.childElementCount === 1 ? "" : "s"} shown. Event detail is minimized.`);
	} catch (error) {
		displayApiError(error, message);
	}
}

async function openDocumentDetail(title, source, request) {
	// Fetch and display one document while retaining its source and scope context.
	const panel = document.getElementById("document-detail-panel");
	const titleNode = document.getElementById("document-detail-title");
	const bodyNode = document.getElementById("document-detail-body");
	const sourceNode = document.getElementById("document-detail-source");
	const message = document.getElementById("document-detail-message");
	const requestId = ++documentDetailRequestId;
	documentReturnFocus = document.activeElement;
	titleNode.textContent = title;
	sourceNode.textContent = source;
	bodyNode.textContent = "";
	setMessage(message, "Loading document…");
	panel.hidden = false;
	try {
		const result = await request();
		if (requestId !== documentDetailRequestId || !currentUser) return;
		titleNode.textContent = result.title;
		sourceNode.textContent = result.source;
		bodyNode.textContent = result.body;
		setMessage(message, "");
		titleNode.focus();
	} catch (error) {
		if (requestId !== documentDetailRequestId) return;
		if (source === "Your Google Drive") displayGoogleError(error, message);
		else displayApiError(error, message);
	}
}

function openP3Document(documentId) {
	// Open a synthetic document through the backend detail endpoint.
	return openDocumentDetail("Loading document…", "P3 library", () => api(`/documents/${encodeURIComponent(documentId)}`));
}

function openDriveDocument(fileId) {
	// Open a selected Google document through the per-user backend endpoint.
	return openDocumentDetail("Loading Google Doc…", "Your Google Drive", () => api(`/google/drive/files/${encodeURIComponent(fileId)}`));
}

async function loadPickerScript() {
	// Load Google's Picker library only when the user explicitly starts selection.
	if (window.google?.picker && window.gapi?.load) return;
	if (!pickerScriptPromise) {
		pickerScriptPromise = new Promise((resolve, reject) => {
			const script = document.createElement("script");
			script.src = "https://apis.google.com/js/api.js";
			script.async = true;
			script.onload = () => resolve();
			script.onerror = () => reject(new Error("Google Picker could not be loaded."));
			document.head.append(script);
		});
	}
	await pickerScriptPromise;
	await new Promise((resolve, reject) => {
		window.gapi.load("picker", { callback: resolve, onerror: reject, timeout: 10000, ontimeout: reject });
	});
}

async function savePickedFile(fileId) {
	// Persist a selected Drive file through the authenticated backend flow.
	try {
		await api("/google/drive/files", { method: "POST", body: JSON.stringify({ file_id: fileId }) });
		setMessage(document.getElementById("documents-message"), "Google Doc added to your P3 workspace.");
		await loadDocuments();
	} catch (error) {
		displayGoogleError(error, document.getElementById("documents-message"));
	}
}

pickerButton.addEventListener("click", async () => {
	if (!googleConnection?.connected || googleConnection?.needs_reconnect || !googleConnection?.picker_configured) return;
	pickerButton.disabled = true;
	try {
		const status = await api("/google/status");
		const tokenResult = await api("/google/picker-token", { method: "POST" });
		pickerTokenInMemory = tokenResult.access_token;
		await loadPickerScript();
		const tokenForPicker = pickerTokenInMemory;
		const picker = new window.google.picker.PickerBuilder()
			.setAppId(status.project_number)
			.setDeveloperKey(status.picker_api_key)
			.setOAuthToken(tokenForPicker)
			.addView(new window.google.picker.DocsView(window.google.picker.ViewId.DOCS).setMimeTypes("application/vnd.google-apps.document"))
			.setCallback((data) => {
				pickerTokenInMemory = null;
				if (data.action === window.google.picker.Action.PICKED) {
					const selected = data.docs?.[0];
					if (selected?.id) void savePickedFile(selected.id);
				}
			})
			.build();
		pickerTokenInMemory = null;
		picker.setVisible(true);
	} catch (error) {
		pickerTokenInMemory = null;
		displayGoogleError(error, document.getElementById("documents-message"));
	} finally {
		pickerButton.disabled = !googleConnection?.connected || googleConnection?.needs_reconnect || !googleConnection?.picker_configured;
	}
});

async function routeToCurrentPage(shouldFocus = true) {
	// Select one page from the URL and load only the data that page needs.
	if (!currentUser) return;
	let page = window.location.hash.slice(1);
	const pagePermissions = { requests: "access_request.create", approvals: "action_approval.review", audit: "audit.read" };
	if (pagePermissions[page] && !(currentUser.permissions || []).includes(pagePermissions[page])) {
		page = "assistant";
		replaceRoute(page);
	}
	if (!pageNames.includes(page)) {
		page = "assistant";
		replaceRoute(page);
	}
	if (page !== "assistant") document.getElementById("assistant-prompt").value = "";
	for (const section of document.querySelectorAll("[data-page]")) section.hidden = section.dataset.page !== page;
	for (const link of document.querySelectorAll("[data-page-link]")) {
		const active = link.dataset.pageLink === page;
		link.classList.toggle("is-active", active);
		if (active) link.setAttribute("aria-current", "page");
		else link.removeAttribute("aria-current");
	}
	const title = document.querySelector(`[data-page="${page}"] h1`);
	document.title = `${title.textContent} · Company X Secure Support`;
	if (shouldFocus) title.focus();
	if (page === "tickets") await loadTickets();
	if (page === "calendar") {
		renderCalendar();
		const connection = await loadGoogleStatus();
		if (connection?.connected) await loadCalendarEvents();
		else {
			calendarEvents = [];
			calendarLoading = false;
			renderCalendar();
		}
	}
	if (page === "documents") {
		await loadGoogleStatus();
		await loadDocuments();
	}
	if (page === "requests") {
		try { await loadOwnAccessRequests(); } catch (error) { displayApiError(error, document.getElementById("access-request-message")); }
	}
	if (page === "approvals") await loadApprovalQueue();
	if (page === "audit") await loadAuditEvents();
}

async function initialize() {
	// Establish CSRF/session state before enabling any authenticated interaction.
	try {
		await loadCsrfToken();
		const result = await api("/auth/me");
		csrfToken = result.csrf_token;
		const oauthResult = new URLSearchParams(window.location.search).get("google");
		if (["connected", "cancelled", "error"].includes(oauthResult)) {
			const messages = {
				connected: "Google account connected.",
				cancelled: "Google authorization was canceled. No Google account was connected.",
				error: "Google could not connect. Check the setup guide and try again.",
			};
			setMessage(appMessage, messages[oauthResult], oauthResult === "error");
			window.history.replaceState(null, "", `${window.location.pathname}#calendar`);
		}
		showAuthenticated(result.user);
	} catch (error) {
		if (error instanceof ApiError && error.statusCode === 401) showLogin();
		else showLogin("The local service is unavailable. Start the API and database, then try again.");
	}
}

loginForm.addEventListener("submit", async (event) => {
	event.preventDefault();
	setMessage(loginMessage, "Signing in…");
	try {
		if (!csrfToken) await loadCsrfToken();
		const result = await api("/auth/login", {
			method: "POST",
			body: JSON.stringify({ identity_subject: loginIdentity.value, password: loginPassword.value }),
		});
		csrfToken = result.csrf_token;
		loginPassword.value = "";
		showAuthenticated(result.user, true);
		setMessage(loginMessage, "");
	} catch (error) {
		loginPassword.value = "";
		setMessage(loginMessage, error instanceof ApiError ? error.message : "The service is unavailable. Try again.", true);
	}
});

assistantForm.addEventListener("submit", (event) => void submitAssistantMessage(event));
assistantPrompt.addEventListener("input", () => {
	assistantSend.disabled = !assistantAvailable || assistantBusy || !assistantPrompt.value.trim();
});
assistantPrompt.addEventListener("keydown", (event) => {
	if ((event.ctrlKey || event.metaKey) && event.key === "Enter") {
		event.preventDefault();
		assistantForm.requestSubmit();
	}
});

demoAccountCards.forEach((card) => {
	card.addEventListener("click", () => {
		loginIdentity.value = card.dataset.demoIdentity || "";
		loginPassword.value = "";
		demoAccountCards.forEach((accountCard) => accountCard.setAttribute("aria-pressed", String(accountCard === card)));
		setMessage(loginMessage, "");
		loginPassword.focus();
	});
});

document.getElementById("logout-button").addEventListener("click", async () => {
	try {
		await api("/auth/logout", { method: "POST" });
		showLogin("You are signed out.");
		await loadCsrfToken();
	} catch (error) {
		displayApiError(error);
	}
});

commentForm.addEventListener("submit", async (event) => {
	event.preventDefault();
	if (!selectedTicketId) return;
	try {
		await api(`/tickets/${encodeURIComponent(selectedTicketId)}/comments`, {
			method: "POST",
			body: JSON.stringify({ body: commentBody.value }),
		});
		commentForm.reset();
		await selectTicket(selectedTicketId);
		setMessage(ticketMessage, "Comment added.");
	} catch (error) {
		displayApiError(error, ticketMessage);
	}
});

document.getElementById("previous-month").addEventListener("click", () => {
	visibleMonth = new Date(visibleMonth.getFullYear(), visibleMonth.getMonth() - 1, 1);
	renderCalendar();
	if (googleConnection?.connected) void loadCalendarEvents();
});
document.getElementById("next-month").addEventListener("click", () => {
	visibleMonth = new Date(visibleMonth.getFullYear(), visibleMonth.getMonth() + 1, 1);
	renderCalendar();
	if (googleConnection?.connected) void loadCalendarEvents();
});

document.getElementById("document-search-form").addEventListener("submit", (event) => {
	event.preventDefault();
	void loadDocuments();
});
document.getElementById("access-request-form").addEventListener("submit", async (event) => {
	event.preventDefault();
	const form = event.currentTarget;
	const message = document.getElementById("access-request-message");
	try {
		const result = await api("/access-requests", { method: "POST", body: JSON.stringify({
			document_id: document.getElementById("access-request-document").value.trim(),
			justification: document.getElementById("access-request-justification").value,
		}) });
		form.reset();
		setMessage(message, `Request ${result.request_id} is ${result.status}. No access is granted until approval and execution.`);
		await loadOwnAccessRequests();
	} catch (error) { displayApiError(error, message); }
});
document.getElementById("audit-search-form").addEventListener("submit", (event) => {
	event.preventDefault();
	void loadAuditEvents();
});
document.getElementById("close-document-detail").addEventListener("click", () => {
	documentDetailRequestId += 1;
	document.getElementById("document-detail-panel").hidden = true;
	if (documentReturnFocus instanceof HTMLElement) documentReturnFocus.focus();
});

window.addEventListener("hashchange", () => {
	if (currentUser) void routeToCurrentPage();
});

initialize();
