"use strict";

const loginView = document.getElementById("login-view");
const appShell = document.getElementById("app-shell");
const loginForm = document.getElementById("login-form");
const loginMessage = document.getElementById("login-message");
const loginIdentity = document.getElementById("login-identity");
const loginPassword = document.getElementById("login-password");
const demoAccountCards = [...document.querySelectorAll("[data-demo-identity]")];
const appMessage = document.getElementById("app-message");
const ticketRows = document.getElementById("ticket-rows");
const ticketEmpty = document.getElementById("ticket-empty");
const ticketLoadState = document.getElementById("ticket-load-state");
const ticketForm = document.getElementById("ticket-form");
const ticketFormMessage = document.getElementById("ticket-form-message");
const commentForm = document.getElementById("comment-form");
const commentBody = document.getElementById("comment-body");
const detailContent = document.getElementById("ticket-detail-content");
const ticketWorkspace = document.getElementById("ticket-workspace");
const adminPanel = document.getElementById("admin-panel");
const approverPanel = document.getElementById("approver-panel");
const demoAccountList = document.getElementById("demo-account-list");
const generatedPasswordPanel = document.getElementById("generated-password");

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
		support: "Support",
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
	const permissions = new Set(user.permissions || []);
	const canReadTickets = permissions.has("ticket.read.own") || permissions.has("ticket.read.synthetic");
	const canCreateTickets = permissions.has("ticket.create.own");
	const canManageAccounts = permissions.has("demo_accounts.read");
	const isApprover = user.roles.includes("human_approver");
	ticketWorkspace.hidden = !canReadTickets;
	adminPanel.hidden = !canManageAccounts;
	approverPanel.hidden = !isApprover;
	document.getElementById("ticket-search-form").hidden = !canReadTickets;
	document.getElementById("tickets-nav-link").hidden = !canReadTickets;
	document.getElementById("ticket-owner-heading").hidden = !permissions.has("ticket.read.synthetic");
	document.querySelector(".create-panel").hidden = !canCreateTickets;
	document.getElementById("workspace-description").textContent = canManageAccounts
		? "Manage synthetic demo accounts and their role assignments. Ticket contents remain outside your role's access."
		: permissions.has("ticket.read.synthetic")
			? "Review and comment on tickets owned by synthetic demo accounts for support purposes."
			: canCreateTickets
				? "Create tickets and view or comment on tickets you own."
				: "Your account is reserved for reviewing sensitive actions. That review workflow is not implemented yet.";
	document.getElementById("ticket-queue-kicker").textContent = permissions.has("ticket.read.synthetic") ? "Support queue" : "My queue";
	document.getElementById("tickets-title").textContent = permissions.has("ticket.read.synthetic") ? "Synthetic tickets" : "Your tickets";
	document.getElementById("ticket-table-caption").textContent = permissions.has("ticket.read.synthetic")
		? "Tickets owned by synthetic demo accounts"
		: "Tickets owned by your account";
	document.querySelector(".summary-label").textContent = permissions.has("ticket.read.synthetic") ? "Support tickets" : "Your tickets";
	document.querySelector(".summary-detail").textContent = permissions.has("ticket.read.synthetic")
		? "Tickets owned by synthetic demo accounts"
		: "Tickets owned by your account";
}

function showLogin(message = "") {
	csrfToken = "";
	currentUser = null;
	tickets = [];
	selectedTicketId = null;
	appShell.hidden = true;
	loginView.hidden = false;
	loginForm.reset();
	ticketWorkspace.hidden = true;
	adminPanel.hidden = true;
	approverPanel.hidden = true;
	generatedPasswordPanel.hidden = true;
	generatedPasswordPanel.replaceChildren();
	demoAccountCards.forEach((card) => card.setAttribute("aria-pressed", "false"));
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
		`${ticket.ticket_number} ${ticket.subject} ${ticket.owner_name || ""} ${ticket.status}`.toLocaleLowerCase().includes(filter),
	);
	const showOwner = !document.getElementById("ticket-owner-heading").hidden;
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
		const ownerCell = document.createElement("td");
		ownerCell.textContent = ticket.owner_name || "—";

		const statusCell = document.createElement("td");
		const badge = document.createElement("span");
		badge.className = `status ${statusClass(ticket.status)}`;
		badge.textContent = ticket.status.replaceAll("_", " ");
		statusCell.append(badge);

		const createdCell = document.createElement("td");
		createdCell.textContent = formatDate(ticket.created_at);
		if (showOwner) row.append(numberCell, subjectCell, ownerCell, statusCell, createdCell);
		else row.append(numberCell, subjectCell, statusCell, createdCell);
		ticketRows.append(row);
	}
	const isEmpty = visibleTickets.length === 0;
	ticketEmpty.hidden = !isEmpty;
	const canCreateTickets = (currentUser?.permissions || []).includes("ticket.create.own");
	ticketEmpty.textContent = filter
		? "No tickets match this filter."
		: canCreateTickets
			? "No tickets yet. Create one to get started."
			: "There are no synthetic tickets to support yet.";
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
		const parts = [];
		if ((currentUser?.permissions || []).includes("ticket.read.synthetic")) {
			const ownerHeading = document.createElement("h3");
			ownerHeading.textContent = "Ticket owner";
			const ownerName = document.createElement("p");
			ownerName.className = "text-muted";
			ownerName.textContent = ticket.owner_name || "Synthetic demo account";
			parts.push(ownerHeading, ownerName);
		}
		const commentsHeading = document.createElement("h3");
		commentsHeading.textContent = "Comments";
		detailContent.replaceChildren(...parts, descriptionHeading, description, commentsHeading, renderComments(ticket.comments));
		document.getElementById("current-status").textContent = ticket.status.replaceAll("_", " ");
		const permissions = new Set(currentUser?.permissions || []);
		commentForm.hidden = !permissions.has("ticket.comment.own") && !permissions.has("ticket.comment.synthetic");
		setMessage(appMessage, "");
	} catch (error) {
		displayApiError(error);
	}
}

async function refreshTickets() {
	if (!currentUser || ticketWorkspace.hidden) return;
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
		await loadRoleWorkspace();
	} catch (error) {
		if (error instanceof ApiError && error.statusCode === 401) {
			showLogin();
		} else {
			showLogin("The local service is unavailable. Start the API and database, then try again.");
		}
	}
}

async function loadRoleWorkspace() {
	if (!currentUser) return;
	if (!ticketWorkspace.hidden) await refreshTickets();
	if (!adminPanel.hidden) await refreshDemoAccounts();
}

const demoRoles = [
	["employee", "Employee"],
	["support", "Support"],
	["administrator", "Administrator"],
	["human_approver", "Human approver"],
];

function renderDemoAccounts(accounts) {
	demoAccountList.replaceChildren();
	if (accounts.length === 0) {
		const empty = document.createElement("p");
		empty.className = "panel-empty";
		empty.textContent = "No synthetic demo accounts are available.";
		demoAccountList.append(empty);
		return;
	}
	for (const account of accounts) {
		const card = document.createElement("article");
		card.className = "account-card";
		const info = document.createElement("div");
		info.className = "account-info";
		const name = document.createElement("strong");
		name.textContent = account.display_name;
		const identity = document.createElement("span");
		identity.textContent = account.identity_subject;
		const role = document.createElement("span");
		role.className = "role-chip";
		role.textContent = roleLabel(account.roles) || "No active role";
		const active = document.createElement("span");
		active.className = account.is_active ? "account-state is-active" : "account-state";
		active.textContent = account.is_active ? "Active" : "Inactive";
		info.append(name, identity, role, active);

		const actions = document.createElement("div");
		actions.className = "account-actions";
		const roleSelect = document.createElement("select");
		roleSelect.setAttribute("aria-label", `Role for ${account.identity_subject}`);
		for (const [value, label] of demoRoles) {
			const option = document.createElement("option");
			option.value = value;
			option.textContent = label;
			option.selected = account.roles.length === 1 && account.roles[0] === value;
			roleSelect.append(option);
		}
		const self = account.identity_subject === currentUser.identity_subject;
		roleSelect.disabled = self;
		const saveRole = document.createElement("button");
		saveRole.type = "button";
		saveRole.className = "outline-button account-action-button";
		saveRole.textContent = self ? "Your account" : "Save role";
		saveRole.disabled = self;
		saveRole.addEventListener("click", async () => {
			try {
				await api(`/admin/accounts/${encodeURIComponent(account.user_id)}/role`, {
					method: "PUT",
					body: JSON.stringify({ role: roleSelect.value }),
				});
				setMessage(appMessage, `Role updated for ${account.identity_subject}.`);
				await refreshDemoAccounts();
			} catch (error) {
				displayApiError(error);
			}
		});
		const toggleActive = document.createElement("button");
		toggleActive.type = "button";
		toggleActive.className = "outline-button account-action-button";
		toggleActive.textContent = account.is_active ? "Deactivate" : "Reactivate";
		toggleActive.disabled = self;
		toggleActive.addEventListener("click", async () => {
			try {
				await api(`/admin/accounts/${encodeURIComponent(account.user_id)}/active`, {
					method: "PATCH",
					body: JSON.stringify({ is_active: !account.is_active }),
				});
				setMessage(appMessage, `${account.identity_subject} is now ${account.is_active ? "inactive" : "active"}.`);
				await refreshDemoAccounts();
			} catch (error) {
				displayApiError(error);
			}
		});
		actions.append(roleSelect, saveRole, toggleActive);
		card.append(info, actions);
		demoAccountList.append(card);
	}
}

async function refreshDemoAccounts() {
	demoAccountList.replaceChildren();
	const loading = document.createElement("p");
	loading.className = "panel-empty";
	loading.textContent = "Loading synthetic accounts…";
	demoAccountList.append(loading);
	try {
		const result = await api("/admin/accounts");
		renderDemoAccounts(result.items);
	} catch (error) {
		const unavailable = document.createElement("p");
		unavailable.className = "panel-empty";
		unavailable.textContent = "Synthetic accounts could not be loaded.";
		demoAccountList.replaceChildren(unavailable);
		displayApiError(error);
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
		showAuthenticated(result.user);
		setMessage(loginMessage, "");
		setMessage(appMessage, "Signed in.");
		await loadRoleWorkspace();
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

document.getElementById("ticket-search-form").addEventListener("submit", (event) => event.preventDefault());
document.getElementById("ticket-search").addEventListener("input", renderTickets);

document.getElementById("demo-account-form").addEventListener("submit", async (event) => {
	event.preventDefault();
	const button = event.currentTarget.querySelector("button[type='submit']");
	button.disabled = true;
	generatedPasswordPanel.hidden = true;
	generatedPasswordPanel.replaceChildren();
	setMessage(document.getElementById("demo-account-form-message"), "Creating synthetic account…");
	try {
		const result = await api("/admin/accounts", {
			method: "POST",
			body: JSON.stringify({
				identity_subject: document.getElementById("new-account-name").value,
				role: document.getElementById("new-account-role").value,
			}),
		});
		event.currentTarget.reset();
		const note = document.createElement("p");
		note.textContent = `One-time password for ${result.account.identity_subject}. Save it before leaving this page; it cannot be recovered.`;
		const password = document.createElement("code");
		password.className = "generated-password-value";
		password.textContent = result.temporary_password;
		generatedPasswordPanel.append(note, password);
		generatedPasswordPanel.hidden = false;
		setMessage(document.getElementById("demo-account-form-message"), "Synthetic account created. Store the one-time password securely.");
		await refreshDemoAccounts();
	} catch (error) {
		displayApiError(error, document.getElementById("demo-account-form-message"));
	} finally {
		button.disabled = false;
	}
});

initialize();
