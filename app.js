"use strict";

const loginView = document.getElementById("login-view");
const appShell = document.getElementById("app-shell");
const loginForm = document.getElementById("login-form");
const loginMessage = document.getElementById("login-message");
const appMessage = document.getElementById("app-message");
const ticketRows = document.getElementById("ticket-rows");
const ticketEmpty = document.getElementById("ticket-empty");
const ticketLoadState = document.getElementById("ticket-load-state");
const ticketForm = document.getElementById("ticket-form");
const ticketFormMessage = document.getElementById("ticket-form-message");
const commentForm = document.getElementById("comment-form");
const commentBody = document.getElementById("comment-body");
const detailContent = document.getElementById("ticket-detail-content");
const nextStatus = document.getElementById("next-status");
const changeStatusButton = document.getElementById("change-status-button");

let csrfToken = "";
let currentUser = null;
let tickets = [];
let selectedTicketId = null;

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
		administrator: "Administrator",
		human_approver: "Human approver",
	};
	return roles.map((role) => labels[role] || "Unrecognized role").join(", ");
}

function showAuthenticated(user) {
	currentUser = user;
	loginView.hidden = true;
	appShell.hidden = false;
	document.getElementById("user-name").textContent = user.display_name;
	document.getElementById("welcome-name").textContent = user.display_name;
	document.getElementById("user-role").textContent = roleLabel(user.roles);
	document.getElementById("role-count").textContent = roleLabel(user.roles);
	const initials = user.display_name.trim().split(/\s+/).slice(0, 2).map((part) => part[0]).join("").toUpperCase();
	document.getElementById("user-avatar").textContent = initials || "U";
}

function showLogin(message = "") {
	csrfToken = "";
	currentUser = null;
	tickets = [];
	selectedTicketId = null;
	appShell.hidden = true;
	loginView.hidden = false;
	loginForm.reset();
	setMessage(loginMessage, message, Boolean(message));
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

function renderTickets() {
	ticketRows.replaceChildren();
	const filter = document.getElementById("ticket-search").value.trim().toLocaleLowerCase();
	const visibleTickets = tickets.filter((ticket) =>
		`${ticket.ticket_number} ${ticket.subject} ${ticket.status}`.toLocaleLowerCase().includes(filter),
	);
	for (const ticket of visibleTickets) {
		const row = document.createElement("tr");
		const numberCell = document.createElement("td");
		const openButton = document.createElement("button");
		openButton.type = "button";
		openButton.className = "ticket-id-button";
		openButton.textContent = ticket.ticket_number;
		openButton.addEventListener("click", () => selectTicket(ticket.ticket_id));
		numberCell.append(openButton);

		const subjectCell = document.createElement("td");
		const subject = document.createElement("strong");
		subject.textContent = ticket.subject;
		subjectCell.append(subject);

		const statusCell = document.createElement("td");
		const badge = document.createElement("span");
		badge.className = `status ${statusClass(ticket.status)}`;
		badge.textContent = ticket.status.replaceAll("_", " ");
		statusCell.append(badge);

		const createdCell = document.createElement("td");
		createdCell.textContent = formatDate(ticket.created_at);
		row.append(numberCell, subjectCell, statusCell, createdCell);
		ticketRows.append(row);
	}
	const isEmpty = visibleTickets.length === 0;
	ticketEmpty.hidden = !isEmpty;
	ticketEmpty.textContent = filter ? "No tickets match this filter." : "No tickets yet. Create one to get started.";
	document.getElementById("ticket-count").textContent = String(tickets.length);
	document.getElementById("open-count").textContent = String(tickets.filter((ticket) => ticket.status === "open").length);
	ticketLoadState.textContent = `${visibleTickets.length} shown`;
}

function renderComments(comments) {
	const list = document.createElement("ul");
	list.className = "comment-list";
	if (comments.length === 0) {
		const empty = document.createElement("li");
		empty.className = "text-muted";
		empty.textContent = "No comments yet.";
		list.append(empty);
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
		body.className = "untrusted-text";
		body.textContent = comment.body;
		heading.append(author, date);
		item.append(heading, body);
		list.append(item);
	}
	return list;
}

async function selectTicket(ticketId) {
	try {
		setMessage(appMessage, "Loading ticket…");
		const ticket = await api(`/tickets/${encodeURIComponent(ticketId)}`);
		selectedTicketId = ticket.ticket_id;
		const title = document.getElementById("detail-title");
		title.textContent = `${ticket.ticket_number} · ${ticket.subject}`;
		const descriptionHeading = document.createElement("h3");
		descriptionHeading.textContent = "Description";
		const description = document.createElement("p");
		description.className = "untrusted-text ticket-description";
		description.textContent = ticket.description;
		const commentsHeading = document.createElement("h3");
		commentsHeading.textContent = "Comments";
		detailContent.replaceChildren(descriptionHeading, description, commentsHeading, renderComments(ticket.comments));
		document.getElementById("current-status").textContent = ticket.status.replaceAll("_", " ");
		const allowed = Array.isArray(ticket.allowed_status_transitions) ? ticket.allowed_status_transitions : [];
		nextStatus.replaceChildren();
		for (const transition of allowed) {
			const option = document.createElement("option");
			option.value = transition;
			option.textContent = transition.replaceAll("_", " ");
			nextStatus.append(option);
		}
		if (allowed.length === 0) {
			const option = document.createElement("option");
			option.textContent = "No transitions configured";
			nextStatus.append(option);
		}
		nextStatus.disabled = allowed.length === 0;
		changeStatusButton.disabled = allowed.length === 0;
		commentForm.hidden = false;
		setMessage(appMessage, "");
	} catch (error) {
		displayApiError(error);
	}
}

async function refreshTickets() {
	ticketLoadState.textContent = "Loading…";
	try {
		const result = await api("/tickets");
		tickets = result.items;
		renderTickets();
		if (selectedTicketId && tickets.some((ticket) => ticket.ticket_id === selectedTicketId)) {
			await selectTicket(selectedTicketId);
		} else {
			selectedTicketId = null;
			commentForm.hidden = true;
			document.getElementById("detail-title").textContent = "Select a ticket";
			detailContent.replaceChildren();
			const empty = document.createElement("p");
			empty.className = "panel-empty";
			empty.textContent = "Choose a ticket from your queue to view its details and comments.";
			detailContent.append(empty);
			document.getElementById("current-status").textContent = "—";
		}
	} catch (error) {
		ticketLoadState.textContent = "Unavailable";
		displayApiError(error);
	}
}

async function initialize() {
	try {
		await loadCsrfToken();
		const result = await api("/auth/me");
		csrfToken = result.csrf_token;
		showAuthenticated(result.user);
		await refreshTickets();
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
	const identity = document.getElementById("login-identity").value;
	const passwordInput = document.getElementById("login-password");
	try {
		if (!csrfToken) await loadCsrfToken();
		const result = await api("/auth/login", {
			method: "POST",
			body: JSON.stringify({ identity_subject: identity, password: passwordInput.value }),
		});
		csrfToken = result.csrf_token;
		passwordInput.value = "";
		showAuthenticated(result.user);
		setMessage(loginMessage, "");
		setMessage(appMessage, "Signed in.");
		await refreshTickets();
	} catch (error) {
		passwordInput.value = "";
		setMessage(loginMessage, error instanceof ApiError ? error.message : "The service is unavailable. Try again.", true);
	}
});

document.getElementById("logout-button").addEventListener("click", async () => {
	try {
		await api("/auth/logout", { method: "POST" });
		csrfToken = "";
		showLogin("You are signed out.");
		await loadCsrfToken();
	} catch (error) {
		displayApiError(error);
	}
});

ticketForm.addEventListener("submit", async (event) => {
	event.preventDefault();
	const button = document.getElementById("create-ticket-button");
	button.disabled = true;
	setMessage(ticketFormMessage, "Creating ticket…");
	try {
		const created = await api("/tickets", {
			method: "POST",
			body: JSON.stringify({
				subject: document.getElementById("ticket-subject").value,
				description: document.getElementById("ticket-description").value,
			}),
		});
		ticketForm.reset();
		setMessage(ticketFormMessage, "Ticket created.");
		await refreshTickets();
		await selectTicket(created.ticket_id);
	} catch (error) {
		displayApiError(error, ticketFormMessage);
	} finally {
		button.disabled = false;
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
		setMessage(appMessage, "Comment added.");
	} catch (error) {
		displayApiError(error);
	}
});

changeStatusButton.addEventListener("click", async () => {
	if (!selectedTicketId || nextStatus.disabled) return;
	try {
		await api(`/tickets/${encodeURIComponent(selectedTicketId)}/status`, {
			method: "PATCH",
			body: JSON.stringify({ status: nextStatus.value }),
		});
		await refreshTickets();
	} catch (error) {
		displayApiError(error);
	}
});

document.getElementById("ticket-search-form").addEventListener("submit", (event) => event.preventDefault());
document.getElementById("ticket-search").addEventListener("input", renderTickets);

initialize();
