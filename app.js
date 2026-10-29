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
const pageNames = ["assistant", "tickets", "calendar", "documents"];

let csrfToken = "";
let currentUser = null;
let tickets = [];
let selectedTicketId = null;
let ticketRequestId = 0;
let detailRequestId = 0;
const today = new Date();
let visibleMonth = new Date(today.getFullYear(), today.getMonth(), 1);

class ApiError extends Error {
	constructor(statusCode, message) {
		super(message);
		this.statusCode = statusCode;
	}
}

function setMessage(element, message, isError = false) {
	element.textContent = message;
	element.classList.toggle("is-error", isError);
}

async function api(path, options = {}) {
	const method = (options.method || "GET").toUpperCase();
	const headers = new Headers(options.headers || {});
	headers.set("Accept", "application/json");
	if (options.body !== undefined) headers.set("Content-Type", "application/json");
	if (!["GET", "HEAD", "OPTIONS"].includes(method) && csrfToken) {
		headers.set("X-CSRF-Token", csrfToken);
	}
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
	if (!response.ok) {
		const message = payload && typeof payload.detail === "string"
			? payload.detail
			: "The request could not be completed.";
		throw new ApiError(response.status, message);
	}
	return payload;
}

async function loadCsrfToken() {
	const response = await api("/auth/csrf");
	csrfToken = response.csrf_token;
}

function roleLabel(roles) {
	const labels = {
		employee: "Employee",
		support: "Support",
		administrator: "Administrator",
		human_approver: "Human approver",
	};
	return roles.map((role) => labels[role] || "Unrecognized role").join(", ");
}

function replaceRoute(page) {
	window.history.replaceState(null, "", `${window.location.pathname}${window.location.search}#${page}`);
}

function showAuthenticated(user, landOnAssistant = false) {
	currentUser = user;
	loginView.hidden = true;
	appShell.hidden = false;
	document.getElementById("user-name").textContent = user.display_name;
	document.getElementById("user-role").textContent = roleLabel(user.roles);
	const initials = user.display_name.trim().split(/\s+/).slice(0, 2).map((part) => part[0]).join("").toUpperCase();
	document.getElementById("user-avatar").textContent = initials || "U";

	if (landOnAssistant || !pageNames.includes(window.location.hash.slice(1))) {
		replaceRoute("assistant");
	}
	void routeToCurrentPage(false);
}

function clearTicketView() {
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

function showLogin(message = "") {
	csrfToken = "";
	currentUser = null;
	document.getElementById("assistant-prompt").value = "";
	ticketRequestId += 1;
	detailRequestId += 1;
	clearTicketView();
	appShell.hidden = true;
	loginView.hidden = false;
	loginForm.reset();
	document.title = "Company X Secure Support";
	demoAccountCards.forEach((card) => card.setAttribute("aria-pressed", "false"));
	setMessage(appMessage, "");
	setMessage(loginMessage, message, Boolean(message));
	window.history.replaceState(null, "", `${window.location.pathname}${window.location.search}`);
}

function displayApiError(error, target = appMessage) {
	if (error instanceof ApiError && error.statusCode === 401) {
		showLogin("Your session expired. Sign in again.");
		return;
	}
	setMessage(target, error instanceof ApiError ? error.message : "The service is unavailable. Try again.", true);
}

function formatDate(value) {
	const date = new Date(value);
	return Number.isNaN(date.getTime()) ? "" : date.toLocaleString();
}

function statusClass(value) {
	const names = { open: "status-open", in_progress: "status-progress", waiting: "status-waiting", resolved: "status-resolved" };
	return names[value] || "status-open";
}

function renderTicketList() {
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
		document.getElementById("ticket-meta").textContent = [
			ticket.owner_name,
			ticket.status.replaceAll("_", " "),
			formatDate(ticket.created_at),
		].filter(Boolean).join(" · ");
		const descriptionHeading = document.createElement("h3");
		descriptionHeading.textContent = "Description";
		const description = document.createElement("p");
		description.textContent = ticket.description;
		document.getElementById("ticket-description").replaceChildren(descriptionHeading, description);
		renderComments(ticket.comments);

		const permissions = new Set(currentUser.permissions || []);
		commentForm.hidden = !permissions.has("ticket.comment.own") && !permissions.has("ticket.comment.synthetic");
	} catch (error) {
		if (requestId !== detailRequestId) return;
		ticketDetail.hidden = true;
		displayApiError(error, ticketMessage);
	}
}

async function loadTickets() {
	if (!currentUser) return;
	const requestId = ++ticketRequestId;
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
		if (requestId !== ticketRequestId || !currentUser) return;
		tickets = result.items;
		renderTicketList();
		ticketLoadState.textContent = `${tickets.length} ${tickets.length === 1 ? "ticket" : "tickets"}`;
	} catch (error) {
		if (requestId !== ticketRequestId) return;
		ticketLoadState.textContent = "";
		if (error instanceof ApiError && error.statusCode === 403) {
			setMessage(ticketMessage, "Ticket access is not enabled for this account.");
		} else {
			displayApiError(error, ticketMessage);
		}
	}
}

function renderCalendar() {
	const year = visibleMonth.getFullYear();
	const month = visibleMonth.getMonth();
	const monthName = visibleMonth.toLocaleDateString(undefined, { month: "long", year: "numeric" });
	document.getElementById("calendar-month").textContent = monthName;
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
			const dateLabel = document.createElement("time");
			const isoDate = `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}-${String(date.getDate()).padStart(2, "0")}`;
			dateLabel.dateTime = isoDate;
			dateLabel.textContent = String(date.getDate());
			if (date.getMonth() !== month) cell.className = "outside-month";
			const isToday = date.getFullYear() === today.getFullYear()
				&& date.getMonth() === today.getMonth()
				&& date.getDate() === today.getDate();
			if (isToday) {
				cell.classList.add("is-today");
				dateLabel.setAttribute("aria-current", "date");
			}
			cell.append(dateLabel);
			row.append(cell);
		}
		body.append(row);
	}
}

async function routeToCurrentPage(shouldFocus = true) {
	if (!currentUser) return;
	let page = window.location.hash.slice(1);
	if (!pageNames.includes(page)) {
		page = "assistant";
		replaceRoute(page);
	}
	if (page !== "assistant") document.getElementById("assistant-prompt").value = "";

	for (const section of document.querySelectorAll("[data-page]")) {
		section.hidden = section.dataset.page !== page;
	}
	for (const link of document.querySelectorAll("[data-page-link]")) {
		const isCurrent = link.dataset.pageLink === page;
		link.classList.toggle("is-active", isCurrent);
		if (isCurrent) link.setAttribute("aria-current", "page");
		else link.removeAttribute("aria-current");
	}

	const title = document.querySelector(`[data-page="${page}"] h1`);
	document.title = `${title.textContent} · Company X Secure Support`;
	if (shouldFocus) title.focus();
	if (page === "tickets") await loadTickets();
	if (page === "calendar") renderCalendar();
}

async function initialize() {
	try {
		await loadCsrfToken();
		const result = await api("/auth/me");
		csrfToken = result.csrf_token;
		showAuthenticated(result.user);
	} catch (error) {
		if (error instanceof ApiError && error.statusCode === 401) {
			showLogin();
		} else {
			showLogin("The local service is unavailable. Start the API and database, then try again.");
		}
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

demoAccountCards.forEach((card) => {
	card.addEventListener("click", () => {
		loginIdentity.value = card.dataset.demoIdentity || "";
		loginPassword.value = "";
		demoAccountCards.forEach((accountCard) => {
			accountCard.setAttribute("aria-pressed", String(accountCard === card));
		});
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
});
document.getElementById("next-month").addEventListener("click", () => {
	visibleMonth = new Date(visibleMonth.getFullYear(), visibleMonth.getMonth() + 1, 1);
	renderCalendar();
});

window.addEventListener("hashchange", () => {
	if (currentUser) void routeToCurrentPage();
});

initialize();
