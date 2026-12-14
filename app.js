// The browser code runs the portal, sends requests to FastAPI and updates the page with the server’s replies.
// “use strict”.
"use strict";

// Find the HTML element whose id is login-view and keep it as loginView. Later code can read or update this
// element without searching the page again.
const loginView = document.getElementById("login-view");
// Find the HTML element whose id is app-shell and keep it as appShell. Later code can read or update this
// element without searching the page again.
const appShell = document.getElementById("app-shell");
// Find the HTML element whose id is login-form and keep it as loginForm. Later code can read or update this
// element without searching the page again.
const loginForm = document.getElementById("login-form");
// Find the HTML element whose id is login-message and keep it as loginMessage. Later code can read or
// update this element without searching the page again.
const loginMessage = document.getElementById("login-message");
// Find the HTML element whose id is login-identity and keep it as loginIdentity. Later code can read or
// update this element without searching the page again.
const loginIdentity = document.getElementById("login-identity");
// Find the HTML element whose id is login-password and keep it as loginPassword. Later code can read or
// update this element without searching the page again.
const loginPassword = document.getElementById("login-password");
// Save a list containing all items from all page elements matching “[data-demo-identity]” as demo account cards.
const demoAccountCards = [...document.querySelectorAll("[data-demo-identity]")];
// Find the HTML element whose id is app-message and keep it as appMessage. Later code can read or update
// this element without searching the page again.
const appMessage = document.getElementById("app-message");
// Find the HTML element whose id is ticket-message and keep it as ticketMessage. Later code can read or
// update this element without searching the page again.
const ticketMessage = document.getElementById("ticket-message");
// Find the HTML element whose id is ticket-list and keep it as ticketList. Later code can read or update
// this element without searching the page again.
const ticketList = document.getElementById("ticket-list");
// Find the HTML element whose id is ticket-empty and keep it as ticketEmpty. Later code can read or update
// this element without searching the page again.
const ticketEmpty = document.getElementById("ticket-empty");
// Find the HTML element whose id is ticket-load-state and keep it as ticketLoadState. Later code can read
// or update this element without searching the page again.
const ticketLoadState = document.getElementById("ticket-load-state");
// Find the HTML element whose id is ticket-detail and keep it as ticketDetail. Later code can read or
// update this element without searching the page again.
const ticketDetail = document.getElementById("ticket-detail");
// Find the HTML element whose id is ticket-create-panel and keep it as ticketCreatePanel. Later code can
// read or update this element without searching the page again.
const ticketCreatePanel = document.getElementById("ticket-create-panel");
// Find the HTML element whose id is ticket-create-form and keep it as ticketCreateForm. Later code can read
// or update this element without searching the page again.
const ticketCreateForm = document.getElementById("ticket-create-form");
// Find the HTML element whose id is ticket-assignment-form and keep it as ticketAssignmentForm. Later code
// can read or update this element without searching the page again.
const ticketAssignmentForm = document.getElementById("ticket-assignment-form");
// Find the HTML element whose id is ticket-review-form and keep it as ticketReviewForm. Later code can read
// or update this element without searching the page again.
const ticketReviewForm = document.getElementById("ticket-review-form");
// Find the HTML element whose id is ticket-assignee and keep it as ticketAssignee. Later code can read or
// update this element without searching the page again.
const ticketAssignee = document.getElementById("ticket-assignee");
// Find the HTML element whose id is comment-form and keep it as commentForm. Later code can read or update
// this element without searching the page again.
const commentForm = document.getElementById("comment-form");
// Find the HTML element whose id is comment-body and keep it as commentBody. Later code can read or update
// this element without searching the page again.
const commentBody = document.getElementById("comment-body");
// Find the HTML element whose id is assistant-form and keep it as assistantForm. Later code can read or
// update this element without searching the page again.
const assistantForm = document.getElementById("assistant-form");
// Find the HTML element whose id is assistant-prompt and keep it as assistantPrompt. Later code can read or
// update this element without searching the page again.
const assistantPrompt = document.getElementById("assistant-prompt");
// Find the HTML element whose id is assistant-send and keep it as assistantSend. Later code can read or
// update this element without searching the page again.
const assistantSend = document.getElementById("assistant-send");
// Find the HTML element whose id is assistant-transcript and keep it as assistantTranscript. Later code can
// read or update this element without searching the page again.
const assistantTranscript = document.getElementById("assistant-transcript");
// Find the HTML element whose id is assistant-chat-list and keep it as assistantChatList. Later code can
// read or update this element without searching the page again.
const assistantChatList = document.getElementById("assistant-chat-list");
const toggleAssistantChats = document.getElementById("toggle-assistant-chats");
toggleAssistantChats.addEventListener("click", () => {
	const expanded = toggleAssistantChats.getAttribute("aria-expanded") === "true";
	toggleAssistantChats.setAttribute("aria-expanded", String(!expanded));
	assistantChatList.hidden = expanded;
});
// Find the HTML element whose id is new-assistant-chat and keep it as newAssistantChatButton. Later code
// can read or update this element without searching the page again.
const newAssistantChatButton = document.getElementById("new-assistant-chat");
// Find the HTML element whose id is assistant-connection-note and keep it as assistantConnectionNote. Later
// code can read or update this element without searching the page again.
const assistantConnectionNote = document.getElementById("assistant-connection-note");
// Save a list containing “assistant”, “tickets”, “calendar”, “documents” and more as page names.
const pageNames = ["assistant", "tickets", "support", "calendar", "documents", "requests", "audit"];
// Find the HTML element whose id is open-drive-chooser and keep it as openDriveChooserButton. Later code
// can read or update this element without searching the page again.
const openDriveChooserButton = document.getElementById("open-drive-chooser");
// Find the HTML element whose id is drive-chooser-dialog and keep it as driveChooserDialog. Later code can
// read or update this element without searching the page again.
const driveChooserDialog = document.getElementById("drive-chooser-dialog");
// Find the HTML element whose id is refresh-drive-files and keep it as refreshDriveFilesButton. Later code
// can read or update this element without searching the page again.
const refreshDriveFilesButton = document.getElementById("refresh-drive-files");
// Find the HTML element whose id is drive-chooser-more and keep it as driveChooserMoreButton. Later code
// can read or update this element without searching the page again.
const driveChooserMoreButton = document.getElementById("drive-chooser-more");

// Save “” as CSRF token.
let csrfToken = "";
// Save no value as current user.
let currentUser = null;
// Save an empty list as tickets.
let tickets = [];
// Save an empty list as assignable support users.
let assignableSupportUsers = [];
// Save no as support users loaded.
let supportUsersLoaded = false;
// Save no value as selected ticket ID.
let selectedTicketId = null;
// Save no value as selected ticket assignee ID.
let selectedTicketAssigneeId = null;
// Save 0 as detail request ID.
let detailRequestId = 0;
// Save 0 as calendar request ID.
let calendarRequestId = 0;
// Save 0 as document request ID.
let documentRequestId = 0;
// Save 0 as available drive request ID.
let availableDriveRequestId = 0;
// Save 0 as document detail request ID.
let documentDetailRequestId = 0;
// Save 0 as tickets request ID.
let ticketsRequestId = 0;
// Save no as assistant available.
let assistantAvailable = false;
// Save no as assistant busy.
let assistantBusy = false;
// Save 0 as assistant request ID.
let assistantRequestId = 0;
// Save an empty list as assistant Google context doc IDs.
let assistantGoogleContextDocIds = [];
// Save an empty list as assistant chats.
let assistantChats = [];
// Save no value as active assistant chat ID.
let activeAssistantChatId = null;
// Save an empty list as calendar events.
let calendarEvents = [];
// Save no as calendar loading.
let calendarLoading = false;
// Save no value as Google connection.
let googleConnection = null;
// Save an empty list as p3 documents.
let p3Documents = [];
// Save an empty list as drive documents.
let driveDocuments = [];
// Save an empty list as available drive documents.
let availableDriveDocuments = [];
// Save no as drive files loading.
let driveFilesLoading = false;
// Save no value as drive files next page token.
let driveFilesNextPageToken = null;
// Save “” as drive chooser query.
let driveChooserQuery = "";
// Save no value as document return focus.
let documentReturnFocus = null;
// Save date as today.
const today = new Date();
// Save date using get full year on today, get month on today, 1 as visible month.
let visibleMonth = new Date(today.getFullYear(), today.getMonth(), 1);

// Define a browser error that carries the HTTP status code returned by the server.
class ApiError extends Error {
	// Create the error from a numeric HTTP status and a message.
	constructor(statusCode, message) {
		// Super using message.
		super(message);
		// Set status code of this to status code.
		this.statusCode = statusCode;
	}
}

// Set message.
function setMessage(element, message, isError = false) {
	// Show message as plain text in element.
	element.textContent = message;
	// Toggle on CSS classes of element using “is-error”, is error.
	element.classList.toggle("is-error", isError);
}

// Use one place for requests from the page to the server. It sets the data format, sends the session cookie
// with requests to this site, and adds the request token for changes. It turns a successful response into
// data the caller can use and an unsuccessful one into an error with the server’s status and message.
async function api(path, options = {}) {
	// Use GET by default and write the request method in uppercase.
	const method = (options.method || "GET").toUpperCase();
	// Start with any request headers supplied by the caller.
	const headers = new Headers(options.headers || {});
	// Tell the server that the browser expects a JSON response.
	headers.set("Accept", "application/json");
	// Tell the server how to read the request body when there is data to send.
	if (options.body !== undefined) headers.set("Content-Type", "application/json");
	// For methods that can change data, attach the request-protection token if the server has issued one.
	if (!["GET", "HEAD", "OPTIONS"].includes(method) && csrfToken) {
		// Send the token so the server can check that the request came from this browser session.
		headers.set("X-CSRF-Token", csrfToken);
	}
	// Send the request and wait for the server to respond.
	const response = await fetch(path, {
		// Copy all items from options into the settings or list being built here.
		...options,
		// Include the current method under that name.
		method,
		// Include the current headers under that name.
		headers,
		// Send the session cookie only to the same site that served this page.
		credentials: "same-origin",
		// Ask the browser to avoid keeping or reusing a cached response.
		cache: "no-store",
	});
	// Start with no response data until there is a body to read.
	let payload = null;
	// Look for a response body unless the server returned 204, which means there is no content.
	if (response.status !== 204) {
		// Read the format reported by the server, or use empty text when the header is missing.
		const contentType = response.headers.get("content-type") || "";
		// Read the response body as JSON when the server says it is JSON.
		if (contentType.includes("application/json")) payload = await response.json();
	}
	// Handle an unsuccessful HTTP response and show a useful error to the caller.
	if (!response.ok) {
		// Use the server’s error message when it provides one. Otherwise, use the general message below.
		const message = payload && typeof payload.detail === "string"
			? payload.detail
			: "The request could not be completed.";
		// Report the failure with the server’s status code and a message suitable for the user.
		throw new ApiError(response.status, message);
	}
	// Return payload to the caller.
	return payload;
}

// Load CSRF token.
async function loadCsrfToken() {
	// Get the token the server expects on requests that change data.
	const response = await api("/auth/csrf");
	// Remember the token for later requests.
	csrfToken = response.csrf_token;
}

// Translate internal role names into labels shown in the workspace.
function roleLabel(roles) {
	// Match each role identifier from the server with its display label.
	const labels = {
		// Use “Employee” for employee.
		employee: "Employee",
		// Use “Support” for support.
		support: "Support",
		// Use “Administrator” for administrator.
		administrator: "Administrator",
		// Use “Human approver” for human approver.
		human_approver: "Human approver",
	};
	// Turn each role into a display label and join the labels with commas.
	return roles.map((role) => labels[role] || "Unrecognized role").join(", ");
}

// Update the page name in the URL without reloading the browser.
function replaceRoute(page) {
	// Replace state on history of window using no value, “”, text combining “#” with pathname of location of window, search of location of window, page.
	window.history.replaceState(null, "", `${window.location.pathname}${window.location.search}#${page}`);
}

// Build the signed-in workspace from the account the server returned. Keep the current user, show the
// permitted navigation links and start loading the assistant and chat list. These display checks help
// people navigate. The server still checks access whenever it receives a request.
function showAuthenticated(user, landOnAssistant = false) {
	// Remember the account returned by the server as the signed-in user.
	currentUser = user;
	// Enable assistant prompt.
	assistantPrompt.disabled = false;
	// Reset the assistant to show it is ready to accept a message.
	assistantBusy = false;
	// Make the server-provided permissions easy to look up. Use an empty set if none were returned.
	const userPermissions = new Set(user.permissions || []);
	// Make sure the list of assignable support staff can be reloaded for this account.
	supportUsersLoaded = false;
	// Show the ticket creation form only to an account with permission to create tickets.
	ticketCreatePanel.hidden = !userPermissions.has("ticket.create.own");
	// Find the HTML element whose id is ticket-scope-description and keep it as ticketScopeDescription. Later
	// code can read or update this element without searching the page again.
	const ticketScopeDescription = document.getElementById("ticket-scope-description");
	// Run this step if “ticket.create.own” is in user permissions.
	if (userPermissions.has("ticket.create.own")) {
		// Show “You can create tickets and read or comment on tickets you own. Suppo…” as plain text in ticket scope description.
		ticketScopeDescription.textContent = "You can create tickets and read or comment on tickets you own. Support sees your ticket only when it is assigned or designated to a Support account.";
	// Use this path when the preceding check fails.
	} else if (userPermissions.has("ticket.read.assigned")) {
		// Show “You can read and comment on tickets assigned or explicitly designate…” as plain text in ticket scope description.
		ticketScopeDescription.textContent = "You can read and comment on tickets assigned or explicitly designated to your Support account. New employee tickets are not automatically assigned.";
	// Use this path when the preceding check fails.
	} else if (userPermissions.has("ticket.read.all")) {
		// Show “Administrators can view, comment on, and assign tickets, and approve…” as plain text in ticket scope description.
		ticketScopeDescription.textContent = "Administrators can view, comment on, and assign tickets, and approve or reject submitted requests.";
	// Use this path when the preceding check fails.
	} else {
		// Show “This account has no ticket permissions.” as plain text in ticket scope description.
		ticketScopeDescription.textContent = "This account has no ticket permissions.";
	}
	// Go through each navigation link that requires a particular permission.
	for (const link of document.querySelectorAll("[data-permission-link]")) {
		// Hide the link when the account lacks its permission. The server still checks access on each request.
		link.hidden = !userPermissions.has(link.dataset.permissionLink);
	}
	document.getElementById("access-navigation").hidden =
		!userPermissions.has("access_request.create") && !userPermissions.has("action_approval.review");
	// Hide login view.
	loginView.hidden = true;
	// Show app shell.
	appShell.hidden = false;
	// Show display name of user as plain text in the page element identified by “user-name”.
	document.getElementById("user-name").textContent = user.display_name;
	// Show role label using roles of user as plain text in the page element identified by “user-role”.
	document.getElementById("user-role").textContent = roleLabel(user.roles);
	// Take the first letter of up to two words in the display name to show in the user icon.
	const initials = user.display_name.trim().split(/\s+/).slice(0, 2).map((part) => part[0]).join("").toUpperCase();
	// Show initials or, if that is empty or false, “U” as plain text in the page element identified by “user-avatar”.
	document.getElementById("user-avatar").textContent = initials || "U";
	// Run this step if land on assistant or, if that is empty or false, the opposite of whether page names contains a portion of hash of location of window starting at 1.
	if (landOnAssistant || !pageNames.includes(window.location.hash.slice(1))) replaceRoute("assistant");
	// Start without using the result of load assistant status.
	void loadAssistantStatus();
	// Start without using the result of load assistant chats.
	void loadAssistantChats();
	// Run this step if “ticket.assign” is in user permissions.
	if (userPermissions.has("ticket.assign")) void loadAssignableSupportUsers();
	// Start without using the result of route to current page using no.
	void routeToCurrentPage(false);
}

// Clear ticket view.
function clearTicketView() {
	// Set tickets to an empty list.
	tickets = [];
	// Set selected ticket ID to no value.
	selectedTicketId = null;
	// Set selected ticket assignee ID to no value.
	selectedTicketAssigneeId = null;
	// Reset on ticket create form.
	ticketCreateForm.reset();
	// Replace the contents of ticket list with an empty list.
	ticketList.replaceChildren();
	// Hide ticket detail.
	ticketDetail.hidden = true;
	// Hide comment form.
	commentForm.hidden = true;
	// Reset on comment form.
	commentForm.reset();
	// Hide ticket assignment form.
	ticketAssignmentForm.hidden = true;
	// Reset on ticket assignment form.
	ticketAssignmentForm.reset();
	// Set message using ticket message, “”.
	setMessage(ticketMessage, "");
	// Show “” as plain text in ticket load state.
	ticketLoadState.textContent = "";
	// Hide ticket empty.
	ticketEmpty.hidden = true;
}

// Clear Google views.
function clearGoogleViews() {
	// Set Google connection to no value.
	googleConnection = null;
	// Set calendar events to an empty list.
	calendarEvents = [];
	// Set calendar loading to no.
	calendarLoading = false;
	// Set drive documents to an empty list.
	driveDocuments = [];
	// Set available drive documents to an empty list.
	availableDriveDocuments = [];
	// Set drive files loading to no.
	driveFilesLoading = false;
	// Set drive files next page token to no value.
	driveFilesNextPageToken = null;
	// Set drive chooser query to “”.
	driveChooserQuery = "";
	// Update document request ID using 1.
	documentRequestId += 1;
	// Update available drive request ID using 1.
	availableDriveRequestId += 1;
	// Update calendar request ID using 1.
	calendarRequestId += 1;
	// Replace the contents of the page element identified by “drive-document-list” with an empty list.
	document.getElementById("drive-document-list").replaceChildren();
	// Replace the contents of the page element identified by “drive-chooser-list” with an empty list.
	document.getElementById("drive-chooser-list").replaceChildren();
	// Hide the page element identified by “drive-chooser-empty”.
	document.getElementById("drive-chooser-empty").hidden = true;
	// Show “” as plain text in the page element identified by “drive-chooser-status”.
	document.getElementById("drive-chooser-status").textContent = "";
	// Show “” as plain text in the page element identified by “drive-chooser-load-state”.
	document.getElementById("drive-chooser-load-state").textContent = "";
	// Run this step if open of drive chooser dialog.
	if (driveChooserDialog.open) driveChooserDialog.close();
	// Replace the contents of the page element identified by “calendar-event-list” with an empty list.
	document.getElementById("calendar-event-list").replaceChildren();
	// Hide the page element identified by “document-detail-panel”.
	document.getElementById("document-detail-panel").hidden = true;
	// Set message using the page element identified by “calendar-message”, “”.
	setMessage(document.getElementById("calendar-message"), "");
	// Set message using the page element identified by “documents-message”, “”.
	setMessage(document.getElementById("documents-message"), "");
}

// Switch the screen back to sign-in and clear information connected to the previous account. Pending
// replies from the old session are invalidated so they cannot refill the cleared workspace after logout.
function showLogin(message = "") {
	// Set CSRF token to “”.
	csrfToken = "";
	// Set current user to no value.
	currentUser = null;
	// Set input value of the page element identified by “assistant-prompt” to “”.
	document.getElementById("assistant-prompt").value = "";
	// Enable assistant prompt.
	assistantPrompt.disabled = false;
	// Update assistant request ID using 1.
	assistantRequestId += 1;
	// Forget the cited Google Doc IDs from the previous context so a different conversation or account does
	// not send them as follow-up hints.
	assistantGoogleContextDocIds = [];
	// Set assistant chats to an empty list.
	assistantChats = [];
	// Set active assistant chat ID to no value.
	activeAssistantChatId = null;
	// Replace the contents of assistant chat list with an empty list.
	assistantChatList.replaceChildren();
	// Set assistant available to no.
	assistantAvailable = false;
	// Reset the assistant to show it is ready to accept a message.
	assistantBusy = false;
	// Empty the message area. When the selected conversation or account changes, its old messages should
	// disappear before new data is drawn.
	assistantTranscript.replaceChildren();
	// Disable the Send button while the current message is being processed so it cannot be submitted again by
	// clicking it.
	assistantSend.disabled = true;
	// Make pending requests for a ticket's details or the ticket list ignore their results after sign-out.
	detailRequestId += 1;
	ticketsRequestId += 1;
	// Update document detail request ID using 1.
	documentDetailRequestId += 1;
	// Clear ticket view.
	clearTicketView();
	// Clear Google views.
	clearGoogleViews();
	// Set p3 documents to an empty list.
	p3Documents = [];
	document.getElementById("company-document-owner").replaceChildren(new Option("All owners", ""));
	document.getElementById("company-document-provider").value = "";
	// Hide app shell.
	appShell.hidden = true;
	// Show login view.
	loginView.hidden = false;
	// Reset on login form.
	loginForm.reset();
	// Set title of document to “Company X Secure Support”.
	document.title = "Company X Secure Support";
	// For each on demo account cards using set “aria-pressed” on card to “false”.
	demoAccountCards.forEach((card) => card.setAttribute("aria-pressed", "false"));
	// Set message using app message, “”.
	setMessage(appMessage, "");
	// Set message using login message, message, boolean using message.
	setMessage(loginMessage, message, Boolean(message));
	// Replace state on history of window using no value, “”, pathname of location of window.
	window.history.replaceState(null, "", window.location.pathname);
}

// Update what the assistant form can do using the server’s reported availability and connected features.
// Use the provider and Google availability to tell the user where requests can go and which sources are
// available.
function setAssistantAvailability(available, googleDocsAvailable = false, googleCalendarAvailable = false, provider = "") {
	// Save whether permissions of current user contains “ticket.create.own” as can draft ticket.
	const canDraftTicket = currentUser?.permissions?.includes("ticket.create.own");
	// Save whether permissions of current user contains “document.create” as can draft document.
	const canDraftDocument = currentUser?.permissions?.includes("document.create");
	// Save can draft ticket or, if that is empty or false, can draft document as can draft.
	const canDraft = canDraftTicket || canDraftDocument;
	// Set assistant available to available or, if that is empty or false, boolean using can draft.
	assistantAvailable = available || Boolean(canDraft);
	// Find the HTML element whose id is assistant-connection-state and keep it as state. Later code can read
	// or update this element without searching the page again.
	const state = document.getElementById("assistant-connection-state");
	// Find the HTML element whose id is assistant-connection-summary and keep it as summary. Later code can
	// read or update this element without searching the page again.
	const summary = document.getElementById("assistant-connection-summary");
	// Show “Assistant ready” if available, otherwise “Assistant offline” as plain text in state.
	state.textContent = available ? "Assistant ready" : "Assistant offline";
	// Run this step if the opposite of available.
	if (!available) {
		// Show “Drafts are available.” if can draft, otherwise “Prompts are not sent.” as plain text in summary.
		summary.textContent = canDraft ? "Drafts are available." : "Prompts are not sent.";
		// Show “Drafts are available while the model is offline. Try “Create a docum…” if can draft, otherwise “Assistant is unavailable. Prompts and Google content are not sent or…” as plain text in assistant connection note.
		assistantConnectionNote.textContent = canDraft
			? "Drafts are available while the model is offline. Try “Create a document called Meeting Notes.”"
			: "Assistant is unavailable. Prompts and Google content are not sent or saved.";
	// Use this path when the preceding check fails.
	} else {
		// Show “Prompts stay on this computer.” if provider equals “ollama”, otherwise “Prompts may be sent to OpenAI.” if provider equals “openai”, otherwise “AI connection ready.” as plain text in summary.
		summary.textContent = provider === "ollama"
			? "Prompts stay on this computer."
			: provider === "openai"
				// If the check succeeds, use “Prompts may be sent to OpenAI.”.
				? "Prompts may be sent to OpenAI."
				// Otherwise, use “AI connection ready.”.
				: "AI connection ready.";
		// Save the items in a list containing “selected Google Docs” if Google docs available, otherwise “”, “connected Google Calendar events” if Google calendar available, otherwise “” that satisfy boolean as enabled Google sharing.
		const enabledGoogleSharing = [
			// Add “selected Google Docs” if Google docs available, otherwise “” to this list.
			googleDocsAvailable ? "selected Google Docs" : "",
			// Add “connected Google Calendar events” if Google calendar available, otherwise “” to this list.
			googleCalendarAvailable ? "connected Google Calendar events" : "",
		// Pass boolean into the operation above.
		].filter(Boolean);
		// Save the items in a list containing “” if Google docs available, otherwise “Google Docs”, “” if Google calendar available, otherwise “Google Calendar events” that satisfy boolean as excluded Google sharing.
		const excludedGoogleSharing = [
			// Add “” if Google docs available, otherwise “Google Docs” to this list.
			googleDocsAvailable ? "" : "Google Docs",
			// Add “” if Google calendar available, otherwise “Google Calendar events” to this list.
			googleCalendarAvailable ? "" : "Google Calendar events",
		// Pass boolean into the operation above.
		].filter(Boolean);
		// Save text combining “Enabled Google content may be included when requeste…” with the items in enabled Google sharing combined into text with “and” between them if length of enabled Google sharing, otherwise “” as sharing note.
		const sharingNote = enabledGoogleSharing.length
			// Pass “and” into the operation above.
			? ` Enabled Google content may be included when requested: ${enabledGoogleSharing.join(" and ")}.`
			: "";
		// Save text combining “remain excluded.” with the items in excluded Google sharing combined into text with “and” between them if length of excluded Google sharing, otherwise “” as excluded note.
		const excludedNote = excludedGoogleSharing.length
			// Pass “and” into the operation above.
			? ` ${excludedGoogleSharing.join(" and ")} remain excluded.`
			: "";
		// Save “Prompts and authorized excerpts are processed by the local Ollama mo…” if provider equals “ollama”, otherwise “This request and authorized Company X excerpts may be sent to OpenAI…” if provider equals “openai”, otherwise “The configured AI provider may receive this request and authorized e…” as provider note.
		const providerNote = provider === "ollama"
			? "Prompts and authorized excerpts are processed by the local Ollama model on this computer; they are not sent to OpenAI."
			: provider === "openai"
				// If the check succeeds, use “This request and authorized Company X excerpts may be sent to OpenAI…”.
				? "This request and authorized Company X excerpts may be sent to OpenAI."
				// Otherwise, use “The configured AI provider may receive this request and authorized e…”.
				: "The configured AI provider may receive this request and authorized excerpts.";
		// Show text combining “Your chats are saved to this local P3 database and a…” with provider note, sharing note, excluded note as plain text in assistant connection note.
		assistantConnectionNote.textContent = `${providerNote}${sharingNote}${excludedNote} Your chats are saved to this local P3 database and are visible only to your account. Delete a chat to remove its messages.`;
	}
	// Set disabled of assistant prompt to assistant busy.
	assistantPrompt.disabled = assistantBusy;
	// Set disabled of assistant send to the opposite of assistant available or, if that is empty or false, assistant busy or, if that is empty or false, the opposite of input value of assistant prompt with spaces removed from the ends.
	assistantSend.disabled = !assistantAvailable || assistantBusy || !assistantPrompt.value.trim();
}

// Load assistant status.
async function loadAssistantStatus() {
	// Save current user as checked user.
	const checkedUser = currentUser;
	// Run this step if the opposite of checked user.
	if (!checkedUser) return;
	// Try these steps so the recovery block can handle an error.
	try {
		// Save the result after waiting for the server response for “/assistant/status” as result.
		const result = await api("/assistant/status");
		// Run this step if current user differs from checked user.
		if (currentUser !== checkedUser) return;
		// Set assistant availability using available of result equals yes, Google docs available of result equals yes, Google calendar available of result equals yes.
		setAssistantAvailability(
			// Pass available of result equals yes into the operation above.
			result.available === true,
			// Pass Google docs available of result equals yes into the operation above.
			result.google_docs_available === true,
			// Pass Google calendar available of result equals yes into the operation above.
			result.google_calendar_available === true,
			// Pass provider of result if provider of result equals “ollama” or, if that is empty or false, provider of result equals “openai”, otherwise “” into the operation above.
			result.provider === "ollama" || result.provider === "openai" ? result.provider : "",
		);
	// Use these recovery steps if the code above raises an error.
	} catch (_error) {
		// Run this step if current user equals checked user.
		if (currentUser === checkedUser) setAssistantAvailability(false);
	}
}

// The same read-only field layout serves the assistant, Tickets, and access review.
function requestCard(title, state, details) {
	const card = document.createElement("article");
	card.className = "calendar-request-card";
	const header = document.createElement("header");
	const heading = document.createElement("h3");
	heading.textContent = title;
	const status = document.createElement("span");
	status.className = "calendar-request-status";
	status.dataset.status = state;
	const labels = {
		pending: "Pending approval", approved: "Approved", declined: "Declined",
		executed: "Executed", failed: "Failed", expired: "Expired", granted: "Access granted", superseded: "Replaced",
	};
	status.textContent = labels[state] || state;
	header.append(heading, status);
	const fields = document.createElement("dl");
	for (const [label, value] of details) {
		const group = document.createElement("div");
		if (["Execution plan", "Original request", "Document text"].includes(label)) {
			group.className = "request-field-wide";
		}
		const term = document.createElement("dt");
		term.textContent = label;
		const detail = document.createElement("dd");
		detail.textContent = value;
		group.append(term, detail);
		fields.append(group);
	}
	card.append(header, fields);
	return card;
}

function requestDecisionButtons(card, positiveLabel, negativeLabel, decide, allowApprove = true) {
	const actions = document.createElement("div");
	actions.className = "calendar-request-actions";
	const message = document.createElement("p");
	message.className = "view-message";
	message.setAttribute("role", "status");
	const buttons = [positiveLabel, negativeLabel].map((label, index) => {
		const button = document.createElement("button");
		button.type = "button";
		button.className = index === 0 ? "primary-button" : "quiet-button calendar-request-decline";
		button.textContent = label;
		button.disabled = index === 0 && !allowApprove;
		button.addEventListener("click", async () => {
			buttons.forEach((item) => { item.disabled = true; });
			setMessage(message, "Saving your decision…");
			try {
				await decide(index === 0);
			} catch (error) {
				buttons.forEach((item, position) => { item.disabled = position === 0 && !allowApprove; });
				displayApiError(error, message);
			}
		});
		return button;
	});
	actions.append(...buttons);
	card.append(actions, message);
}

function googleDocumentLink(id, label) {
	if (typeof id !== "string" || !/^[A-Za-z0-9_-]{1,256}$/.test(id)) return null;
	const link = document.createElement("a");
	link.href = `https://docs.google.com/document/d/${encodeURIComponent(id)}/edit`;
	link.target = "_blank";
	link.rel = "noopener noreferrer";
	link.textContent = label;
	return link;
}

function renderActionTicket(ticket) {
	if (ticket.source_unavailable) {
		return requestCard("Action ticket", ticket.status, [["Details", "The original sources are no longer available."]]);
	}
	const p = ticket.parameters;
	const driveDocument = ticket.operation_key === "google.document.create";
	const driveShare = ticket.operation_key === "google.document.share";
	const details = [["Operation", ticket.operation], ["Requested by", `${ticket.requester_name} · ${roleLabel(ticket.roles)}`]];
	if (ticket.operation_key === "calendar.create") {
		// Show the submitted wall times and UTC offsets, independent of the viewer's time zone.
		const dateLabel = (value) => formatDate(value.slice(0, 10) + "T00:00:00Z", { dateStyle: "long", timeZone: "UTC" });
		const timeLabel = (value) => `${value.slice(11, 16)} (UTC${value.match(/[+-]\d\d:\d\d$/)?.[0] || ""})`;
		details.push(["Meeting title", p.summary], ["Date", p.start.slice(0, 10) === p.end.slice(0, 10)
			? dateLabel(p.start) : `${dateLabel(p.start)} – ${dateLabel(p.end)}`],
			["Start time", timeLabel(p.start)], ["End time", timeLabel(p.end)],
			["Target calendar", ticket.calendar_identity || "Your connected primary Google Calendar"],
			["Description", p.description || "None"], ["Attendees", p.attendees.join(", ") || "None"]);
	} else {
		if (driveDocument || driveShare) details.push(["Google account", ticket.calendar_identity || "Your bound Google account"]);
		details.push(["Target", ticket.target], [p.title ? "Title" : "Subject", p.title || p.subject]);
		if (!driveShare) details.push([p.title ? "Document text" : "Details", p.body || p.description]);
		if (p.company_reader) {
			details.push(["Company visibility", `${p.company_reader.email} will receive Google reader access to this file.`]);
		} else if (driveDocument) {
			details.push(["Company visibility", "Registered in Company X. No Google sharing permission is added by this ticket."]);
		}
	}
	details.push(["Execution plan", ticket.plan], ["Original request", ticket.original_request],
		["Created", formatDate(ticket.created_at)], ["Expires", formatDate(ticket.expires_at)],
		["Ticket ID", ticket.ticket_id]);
	if (ticket.decided_at) details.push(["Decision", { declined: "Declined", superseded: "Replaced" }[ticket.status] || "Approved"]);
	if (ticket.outcome) {
		details.push(["Outcome", ticket.outcome.message || (ticket.outcome.event
			? "Google Calendar confirmed creation." : (ticket.outcome.ticket_number || (driveDocument
				? (ticket.status === "executed" ? "Google confirmed the document and exact text." : "Check the Google reference for partial creation.")
				: "Saved successfully.")))]);
	} else if (ticket.status === "approved") {
		details.push(["Outcome", "Execution has not been confirmed. Check the target before submitting a replacement."]);
	}
	const card = requestCard(`Action ticket · ${ticket.ticket_id.slice(0, 8).toUpperCase()}`, ticket.status, details);
	card.dataset.ticketId = ticket.ticket_id;
	if ((driveDocument || driveShare) && ticket.outcome?.google_doc_id) {
		const link = googleDocumentLink(ticket.outcome.google_doc_id,
			ticket.status === "executed" ? "Open in Google Docs" : "Inspect Google Doc");
		if (link) {
			link.className = "action-document-link";
			card.append(link);
		}
	}
	if (ticket.status === "pending") {
		if ((driveDocument || driveShare) && !ticket.drive_access) {
			const reconnect = document.createElement("a");
			reconnect.href = "/google/oauth/start?drive_write=true";
			reconnect.className = "action-document-link";
			reconnect.textContent = "Grant Google Doc creation access";
			card.append(reconnect);
		}
		requestDecisionButtons(card, "Approve & execute", "Decline", async (approve) => {
			const updated = await api(`/action-tickets/${encodeURIComponent(ticket.ticket_id)}/decision`, {
				method: "POST", body: JSON.stringify({ decision: approve ? "approve" : "decline" }),
			});
			// A ticket can appear in both chat and the Tickets page. Update both.
			for (const existing of document.querySelectorAll("[data-ticket-id]")) {
				if (existing.dataset.ticketId === ticket.ticket_id) existing.replaceWith(renderActionTicket(updated));
			}
		}, !(driveDocument || driveShare) || ticket.drive_access);
	}
	return card;
}

async function loadActionTickets() {
	const list = document.getElementById("action-ticket-list");
	const account = currentUser;
	try {
		const result = await api("/action-tickets");
		if (currentUser !== account) return;
		list.replaceChildren(...result.items.map(renderActionTicket));
		if (!list.childElementCount) list.textContent = "No action tickets yet.";
	} catch (error) {
		if (currentUser === account) displayApiError(error, list);
	}
}

// Add a turn to the conversation display. Show the user message, assistant reply, citations and any
// proposed actions. Returned text is displayed as text, while the app creates the buttons and forms that
// let a person confirm a change.
function renderAssistantResult(message, answer, sources, loading = false, actionRequests = [], calendarEventDrafts = [], actionTickets = []) {
	// Save no value if loading, otherwise the first matching element for “.assistant-exchange.is-loading” inside assistant transcript as pending exchange.
	const pendingExchange = loading ? null : assistantTranscript.querySelector(".assistant-exchange.is-loading");
	// Save a new “div” page element as exchange.
	const exchange = document.createElement("div");
	// Set class name of exchange to text combining “assistant-exchange” with “is-loading” if loading, otherwise “”.
	exchange.className = `assistant-exchange${loading ? " is-loading" : ""}`;
	// Save a new “div” page element as question.
	const question = document.createElement("div");
	// Set class name of question to “assistant-turn”.
	question.className = "assistant-turn";
	// Show message as plain text in question.
	question.textContent = message;
	// Save a new “div” page element as reply.
	const reply = document.createElement("div");
	// Set class name of reply to text combining “assistant-reply” with “assistant-loading” if loading, otherwise “”.
	reply.className = `assistant-reply${loading ? " assistant-loading" : ""}`;
	// Set “role” on reply to “status”.
	reply.setAttribute("role", "status");
	// Save a new “p” page element as answer text.
	const answerText = document.createElement("p");
	// Show answer as plain text in answer text.
	answerText.textContent = answer;
	// Add answer text to reply.
	reply.append(answerText);
	// Run this step if ticket draft.
	for (const ticket of actionTickets || []) reply.append(renderActionTicket(ticket));
	// Run this step if the opposite of loading and is array on array using sources and length of sources is greater than 0.
	if (!loading && Array.isArray(sources) && sources.length > 0) {
		// Save a new “ul” page element as list.
		const list = document.createElement("ol");
		// Set class name of list to “assistant-sources”.
		list.className = "assistant-sources";
		// Set “aria-label” on list to “Sources”.
		list.setAttribute("aria-label", "Sources");
		// Repeat these steps for each source in sources.
		for (const source of sources) {
			// Run this step if the opposite of source or, if that is empty or false, the kind of value held in label of source differs from “string” or, if that is empty or false, the kind of value held in type of source differs from “string” or, if that is empty or false, the kind of value held in ID of source differs from “string”.
			if (!source || typeof source.label !== "string" || typeof source.type !== "string" || typeof source.id !== "string") continue;
			// Save a new “li” page element as item.
			const item = document.createElement("li");
			// Save a record with ticket, document and more fields as source names.
			const sourceNames = {
				// Use “Ticket” for ticket.
				ticket: "Ticket",
				// Use “Company X document” for document.
				document: "Company X document",
				// Use “Google Doc” for Google document.
				google_document: "Google Doc",
				company_google_document: "Company Google Doc",
				company_google_catalogue: "Company Google Doc",
				// Use “Google Calendar” for calendar.
				calendar: "Google Calendar",
			};
			// Save type of source of source names or, if that is empty or false, “Source” as prefix.
			const prefix = sourceNames[source.type] || "Source";
			// Save text combining “:” with prefix, label of source, ID of source as label.
			const label = `${prefix}: ${source.label} (${source.id})`;
			// Save no value as source URL.
			let sourceUrl = null;
			// Run this step if type of source equals “google_document” and the kind of value held in URL of source equals “string”.
			if (["google_document", "company_google_document", "company_google_catalogue"].includes(source.type)
				&& typeof source.url === "string") {
				// Try these steps so the recovery block can handle an error.
				try {
					// Save URL using URL of source as candidate.
					const candidate = new URL(source.url);
					// Run this step if protocol of candidate equals “https:” and hostname of candidate equals “docs.google.com” and starts with on pathname of candidate using “/document/d/”.
					if (candidate.protocol === "https:" && candidate.hostname === "docs.google.com" && candidate.pathname.startsWith("/document/d/")) {
						// Set source URL to candidate.
						sourceUrl = candidate;
					}
				// Use these recovery steps if the code above raises an error.
				} catch (_error) {
					// Set source URL to no value.
					sourceUrl = null;
				}
			}
			// Run this step if source URL.
			if (sourceUrl) {
				// Save a new “a” page element as link.
				const link = document.createElement("a");
				// Set href of link to href of source URL.
				link.href = sourceUrl.href;
				// Set target of link to “_blank”.
				link.target = "_blank";
				// Set rel of link to “noopener noreferrer”.
				link.rel = "noopener noreferrer";
				// Show label as plain text in link.
				link.textContent = label;
				// Add link to item.
				item.append(link);
			// Use this path when the preceding check fails.
			} else {
				// Show label as plain text in item.
				item.textContent = label;
			}
			// Add item to list.
			list.append(item);
		}
		// Run this step if child element count of list.
		if (list.childElementCount) reply.append(list);
	}
	// Run this step if the opposite of loading and is array on array using action requests and length of action requests is greater than 0.
	if (!loading && Array.isArray(actionRequests) && actionRequests.length > 0) {
		// Save a new “ul” page element as actions.
		const actions = document.createElement("ul");
		// Set class name of actions to “assistant-sources”.
		actions.className = "assistant-sources";
		// Repeat these steps for each action in action requests.
		for (const action of actionRequests) {
			// Run this step if the opposite of action or, if that is empty or false, the kind of value held in request ID of action differs from “string” or, if that is empty or false, the kind of value held in status of action differs from “string”.
			if (!action || typeof action.request_id !== "string" || typeof action.status !== "string") continue;
			// Save a new “li” page element as item.
			const item = document.createElement("li");
			// Show text combining “Access request” with request ID of action, status of action as plain text in item.
			item.textContent = `Access request ${action.request_id}: ${action.status}. It grants no access until approved and executed.`;
			// Add item to actions.
			actions.append(item);
		}
		// Run this step if child element count of actions.
		if (actions.childElementCount) reply.append(actions);
	}
	// Run this step if the opposite of loading and is array on array using calendar event drafts.
	if (!loading && Array.isArray(calendarEventDrafts)) {
		// Repeat these steps for each draft in calendar event drafts.
		for (const draft of calendarEventDrafts) {

			// Run this step if the opposite of draft or, if that is empty or false, the kind of value held in draft ID of draft differs from “string” or, if that is empty or false, the kind of value held in summary of draft differs from “string”.
			if (!draft || typeof draft.draft_id !== "string" || typeof draft.summary !== "string") continue;
			// Save a new “section” page element as card.
			const card = document.createElement("section");
			// Set class name of card to “assistant-calendar-draft”.
			card.className = "assistant-calendar-draft";
			// Set calendar draft ID of dataset of card to draft ID of draft.
			card.dataset.calendarDraftId = draft.draft_id;
			// Repeat these steps for each earlier in all page elements matching “[data-calendar-draft-id]”.
			for (const earlier of assistantTranscript.querySelectorAll("[data-calendar-draft-id]")) {
				// Run this step if calendar draft ID of dataset of earlier equals draft ID of draft.
				if (earlier.dataset.calendarDraftId === draft.draft_id) earlier.remove();
			}
			// Save a new “strong” page element as heading.
			const heading = document.createElement("strong");
			// Show summary of draft as plain text in heading.
			heading.textContent = draft.summary;
			// Save a new “p” page element as date.
			const date = document.createElement("p");
			// Show text combining “–” with format date using start of draft, format date using end of draft as plain text in date.
			date.textContent = `${formatDate(draft.start)} – ${formatDate(draft.end)}`;
			// Save a new “p” page element as calendar.
			const calendar = document.createElement("p");
			// Show “Calendar: your connected primary Google Calendar” as plain text in calendar.
			calendar.textContent = "Calendar: your connected primary Google Calendar";
			// Save a new “p” page element as description.
			const description = document.createElement("p");
			// Show description of draft if the kind of value held in description of draft equals “string” and description of draft, otherwise “No description” as plain text in description.
			description.textContent = typeof draft.description === "string" && draft.description
				? draft.description
				: "No description";
			// Save a new “p” page element as note.
			const note = document.createElement("p");
			// Save the items in attendees of draft that satisfy the kind of value held in email equals “string” if is array on array using attendees of draft, otherwise an empty list as attendees.
			const attendees = Array.isArray(draft.attendees)
				? draft.attendees.filter((email) => typeof email === "string")
				: [];
			// Save conflicts of draft if is array on array using conflicts of draft, otherwise an empty list as conflicts.
			const conflicts = Array.isArray(draft.conflicts) ? draft.conflicts : [];
			// Save text combining “Possible calendar conflict:” with the items in a list made by transforming each item in conflicts into text combining “(” with summary of item, format date using start of item, format date using end of item combined into text with “;” between them if length of conflicts, otherwise “P3 could not check for overlapping events. Review your calendar befo…” if conflict check available of draft equals no, otherwise “” as conflict text.
			const conflictText = conflicts.length
				// Pass start of item into the operation above.
				? `Possible calendar conflict: ${conflicts.map((item) => `${item.summary} (${formatDate(item.start)}–${formatDate(item.end)})`).join("; ")}. `
				: draft.conflict_check_available === false
					// If the check succeeds, use “P3 could not check for overlapping events. Review your calendar befo…”.
					? "P3 could not check for overlapping events. Review your calendar before confirming. "
					// Otherwise, use “”.
					: "";
			// Show conflict text plus text combining “This is a draft. Confirming will add it and email in…” with the items in attendees combined into text with “,” between them if length of attendees, otherwise “This event is only a draft. It will be added after you confirm.” as plain text in note.
			note.textContent = conflictText + (attendees.length
				// Pass “,” into the operation above.
				? `This is a draft. Confirming will add it and email invitations to: ${attendees.join(", ")}.`
				: "This event is only a draft. It will be added after you confirm.");
			// Save a record with created, submitted, cancelled, expired as saved states.
			const savedStates = {
				// Use “Created in Google Calendar.” for created.
				created: "Created in Google Calendar.",
				// Use “This draft was submitted. Check Google Calendar for the result.” for submitted.
				submitted: "This draft was submitted. Check Google Calendar for the result.",
				// Use “This meeting draft was cancelled.” for cancelled.
				cancelled: "This meeting draft was cancelled.",
				// Use “This meeting draft expired. Ask the assistant to prepare a new one.” for expired.
				expired: "This meeting draft expired. Ask the assistant to prepare a new one.",
			};
			// Run this step if has own on object using saved states, state of draft.
			if (Object.hasOwn(savedStates, draft.state)) {
				// Show state of draft of saved states as plain text in note.
				note.textContent = savedStates[draft.state];
				// Add heading to card.
				card.append(heading, date, calendar, description, note);
				// Add card to reply.
				reply.append(card);
				// Skip this item and move on to the next one.
				continue;
			}
			// Save a new “button” page element as cancel.
			const cancel = document.createElement("button");
			// Set type of cancel to “button”.
			cancel.type = "button";
			// Set class name of cancel to “secondary-button”.
			cancel.className = "secondary-button";
			// Show “Cancel draft” as plain text in cancel.
			cancel.textContent = "Cancel draft";
			// Save a new “button” page element as confirm.
			const confirm = document.createElement("button");
			// Set type of confirm to “button”.
			confirm.type = "button";
			// Set class name of confirm to “secondary-button”.
			confirm.className = "secondary-button";
			// Show “Confirm event and send invitations” if length of attendees, otherwise “Confirm and add to Google Calendar” as plain text in confirm.
			confirm.textContent = attendees.length
				? "Confirm event and send invitations"
				: "Confirm and add to Google Calendar";
			// Save no as reconnect required.
			let reconnectRequired = false;
			// Listen for “click” events on confirm and run the code provided when they happen.
			confirm.addEventListener("click", async () => {
				// Run this step if reconnect required.
				if (reconnectRequired) {
					// Assign on location of window using “/google/oauth/start”.
					window.location.assign("/google/oauth/start");
					// Leave this routine here.
					return;
				}
				// Disable confirm.
				confirm.disabled = true;
				// Disable cancel.
				cancel.disabled = true;
				// Show “Adding event…” as plain text in confirm.
				confirm.textContent = "Adding event…";
				// Try these steps so the recovery block can handle an error.
				try {
					// The result after waiting for the server response for text combining “/google/calendar/events/” with encode uri component using draft ID of draft.
					await api(`/google/calendar/events/${encodeURIComponent(draft.draft_id)}/approve`, {
						// Use POST because this request submits data or asks the server to perform an action.
						method: "POST",
					});
					// Save the result after waiting for the server response for “/google/calendar/events” as result.
					const result = await api("/google/calendar/events", {
						// Use POST because this request submits data or asks the server to perform an action.
						method: "POST",
						// Use a record with draft ID converted to JSON text for transport for body.
						body: JSON.stringify({ draft_id: draft.draft_id }),
					});
					// Save event of result as created.
					const created = result?.event;
					// Run this step if created of result differs from yes or, if that is empty or false, the opposite of ID of created or, if that is empty or false, the opposite of start of created or, if that is empty or false, the opposite of end of created.
					if (result?.created !== true || !created?.id || !created.start || !created.end) {
						// Stop this path by raising an error with the message “Google did not confirm the event.”.
						throw new Error("Google did not confirm the event.");
					}
					// Show summary of created as plain text in heading.
					heading.textContent = created.summary;
					// Show text combining “–” with format date using start of created, format date using end of created as plain text in date.
					date.textContent = `${formatDate(created.start)} – ${formatDate(created.end)}`;
					// Hide confirm.
					confirm.hidden = true;
					// Hide cancel.
					cancel.hidden = true;
					// Show “Created in Google Calendar. Google was asked to notify the guests.” if length of attendees, otherwise “Created in Google Calendar.” as plain text in note.
					note.textContent = attendees.length
						? "Created in Google Calendar. Google was asked to notify the guests."
						: "Created in Google Calendar.";
					// Save a new “a” page element as calendar link.
					const calendarLink = document.createElement("a");
					// Set href of calendar link to “#calendar”.
					calendarLink.href = "#calendar";
					// Show “View in Company X Calendar” as plain text in calendar link.
					calendarLink.textContent = "View in Company X Calendar";
					// Listen for “click” events on calendar link and run the code provided when they happen.
					calendarLink.addEventListener("click", () => {
						// Save date using start of created as starts at.
						const startsAt = new Date(created.start);
						// Set visible month to date using get full year on starts at, get month on starts at, 1.
						visibleMonth = new Date(startsAt.getFullYear(), startsAt.getMonth(), 1);
					});
					// Add calendar link to card.
					card.append(calendarLink);
					// Save calendar web link using html link of created as Google link.
					const googleLink = calendarWebLink(created.html_link);
					// Run this step if Google link.
					if (googleLink) card.append(googleLink);
				// Use these recovery steps if the code above raises an error.
				} catch (error) {
					// Enable cancel.
					cancel.disabled = false;
					// Run this step if error instanceof API error and status code of error equals 409 and test on the text pattern “/connect (?:your )?google/i” using message of error.
					if (error instanceof ApiError && error.statusCode === 409 && /connect (?:your )?google/i.test(error.message)) {
						// Set reconnect required to yes.
						reconnectRequired = true;
						// Show message of error as plain text in note.
						note.textContent = error.message;
						// Enable confirm.
						confirm.disabled = false;
						// Show “Reconnect Google to add this event” as plain text in confirm.
						confirm.textContent = "Reconnect Google to add this event";
					// Use this path when the preceding check fails.
					} else {
					// Enable confirm.
					confirm.disabled = false;
					// Show “Try adding this event again” as plain text in confirm.
					confirm.textContent = "Try adding this event again";
						// Show message of error if error instanceof API error, otherwise “Google Calendar could not add the event.” as plain text in note.
						note.textContent = error instanceof ApiError ? error.message : "Google Calendar could not add the event.";
					}
				}
			});
			// Listen for “click” events on cancel and run the code provided when they happen.
			cancel.addEventListener("click", async () => {
				// Disable cancel.
				cancel.disabled = true;
				// Disable confirm.
				confirm.disabled = true;
				// Try these steps so the recovery block can handle an error.
				try {
					// The result after waiting for the server response for text combining “/google/calendar/events/” with encode uri component using draft ID of draft.
					await api(`/google/calendar/events/${encodeURIComponent(draft.draft_id)}/cancel`, { method: "POST" });
					// Show cancelled of saved states as plain text in note.
					note.textContent = savedStates.cancelled;
					// Hide cancel.
					cancel.hidden = true;
					// Hide confirm.
					confirm.hidden = true;
				// Use these recovery steps if the code above raises an error.
				} catch (error) {
					// Show message of error if error instanceof API error, otherwise “The meeting draft could not be cancelled.” as plain text in note.
					note.textContent = error instanceof ApiError ? error.message : "The meeting draft could not be cancelled.";
					// Enable cancel.
					cancel.disabled = false;
					// Enable confirm.
					confirm.disabled = false;
				}
			});
			// Add heading to card.
			card.append(heading, date, calendar, description, note, confirm, cancel);
			// Add card to reply.
			reply.append(card);
		}
	}
	// Add question to exchange.
	exchange.append(question, reply);
	// Run this step if pending exchange.
	if (pendingExchange) pendingExchange.replaceWith(exchange);
	// Use this path when the preceding check fails.
	else assistantTranscript.append(exchange);
	// Set scroll top of assistant transcript to scroll height of assistant transcript.
	assistantTranscript.scrollTop = assistantTranscript.scrollHeight;
}

// Turn a Calendar link into a clickable link only after checking that its address is acceptable. Opening it
// in a new tab lets the user inspect the Google event while keeping the portal open.
function calendarWebLink(value) {
	// Run this step if the kind of value held in value differs from “string”.
	if (typeof value !== "string") return null;
	// Set aside a place for URL.
	let url;
	// Try these steps so the recovery block can handle an error.
	try {
		// Set URL to URL using value.
		url = new URL(value);
	// Use these recovery steps if the code above raises an error.
	} catch (_error) {
		// Return no value to the caller.
		return null;
	}
	// Run this step if protocol of URL differs from “https:” or, if that is empty or false, the opposite of hostname of URL equals “calendar.google.com” or, if that is empty or false, hostname of URL equals “www.google.com” and starts with on pathname of URL using “/calendar/”.
	if (url.protocol !== "https:" || !(
		url.hostname === "calendar.google.com"
		// Pass “/calendar/” into the operation above.
		|| (url.hostname === "www.google.com" && url.pathname.startsWith("/calendar/"))
	// Return no value to the caller.
	)) return null;
	// Save a new “a” page element as link.
	const link = document.createElement("a");
	// Set href of link to href of URL.
	link.href = url.href;
	// Set target of link to “_blank”.
	link.target = "_blank";
	// Set rel of link to “noopener noreferrer”.
	link.rel = "noopener noreferrer";
	// Show “Open in Google Calendar” as plain text in link.
	link.textContent = "Open in Google Calendar";
	// Return link to the caller.
	return link;
}

// Build the chat list and mark the active conversation. Each row has an action to open it and controls that
// act on that conversation ID.
function renderAssistantChats() {
	// Close assistant chat menus.
	closeAssistantChatMenus();
	// Replace the contents of assistant chat list with an empty list.
	assistantChatList.replaceChildren();
	// Run this step if the opposite of length of assistant chats.
	if (!assistantChats.length) {
		// Save a new “p” page element as empty.
		const empty = document.createElement("p");
		// Set class name of empty to “assistant-chat-empty”.
		empty.className = "assistant-chat-empty";
		// Show “Your conversations will appear here.” as plain text in empty.
		empty.textContent = "Your conversations will appear here.";
		// Add empty to assistant chat list.
		assistantChatList.append(empty);
		// Leave this routine here.
		return;
	}
	// Repeat these steps for each chat in assistant chats.
	for (const chat of assistantChats) {
		// Save a new “div” page element as row.
		const row = document.createElement("div");
		// Set class name of row to “assistant-chat-row”.
		row.className = "assistant-chat-row";
		// Set “role” on row to “listitem”.
		row.setAttribute("role", "listitem");
		// Save a new “button” page element as open.
		const open = document.createElement("button");
		// Set type of open to “button”.
		open.type = "button";
		// Set class name of open to “assistant-chat-open”.
		open.className = "assistant-chat-open";
		// Show title of chat or, if that is empty or false, “New chat” as plain text in open.
		open.textContent = chat.title || "New chat";
		// Set “aria-current” on open to string using conversation ID of chat equals active assistant chat ID.
		open.setAttribute("aria-current", String(chat.conversation_id === activeAssistantChatId));
		// Listen for “click” events on open and run the code provided when they happen.
		open.addEventListener("click", () => void openAssistantChat(chat.conversation_id));
		// Save a new “div” page element as actions.
		const actions = document.createElement("div");
		// Set class name of actions to “assistant-chat-actions”.
		actions.className = "assistant-chat-actions";
		// Save a new “button” page element as more.
		const more = document.createElement("button");
		// Set type of more to “button”.
		more.type = "button";
		// Set class name of more to “assistant-chat-more”.
		more.className = "assistant-chat-more";
		// Show “⋯” as plain text in more.
		more.textContent = "⋯";
		// Set “aria-label” on more to text combining “More options for” with title of chat or, if that is empty or false, “new chat”.
		more.setAttribute("aria-label", `More options for ${chat.title || "new chat"}`);
		// Set “aria-haspopup” on more to “menu”.
		more.setAttribute("aria-haspopup", "menu");
		// Set “aria-expanded” on more to “false”.
		more.setAttribute("aria-expanded", "false");
		// Save a new “div” page element as menu.
		const menu = document.createElement("div");
		// Set class name of menu to “assistant-chat-menu”.
		menu.className = "assistant-chat-menu";
		// Set “role” on menu to “menu”.
		menu.setAttribute("role", "menu");
		// Hide menu.
		menu.hidden = true;
		// Save a new “button” page element as remove.
		const remove = document.createElement("button");
		// Set type of remove to “button”.
		remove.type = "button";
		// Set “role” on remove to “menuitem”.
		remove.setAttribute("role", "menuitem");
		// Show “Delete chat” as plain text in remove.
		remove.textContent = "Delete chat";
		// Listen for “click” events on remove and run the code provided when they happen.
		remove.addEventListener("click", () => {
			// Hide menu.
			menu.hidden = true;
			// Set “aria-expanded” on more to “false”.
			more.setAttribute("aria-expanded", "false");
			// Start without using the result of delete assistant chat using conversation ID of chat.
			void deleteAssistantChat(chat.conversation_id);
		});
		// Listen for “click” events on more and run the code provided when they happen.
		more.addEventListener("click", () => {
			// Remember whether menu is hidden as will open.
			const willOpen = menu.hidden;
			// Close assistant chat menus.
			closeAssistantChatMenus();
			// Set hidden of menu to the opposite of will open.
			menu.hidden = !willOpen;
			// Set “aria-expanded” on more to string using will open.
			more.setAttribute("aria-expanded", String(willOpen));
		});
		// Add remove to menu.
		menu.append(remove);
		// Add more to actions.
		actions.append(more, menu);
		// Add open to row.
		row.append(open, actions);
		// Add row to assistant chat list.
		assistantChatList.append(row);
	}
}

// Close assistant chat menus.
function closeAssistantChatMenus() {
	// Repeat these steps for each more in all page elements matching “.assistant-chat-more”.
	for (const more of assistantChatList.querySelectorAll(".assistant-chat-more")) {
		// Set “aria-expanded” on more to “false”.
		more.setAttribute("aria-expanded", "false");
		// Save the first matching element for “.assistant-chat-menu” inside parent element of more as menu.
		const menu = more.parentElement.querySelector(".assistant-chat-menu");
		// Run this step if menu.
		if (menu) menu.hidden = true;
	}
}

// Get the conversations owned by the signed-in user and choose which one to show. The browser can remember
// an active conversation ID, while the server stores and checks ownership of the actual chat records.
async function loadAssistantChats() {
	// Run this step if the opposite of current user.
	if (!currentUser) return;
	// Try these steps so the recovery block can handle an error.
	try {
		// Save the result after waiting for the server response for “/assistant/chats” as result.
		const result = await api("/assistant/chats");
		// Run this step if the opposite of current user.
		if (!currentUser) return;
		// Set assistant chats to items of result if is array on array using items of result, otherwise an empty list.
		assistantChats = Array.isArray(result.items) ? result.items : [];
		// Render assistant chats.
		renderAssistantChats();
		// Run this step if length of assistant chats.
		if (assistantChats.length) {
			// Save get item on session storage using text combining “p3-active-chat:” with user ID of current user as saved chat ID.
			const savedChatId = sessionStorage.getItem(`p3-active-chat:${currentUser.user_id}`);
			// Save find on assistant chats using conversation ID of chat equals saved chat ID as saved chat.
			const savedChat = assistantChats.find((chat) => chat.conversation_id === savedChatId);
			// The result after waiting for open assistant chat using conversation ID of saved chat or, if that is empty or false, 0 of assistant chats.
			await openAssistantChat((savedChat || assistantChats[0]).conversation_id);
		}
		// Use this path when the preceding check fails.
		else await createAssistantChat();
	// Use these recovery steps if the code above raises an error.
	} catch (error) {
		// Run this step if error instanceof API error and status code of error equals 401.
		if (error instanceof ApiError && error.statusCode === 401) displayApiError(error);
		// Use this path when the preceding check fails.
		else setMessage(appMessage, "Your saved chats could not be loaded.", true);
	}
}

// Create assistant chat.
async function createAssistantChat() {
	// Run this step if the opposite of current user or, if that is empty or false, assistant busy.
	if (!currentUser || assistantBusy) return;
	// Try these steps so the recovery block can handle an error.
	try {
		// Save the result after waiting for the server response for “/assistant/chats” as chat.
		const chat = await api("/assistant/chats", { method: "POST", body: "{}" });
		// Run this step if the opposite of current user.
		if (!currentUser) return;
		// Set assistant chats to a list containing chat, all items from the items in assistant chats that satisfy conversation ID of item differs from conversation ID of chat.
		assistantChats = [chat, ...assistantChats.filter((item) => item.conversation_id !== chat.conversation_id)];
		// Set active assistant chat ID to conversation ID of chat.
		activeAssistantChatId = chat.conversation_id;
		// Set item on session storage using text combining “p3-active-chat:” with user ID of current user, active assistant chat ID.
		sessionStorage.setItem(`p3-active-chat:${currentUser.user_id}`, activeAssistantChatId);
		// Forget the cited Google Doc IDs from the previous context so a different conversation or account does
		// not send them as follow-up hints.
		assistantGoogleContextDocIds = [];
		// Empty the message area. When the selected conversation or account changes, its old messages should
		// disappear before new data is drawn.
		assistantTranscript.replaceChildren();
		// Render assistant chats.
		renderAssistantChats();
		// Focus on assistant prompt.
		assistantPrompt.focus();
	// Use these recovery steps if the code above raises an error.
	} catch (error) {
		// Display API error using error.
		displayApiError(error);
	}
}

// Ask the server for the selected conversation and show its messages in order. The server supplies the
// conversation content after checking the current user and any cited sources. The browser checks that the
// result still belongs to the chat the user has selected.
async function openAssistantChat(conversationId) {
	// Run this step if the opposite of current user or, if that is empty or false, assistant busy.
	if (!currentUser || assistantBusy) return;
	// Try these steps so the recovery block can handle an error.
	try {
		// Save the result after waiting for the server response for text combining “/assistant/chats/” with encode uri component using conversation ID as result.
		const result = await api(`/assistant/chats/${encodeURIComponent(conversationId)}`);
		// Run this step if the opposite of current user.
		if (!currentUser) return;
		// Set active assistant chat ID to conversation ID of conversation of result.
		activeAssistantChatId = result.conversation.conversation_id;
		// Set item on session storage using text combining “p3-active-chat:” with user ID of current user, active assistant chat ID.
		sessionStorage.setItem(`p3-active-chat:${currentUser.user_id}`, activeAssistantChatId);
		// Empty the message area. When the selected conversation or account changes, its old messages should
		// disappear before new data is drawn.
		assistantTranscript.replaceChildren();
		// Forget the cited Google Doc IDs from the previous context so a different conversation or account does
		// not send them as follow-up hints.
		assistantGoogleContextDocIds = [];
		// Save messages of result if is array on array using messages of result, otherwise an empty list as messages.
		const messages = Array.isArray(result.messages) ? result.messages : [];
		// Repeat these steps while index is less than length of messages.
		for (let index = 0; index < messages.length; index += 2) {
			// Save index of messages as question.
			const question = messages[index];
			// Save index plus 1 of messages as reply.
			const reply = messages[index + 1];
			// Run this step if role of question equals “user” and role of reply equals “assistant”.
			if (question?.role === "user" && reply?.role === "assistant") {
				// Render assistant result using content of question, content of reply, sources of reply.
				renderAssistantResult(question.content, reply.content, reply.sources, false, [], reply.calendar_event_drafts, reply.action_tickets);
				// Save a list made by transforming each item in the items in sources of reply or, if that is empty or false, an empty list that satisfy type of source equals “google_document” into ID of source as doc IDs.
				const docIds = (reply.sources || []).filter((source) => source.type === "google_document").map((source) => source.id);
				// Run this step if length of doc IDs.
				if (docIds.length) assistantGoogleContextDocIds = [...new Set(docIds)].slice(0, 3);
			}
		}
		// Render assistant chats.
		renderAssistantChats();
	// Use these recovery steps if the code above raises an error.
	} catch (error) {
		// Display API error using error.
		displayApiError(error);
	}
}

// Delete assistant chat.
async function deleteAssistantChat(conversationId) {
	// Save find on assistant chats using conversation ID of item equals conversation ID as chat.
	const chat = assistantChats.find((item) => item.conversation_id === conversationId);
	// Run this step if the opposite of chat or, if that is empty or false, the opposite of confirm on window using text combining “Delete “” with title of chat or, if that is empty or false, “New chat”.
	if (!chat || !window.confirm(`Delete “${chat.title || "New chat"}” and its messages? This cannot be undone.`)) return;
	// Try these steps so the recovery block can handle an error.
	try {
		// The result after waiting for the server response for text combining “/assistant/chats/” with encode uri component using conversation ID.
		await api(`/assistant/chats/${encodeURIComponent(conversationId)}`, { method: "DELETE" });
		// Set assistant chats to the items in assistant chats that satisfy conversation ID of item differs from conversation ID.
		assistantChats = assistantChats.filter((item) => item.conversation_id !== conversationId);
		// Run this step if active assistant chat ID equals conversation ID.
		if (activeAssistantChatId === conversationId) {
			// Set active assistant chat ID to no value.
			activeAssistantChatId = null;
			// Empty the message area. When the selected conversation or account changes, its old messages should
			// disappear before new data is drawn.
			assistantTranscript.replaceChildren();
			// Forget the cited Google Doc IDs from the previous context so a different conversation or account does
			// not send them as follow-up hints.
			assistantGoogleContextDocIds = [];
		}
		// Render assistant chats.
		renderAssistantChats();
		// Run this step if the opposite of length of assistant chats.
		if (!assistantChats.length) await createAssistantChat();
		// Use this path when the preceding check fails.
		else if (activeAssistantChatId === null) await openAssistantChat(assistantChats[0].conversation_id);
	// Use these recovery steps if the code above raises an error.
	} catch (error) {
		// Display API error using error.
		displayApiError(error);
	}
}

// Send the typed message and active conversation ID to FastAPI. Lock the form while waiting and display a
// loading reply. Before drawing the result, check the request number and current session so a late reply
// cannot appear in the wrong chat.
async function submitAssistantMessage(event) {
	// Stop the browser’s built-in reaction to this event. For form submissions this prevents a page reload,
	// allowing the JavaScript below to send the request and update the screen in place.
	event.preventDefault();
	// Ignore a submit attempt when the server reports that the assistant is unavailable or another message is
	// still being processed.
	if (!assistantAvailable || assistantBusy) return;
	// Read the text from the chat box and remove spaces at the beginning and end. The next check treats a
	// message made only of spaces as empty.
	const message = assistantPrompt.value.trim();
	// Stop here when the input is empty after trimming spaces. This prevents a blank turn from being sent to
	// the server.
	if (!message) return;
	// Increase the shared message-request counter and keep its new value for this submission. Later the reply
	// Give this request a new number using the assistant request ID counter. Later the code compares that
	// number with the current one so only the newest response updates the page.
	const requestId = ++assistantRequestId;
	// Mark the assistant as busy while this request is running. The submit handler checks this flag so a
	// second message cannot be started during this turn.
	assistantBusy = true;
	// Disable the Send button while the current message is being processed so it cannot be submitted again by
	// clicking it.
	assistantSend.disabled = true;
	// Temporarily prevent editing the chat input while its message is being processed.
	assistantPrompt.disabled = true;
	// Render assistant result using message, “Searching information you are authorized to access…”, an empty list.
	renderAssistantResult(message, "Searching information you are authorized to access…", [], true);
	// Try these steps so the recovery block can handle an error.
	try {
		// Collect the data FastAPI needs for this one message. The server uses the conversation ID to load its
		// own saved context.
		const assistantRequestPayload = {
			// Include the current message under that name.
			message,
			// Identify the selected conversation. FastAPI uses this ID together with the signed-in account to look
			// up that account’s saved messages.
			conversation_id: activeAssistantChatId,
			// Send the browser’s local time zone so the backend can interpret phrases such as tomorrow and times on
			// the Calendar. Use UTC if the browser supplies no zone.
			time_zone: Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC",
		};
		// Run this step if length of assistant Google context doc IDs.
		if (assistantGoogleContextDocIds.length) {
			// Set context Google doc IDs of assistant request payload to assistant Google context doc IDs.
			assistantRequestPayload.context_google_doc_ids = assistantGoogleContextDocIds;
		}
		// Send the message to the assistant endpoint and pause here until the server returns a response or raises
		// an error.
		const result = await api("/assistant/ask", {
			// Use POST because this request submits data or asks the server to perform an action.
			method: "POST",
			// Use assistant request payload converted to JSON text for transport for body.
			body: JSON.stringify(assistantRequestPayload),
		});
		// Discard a result or error if a newer action replaced this request number or the user has signed out
		// Ignore the result if a newer action replaced the assistant request ID or the user signed out during the
		// wait.
		if (requestId !== assistantRequestId || !currentUser) return;
		// Set active assistant chat ID to conversation ID of result.
		activeAssistantChatId = result.conversation_id;
		// Set item on session storage using text combining “p3-active-chat:” with user ID of current user, active assistant chat ID.
		sessionStorage.setItem(`p3-active-chat:${currentUser.user_id}`, activeAssistantChatId);
		// Save a list made by transforming each item in the items in sources of result that satisfy type of source equals “google_document” and the kind of value held in ID of source equals “string” into ID of source if is array on array using sources of result, otherwise an empty list as returned Google doc IDs.
		const returnedGoogleDocIds = Array.isArray(result.sources)
			? result.sources
				// Continue the previous result by using type.
				.filter((source) => source?.type === "google_document" && typeof source.id === "string")
				// Continue the previous result by using ID.
				.map((source) => source.id)
			: [];
		// Run this step if length of returned Google doc IDs.
		if (returnedGoogleDocIds.length) {
			// Remember up to three different Google Doc IDs cited by the reply so a follow-up can refer to them. The
			// backend still checks whether they are selected and accessible.
			assistantGoogleContextDocIds = [...new Set(returnedGoogleDocIds)].slice(0, 3);
		}
		// Clear the composer after a successful response so the user can type the next message.
		assistantPrompt.value = "";
		// Render assistant result using message, answer of result, sources of result.
		for (const replacement of result.action_tickets || []) {
			if (!replacement.supersedes) continue;
			for (const old of document.querySelectorAll("[data-ticket-id]")) {
				if (old.dataset.ticketId !== replacement.supersedes) continue;
				const status = old.querySelector(".calendar-request-status");
				status.textContent = "Replaced";
				status.dataset.status = "superseded";
				old.querySelector(".calendar-request-actions")?.remove();
			}
		}
		renderAssistantResult(message, result.answer, result.sources, false, result.action_requests, result.calendar_event_drafts, result.action_tickets);
		// Save find on assistant chats using conversation ID of chat equals active assistant chat ID as saved.
		const saved = assistantChats.find((chat) => chat.conversation_id === activeAssistantChatId);
		// Run this step if saved and title of saved equals “New chat”.
		if (saved && saved.title === "New chat") {
			// Set title of saved to a portion of replace on message using the text pattern “/\s+/g”, “” with spaces removed from the ends starting at 0 and stopping before 120 or, if that is empty or false, “New chat”.
			saved.title = message.replace(/\s+/g, " ").trim().slice(0, 120) || "New chat";
			// Set updated at of saved to to iso string on date.
			saved.updated_at = new Date().toISOString();
			// Sort on assistant chats using locale compare on updated at of right using updated at of left.
			assistantChats.sort((left, right) => right.updated_at.localeCompare(left.updated_at));
			// Render assistant chats.
			renderAssistantChats();
		}
	// Use these recovery steps if the code above raises an error.
	} catch (error) {
		// Discard a result or error if a newer action replaced this request number or the user has signed out
		// Ignore the result if a newer action replaced the assistant request ID or the user signed out during the
		// wait.
		if (requestId !== assistantRequestId || !currentUser) return;
		// Handle an expired or missing session separately. The error display flow returns the user to sign-in for
		// an HTTP 401 response.
		if (error instanceof ApiError && error.statusCode === 401) {
			// Display API error using error.
			displayApiError(error);
			// Leave this routine here.
			return;
		}
		// Render assistant result using message, message of error if error instanceof API error, otherwise “The assistant is unavailable. Try again later.”, an empty list.
		renderAssistantResult(
			// Pass message into the operation above.
			message,
			// Pass message of error if error instanceof API error, otherwise “The assistant is unavailable. Try again later.” into the operation above.
			error instanceof ApiError ? error.message : "The assistant is unavailable. Try again later.",
			// Pass an empty list into the operation above.
			[],
		);
	// Run these cleanup steps whether the attempt succeeds or fails.
	} finally {
		// Run this step if request ID equals assistant request ID.
		if (requestId === assistantRequestId) {
			// Reset the assistant to show it is ready to accept a message.
			assistantBusy = false;
			// Enable assistant prompt.
			assistantPrompt.disabled = false;
			// Set disabled of assistant send to the opposite of assistant available or, if that is empty or false, the opposite of input value of assistant prompt with spaces removed from the ends.
			assistantSend.disabled = !assistantAvailable || !assistantPrompt.value.trim();
		}
	}
}

// Work with display API error.
function displayApiError(error, target = appMessage) {
	// Handle an expired or missing session separately. The error display flow returns the user to sign-in for
	// an HTTP 401 response.
	if (error instanceof ApiError && error.statusCode === 401) {
		// Show login using “Your session expired. Sign in again.”.
		showLogin("Your session expired. Sign in again.");
		// Leave this routine here.
		return;
	}
	// Set message using target, message of error if error instanceof API error, otherwise “The service is unavailable. Try again.”, yes.
	setMessage(target, error instanceof ApiError ? error.message : "The service is unavailable. Try again.", true);
}

// Work with display Google error.
function displayGoogleError(error, target) {
	// Run this step if error instanceof API error and status code of error equals 409 and connected of Google connection.
	if (error instanceof ApiError && error.statusCode === 409 && googleConnection?.connected) {
		// Set needs reconnect of Google connection to yes.
		googleConnection.needs_reconnect = true;
		// Render Google connection.
		renderGoogleConnection();
	}
	// Display API error using error, target.
	displayApiError(error, target);
}

// Format date.
function formatDate(value, options = {}) {
	// Save date using value as date.
	const date = new Date(value);
	// Return “” if is na n on number using get time on date, otherwise to locale string on date using no value, options to the caller.
	return Number.isNaN(date.getTime()) ? "" : date.toLocaleString(undefined, options);
}

// Work with status class.
function statusClass(value) {
	// Save a record with open, in progress, waiting, resolved as names.
	const names = { open: "status-open", in_progress: "status-progress", waiting: "status-waiting", resolved: "status-resolved" };
	// Return input value of names or, if that is empty or false, “status-open” to the caller.
	return names[value] || "status-open";
}

// Turn tickets returned by the server into buttons in the list. Text such as a ticket subject goes into the
// button as literal text so a user’s description cannot become page markup.
function renderTicketList() {
	// Replace the contents of ticket list with an empty list.
	ticketList.replaceChildren();
	// Repeat these steps for each ticket in tickets.
	for (const ticket of tickets) {
		// Save a new “li” page element as item.
		const item = document.createElement("li");
		// Save a new “button” page element as button.
		const button = document.createElement("button");
		// Set type of button to “button”.
		button.type = "button";
		// Set class name of button to “ticket-row”.
		button.className = "ticket-row";
		// Set “aria-pressed” on button to string using ticket ID of ticket equals selected ticket ID.
		button.setAttribute("aria-pressed", String(ticket.ticket_id === selectedTicketId));
		// Listen for “click” events on button and run the code provided when they happen.
		button.addEventListener("click", () => void selectTicket(ticket.ticket_id));
		// Save a new “span” page element as copy.
		const copy = document.createElement("span");
		// Set class name of copy to “ticket-row-copy”.
		copy.className = "ticket-row-copy";
		// Save a new “span” page element as number.
		const number = document.createElement("span");
		// Set class name of number to “ticket-number”.
		number.className = "ticket-number";
		// Show ticket number of ticket as plain text in number.
		number.textContent = ticket.ticket_number;
		// Save a new “strong” page element as subject.
		const subject = document.createElement("strong");
		// Display the saved ticket subject literally, so characters entered by the ticket author are treated as
		// part of the label.
		subject.textContent = ticket.subject;
		// Save a new “span” page element as owner.
		const owner = document.createElement("span");
		// Set class name of owner to “ticket-owner”.
		owner.className = "ticket-owner";
		// Show owner name of ticket or, if that is empty or false, “” as plain text in owner.
		owner.textContent = ticket.owner_name || "";
		// Add number to copy.
		copy.append(number, subject);
		// Run this step if visible text of owner.
		if (owner.textContent) copy.append(owner);
		// Save a new “span” page element as status.
		const status = document.createElement("span");
		// Set class name of status to text combining “status-pill” with status class using status of ticket.
		status.className = `status-pill ${statusClass(ticket.status)}`;
		// Show “Pending review” if review state of ticket equals “pending”, otherwise replace all on review state of ticket or, if that is empty or false, status of ticket using “_”, “” as plain text in status.
		status.textContent = ticket.review_state === "pending"
			? "Pending review"
			// Pass “_” into the operation above.
			: (ticket.review_state || ticket.status).replaceAll("_", " ");
		// Add copy to button.
		button.append(copy, status);
		// Add button to item.
		item.append(button);
		// Add item to ticket list.
		ticketList.append(item);
	}
	// Set hidden of ticket empty to length of tickets is greater than 0.
	ticketEmpty.hidden = tickets.length > 0;
	// Run this step if length of tickets equals 0.
	if (tickets.length === 0) {
		// Save the first matching element for “p” inside ticket empty as empty description.
		const emptyDescription = ticketEmpty.querySelector("p");
		// Run this step if permissions of current user contains “ticket.create.own”.
		if (currentUser?.permissions?.includes("ticket.create.own")) {
			// Show “You have not created any tickets yet. Use the form above to open a s…” as plain text in empty description.
			emptyDescription.textContent = "You have not created any tickets yet. Use the form above to open a support request.";
		// Use this path when the preceding check fails.
		} else if (currentUser?.permissions?.includes("ticket.read.assigned")) {
			// Show “No tickets are assigned or designated to your Support account yet.” as plain text in empty description.
			emptyDescription.textContent = "No tickets are assigned or designated to your Support account yet.";
		// Use this path when the preceding check fails.
		} else if (currentUser?.permissions?.includes("ticket.read.all")) {
			// Show “There are no tickets in the system yet.” as plain text in empty description.
			emptyDescription.textContent = "There are no tickets in the system yet.";
		// Use this path when the preceding check fails.
		} else {
			// Show “This account does not have permission to read tickets.” as plain text in empty description.
			emptyDescription.textContent = "This account does not have permission to read tickets.";
		}
	}
}

// Build the comment list from the response, using one heading for the author and time and one text
// paragraph for the body of each comment.
function renderComments(comments) {
	// Find the HTML element whose id is comment-list and keep it as list. Later code can read or update this
	// element without searching the page again.
	const list = document.getElementById("comment-list");
	// Replace the contents of list with an empty list.
	list.replaceChildren();
	// Run this step if length of comments equals 0.
	if (comments.length === 0) {
		// Save a new “li” page element as empty.
		const empty = document.createElement("li");
		// Set class name of empty to “comment-empty”.
		empty.className = "comment-empty";
		// Show “No comments yet.” as plain text in empty.
		empty.textContent = "No comments yet.";
		// Add empty to list.
		list.append(empty);
		// Leave this routine here.
		return;
	}
	// Repeat these steps for each comment in comments.
	for (const comment of comments) {
		// Save a new “li” page element as item.
		const item = document.createElement("li");
		// Save a new “div” page element as heading.
		const heading = document.createElement("div");
		// Set class name of heading to “comment-heading”.
		heading.className = "comment-heading";
		// Save a new “strong” page element as author.
		const author = document.createElement("strong");
		// Show author name of comment as plain text in author.
		author.textContent = comment.author_name;
		// Save a new “time” page element as date.
		const date = document.createElement("time");
		// Set date time of date to created at of comment.
		date.dateTime = comment.created_at;
		// Show format date using created at of comment as plain text in date.
		date.textContent = formatDate(comment.created_at);
		// Save a new “p” page element as body.
		const body = document.createElement("p");
		// Set class name of body to “comment-body”.
		body.className = "comment-body";
		// Display the saved comment literally. Assigning to the text property keeps a user’s comment from being
		// interpreted as page markup.
		body.textContent = comment.body;
		// Add author to heading.
		heading.append(author, date);
		// Add heading to item.
		item.append(heading, body);
		// Add item to list.
		list.append(item);
	}
}

// Switch the workspace to the selected ticket, clear old details while waiting, and request the fresh
// ticket from the server. Once it arrives, show the description and comments and toggle the actions the
// account may use. A request number prevents an earlier reply from replacing the current selection.
async function selectTicket(ticketId) {
	// Set selected ticket ID to ticket ID.
	selectedTicketId = ticketId;
	// Give this ticket-details request its own number. If another ticket is selected first, that newer request
	// Give this request a new number using the detail request ID counter. Later the code compares that number
	// with the current one so only the newest response updates the page.
	const requestId = ++detailRequestId;
	// Render ticket list.
	renderTicketList();
	// Show ticket detail.
	ticketDetail.hidden = false;
	// Show “Loading ticket…” as plain text in the page element identified by “ticket-detail-title”.
	document.getElementById("ticket-detail-title").textContent = "Loading ticket…";
	// Show “” as plain text in the page element identified by “ticket-meta”.
	document.getElementById("ticket-meta").textContent = "";
	// Replace the contents of the page element identified by “ticket-description” with an empty list.
	document.getElementById("ticket-description").replaceChildren();
	// Replace the contents of the page element identified by “comment-list” with an empty list.
	document.getElementById("comment-list").replaceChildren();
	// Hide comment form.
	commentForm.hidden = true;
	// Hide ticket assignment form.
	ticketAssignmentForm.hidden = true;
	// Hide ticket review form.
	ticketReviewForm.hidden = true;
	// Set message using ticket message, “”.
	setMessage(ticketMessage, "");
	// Try these steps so the recovery block can handle an error.
	try {
		// Ask the server for the selected ticket and its comments. Encode the ID so it stays in one part of the
		// URL, then let the server check this session’s visibility.
		const ticket = await api(`/tickets/${encodeURIComponent(ticketId)}`);
		// Use the ticket reply only if it still belongs to the newest selection and an account is still signed
		// in.
		if (requestId !== detailRequestId || !currentUser) return;
		// Set selected ticket assignee ID to assignee user ID of ticket or, if that is empty or false, no value.
		selectedTicketAssigneeId = ticket.assignee_user_id || null;
		// Show text combining “·” with ticket number of ticket, subject of ticket as plain text in the page element identified by “ticket-detail-title”.
		document.getElementById("ticket-detail-title").textContent = `${ticket.ticket_number} · ${ticket.subject}`;
		// Save “Pending review” if review state of ticket equals “pending”, otherwise review state of ticket as review.
		const review = ticket.review_state === "pending" ? "Pending review" : ticket.review_state;
		// Show the items in the items in a list containing comment, owner name of ticket, text combining “request” with request kind of ticket if request kind of ticket, otherwise “”, review or, if that is empty or false, replace all on status of ticket using “_”, “” and more that satisfy boolean combined into text with “·” between them as plain text in the page element identified by “ticket-meta”.
		document.getElementById("ticket-meta").textContent = [
			// Add owner name of ticket to this list.
			ticket.owner_name, ticket.request_kind ? `${ticket.request_kind} request` : "",
			// Pass “_” into the operation above.
			review || ticket.status.replaceAll("_", " "), formatDate(ticket.created_at),
		// Pass boolean into the operation above.
		].filter(Boolean).join(" · ");
		// Save a new “h3” page element as heading.
		const heading = document.createElement("h3");
		// Show “Description” as plain text in heading.
		heading.textContent = "Description";
		// Save a new “p” page element as description.
		const description = document.createElement("p");
		// Put the description inside the paragraph as visible text. Even if it contains tag-like characters, the
		// browser does not turn them into page elements.
		description.textContent = ticket.description;
		// Replace the contents of the page element identified by “ticket-description” with heading.
		document.getElementById("ticket-description").replaceChildren(heading, description);
		// Render comments using comments of ticket.
		renderComments(ticket.comments);
		// Save a collection that keeps only unique values from permissions of current user or, if that is empty or false, an empty list as permissions.
		const permissions = new Set(currentUser.permissions || []);
		// Offer the review controls only when the account can review and the selected ticket is still pending.
		// The server verifies both conditions again on submission.
		ticketReviewForm.hidden = !permissions.has("ticket.review") || ticket.review_state !== "pending";
		// Set hidden of comment form to the opposite of whether “ticket.comment.own” is in permissions and the opposite of whether “ticket.comment.assigned” is in permissions and the opposite of whether “ticket.comment.all” is in permissions.
		commentForm.hidden = !permissions.has("ticket.comment.own") && !permissions.has("ticket.comment.assigned") && !permissions.has("ticket.comment.all");
		// Show the assignment form only to an account whose grants include ticket assignment.
		ticketAssignmentForm.hidden = !permissions.has("ticket.assign");
		// Run this step if “ticket.assign” is in permissions.
		if (permissions.has("ticket.assign")) {
			// Set input value of ticket assignee to selected ticket assignee ID or, if that is empty or false, “”.
			ticketAssignee.value = selectedTicketAssigneeId || "";
			// Keep assignment disabled until the server has returned the eligible support accounts. The user needs
			// that list before they can choose an assignee.
			ticketAssignmentForm.querySelector('button[type="submit"]').disabled = !supportUsersLoaded;
		}
	// Use these recovery steps if the code above raises an error.
	} catch (error) {
		// Ignore a reply for a ticket the user has stopped viewing. A newer ticket selection changes the shared
		// request number.
		if (requestId !== detailRequestId) return;
		// Hide ticket detail.
		ticketDetail.hidden = true;
		// Display API error using error, ticket message.
		displayApiError(error, ticketMessage);
	}
}

// Read whether the user clicked Approve or Reject and send that decision for the selected ticket. The
// server checks whether the ticket is still pending and the signed-in account may review it.
async function submitTicketReview(event) {
	// Stop the browser’s built-in reaction to this event. For form submissions this prevents a page reload,
	// allowing the JavaScript below to send the request and update the screen in place.
	event.preventDefault();
	// Save selected ticket ID as ticket ID.
	const ticketId = selectedTicketId;
	// Save input value of submitter of event as decision.
	const decision = event.submitter?.value;
	// Run this step if the opposite of ticket ID or, if that is empty or false, the opposite of decision.
	if (!ticketId || !decision) return;
	// Save a list containing all items from all page elements matching “button” as buttons.
	const buttons = [...ticketReviewForm.querySelectorAll("button")];
	// For each on buttons using the steps below.
	buttons.forEach((button) => { button.disabled = true; });
	// Try these steps so the recovery block can handle an error.
	try {
		// The result after waiting for the server response for text combining “/tickets/” with encode uri component using ticket ID.
		await api(`/tickets/${encodeURIComponent(ticketId)}/review`, {
			// Use POST because this request submits data or asks the server to perform an action.
			method: "POST",
			// Use a record with decision converted to JSON text for transport for body.
			body: JSON.stringify({ decision }),
		});
		// Run this step if selected ticket ID differs from ticket ID.
		if (selectedTicketId !== ticketId) return;
		// The result after waiting for load tickets.
		await loadTickets();
		// The result after waiting for select ticket using ticket ID.
		await selectTicket(ticketId);
		// Set message using ticket message, text combining “Request” with decision.
		setMessage(ticketMessage, `Request ${decision}.`);
	// Use these recovery steps if the code above raises an error.
	} catch (error) {
		// Display API error using error, ticket message.
		displayApiError(error, ticketMessage);
	// Run these cleanup steps whether the attempt succeeds or fails.
	} finally {
		// For each on buttons using the steps below.
		buttons.forEach((button) => { button.disabled = false; });
	}
}

// Load assignable support users.
async function loadAssignableSupportUsers() {
	// Try these steps so the recovery block can handle an error.
	try {
		// Save the result after waiting for the server response for “/tickets/assignable-support-users” as result.
		const result = await api("/tickets/assignable-support-users");
		// Run this step if the opposite of whether permissions of current user contains “ticket.assign”.
		if (!currentUser?.permissions?.includes("ticket.assign")) return;
		// Set assignable support users to items of result if is array on array using items of result, otherwise an empty list.
		assignableSupportUsers = Array.isArray(result.items) ? result.items : [];
		// Set support users loaded to yes.
		supportUsersLoaded = true;
		// Replace the contents of ticket assignee with option using “Unassigned”, “”.
		ticketAssignee.replaceChildren(new Option("Unassigned", ""));
		// Repeat these steps for each support user in assignable support users.
		for (const supportUser of assignableSupportUsers) {
			// Add option using display name of support user, user ID of support user to ticket assignee.
			ticketAssignee.add(new Option(supportUser.display_name, supportUser.user_id));
		}
		// Run this step if selected ticket ID and the opposite of hidden of ticket detail.
		if (selectedTicketId && !ticketDetail.hidden) {
			// Set input value of ticket assignee to selected ticket assignee ID or, if that is empty or false, “”.
			ticketAssignee.value = selectedTicketAssigneeId || "";
			// Enable the first matching element for “button[type="submit"]” inside ticket assignment form.
			ticketAssignmentForm.querySelector('button[type="submit"]').disabled = false;
		}
	// Use these recovery steps if the code above raises an error.
	} catch (_error) {
		// Set assignable support users to an empty list.
		assignableSupportUsers = [];
		// Make sure the list of assignable support staff can be reloaded for this account.
		supportUsersLoaded = false;
		// Set message using ticket message, “Support accounts could not be loaded for assignment.”, yes.
		setMessage(ticketMessage, "Support accounts could not be loaded for assignment.", true);
	}
}

// Submit ticket assignment.
async function submitTicketAssignment(event) {
	// Stop the browser’s built-in reaction to this event. For form submissions this prevents a page reload,
	// allowing the JavaScript below to send the request and update the screen in place.
	event.preventDefault();
	// Run this step if the opposite of whether permissions of current user contains “ticket.assign” or, if that is empty or false, the opposite of selected ticket ID.
	if (!currentUser?.permissions?.includes("ticket.assign") || !selectedTicketId) return;
	// Save the first matching element for “button[type="submit"]” inside ticket assignment form as submit.
	const submit = ticketAssignmentForm.querySelector('button[type="submit"]');
	// Disable submit.
	submit.disabled = true;
	// Save selected ticket ID as ticket ID.
	const ticketId = selectedTicketId;
	// Save input value of ticket assignee or, if that is empty or false, no value as support user ID.
	const supportUserId = ticketAssignee.value || null;
	// Try these steps so the recovery block can handle an error.
	try {
		// The result after waiting for the server response for text combining “/tickets/” with encode uri component using ticket ID.
		await api(`/tickets/${encodeURIComponent(ticketId)}/assignment`, {
			// Use “PUT” for method.
			method: "PUT",
			// Use a record with support user ID converted to JSON text for transport for body.
			body: JSON.stringify({ support_user_id: supportUserId }),
		});
		// Set message using ticket message, “Ticket assigned to Support.” if support user ID, otherwise “Ticket is now unassigned.”.
		setMessage(ticketMessage, supportUserId ? "Ticket assigned to Support." : "Ticket is now unassigned.");
		// The result after waiting for load tickets.
		await loadTickets();
		// The result after waiting for select ticket using ticket ID.
		await selectTicket(ticketId);
	// Use these recovery steps if the code above raises an error.
	} catch (error) {
		// Display API error using error, ticket message.
		displayApiError(error, ticketMessage);
	// Run these cleanup steps whether the attempt succeeds or fails.
	} finally {
		// Enable submit.
		submit.disabled = false;
	}
}

// Load tickets.
async function loadTickets() {
	// Run this step if the opposite of current user.
	if (!currentUser) return;
	// Give this request a new number using the tickets request ID counter. Later the code compares that number
	// with the current one so only the newest response updates the page.
	const requestId = ++ticketsRequestId;
	// Update detail request ID using 1.
	detailRequestId += 1;
	// Set tickets to an empty list.
	tickets = [];
	// Set selected ticket ID to no value.
	selectedTicketId = null;
	// Replace the contents of ticket list with an empty list.
	ticketList.replaceChildren();
	// Hide ticket empty.
	ticketEmpty.hidden = true;
	// Hide ticket detail.
	ticketDetail.hidden = true;
	// Hide comment form.
	commentForm.hidden = true;
	// Set message using ticket message, “”.
	setMessage(ticketMessage, "");
	// Show “Loading…” as plain text in ticket load state.
	ticketLoadState.textContent = "Loading…";
	// Try these steps so the recovery block can handle an error.
	try {
		// Save the result after waiting for the server response for “/tickets” as result.
		const result = await api("/tickets");
		// Ignore the result if a newer action replaced the tickets request ID or the user signed out during the
		// wait.
		if (requestId !== ticketsRequestId || !currentUser) return;
		// Set tickets to items of result.
		tickets = result.items;
		// Render ticket list.
		renderTicketList();
		// Show text combining length of tickets, “ticket” if length of tickets equals 1, otherwise “tickets” as plain text in ticket load state.
		ticketLoadState.textContent = `${tickets.length} ${tickets.length === 1 ? "ticket" : "tickets"}`;
	// Use these recovery steps if the code above raises an error.
	} catch (error) {
		// Run this step if request ID differs from tickets request ID.
		if (requestId !== ticketsRequestId) return;
		// Show “” as plain text in ticket load state.
		ticketLoadState.textContent = "";
		// Run this step if error instanceof API error and status code of error equals 403.
		if (error instanceof ApiError && error.statusCode === 403) setMessage(ticketMessage, "Ticket access is not enabled for this account.", true);
		// Use this path when the preceding check fails.
		else displayApiError(error, ticketMessage);
	}
}

// Submit ticket create.
async function submitTicketCreate(event) {
	// Stop the browser’s built-in reaction to this event. For form submissions this prevents a page reload,
	// allowing the JavaScript below to send the request and update the screen in place.
	event.preventDefault();
	// Run this step if the opposite of whether permissions of current user contains “ticket.create.own”.
	if (!currentUser?.permissions?.includes("ticket.create.own")) return;
	// Save the first matching element for “button[type="submit"]” inside ticket create form as submit.
	const submit = ticketCreateForm.querySelector('button[type="submit"]');
	// Save input value of the page element identified by “ticket-subject” with spaces removed from the ends as subject.
	const subject = document.getElementById("ticket-subject").value.trim();
	// Save input value of the page element identified by “ticket-description-input” with spaces removed from the ends as description.
	const description = document.getElementById("ticket-description-input").value.trim();
	// Run this step if the opposite of subject or, if that is empty or false, the opposite of description.
	if (!subject || !description) return;
	// Disable submit.
	submit.disabled = true;
	// Show “Creating ticket…” as plain text in submit.
	submit.textContent = "Creating ticket…";
	// Set message using ticket message, “Submitting your ticket…”.
	setMessage(ticketMessage, "Submitting your ticket…");
	// Try these steps so the recovery block can handle an error.
	try {
		// Save the result after waiting for the server response for “/tickets” as created.
		const created = await api("/tickets", {
			// Use POST because this request submits data or asks the server to perform an action.
			method: "POST",
			// Use a record with subject, description converted to JSON text for transport for body.
			body: JSON.stringify({ subject, description }),
		});
		// Reset on ticket create form.
		ticketCreateForm.reset();
		// The result after waiting for load tickets.
		await loadTickets();
		// The result after waiting for select ticket using ticket ID of created.
		await selectTicket(created.ticket_id);
		// Set message using ticket message, text combining “Ticket” with ticket number of created.
		setMessage(ticketMessage, `Ticket ${created.ticket_number} was created and is now visible in your list.`);
	// Use these recovery steps if the code above raises an error.
	} catch (error) {
		// Display API error using error, ticket message.
		displayApiError(error, ticketMessage);
	// Run these cleanup steps whether the attempt succeeds or fails.
	} finally {
		// Enable submit.
		submit.disabled = false;
		// Show “Create ticket” as plain text in submit.
		submit.textContent = "Create ticket";
	}
}

// Work with event date key.
function eventDateKey(event) {
	// Run this step if all day of event.
	if (event.all_day) return event.start || "";
	// Save date using start of event as date.
	const date = new Date(event.start);
	// Run this step if is na n on number using get time on date.
	if (Number.isNaN(date.getTime())) return "";
	// Return text combining “-” with get full year on date, pad start on string using get month on date plus 1 using 2, “0”, pad start on string using get date on date using 2, “0” to the caller.
	return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}-${String(date.getDate()).padStart(2, "0")}`;
}

// Draw the visible month and place the loaded events on their days. Month navigation changes the date this
// view displays. The calendar loader separately asks the server for the events for that month when Google
// is connected.
function renderCalendar() {
	// Save get full year on visible month as year.
	const year = visibleMonth.getFullYear();
	// Save get month on visible month as month.
	const month = visibleMonth.getMonth();
	// Save to locale date string on visible month using no value, a record with month, year as month name.
	const monthName = visibleMonth.toLocaleDateString(undefined, { month: "long", year: "numeric" });
	// Show month name as plain text in the page element identified by “calendar-month”.
	document.getElementById("calendar-month").textContent = monthName;
	// Save map as event map.
	const eventMap = new Map();
	// Repeat these steps for each event in calendar events.
	for (const event of calendarEvents) {
		// Save event date key using event as key.
		const key = eventDateKey(event);
		// Run this step if the opposite of key.
		if (!key) continue;
		// Run this step if the opposite of whether key is in event map.
		if (!eventMap.has(key)) eventMap.set(key, []);
		// Add event to get on event map using key.
		eventMap.get(key).push(event);
	}
	// Save get day on date using year, month, 1 plus 6 % 7 as first weekday.
	const firstWeekday = (new Date(year, month, 1).getDay() + 6) % 7;
	// Save get date on date using year, month plus 1, 0 as number of days.
	const numberOfDays = new Date(year, month + 1, 0).getDate();
	// Save ceil on math using first weekday plus number of days / 7 as week count.
	const weekCount = Math.ceil((firstWeekday + numberOfDays) / 7);
	// Save date using year, month, 1 minus first weekday as grid start.
	const gridStart = new Date(year, month, 1 - firstWeekday);
	// Find the HTML element whose id is calendar-days and keep it as body. Later code can read or update this
	// element without searching the page again.
	const body = document.getElementById("calendar-days");
	// Replace the contents of body with an empty list.
	body.replaceChildren();
	// Repeat these steps while week is less than week count.
	for (let week = 0; week < weekCount; week += 1) {
		// Save a new “tr” page element as row.
		const row = document.createElement("tr");
		// Repeat these steps while weekday is less than 7.
		for (let weekday = 0; weekday < 7; weekday += 1) {
			// Save date using get full year on grid start, get month on grid start, get date on grid start plus week times 7 plus weekday as date.
			const date = new Date(gridStart.getFullYear(), gridStart.getMonth(), gridStart.getDate() + week * 7 + weekday);
			// Save a new “td” page element as cell.
			const cell = document.createElement("td");
			// Save text combining “-” with get full year on date, pad start on string using get month on date plus 1 using 2, “0”, pad start on string using get date on date using 2, “0” as iso date.
			const isoDate = `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}-${String(date.getDate()).padStart(2, "0")}`;
			// Save a new “time” page element as date label.
			const dateLabel = document.createElement("time");
			// Set date time of date label to iso date.
			dateLabel.dateTime = isoDate;
			// Show string using get date on date as plain text in date label.
			dateLabel.textContent = String(date.getDate());
			// Run this step if get month on date differs from month.
			if (date.getMonth() !== month) cell.classList.add("outside-month");
			// Save get full year on date equals get full year on today and get month on date equals get month on today and get date on date equals get date on today as is today.
			const isToday = date.getFullYear() === today.getFullYear() && date.getMonth() === today.getMonth() && date.getDate() === today.getDate();
			// Run this step if is today.
			if (isToday) {
				// Add “is-today” to CSS classes of cell.
				cell.classList.add("is-today");
				// Set “aria-current” on date label to “date”.
				dateLabel.setAttribute("aria-current", "date");
			}
			// Add date label to cell.
			cell.append(dateLabel);
			// Save get on event map using iso date or, if that is empty or false, an empty list as day events.
			const dayEvents = eventMap.get(isoDate) || [];
			// Run this step if length of day events.
			if (dayEvents.length) {
				// Save a new “ul” page element as list.
				const list = document.createElement("ul");
				// Set class name of list to “calendar-cell-events”.
				list.className = "calendar-cell-events";
				// Repeat these steps for each event in a portion of day events starting at 0 and stopping before 2.
				for (const event of dayEvents.slice(0, 2)) {
					// Save a new “li” page element as item.
					const item = document.createElement("li");
					// Show summary of event as plain text in item.
					item.textContent = event.summary;
					// Set title of item to summary of event.
					item.title = event.summary;
					// Add item to list.
					list.append(item);
				}
				// Run this step if length of day events is greater than 2.
				if (dayEvents.length > 2) {
					// Save a new “li” page element as more.
					const more = document.createElement("li");
					// Set class name of more to “calendar-more”.
					more.className = "calendar-more";
					// Show text combining “+” with length of day events minus 2 as plain text in more.
					more.textContent = `+${dayEvents.length - 2} more`;
					// Add more to list.
					list.append(more);
				}
				// Add list to cell.
				cell.append(list);
			}
			// Add cell to row.
			row.append(cell);
		}
		// Add row to body.
		body.append(row);
	}
	// Find the HTML element whose id is calendar-event-list and keep it as list. Later code can read or update
	// this element without searching the page again.
	const list = document.getElementById("calendar-event-list");
	// Replace the contents of list with an empty list.
	list.replaceChildren();
	// Repeat these steps for each event in calendar events.
	for (const event of calendarEvents) {
		// Save a new “li” page element as item.
		const item = document.createElement("li");
		// Save a new “time” page element as date.
		const date = document.createElement("time");
		// Set date time of date to start of event.
		date.dateTime = event.start;
		// Show format date using start of event, a record with date style, time zone if all day of event, otherwise format date using start of event, a record with date style, time style as plain text in date.
		date.textContent = event.all_day ? formatDate(event.start, { dateStyle: "medium", timeZone: "UTC" }) : formatDate(event.start, { dateStyle: "medium", timeStyle: "short" });
		// Save a new “strong” page element as title.
		const title = document.createElement("strong");
		// Show summary of event as plain text in title.
		title.textContent = event.summary;
		// Add date to item.
		item.append(date, title);
		// Add item to list.
		list.append(item);
	}
	// Find the HTML element whose id is calendar-events-empty and keep it as empty. Later code can read or
	// update this element without searching the page again.
	const empty = document.getElementById("calendar-events-empty");
	// Set hidden of empty to the opposite of connected of Google connection or, if that is empty or false, calendar loading or, if that is empty or false, length of calendar events is greater than 0.
	empty.hidden = !googleConnection?.connected || calendarLoading || calendarEvents.length > 0;
	// Run this step if the opposite of connected of Google connection.
	if (!googleConnection?.connected) empty.hidden = true;
	// Run this step if length of calendar events is greater than 0.
	if (calendarEvents.length > 0) empty.hidden = true;
	// Run this step if calendar loading.
	if (calendarLoading) empty.hidden = true;
}

// Work with connection button.
function connectionButton(label, onClick, disabled = false, className = "secondary-button") {
	// Save a new “button” page element as button.
	const button = document.createElement("button");
	// Set type of button to “button”.
	button.type = "button";
	// Set class name of button to class name.
	button.className = className;
	// Show label as plain text in button.
	button.textContent = label;
	// Set disabled of button to disabled.
	button.disabled = disabled;
	// Listen for “click” events on button and run the code provided when they happen.
	button.addEventListener("click", onClick);
	// Return button to the caller.
	return button;
}

// Draw Google connection.
function renderGoogleConnection() {
	// Save a list containing a list containing “calendar-connection-state”, “calendar-connection-actions”, “calendar”, a list containing “drive-connection-state”, “drive-connection-actions”, “drive” as destinations.
	const destinations = [
		// Include “calendar-connection-state” in this list.
		["calendar-connection-state", "calendar-connection-actions", "calendar"],
		// Include “drive-connection-state” in this list.
		["drive-connection-state", "drive-connection-actions", "drive"],
	];
	// Repeat these steps for each the listed pieces in destinations.
	for (const [stateId, actionsId, service] of destinations) {
		// Save the page element identified by state ID as state.
		const state = document.getElementById(stateId);
		// Save the page element identified by actions ID as actions.
		const actions = document.getElementById(actionsId);
		// Replace the contents of actions with an empty list.
		actions.replaceChildren();
		// Run this step if the opposite of Google connection.
		if (!googleConnection) {
			// Show “Connection status is unavailable. Reload this page to try again.” as plain text in state.
			state.textContent = "Connection status is unavailable. Reload this page to try again.";
			// Skip this item and move on to the next one.
			continue;
		}
		// Run this step if the opposite of OAuth configured of Google connection.
		if (!googleConnection.oauth_configured) {
			// Run this step if connected of Google connection.
			if (googleConnection.connected) {
				// Show “Google setup is unavailable. Restore the local credentials or discon…” as plain text in state.
				state.textContent = "Google setup is unavailable. Restore the local credentials or disconnect the saved account.";
				// Add connection button using “Disconnect”, start without using the result of disconnect Google, no to actions.
				actions.append(connectionButton("Disconnect", () => void disconnectGoogle(), false, "quiet-button"));
			// Use this path when the preceding check fails.
			} else {
				// Show “Google connection is not set up in this local app yet.” as plain text in state.
				state.textContent = "Google connection is not set up in this local app yet.";
				// Save connection button using “Connect Google”, the steps below, yes as connect.
				const connect = connectionButton("Connect Google", () => {}, true);
				// Set “aria-describedby” on connect to state ID.
				connect.setAttribute("aria-describedby", stateId);
				// Add connect to actions.
				actions.append(connect);
			}
			// Skip this item and move on to the next one.
			continue;
		}
		// Run this step if the opposite of connected of Google connection.
		if (!googleConnection.connected) {
			// Show “No Google account is connected.” as plain text in state.
			state.textContent = googleConnection.identity_conflict
				? "This Google account is linked to another P3 user. Connect your own dedicated Google account."
				: "No Google account is connected.";
			// Add connection button using “Connect Google”, the steps below to actions.
			actions.append(connectionButton("Connect Google", () => {
				// Assign on location of window using “/google/oauth/start”.
				window.location.assign("/google/oauth/start");
			}));
			// Skip this item and move on to the next one.
			continue;
		}
		// Run this step if needs reconnect of Google connection.
		if (googleConnection.needs_reconnect) {
			// Show “Google authorization expired or was revoked. Reconnect to continue.” as plain text in state.
			state.textContent = "Google authorization expired or was revoked. Reconnect to continue.";
			// Add connection button using “Reconnect Google”, the steps below to actions.
			actions.append(connectionButton("Reconnect Google", () => {
				// Assign on location of window using “/google/oauth/start”.
				window.location.assign("/google/oauth/start");
			}));
			// Add connection button using “Disconnect”, start without using the result of disconnect Google, no to actions.
			actions.append(connectionButton("Disconnect", () => void disconnectGoogle(), false, "quiet-button"));
			// Skip this item and move on to the next one.
			continue;
		}
		// Run this step if service equals “drive” and drive scope missing of Google connection.
		if (service === "drive" && googleConnection.drive_scope_missing) {
			// Show “Reconnect Google to allow P3 to list documents in your Drive.” as plain text in state.
			state.textContent = "Reconnect Google to allow P3 to list documents in your Drive.";
			// Add connection button using “Grant Drive access”, the steps below to actions.
			actions.append(connectionButton("Grant Drive access", () => {
				// Assign on location of window using “/google/oauth/start”.
				window.location.assign("/google/oauth/start");
			}));
			// Skip this item and move on to the next one.
			continue;
		}
		// Run this step if service equals “calendar” and calendar scope missing of Google connection.
		if (service === "calendar" && googleConnection.calendar_scope_missing) {
			// Show text combining “Connected as” with account email of Google connection or, if that is empty or false, “Google account” as plain text in state.
			state.textContent = `Connected as ${googleConnection.account_email || "Google account"}. Read access works; reconnect to let P3 add events you confirm.`;
			// Add connection button using “Grant event access”, the steps below to actions.
			actions.append(connectionButton("Grant event access", () => {
				// Assign on location of window using “/google/oauth/start”.
				window.location.assign("/google/oauth/start");
			}));
			// Skip this item and move on to the next one.
			continue;
		}
		// Show text combining “Connected as” with account email of Google connection or, if that is empty or false, “Google account” if service equals “calendar”, otherwise text combining “Connected as” with account email of Google connection or, if that is empty or false, “Google account” as plain text in state.
		state.textContent = service === "calendar"
			? `Connected as ${googleConnection.account_email || "Google account"}. P3 adds events only after you confirm.`
			: `Connected as ${googleConnection.account_email || "Google account"}. ${googleConnection.drive_write_available
				? "P3 can create Docs you approve." : "Grant creation access to approve Google Docs tickets."}`;
		if (service === "drive" && !googleConnection.drive_write_available && currentUser?.permissions.includes("document.create")) {
			actions.append(connectionButton("Grant Google Doc creation access", () => {
				window.location.assign("/google/oauth/start?drive_write=true");
			}));
		}
		// Add connection button using “Disconnect”, start without using the result of disconnect Google, no to actions.
		actions.append(connectionButton("Disconnect", () => void disconnectGoogle(), false, "quiet-button"));
	}
	// Save boolean using connected of Google connection and the opposite of needs reconnect of Google connection and the opposite of drive scope missing of Google connection as drive ready.
	const driveReady = Boolean(
		// Pass connected of Google connection and the opposite of needs reconnect of Google connection and the opposite of drive scope missing of Google connection into the operation above.
		googleConnection?.connected
		// Include this additional condition in the check above.
		&& !googleConnection.needs_reconnect
		// Include this additional condition in the check above.
		&& !googleConnection.drive_scope_missing
	);
	// Set disabled of open drive chooser button to the opposite of drive ready.
	openDriveChooserButton.disabled = !driveReady;
	// Set disabled of refresh drive files button to the opposite of drive ready or, if that is empty or false, drive files loading.
	refreshDriveFilesButton.disabled = !driveReady || driveFilesLoading;
	// Set disabled of drive chooser more button to drive files loading.
	driveChooserMoreButton.disabled = driveFilesLoading;
	// Render calendar.
	renderCalendar();
}

// Load Google status.
async function loadGoogleStatus() {
	// Try these steps so the recovery block can handle an error.
	try {
		// Set Google connection to the result after waiting for the server response for “/google/status”.
		googleConnection = await api("/google/status");
		// Render Google connection.
		renderGoogleConnection();
		// Return Google connection to the caller.
		return googleConnection;
	// Use these recovery steps if the code above raises an error.
	} catch (error) {
		// Set Google connection to no value.
		googleConnection = null;
		// Render Google connection.
		renderGoogleConnection();
		// Save the page element identified by “documents-message” if hash of location of window equals “#documents”, otherwise the page element identified by “calendar-message” as target.
		const target = window.location.hash === "#documents"
			// Pass “documents-message” into the operation above.
			? document.getElementById("documents-message")
			// Pass “calendar-message” into the operation above.
			: document.getElementById("calendar-message");
		// Display API error using error, target.
		displayApiError(error, target);
		// Return no value to the caller.
		return null;
	}
}

// Work with disconnect Google.
async function disconnectGoogle() {
	// Try these steps so the recovery block can handle an error.
	try {
		// Save boolean using OAuth configured of Google connection as OAuth configured.
		const oauthConfigured = Boolean(googleConnection?.oauth_configured);
		// Save the result after waiting for the server response for “/google/disconnect” as result.
		const result = await api("/google/disconnect", { method: "POST" });
		// Clear Google views.
		clearGoogleViews();
		// Set Google connection to a record with comment, OAuth configured, picker configured and more fields.
		googleConnection = {
			// Use OAuth configured for OAuth configured.
			oauth_configured: oauthConfigured,
			// Use no for picker configured.
			picker_configured: false,
			// Use “Google Picker stays disabled; P3 uses a server-side Drive chooser.” for picker disabled reason.
			picker_disabled_reason: "Google Picker stays disabled; P3 uses a server-side Drive chooser.",
			// Use no for connected.
			connected: false,
		};
		// Render Google connection.
		renderGoogleConnection();
		// Save the page element identified by “documents-message” if hash of location of window equals “#documents”, otherwise the page element identified by “calendar-message” as message.
		const message = window.location.hash === "#documents"
			// Pass “documents-message” into the operation above.
			? document.getElementById("documents-message")
			// Pass “calendar-message” into the operation above.
			: document.getElementById("calendar-message");
		// Set message using message, “Google account disconnected and Google access revoked.” if Google access revoked of result, otherwise “Disconnected from this P3 account. Google could not confirm revocati…”, the opposite of Google access revoked of result.
		setMessage(
			// Pass message into the operation above.
			message,
			// Pass “Google account disconnected and Google access revoked.” if Google access revoked of result, otherwise “Disconnected from this P3 account. Google could not confirm revocati…” into the operation above.
			result?.google_access_revoked
				? "Google account disconnected and Google access revoked."
				: "Disconnected from this P3 account. Google could not confirm revocation; remove Company X from your Google Account connections if needed.",
			// Pass the opposite of Google access revoked of result into the operation above.
			!result?.google_access_revoked,
		);
		// Set drive documents to an empty list.
		driveDocuments = [];
		// Render drive documents.
		renderDriveDocuments();
	// Use these recovery steps if the code above raises an error.
	} catch (error) {
		// Save the page element identified by “documents-message” if hash of location of window equals “#documents”, otherwise the page element identified by “calendar-message” as message.
		const message = window.location.hash === "#documents"
			// Pass “documents-message” into the operation above.
			? document.getElementById("documents-message")
			// Pass “calendar-message” into the operation above.
			: document.getElementById("calendar-message");
		// Display API error using error, message.
		displayApiError(error, message);
	}
}

// Load calendar events.
async function loadCalendarEvents() {
	// Run this step if the opposite of current user or, if that is empty or false, the opposite of connected of Google connection.
	if (!currentUser || !googleConnection?.connected) {
		// Set calendar events to an empty list.
		calendarEvents = [];
		// Set calendar loading to no.
		calendarLoading = false;
		// Render calendar.
		renderCalendar();
		// Leave this routine here.
		return;
	}
	// Give this request a new number using the calendar request ID counter. Later the code compares that
	// number with the current one so only the newest response updates the page.
	const requestId = ++calendarRequestId;
	// Set calendar loading to yes.
	calendarLoading = true;
	// Set message using the page element identified by “calendar-message”, “Loading calendar events…”.
	setMessage(document.getElementById("calendar-message"), "Loading calendar events…");
	// Render calendar.
	renderCalendar();
	// Save date using get full year on visible month, get month on visible month, 1 as start.
	const start = new Date(visibleMonth.getFullYear(), visibleMonth.getMonth(), 1);
	// Save date using get full year on visible month, get month on visible month plus 1, 1 as end.
	const end = new Date(visibleMonth.getFullYear(), visibleMonth.getMonth() + 1, 1);
	// Try these steps so the recovery block can handle an error.
	try {
		// Save URL search params using a record with time min, time max as query.
		const query = new URLSearchParams({ timeMin: start.toISOString(), timeMax: end.toISOString() });
		// Save the result after waiting for the server response for text combining “/google/calendar/events?” with query as result.
		const result = await api(`/google/calendar/events?${query}`);
		// Ignore the result if a newer action replaced the calendar request ID or the user signed out during the
		// wait.
		if (requestId !== calendarRequestId || !currentUser) return;
		// Set calendar events to items of result.
		calendarEvents = result.items;
		// Set calendar loading to no.
		calendarLoading = false;
		// Set message using the page element identified by “calendar-message”, text combining “in this month.” with length of calendar events, “event” if length of calendar events equals 1, otherwise “events”.
		setMessage(document.getElementById("calendar-message"), `${calendarEvents.length} ${calendarEvents.length === 1 ? "event" : "events"} in this month.`);
		// Render calendar.
		renderCalendar();
	// Use these recovery steps if the code above raises an error.
	} catch (error) {
		// Run this step if request ID differs from calendar request ID.
		if (requestId !== calendarRequestId) return;
		// Set calendar loading to no.
		calendarLoading = false;
		// Set calendar events to an empty list.
		calendarEvents = [];
		// Render calendar.
		renderCalendar();
		// Display Google error using error, the page element identified by “calendar-message”.
		displayGoogleError(error, document.getElementById("calendar-message"));
	}
}

// Draw p3 documents.
function renderP3Documents() {
	// Find the HTML element whose id is document-list and keep it as list. Later code can read or update this
	// element without searching the page again.
	const list = document.getElementById("document-list");
	// Find the HTML element whose id is document-empty and keep it as empty. Later code can read or update
	// this element without searching the page again.
	const empty = document.getElementById("document-empty");
	// Replace the contents of list with an empty list.
	list.replaceChildren();
	// Filter the authorized catalogue already returned by P3. A browser filter cannot add access.
	const owner = document.getElementById("company-document-owner").value;
	const provider = document.getElementById("company-document-provider").value;
	const visible = p3Documents.filter((item) => (!owner || item.owner_user_id === owner)
		&& (!provider || item.provider === provider));
	for (const item of visible) {
		// Save a new “li” page element as row.
		const row = document.createElement("li");
		// Save a new “div” page element as copy.
		const copy = document.createElement("div");
		// Set class name of copy to “document-row-copy”.
		copy.className = "document-row-copy";
		// Save a new “strong” page element as title.
		const title = document.createElement("strong");
		// Show title of item as plain text in title.
		title.textContent = item.title;
		// Save a new “p” page element as excerpt.
		const excerpt = document.createElement("p");
		// Show excerpt of item as plain text in excerpt.
		excerpt.textContent = item.excerpt;
		// Save a new “span” page element as source.
		const source = document.createElement("span");
		// Set class name of source to “document-source”.
		source.className = "document-source";
		// Show source of item as plain text in source.
		const access = item.access_granted_until
			? `Temporary read access until ${formatDate(item.access_granted_until)}` : item.access_status;
		source.textContent = `${item.owner_name} · ${item.source} · ${access}`;
		// Add title to copy.
		copy.append(title, excerpt, source);
		// Save a new “div” page element as actions.
		const actions = document.createElement("div");
		// Set class name of actions to “document-row-actions”.
		actions.className = "document-row-actions";
		const requestReference = () => connectionButton("Copy request reference", async () => {
			await navigator.clipboard.writeText(item.document_id);
			setMessage(document.getElementById("documents-message"), "Document reference copied.");
		}, false, "quiet-button");
		if (item.provider === "google") {
			actions.append(connectionButton("Open in P3", () => void openDocumentDetail(item.title, item.source,
				() => api(`/company-documents/google/${encodeURIComponent(item.document_id)}`)), false, "quiet-button"));
			const googleLink = googleDocumentLink(item.file_id, "Open in Google Docs");
			if (googleLink) actions.append(googleLink);
			if (item.can_prepare_share) {
				const share = connectionButton("Prepare CEO share", () => void prepareCompanyShare(item, share), false, "quiet-button");
				actions.append(share);
			}
			if (item.can_copy_request_reference) actions.append(requestReference());
			row.append(copy, actions);
			list.append(row);
			continue;
		}
		// Add connection button using “Open”, start without using the result of open p3 document using document ID of item, no to actions.
		actions.append(connectionButton("Open", () => void openP3Document(item.document_id), false, "quiet-button"));
		// Save a new “a” page element as download.
		const download = document.createElement("a");
		// Set class name of download to “document-download”.
		download.className = "document-download";
		// Set href of download to text combining “/documents/” with encode uri component using document ID of item.
		download.href = `/documents/${encodeURIComponent(item.document_id)}/download`;
		// Show “Download” as plain text in download.
		download.textContent = "Download";
		// Set “aria-label” on download to text combining “Download” with title of item.
		download.setAttribute("aria-label", `Download ${item.title}`);
		// Add download to actions.
		actions.append(download);
		if (item.owner_user_id === currentUser?.user_id && item.source === "P3 library") {
			actions.append(requestReference());
		}
		// Run this step if can withdraw import of item.
		if (item.can_withdraw_import) {
			// Add connection button using “Withdraw import”, start without using the result of withdraw drive import using document ID of item, no to actions.
			actions.append(connectionButton("Withdraw import", () => void withdrawDriveImport(item.document_id), false, "quiet-button"));
		}
		// Add copy to row.
		row.append(copy, actions);
		// Add row to list.
		list.append(row);
	}
	// Set hidden of empty to length of p3 documents is greater than 0.
	empty.hidden = visible.length > 0;
	// Show text combining length of p3 documents, “document” if length of p3 documents equals 1, otherwise “documents” as plain text in the page element identified by “document-load-state”.
	document.getElementById("document-load-state").textContent = `${visible.length} ${visible.length === 1 ? "document" : "documents"}`;
}

async function prepareCompanyShare(item, button) {
	const account = currentUser;
	const message = document.getElementById("documents-message");
	button.disabled = true;
	try {
		await api(`/action-tickets/company-google/${encodeURIComponent(item.document_id)}/share`, { method: "POST" });
		if (currentUser !== account) return;
		replaceRoute("tickets");
		await routeToCurrentPage();
	} catch (error) {
		if (currentUser === account) displayApiError(error, message);
	} finally {
		button.disabled = false;
	}
}

for (const id of ["company-document-owner", "company-document-provider"]) {
	document.getElementById(id).addEventListener("change", renderP3Documents);
}

// Draw drive documents.
function renderDriveDocuments() {
	// Find the HTML element whose id is drive-document-list and keep it as list. Later code can read or update
	// this element without searching the page again.
	const list = document.getElementById("drive-document-list");
	// Find the HTML element whose id is drive-document-empty and keep it as empty. Later code can read or
	// update this element without searching the page again.
	const empty = document.getElementById("drive-document-empty");
	// Replace the contents of list with an empty list.
	list.replaceChildren();
	// Repeat these steps for each file in drive documents.
	for (const file of driveDocuments) {
		// Save a new “li” page element as row.
		const row = document.createElement("li");
		// Save a new “div” page element as copy.
		const copy = document.createElement("div");
		// Set class name of copy to “document-row-copy”.
		copy.className = "document-row-copy";
		// Save a new “strong” page element as title.
		const title = document.createElement("strong");
		// Show name of file as plain text in title.
		title.textContent = file.name;
		// Save a new “span” page element as source.
		const source = document.createElement("span");
		// Set class name of source to “document-source”.
		source.className = "document-source";
		// Show source of file as plain text in source.
		source.textContent = [
			file.storage_provider || file.source, file.connection_name, file.access_status,
			file.created_at ? `Created ${formatDate(file.created_at)}` : "", `ID ${file.file_id}`,
		].filter(Boolean).join(" · ");
		// Add title to copy.
		copy.append(title, source);
		// Save a new “div” page element as actions.
		const actions = document.createElement("div");
		// Set class name of actions to “document-row-actions”.
		actions.className = "document-row-actions";
		// Add connection button using “Open”, start without using the result of open drive document using file ID of file, no to actions.
		const googleLink = googleDocumentLink(file.file_id, "Open in Google Docs");
		if (googleLink) actions.append(googleLink);
		actions.append(connectionButton("Open in P3", () => void openDriveDocument(file.file_id), false, "quiet-button"));
		// Add connection button using “Import for CEO”, start without using the result of publish drive import using file, current target of event, no to actions.
		actions.append(connectionButton("Import for CEO", (event) => void publishDriveImport(file, event.currentTarget), false, "quiet-button"));
		// Add connection button using “Remove”, start without using the result of remove drive file using file ID of file, no to actions.
		actions.append(connectionButton("Remove", () => void removeDriveFile(file.file_id), false, "quiet-button"));
		// Add copy to row.
		row.append(copy, actions);
		// Add row to list.
		list.append(row);
	}
	// Set hidden of empty to length of drive documents is greater than 0.
	empty.hidden = driveDocuments.length > 0;
}

// Draw available drive documents.
function renderAvailableDriveDocuments() {
	// Find the HTML element whose id is drive-chooser-list and keep it as list. Later code can read or update
	// this element without searching the page again.
	const list = document.getElementById("drive-chooser-list");
	// Find the HTML element whose id is drive-chooser-empty and keep it as empty. Later code can read or
	// update this element without searching the page again.
	const empty = document.getElementById("drive-chooser-empty");
	// Find the HTML element whose id is drive-chooser-load-state and keep it as state. Later code can read or
	// update this element without searching the page again.
	const state = document.getElementById("drive-chooser-load-state");
	// Replace the contents of list with an empty list.
	list.replaceChildren();
	// Save a collection that keeps only unique values from a list made by transforming each item in drive documents into file ID of file as selected IDs.
	const selectedIds = new Set(driveDocuments.map((file) => file.file_id));
	// Repeat these steps for each file in available drive documents.
	for (const file of availableDriveDocuments) {
		// Save a new “li” page element as row.
		const row = document.createElement("li");
		// Save a new “div” page element as copy.
		const copy = document.createElement("div");
		// Set class name of copy to “document-row-copy”.
		copy.className = "document-row-copy";
		// Save a new “strong” page element as title.
		const title = document.createElement("strong");
		// Show name of file as plain text in title.
		title.textContent = file.name;
		// Save a new “span” page element as modified.
		const modified = document.createElement("span");
		// Set class name of modified to “document-source”.
		modified.className = "document-source";
		// Save date using modified time of file if modified time of file, otherwise no value as date.
		const date = file.modified_time ? new Date(file.modified_time) : null;
		// Show text combining “Modified” with to locale date string on date if date and the opposite of is na n on number using get time on date, otherwise “Google Docs” as plain text in modified.
		modified.textContent = date && !Number.isNaN(date.getTime())
			? `Modified ${date.toLocaleDateString()}`
			: "Google Docs";
		// Add title to copy.
		copy.append(title, modified);
		// Save whether file ID of file is in selected IDs as already selected.
		const alreadySelected = selectedIds.has(file.file_id);
		// Save connection button using “”, start without using the result of save picked file using file ID of file, already selected or, if that is empty or false, drive files loading as choose button.
		const chooseButton = connectionButton(
			// Pass “” into the operation above.
			"",
			// Pass file ID of file into the operation above.
			() => void savePickedFile(file.file_id),
			// Pass already selected or, if that is empty or false, drive files loading into the operation above.
			alreadySelected || driveFilesLoading,
			// Pass “drive-document-choice” into the operation above.
			"drive-document-choice",
		);
		// Set “aria-label” on choose button to text combining “, already added to P3” with name of file if already selected, otherwise text combining “Add” with name of file.
		chooseButton.setAttribute(
			// Pass “aria-label” into the operation above.
			"aria-label",
			// Pass text combining “, already added to P3” with name of file if already selected, otherwise text combining “Add” with name of file into the operation above.
			alreadySelected ? `${file.name}, already added to P3` : `Add ${file.name} to P3`,
		);
		// Save a new “span” page element as action label.
		const actionLabel = document.createElement("span");
		// Set class name of action label to “drive-document-choice-action”.
		actionLabel.className = "drive-document-choice-action";
		// Show “Added to P3” if already selected, otherwise “Add to P3” as plain text in action label.
		actionLabel.textContent = alreadySelected ? "Added to P3" : "Add to P3";
		// Add copy to choose button.
		chooseButton.append(copy, actionLabel);
		// Add choose button to row.
		row.append(chooseButton);
		// Add row to list.
		list.append(row);
	}
	// Show “Loading Google Docs…” if drive files loading, otherwise text combining length of available drive documents, “document” if length of available drive documents equals 1, otherwise “documents” as plain text in state.
	state.textContent = driveFilesLoading
		? "Loading Google Docs…"
		: `${availableDriveDocuments.length} ${availableDriveDocuments.length === 1 ? "document" : "documents"}`;
	// Save the first matching element for “strong” inside empty as empty title.
	const emptyTitle = empty.querySelector("strong");
	// Save the first matching element for “p” inside empty as empty description.
	const emptyDescription = empty.querySelector("p");
	// Run this step if drive chooser query.
	if (driveChooserQuery) {
		// Show “No matching Google Docs” as plain text in empty title.
		emptyTitle.textContent = "No matching Google Docs";
		// Show “Try another document name or clear your search.” as plain text in empty description.
		emptyDescription.textContent = "Try another document name or clear your search.";
	// Use this path when the preceding check fails.
	} else {
		// Show “No Google Docs found” as plain text in empty title.
		emptyTitle.textContent = "No Google Docs found";
		// Show “No Google Docs are available in this Drive account.” as plain text in empty description.
		emptyDescription.textContent = "No Google Docs are available in this Drive account.";
	}
	// Set hidden of empty to the opposite of open of drive chooser dialog or, if that is empty or false, drive files loading or, if that is empty or false, length of available drive documents is greater than 0.
	empty.hidden = !driveChooserDialog.open || driveFilesLoading || availableDriveDocuments.length > 0;
	// Set hidden of drive chooser more button to the opposite of drive files next page token.
	driveChooserMoreButton.hidden = !driveFilesNextPageToken;
	// Set disabled of drive chooser more button to drive files loading.
	driveChooserMoreButton.disabled = driveFilesLoading;
	// Set disabled of refresh drive files button to the opposite of connected of Google connection or, if that is empty or false, needs reconnect of Google connection or, if that is empty or false, drive scope missing of Google connection or, if that is empty or false, drive files loading.
	refreshDriveFilesButton.disabled = !googleConnection?.connected
		// Include this additional condition in the check above.
		|| googleConnection.needs_reconnect
		// Include this additional condition in the check above.
		|| googleConnection.drive_scope_missing
		// Include this additional condition in the check above.
		|| driveFilesLoading;
}

// Load available drive documents.
async function loadAvailableDriveDocuments({ append = false } = {}) {
	// Run this step if the opposite of current user or, if that is empty or false, the opposite of connected of Google connection or, if that is empty or false, needs reconnect of Google connection or, if that is empty or false, drive scope missing of Google connection.
	if (
		!currentUser
		// Include this additional condition in the check above.
		|| !googleConnection?.connected
		// Include this additional condition in the check above.
		|| googleConnection.needs_reconnect
		// Include this additional condition in the check above.
		|| googleConnection.drive_scope_missing
	) {
		// Set available drive documents to an empty list.
		availableDriveDocuments = [];
		// Set drive files loading to no.
		driveFilesLoading = false;
		// Render available drive documents.
		renderAvailableDriveDocuments();
		// Leave this routine here.
		return;
	}
	// Give this request a new number using the available drive request ID counter. Later the code compares
	// that number with the current one so only the newest response updates the page.
	const requestId = ++availableDriveRequestId;
	// Set drive files loading to yes.
	driveFilesLoading = true;
	// Set message using the page element identified by “drive-chooser-status”, “”.
	setMessage(document.getElementById("drive-chooser-status"), "");
	// Render available drive documents.
	renderAvailableDriveDocuments();
	// Try these steps so the recovery block can handle an error.
	try {
		// Save URL search params as parameters.
		const parameters = new URLSearchParams();
		// Run this step if drive chooser query.
		if (driveChooserQuery) parameters.set("q", driveChooserQuery);
		// Run this step if append and drive files next page token.
		if (append && driveFilesNextPageToken) parameters.set("page_token", driveFilesNextPageToken);
		// Save to string on parameters as query.
		const query = parameters.toString();
		// Save the result after waiting for the server response for text combining “/google/drive/available-files” with text combining “?” with query if query, otherwise “” as result.
		const result = await api(`/google/drive/available-files${query ? `?${query}` : ""}`);
		// Run this step if request ID differs from available drive request ID or, if that is empty or false, the opposite of current user or, if that is empty or false, the opposite of connected of Google connection.
		if (requestId !== availableDriveRequestId || !currentUser || !googleConnection?.connected) return;
		// Save items of result if is array on array using items of result, otherwise an empty list as incoming.
		const incoming = Array.isArray(result.items) ? result.items : [];
		// Set available drive documents to a list containing all items from values on map using a list made by transforming each item in a list containing all items from available drive documents, all items from incoming into a list containing file ID of file, file if append, otherwise incoming.
		availableDriveDocuments = append
			// Pass a list made by transforming each item in a list containing all items from available drive documents, all items from incoming into a list containing file ID of file, file into the operation above.
			? [...new Map([...availableDriveDocuments, ...incoming].map((file) => [file.file_id, file])).values()]
			: incoming;
		// Set drive files next page token to next page token of result if the kind of value held in next page token of result equals “string”, otherwise no value.
		driveFilesNextPageToken = typeof result.next_page_token === "string" ? result.next_page_token : null;
	// Use these recovery steps if the code above raises an error.
	} catch (error) {
		// Run this step if request ID differs from available drive request ID.
		if (requestId !== availableDriveRequestId) return;
		// Run this step if the opposite of append.
		if (!append) availableDriveDocuments = [];
		// Display Google error using error, the page element identified by “drive-chooser-status”.
		displayGoogleError(error, document.getElementById("drive-chooser-status"));
	// Run these cleanup steps whether the attempt succeeds or fails.
	} finally {
		// Run this step if request ID equals available drive request ID.
		if (requestId === availableDriveRequestId) {
			// Set drive files loading to no.
			driveFilesLoading = false;
			// Render available drive documents.
			renderAvailableDriveDocuments();
		}
	}
}

// Open the dialog that lets the user choose suitable documents from their connected Drive account. The
// selected files can be looked up later through the P3 connection.
function openDriveChooser() {
	// Run this step if disabled of open drive chooser button.
	if (openDriveChooserButton.disabled) return;
	// Set drive chooser query to “”.
	driveChooserQuery = "";
	// Set drive files next page token to no value.
	driveFilesNextPageToken = null;
	// Set available drive documents to an empty list.
	availableDriveDocuments = [];
	// Set input value of the page element identified by “drive-chooser-search” to “”.
	document.getElementById("drive-chooser-search").value = "";
	// Show modal on drive chooser dialog.
	driveChooserDialog.showModal();
	// Focus on the page element identified by “drive-chooser-search”.
	document.getElementById("drive-chooser-search").focus();
	// Start without using the result of load available drive documents.
	void loadAvailableDriveDocuments();
}

// Load the internal document library and the user’s selected Drive documents. These views represent
// different data sources with different access checks on the server.
async function loadDocuments() {
	// Run this step if the opposite of current user.
	if (!currentUser) return;
	// Give this request a new number using the document request ID counter. Later the code compares that
	// number with the current one so only the newest response updates the page.
	const requestId = ++documentRequestId;
	// Find the HTML element whose id is documents-message and keep it as message. Later code can read or
	// update this element without searching the page again.
	const message = document.getElementById("documents-message");
	// Save input value of the page element identified by “document-search-input” with spaces removed from the ends as query.
	const query = document.getElementById("document-search-input").value.trim();
	// Set message using message, “Loading available documents…”.
	setMessage(message, "Loading available documents…");
	// Show “Loading…” as plain text in the page element identified by “document-load-state”.
	document.getElementById("document-load-state").textContent = "Loading…";
	// Try these steps so the recovery block can handle an error.
	try {
		// Save text combining “/documents?q=” with encode uri component using query if query, otherwise “/documents” as path.
		const path = query ? `/company-documents?q=${encodeURIComponent(query)}` : "/company-documents";
		// Save the result after waiting for the server response for path as result.
		const result = await api(path);
		// Ignore the result if a newer action replaced the document request ID or the user signed out during the
		// wait.
		if (requestId !== documentRequestId || !currentUser) return;
		// Set p3 documents to items of result.
		p3Documents = result.items;
		const ownerSelect = document.getElementById("company-document-owner");
		const currentOwner = ownerSelect.value;
		ownerSelect.replaceChildren(new Option("All owners", ""),
			...result.owners.map((owner) => new Option(owner.name, owner.id)));
		if (result.owners.some((owner) => owner.id === currentOwner)) ownerSelect.value = currentOwner;
		// Render p3 documents.
		renderP3Documents();
		// Set message using message, “”.
		setMessage(message, "");
	// Use these recovery steps if the code above raises an error.
	} catch (error) {
		// Run this step if request ID differs from document request ID.
		if (requestId !== documentRequestId) return;
		// Set p3 documents to an empty list.
		p3Documents = [];
		// Render p3 documents.
		renderP3Documents();
		// Run this step if error instanceof API error and status code of error equals 403.
		if (error instanceof ApiError && error.statusCode === 403) setMessage(message, "Document access is not enabled for this account.", true);
		// Use this path when the preceding check fails.
		else displayApiError(error, message);
	}
	// Run this step if request ID differs from document request ID.
	if (requestId !== documentRequestId) return;
	// Run this step if the opposite of Google connection or, if that is empty or false, the opposite of connected of Google connection.
	if (!googleConnection || !googleConnection.connected) {
		// Set drive documents to an empty list.
		driveDocuments = [];
		// Render drive documents.
		renderDriveDocuments();
		// Leave this routine here.
		return;
	}
	// Try these steps so the recovery block can handle an error.
	try {
		// Save the result after waiting for the server response for “/google/drive/files” as result.
		const result = await api("/google/drive/files");
		// Ignore the result if a newer action replaced the document request ID or the user signed out during the
		// wait.
		if (requestId !== documentRequestId || !currentUser) return;
		// Set drive documents to items of result.
		driveDocuments = result.items;
		// Render drive documents.
		renderDriveDocuments();
		// Run this step if open of drive chooser dialog.
		if (driveChooserDialog.open) await loadAvailableDriveDocuments();
	// Use these recovery steps if the code above raises an error.
	} catch (error) {
		// Run this step if request ID equals document request ID.
		if (requestId === documentRequestId) displayGoogleError(error, message);
	}
}

// Load own access requests.
async function loadOwnAccessRequests() {
	// Find the HTML element whose id is own-access-requests and keep it as list. Later code can read or update
	// this element without searching the page again.
	const list = document.getElementById("own-access-requests");
	// Replace the contents of list with an empty list.
	list.replaceChildren();
	// Save the result after waiting for the server response for “/access-requests” as result.
	const result = await api("/access-requests");
	// Repeat these steps for each request in items of result or, if that is empty or false, an empty list.
	for (const request of result.items || []) {
		// Save a new “li” page element as item.
		const item = document.createElement("li");
		// Save a new “p” page element as summary.
		const summary = document.createElement("p");
		// Show text combining “· document” with request ID of request, document ID of request, status of request, format date using expires at of request as plain text in summary.
		const grantExpired = request.grant_expires_at && Date.parse(request.grant_expires_at) <= Date.now();
		const status = request.status === "executed" ? (grantExpired ? "Access expired" : "Access granted")
			: { rejected: "Declined", failed: "Access unavailable", pending: "Pending", approved: "Approved" }[request.status] || request.status;
		summary.textContent = `${request.document_title || request.document_id} · ${status} · ${request.request_id}`;
		// Add summary to item.
		item.append(summary);
		const details = document.createElement("p");
		const resource = request.provider === "google" ? "Google Drive" : "P3 library";
		details.textContent = `${resource} read access · ${request.justification || ""} · Submitted ${formatDate(request.created_at)}`;
		item.append(details);
		if (request.execution_message) {
			const outcome = document.createElement("p");
			outcome.textContent = request.execution_message;
			item.append(outcome);
		}
		if (request.grant_expires_at) {
			const expiry = document.createElement("p");
			expiry.textContent = `Grant ${grantExpired ? "expired" : "expires"} ${formatDate(request.grant_expires_at)}`;
			item.append(expiry);
		}
		// Legacy approvals may still be activated through the original API.
		if (request.status === "approved" && request.provider !== "google") {
			// Save a new “button” page element as execute.
			const execute = document.createElement("button");
			// Set type of execute to “button”.
			execute.type = "button";
			// Set class name of execute to “secondary-button”.
			execute.className = "secondary-button";
			// Show “Execute approved access” as plain text in execute.
			execute.textContent = "Execute approved access";
			// Listen for “click” events on execute and run the code provided when they happen.
			execute.addEventListener("click", async () => {
				// Disable execute.
				execute.disabled = true;
				// Find the HTML element whose id is access-request-message and keep it as message. Later code can read
				// or update this element without searching the page again.
				const message = document.getElementById("access-request-message");
				// Try these steps so the recovery block can handle an error.
				try {
					// The result after waiting for the server response for text combining “/access-requests/” with encode uri component using request ID of request.
					await api(`/access-requests/${encodeURIComponent(request.request_id)}/execute`, { method: "POST" });
					// Set message using message, “Temporary document access is active for eight hours.”.
					setMessage(message, "Temporary document access is active for eight hours.");
					// The result after waiting for load own access requests.
					await loadOwnAccessRequests();
				// Use these recovery steps if the code above raises an error.
				} catch (error) {
					// Enable execute.
					execute.disabled = false;
					// Display API error using error, message.
					displayApiError(error, message);
				}
			});
			// Add execute to item.
			item.append(execute);
		}
		// Add item to list.
		list.append(item);
	}
	// Run this step if the opposite of child element count of list.
	if (!list.childElementCount) {
		// Save a new “li” page element as empty.
		const empty = document.createElement("li");
		// Show “You have no access requests.” as plain text in empty.
		empty.textContent = "You have no access requests.";
		// Add empty to list.
		list.append(empty);
	}
}

async function loadAccessCatalogue() {
	const selector = document.getElementById("access-request-document");
	const account = currentUser;
	const result = await api("/access-requests/catalogue");
	if (currentUser !== account) return;
	const options = result.items.map((item) => new Option(item.title, item.document_id));
	selector.replaceChildren(new Option("Choose a synthetic document", ""), ...options);
}

async function loadApprovalQueue() {
	const list = document.getElementById("approval-queue");
	const message = document.getElementById("approvals-message");
	const account = currentUser;
	try {
		const result = await api("/admin/approvals");
		if (currentUser !== account) return;
		list.replaceChildren();
		for (const request of result.items) {
			const google = request.provider === "google";
			const title = google ? "Google document access request" : "Document access request";
			const details = [
				["Requested by", request.requester_name], ["Requested document", request.document_title || "Unavailable"],
				["Permission", `Read access · ${request.grant_duration_hours} hours`], ["Reason", request.justification],
				["Submitted", formatDate(request.created_at)], ["Request ID", request.request_id],
			];
			if (google) details.push(["Google permission", "Google Drive must confirm reader access with an expiration."]);
			const card = requestCard(title, "pending", details);
			requestDecisionButtons(card, "Grant access", "Decline access", async (approve) => {
				const result = await api(`/admin/approvals/${encodeURIComponent(request.request_id)}/decision`, {
					method: "POST", body: JSON.stringify({ decision: approve ? "approve" : "reject", activate: approve }),
				});
				const status = result.status === "executed" ? "granted" : result.status === "rejected" ? "declined" : result.status;
				const outcome = result.execution_message || (approve ? "Temporary read access is active." : "Request declined.");
				card.replaceWith(requestCard(title, status, result.execution_message ? [...details, ["Outcome", outcome]] : details));
				setMessage(message, outcome);
			});
			list.append(card);
		}
		setMessage(message, list.childElementCount ? "" : "No pending document access requests.");
	} catch (error) {
		if (currentUser === account) displayApiError(error, message);
	}
}

// Load audit events.
async function loadAuditEvents() {
	// Find the HTML element whose id is audit-events and keep it as list. Later code can read or update this
	// element without searching the page again.
	const list = document.getElementById("audit-events");
	// Find the HTML element whose id is audit-message and keep it as message. Later code can read or update
	// this element without searching the page again.
	const message = document.getElementById("audit-message");
	// Replace the contents of list with an empty list.
	list.replaceChildren();
	// Save input value of the page element identified by “audit-correlation” with spaces removed from the ends as correlation.
	const correlation = document.getElementById("audit-correlation").value.trim();
	// Save text combining “?correlation_id=” with encode uri component using correlation if correlation, otherwise “?limit=100” as query.
	const query = correlation ? `?correlation_id=${encodeURIComponent(correlation)}&limit=100` : "?limit=100";
	// Try these steps so the recovery block can handle an error.
	try {
		// Save the result after waiting for the server response for text combining “/admin/audit/events” with query as result.
		const result = await api(`/admin/audit/events${query}`);
		// Repeat these steps for each event in items of result or, if that is empty or false, an empty list.
		for (const event of result.items || []) {
			// Save a new “li” page element as item.
			const item = document.createElement("li");
			// Save a new “p” page element as summary.
			const summary = document.createElement("p");
			// Show text combining “·” with created at of event, operation of event, outcome of event, actor user ID of event, correlation ID of event, result count of event, text combining “·” with reason code of event if reason code of event, otherwise “” as plain text in summary.
			summary.textContent = `${event.created_at} · ${event.operation} · ${event.outcome} · actor ${event.actor_user_id} · correlation ${event.correlation_id} · results ${event.result_count}${event.target_id ? ` · ${event.target_type} ${event.target_id}` : ""}${event.reason_code ? ` · ${event.reason_code}` : ""}`;
			// Add summary to item.
			item.append(summary);
			// Add item to list.
			list.append(item);
		}
		// Set message using message, text combining “event” with child element count of list, “” if child element count of list equals 1, otherwise “s”.
		setMessage(message, `${list.childElementCount} event${list.childElementCount === 1 ? "" : "s"} shown. Event detail is minimized.`);
	// Use these recovery steps if the code above raises an error.
	} catch (error) {
		// Display API error using error, message.
		displayApiError(error, message);
	}
}

// Wait for the document request and put its text into the detail panel. A request number ensures that if
// the user picks a different document while waiting, the older result is discarded.
async function openDocumentDetail(title, source, request) {
	// Find the HTML element whose id is document-detail-panel and keep it as panel. Later code can read or
	// update this element without searching the page again.
	const panel = document.getElementById("document-detail-panel");
	// Find the HTML element whose id is document-detail-title and keep it as titleNode. Later code can read or
	// update this element without searching the page again.
	const titleNode = document.getElementById("document-detail-title");
	// Find the HTML element whose id is document-detail-body and keep it as bodyNode. Later code can read or
	// update this element without searching the page again.
	const bodyNode = document.getElementById("document-detail-body");
	// Find the HTML element whose id is document-detail-source and keep it as sourceNode. Later code can read
	// or update this element without searching the page again.
	const sourceNode = document.getElementById("document-detail-source");
	// Find the HTML element whose id is document-detail-message and keep it as message. Later code can read or
	// update this element without searching the page again.
	const message = document.getElementById("document-detail-message");
	// Give this request a new number using the document detail request ID counter. Later the code compares
	// that number with the current one so only the newest response updates the page.
	const requestId = ++documentDetailRequestId;
	// Set document return focus to active element of document.
	documentReturnFocus = document.activeElement;
	// Show title as plain text in title node.
	titleNode.textContent = title;
	// Show source as plain text in source node.
	sourceNode.textContent = source;
	// Show “” as plain text in body node.
	bodyNode.textContent = "";
	// Set message using message, “Loading document…”.
	setMessage(message, "Loading document…");
	// Show panel.
	panel.hidden = false;
	// Try these steps so the recovery block can handle an error.
	try {
		// Save the result after waiting for request as result.
		const result = await request();
		// Ignore the result if a newer action replaced the document detail request ID or the user signed out
		// during the wait.
		if (requestId !== documentDetailRequestId || !currentUser) return;
		// Show title of result as plain text in title node.
		titleNode.textContent = result.title;
		// Show source of result as plain text in source node.
		sourceNode.textContent = result.owner_name ? `${result.source} · ${result.owner_name}` : result.source;
		// Show body of result as plain text in body node.
		bodyNode.textContent = result.body;
		// Set message using message, “”.
		setMessage(message, "");
		// Focus on title node.
		titleNode.focus();
	// Use these recovery steps if the code above raises an error.
	} catch (error) {
		// Run this step if request ID differs from document detail request ID.
		if (requestId !== documentDetailRequestId) return;
		// Run this step if source equals “Your Google Drive”.
		if (source === "Your Google Drive") displayGoogleError(error, message);
		// Use this path when the preceding check fails.
		else displayApiError(error, message);
	}
}

// Open p3 document.
function openP3Document(documentId) {
	// Return open document detail using “Loading document…”, “P3 library”, the server response for text combining “/documents/” with encode uri component using document ID to the caller.
	return openDocumentDetail("Loading document…", "P3 library", () => api(`/documents/${encodeURIComponent(documentId)}`));
}

// Open drive document.
function openDriveDocument(fileId) {
	// Return open document detail using “Loading Google Doc…”, “Your Google Drive”, the server response for text combining “/google/drive/files/” with encode uri component using file ID to the caller.
	return openDocumentDetail("Loading Google Doc…", "Your Google Drive", () => api(`/google/drive/files/${encodeURIComponent(fileId)}`));
}

// Save picked file.
async function savePickedFile(fileId) {
	// Find the HTML element whose id is documents-message and keep it as message. Later code can read or
	// update this element without searching the page again.
	const message = document.getElementById("documents-message");
	// Run this step if the opposite of current user or, if that is empty or false, the opposite of connected of Google connection.
	if (!currentUser || !googleConnection?.connected) return;
	// Try these steps so the recovery block can handle an error.
	try {
		// The result after waiting for the server response for “/google/drive/files”.
		await api("/google/drive/files", {
			// Use POST because this request submits data or asks the server to perform an action.
			method: "POST",
			// Use a record with file ID converted to JSON text for transport for body.
			body: JSON.stringify({ file_id: fileId }),
		});
		// Set message using message, “Google Doc added to this P3 account.”.
		setMessage(message, "Google Doc added to this P3 account.");
		// The result after waiting for load documents.
		await loadDocuments();
	// Use these recovery steps if the code above raises an error.
	} catch (error) {
		// Display Google error using error, message.
		displayGoogleError(error, message);
	}
}

// Remove drive file.
async function removeDriveFile(fileId) {
	// Find the HTML element whose id is documents-message and keep it as message. Later code can read or
	// update this element without searching the page again.
	const message = document.getElementById("documents-message");
	// Try these steps so the recovery block can handle an error.
	try {
		// The result after waiting for the server response for text combining “/google/drive/files/” with encode uri component using file ID.
		await api(`/google/drive/files/${encodeURIComponent(fileId)}`, { method: "DELETE" });
		// Set message using message, “Google Doc removed from this P3 account.”.
		setMessage(message, "Google Doc removed from this P3 account.");
		// The result after waiting for load documents.
		await loadDocuments();
	// Use these recovery steps if the code above raises an error.
	} catch (error) {
		// Display Google error using error, message.
		displayGoogleError(error, message);
	}
}

// Work with publish drive import.
async function publishDriveImport(file, button) {
	// Run this step if the opposite of confirm on window using text combining “Import “” with name of file.
	if (!window.confirm(`Import “${file.name}” into Company X for CEO access? This saves a text copy in P3.`)) return;
	// Find the HTML element whose id is documents-message and keep it as message. Later code can read or
	// update this element without searching the page again.
	const message = document.getElementById("documents-message");
	// Disable button.
	button.disabled = true;
	// Try these steps so the recovery block can handle an error.
	try {
		// The result after waiting for the server response for “/google/drive/company-imports”.
		await api("/google/drive/company-imports", {
			// Use POST because this request submits data or asks the server to perform an action.
			method: "POST",
			// Use a record with file ID converted to JSON text for transport for body.
			body: JSON.stringify({ file_id: file.file_id }),
		});
		// The result after waiting for load documents.
		await loadDocuments();
		// Set message using message, “Company Drive import is available to you and the CEO.”.
		setMessage(message, "Company Drive import is available to you and the CEO.");
	// Use these recovery steps if the code above raises an error.
	} catch (error) {
		// Display Google error using error, message.
		displayGoogleError(error, message);
	// Run these cleanup steps whether the attempt succeeds or fails.
	} finally {
		// Enable button.
		button.disabled = false;
	}
}

// Work with withdraw drive import.
async function withdrawDriveImport(documentId) {
	// Run this step if the opposite of confirm on window using “Withdraw this copy from the Company X library?”.
	if (!window.confirm("Withdraw this copy from the Company X library?")) return;
	// Find the HTML element whose id is documents-message and keep it as message. Later code can read or
	// update this element without searching the page again.
	const message = document.getElementById("documents-message");
	// Try these steps so the recovery block can handle an error.
	try {
		// The result after waiting for the server response for text combining “/documents/” with encode uri component using document ID.
		await api(`/documents/${encodeURIComponent(documentId)}/drive-import`, { method: "DELETE" });
		// The result after waiting for load documents.
		await loadDocuments();
		// Set message using message, “Company Drive import withdrawn.”.
		setMessage(message, "Company Drive import withdrawn.");
	// Use these recovery steps if the code above raises an error.
	} catch (error) {
		// Display API error using error, message.
		displayApiError(error, message);
	}
}

// Read the part of the address after # to get the selected portal page. If the page is unknown or requires
// a permission the user lacks, switch to the assistant. Otherwise show the matching section, update the
// navigation and load data for that page.
async function routeToCurrentPage(shouldFocus = true) {
	// Run this step if the opposite of current user.
	if (!currentUser) return;
	// Read the page name from the end of the address and remove its leading #. For example, #tickets becomes
	// tickets.
	let page = window.location.hash.slice(1);
	// Save a record with requests, approvals, audit as page permissions.
	const permissions = currentUser.permissions || [];
	if (page === "approvals") {
		page = "requests";
		replaceRoute(page);
	}
	const pagePermissions = { audit: "audit.read" };
	if (page === "requests" && !permissions.includes("access_request.create") && !permissions.includes("action_approval.review")) {
		page = "assistant";
		replaceRoute(page);
	}
	// Run this step if page of page permissions and the opposite of whether permissions of current user or, if that is empty or false, an empty list contains page of page permissions.
	if (pagePermissions[page] && !(currentUser.permissions || []).includes(pagePermissions[page])) {
		// Set page to “assistant”.
		page = "assistant";
		// Replace route using page.
		replaceRoute(page);
	}
	// Run this step if the opposite of whether page names contains page.
	if (!pageNames.includes(page)) {
		// Set page to “assistant”.
		page = "assistant";
		// Replace route using page.
		replaceRoute(page);
	}
	// Run this step if page differs from “assistant”.
	if (page !== "assistant") document.getElementById("assistant-prompt").value = "";
	// Look at each section’s data-page label and compare it with the requested page. Hide sections whose
	// labels do not match.
	for (const section of document.querySelectorAll("[data-page]")) section.hidden = section.dataset.page !== page;
	// Repeat these steps for each link in all page elements matching “[data-page-link]”.
	for (const link of document.querySelectorAll("[data-page-link]")) {
		// Save page link of dataset of link equals page as active.
		const active = link.dataset.pageLink === page;
		// Toggle on CSS classes of link using “is-active”, active.
		link.classList.toggle("is-active", active);
		// Run this step if active.
		if (active) link.setAttribute("aria-current", "page");
		// Use this path when the preceding check fails.
		else link.removeAttribute("aria-current");
	}
	// Save the first matching element for text combining “[data-page="” with page as title.
	const title = document.querySelector(`[data-page="${page}"] h1`);
	// Set title of document to text combining “· Company X Secure Support” with visible text of title.
	document.title = `${title.textContent} · Company X Secure Support`;
	// Move keyboard focus to the new heading when requested so keyboard users and screen-reader users can find
	// the content after navigation.
	if (shouldFocus) title.focus();
	// Run this step if page equals “tickets”.
	if (page === "tickets") await loadActionTickets();
	if (page === "support") await loadTickets();
	// Run this step if page equals “calendar”.
	if (page === "calendar") {
		// Render calendar.
		renderCalendar();
		// Save the result after waiting for load Google status as connection.
		const connection = await loadGoogleStatus();
		// Run this step if connected of connection.
		if (connection?.connected) await loadCalendarEvents();
		// Use this path when the preceding check fails.
		else {
			// Set calendar events to an empty list.
			calendarEvents = [];
			// Set calendar loading to no.
			calendarLoading = false;
			// Render calendar.
			renderCalendar();
		}
	}
	// Run this step if page equals “documents”.
	if (page === "documents") {
		// The result after waiting for load Google status.
		await loadGoogleStatus();
		// The result after waiting for load documents.
		await loadDocuments();
	}
	// Run this step if page equals “requests”.
	if (page === "requests") {
		const canRequest = permissions.includes("access_request.create");
		const canReview = permissions.includes("action_approval.review");
		document.getElementById("document-requester-section").hidden = !canRequest || canReview;
		document.getElementById("document-review-section").hidden = !canReview;
		if (canReview) await loadApprovalQueue();
		else if (canRequest) {
			try {
				await Promise.all([loadAccessCatalogue(), loadOwnAccessRequests()]);
			} catch (error) {
				displayApiError(error, document.getElementById("access-request-message"));
			}
		}
	}
	// Run this step if page equals “audit”.
	if (page === "audit") await loadAuditEvents();
}

// On page load, get the form token and ask whether the browser already has a valid session. Restore the
// workspace if the session is valid. If Google just returned the browser to the app, show the result of
// that authorization before displaying the workspace.
async function initialize() {
	// Try these steps so the recovery block can handle an error.
	try {
		// Ask the server for the token needed for subsequent requests. Await means the steps that depend on the
		// result wait for this call to finish.
		await loadCsrfToken();
		// Ask FastAPI whether the browser has a valid session and request the latest account information for that
		// session.
		const result = await api("/auth/me");
		// Save the token returned for the current browser session. The shared request function will attach it
		// when a later API call changes data.
		csrfToken = result.csrf_token;
		// Save URL search params using search of location of window as query.
		const query = new URLSearchParams(window.location.search);
		// Save get on query using “google” as OAuth result.
		const oauthResult = query.get("google");
		// Run this step if a list containing “connected”, “cancelled”, “error” contains OAuth result.
		if (["connected", "cancelled", "error"].includes(oauthResult)) {
			// Save get on query using “reason” as OAuth reason.
			const oauthReason = query.get("reason");
			// Save a record with connected, cancelled and more fields as messages.
			const messages = {
				// Use “Google account connected.” for connected.
				connected: "Google account connected.",
				// Use “Google authorization was canceled. No Google account was connected.” for cancelled.
				cancelled: "Google authorization was canceled. No Google account was connected.",
				// Use OAuth reason of a record with comment, invalid client, invalid grant and more fields or, if that is empty or false, “Google could not connect. Check the local server log for a safe OAut…” for error.
				error: ({
					// Use “Google rejected the OAuth client. Check that the client ID and fresh…” for invalid client.
					invalid_client: "Google rejected the OAuth client. Check that the client ID and fresh client secret in .env belong to the same Web client, then restart P3.",
					// Use “Google rejected the sign-in code. Start Connect Google again and fin…” for invalid grant.
					invalid_grant: "Google rejected the sign-in code. Start Connect Google again and finish in the same browser tab. If it repeats, check the OAuth redirect URI.",
					// Use “Google rejected the OAuth request. Check the OAuth Web client and it…” for invalid request.
					invalid_request: "Google rejected the OAuth request. Check the OAuth Web client and its redirect URI in Google Cloud.",
					// Use “Google rejected the requested Calendar or Drive permissions. Check t…” for invalid scope.
					invalid_scope: "Google rejected the requested Calendar or Drive permissions. Check the consent screen scopes in Google Cloud.",
					// Use “This Google OAuth client is not allowed to complete the request. Che…” for unauthorized client.
					unauthorized_client: "This Google OAuth client is not allowed to complete the request. Check its type and consent-screen test-user configuration.",
					// Use “Google OAuth settings are missing in .env. Add them and restart P3.” for OAuth not configured.
					oauth_not_configured: "Google OAuth settings are missing in .env. Add them and restart P3.",
					// Use “The P3 sign-in session expired during Google authorization. Start Co…” for invalid or expired state.
					invalid_or_expired_state: "The P3 sign-in session expired during Google authorization. Start Connect Google again and complete it in the same browser tab.",
					// Use “Google returned an incomplete authorization response. Start Connect …” for invalid callback.
					invalid_callback: "Google returned an incomplete authorization response. Start Connect Google again.",
					// Use “Google did not return an authorization code. Start Connect Google ag…” for missing code.
					missing_code: "Google did not return an authorization code. Start Connect Google again.",
					// Use “Google did not grant permission to view and add events on your prima…” for calendar scope missing.
					calendar_scope_missing: "Google did not grant permission to view and add events on your primary calendar. Reconnect and approve the Calendar permission.",
					// Use “Google did not grant read-only Drive access. Reconnect and approve t…” for drive scope missing.
					drive_write_scope_missing: "Google did not grant permission to create Docs. Reconnect the same account and approve creation access.",
					drive_scope_missing: "Google did not grant read-only Drive access. Reconnect and approve the requested Drive permission.",
					// Use “Google did not grant the requested Calendar and read-only Drive perm…” for calendar and drive scopes missing.
					calendar_and_drive_scopes_missing: "Google did not grant the requested Calendar and read-only Drive permissions. Reconnect and approve both permissions.",
					// Use “Google did not grant the sign-in identity permission P3 needs. Recon…” for identity scope missing.
					identity_scope_missing: "Google did not grant the sign-in identity permission P3 needs. Reconnect and approve basic Google sign-in identity access.",
					// Use “Google returned an incomplete token response. Check the local OAuth …” for invalid token response.
					invalid_token_response: "Google returned an incomplete token response. Check the local OAuth client setup and try again.",
					// Use “Google sign-in completed but P3 could not verify the Google account.…” for userinfo failed.
					userinfo_failed: "Google sign-in completed but P3 could not verify the Google account. Try again and check the local network connection.",
					// Use “Google sign-in did not include the account identifier P3 needs. Try …” for invalid userinfo.
					invalid_userinfo: "Google sign-in did not include the account identifier P3 needs. Try connecting again.",
					// Use “Google returned an account that does not match the saved authorizati…” for identity mismatch.
					identity_mismatch: "Google returned an account that does not match the saved authorization. Reconnect and confirm the intended account.",
					identity_in_use: "That Google account is linked to another P3 user. Choose your own dedicated Google account.",
					// Use “The Google connection changed while you were reconnecting. Try again…” for connection changed.
					connection_changed: "The Google connection changed while you were reconnecting. Try again.",
					// Use “Google did not provide offline access for future Calendar and Drive …” for missing refresh token.
					missing_refresh_token: "Google did not provide offline access for future Calendar and Drive reads. Reconnect and approve access when prompted.",
					// Use “P3 could not exchange the Google sign-in code. Check the client secr…” for token exchange failed.
					token_exchange_failed: "P3 could not exchange the Google sign-in code. Check the client secret, redirect URI, and local server logs.",
					// Use “P3 could not verify Google's TLS certificate. Restart P3 so it can u…” for tls certificate verification failed.
					tls_certificate_verification_failed: "P3 could not verify Google's TLS certificate. Restart P3 so it can use the macOS system CA certificates, then retry.",
					// Use “P3 could not reach Google securely. Check the internet connection, D…” for Google network error.
					google_network_error: "P3 could not reach Google securely. Check the internet connection, DNS, or firewall, then retry.",
					// Use “P3 received an unreadable response from Google. Check the local serv…” for provider response invalid.
					provider_response_invalid: "P3 received an unreadable response from Google. Check the local server logs and retry.",
					// Use “P3 could not save the Google connection. Check the local database an…” for token persistence failed.
					token_persistence_failed: "P3 could not save the Google connection. Check the local database and server logs, then retry.",
					// Use “P3 could not finish the Google connection. Check the local server lo…” for callback failed.
					callback_failed: "P3 could not finish the Google connection. Check the local server logs for a safe stage and reason code.",
					// Use “Google rejected the connection. Check the local server log for a saf…” for provider error.
					provider_error: "Google rejected the connection. Check the local server log for a safe OAuth reason code, then retry.",
				})[oauthReason] || "Google could not connect. Check the local server log for a safe OAuth reason code, then try again.",
			};
			// Set message using app message, OAuth result of messages, OAuth result equals “error”.
			setMessage(appMessage, messages[oauthResult], oauthResult === "error");
			// Replace state on history of window using no value, “”, text combining “#calendar” with pathname of location of window.
			window.history.replaceState(null, "", `${window.location.pathname}${window.location.hash === "#documents" ? "#documents" : "#calendar"}`);
		}
		// Show authenticated using user of result.
		showAuthenticated(result.user);
	// Use these recovery steps if the code above raises an error.
	} catch (error) {
		// Run this step if error instanceof API error and status code of error equals 401.
		if (error instanceof ApiError && error.statusCode === 401) showLogin();
		// Use this path when the preceding check fails.
		else showLogin("The local service is unavailable. Start the API and database, then try again.");
	}
}

// Attach the sign-in workflow to the login form. Both clicking its submit button and submitting with the
// keyboard take this path.
loginForm.addEventListener("submit", async (event) => {
	// Stop the browser’s built-in reaction to this event. For form submissions this prevents a page reload,
	// allowing the JavaScript below to send the request and update the screen in place.
	event.preventDefault();
	// Set message using login message, “Signing in…”.
	setMessage(loginMessage, "Signing in…");
	// Try these steps so the recovery block can handle an error.
	try {
		// Another tab can invalidate the anonymous session while this form is open.
		// Get the current cookie-bound token before sending credentials once.
		await loadCsrfToken();
		// Send the sign-in form to the backend and wait for it to verify the credentials. The account information
		// comes from the response to this request.
		const result = await api("/auth/login", {
			// Use POST because this request submits data or asks the server to perform an action.
			method: "POST",
			// Use a record with identity subject, password converted to JSON text for transport for body.
			body: JSON.stringify({ identity_subject: loginIdentity.value, password: loginPassword.value }),
		});
		// Save the token returned for the current browser session. The shared request function will attach it
		// when a later API call changes data.
		csrfToken = result.csrf_token;
		// Clear the password from the form now that this attempt has finished or the account selection has
		// changed.
		loginPassword.value = "";
		// Open the signed-in workspace using the account returned by the server. The second argument asks it to
		// start on the assistant page.
		showAuthenticated(result.user, true);
		// Set message using login message, “”.
		setMessage(loginMessage, "");
	// Use these recovery steps if the code above raises an error.
	} catch (error) {
		// Clear the password from the form now that this attempt has finished or the account selection has
		// changed.
		loginPassword.value = "";
		// Set message using login message, message of error if error instanceof API error, otherwise “The service is unavailable. Try again.”, yes.
		setMessage(loginMessage, error instanceof ApiError ? error.message : "The service is unavailable. Try again.", true);
	}
});

// Listen for “submit” events on assistant form and run the code provided when they happen.
assistantForm.addEventListener("submit", (event) => void submitAssistantMessage(event));
// Listen for “click” events on new assistant chat button and run the code provided when they happen.
newAssistantChatButton.addEventListener("click", () => void createAssistantChat());
// Listen for “click” events on document and run the code provided when they happen.
document.addEventListener("click", (event) => {
	// Run this step if the opposite of target of event instanceof element or, if that is empty or false, the opposite of closest on target of event using “.assistant-chat-actions”.
	if (!(event.target instanceof Element) || !event.target.closest(".assistant-chat-actions")) {
		// Close assistant chat menus.
		closeAssistantChatMenus();
	}
});
// Listen for “keydown” events on document and run the code provided when they happen.
document.addEventListener("keydown", (event) => {
	// Run this step if key of event differs from “Escape”.
	if (event.key !== "Escape") return;
	// Save the first matching element for “.assistant-chat-more[aria-expanded="true"]” inside assistant chat list as open more.
	const openMore = assistantChatList.querySelector('.assistant-chat-more[aria-expanded="true"]');
	// Run this step if open more.
	if (openMore) {
		// Close assistant chat menus.
		closeAssistantChatMenus();
		// Focus on open more.
		openMore.focus();
	}
});
// Listen for “input” events on assistant prompt and run the code provided when they happen.
assistantPrompt.addEventListener("input", () => {
	// Set disabled of assistant send to the opposite of assistant available or, if that is empty or false, assistant busy or, if that is empty or false, the opposite of input value of assistant prompt with spaces removed from the ends.
	assistantSend.disabled = !assistantAvailable || assistantBusy || !assistantPrompt.value.trim();
});
// Listen for “keydown” events on assistant prompt and run the code provided when they happen.
assistantPrompt.addEventListener("keydown", (event) => {
	// Run this step if key of event equals “Enter” and the opposite of shift key of event and the opposite of is composing of event and key code of event differs from 229.
	if (event.key === "Enter" && !event.shiftKey && !event.isComposing && event.keyCode !== 229) {
		// Stop the browser’s built-in reaction to this event. For form submissions this prevents a page reload,
		// allowing the JavaScript below to send the request and update the screen in place.
		event.preventDefault();
		// Request submit on assistant form.
		assistantForm.requestSubmit();
	}
});

// For each on demo account cards using the steps below.
demoAccountCards.forEach((card) => {
	// Listen for “click” events on card and run the code provided when they happen.
	card.addEventListener("click", () => {
		// Set input value of login identity to demo identity of dataset of card or, if that is empty or false, “”.
		loginIdentity.value = card.dataset.demoIdentity || "";
		// Clear the password from the form now that this attempt has finished or the account selection has
		// changed.
		loginPassword.value = "";
		// For each on demo account cards using set “aria-pressed” on account card to string using account card equals card.
		demoAccountCards.forEach((accountCard) => accountCard.setAttribute("aria-pressed", String(accountCard === card)));
		// Set message using login message, “”.
		setMessage(loginMessage, "");
		// Focus on login password.
		loginPassword.focus();
	});
});

// Run the logout flow when the person clicks Sign out. The request ends the server session, then the page
// returns to the login form and requests a fresh form token.
document.getElementById("logout-button").addEventListener("click", async () => {
	// Try these steps so the recovery block can handle an error.
	try {
		// The result after waiting for the server response for “/auth/logout”.
		await api("/auth/logout", { method: "POST" });
		// Show login using “You are signed out.”.
		showLogin("You are signed out.");
		// Ask the server for the token needed for subsequent requests. Await means the steps that depend on the
		// result wait for this call to finish.
		await loadCsrfToken();
	// Use these recovery steps if the code above raises an error.
	} catch (error) {
		// Display API error using error.
		displayApiError(error);
	}
});

// Listen for “submit” events on comment form and run the code provided when they happen.
commentForm.addEventListener("submit", async (event) => {
	// Stop the browser’s built-in reaction to this event. For form submissions this prevents a page reload,
	// allowing the JavaScript below to send the request and update the screen in place.
	event.preventDefault();
	// Run this step if the opposite of selected ticket ID.
	if (!selectedTicketId) return;
	// Try these steps so the recovery block can handle an error.
	try {
		// The result after waiting for the server response for text combining “/tickets/” with encode uri component using selected ticket ID.
		await api(`/tickets/${encodeURIComponent(selectedTicketId)}/comments`, {
			// Use POST because this request submits data or asks the server to perform an action.
			method: "POST",
			// Use a record with body converted to JSON text for transport for body.
			body: JSON.stringify({ body: commentBody.value }),
		});
		// Reset on comment form.
		commentForm.reset();
		// The result after waiting for select ticket using selected ticket ID.
		await selectTicket(selectedTicketId);
		// Set message using ticket message, “Comment added.”.
		setMessage(ticketMessage, "Comment added.");
	// Use these recovery steps if the code above raises an error.
	} catch (error) {
		// Display API error using error, ticket message.
		displayApiError(error, ticketMessage);
	}
});
// Listen for “submit” events on ticket create form and run the code provided when they happen.
ticketCreateForm.addEventListener("submit", (event) => void submitTicketCreate(event));
// Listen for “submit” events on ticket assignment form and run the code provided when they happen.
ticketAssignmentForm.addEventListener("submit", (event) => void submitTicketAssignment(event));
// Listen for “submit” events on ticket review form and run the code provided when they happen.
ticketReviewForm.addEventListener("submit", (event) => void submitTicketReview(event));

// Listen for “click” events on the page element identified by “previous-month” and run the code provided when they happen.
document.getElementById("previous-month").addEventListener("click", () => {
	// Set visible month to date using get full year on visible month, get month on visible month minus 1, 1.
	visibleMonth = new Date(visibleMonth.getFullYear(), visibleMonth.getMonth() - 1, 1);
	// Render calendar.
	renderCalendar();
	// Run this step if connected of Google connection.
	if (googleConnection?.connected) void loadCalendarEvents();
});
// Listen for “click” events on the page element identified by “next-month” and run the code provided when they happen.
document.getElementById("next-month").addEventListener("click", () => {
	// Set visible month to date using get full year on visible month, get month on visible month plus 1, 1.
	visibleMonth = new Date(visibleMonth.getFullYear(), visibleMonth.getMonth() + 1, 1);
	// Render calendar.
	renderCalendar();
	// Run this step if connected of Google connection.
	if (googleConnection?.connected) void loadCalendarEvents();
});

// Listen for “submit” events on the page element identified by “document-search-form” and run the code provided when they happen.
document.getElementById("document-search-form").addEventListener("submit", (event) => {
	// Stop the browser’s built-in reaction to this event. For form submissions this prevents a page reload,
	// allowing the JavaScript below to send the request and update the screen in place.
	event.preventDefault();
	// Start without using the result of load documents.
	void loadDocuments();
});
// Listen for “click” events on open drive chooser button and run the code provided when they happen.
openDriveChooserButton.addEventListener("click", openDriveChooser);
// Listen for “click” events on the page element identified by “close-drive-chooser” and run the code provided when they happen.
document.getElementById("close-drive-chooser").addEventListener("click", () => driveChooserDialog.close());
// Listen for “click” events on drive chooser dialog and run the code provided when they happen.
driveChooserDialog.addEventListener("click", (event) => {
	// Run this step if target of event equals drive chooser dialog.
	if (event.target === driveChooserDialog) driveChooserDialog.close();
});
// Listen for “submit” events on the page element identified by “drive-chooser-search-form” and run the code provided when they happen.
document.getElementById("drive-chooser-search-form").addEventListener("submit", (event) => {
	// Stop the browser’s built-in reaction to this event. For form submissions this prevents a page reload,
	// allowing the JavaScript below to send the request and update the screen in place.
	event.preventDefault();
	// Set drive chooser query to input value of the page element identified by “drive-chooser-search” with spaces removed from the ends.
	driveChooserQuery = document.getElementById("drive-chooser-search").value.trim();
	// Set drive files next page token to no value.
	driveFilesNextPageToken = null;
	// Set available drive documents to an empty list.
	availableDriveDocuments = [];
	// Start without using the result of load available drive documents.
	void loadAvailableDriveDocuments();
});
// Listen for “click” events on refresh drive files button and run the code provided when they happen.
refreshDriveFilesButton.addEventListener("click", () => {
	// Set drive files next page token to no value.
	driveFilesNextPageToken = null;
	// Set available drive documents to an empty list.
	availableDriveDocuments = [];
	// Start without using the result of load available drive documents.
	void loadAvailableDriveDocuments();
});
// Listen for “click” events on drive chooser more button and run the code provided when they happen.
driveChooserMoreButton.addEventListener("click", () => void loadAvailableDriveDocuments({ append: true }));
// Listen for “submit” events on the page element identified by “access-request-form” and run the code provided when they happen.
document.getElementById("access-request-form").addEventListener("submit", async (event) => {
	// Stop the browser’s built-in reaction to this event. For form submissions this prevents a page reload,
	// allowing the JavaScript below to send the request and update the screen in place.
	event.preventDefault();
	// Save current target of event as form.
	const form = event.currentTarget;
	// Find the HTML element whose id is access-request-message and keep it as message. Later code can read or
	// update this element without searching the page again.
	const message = document.getElementById("access-request-message");
	// Try these steps so the recovery block can handle an error.
	try {
		// Save the result after waiting for the server response for “/access-requests” as result.
		const result = await api("/access-requests", { method: "POST", body: JSON.stringify({
			// Use input value of the page element identified by “access-request-document” with spaces removed from the ends for document ID.
			document_id: document.getElementById("access-request-reference").value.trim()
				|| document.getElementById("access-request-document").value,
			// Use input value of the page element identified by “access-request-justification” for justification.
			justification: document.getElementById("access-request-justification").value,
		}) });
		// Reset on form.
		form.reset();
		// Set message using message, text combining “Request” with request ID of result, status of result.
		setMessage(message, `Request ${result.request_id} is ${result.status}. No access is granted until approval and execution.`);
		// The result after waiting for load own access requests.
		await loadOwnAccessRequests();
	// Use these recovery steps if the code above raises an error.
	} catch (error) { displayApiError(error, message); }
});
// Listen for “submit” events on the page element identified by “audit-search-form” and run the code provided when they happen.
document.getElementById("audit-search-form").addEventListener("submit", (event) => {
	// Stop the browser’s built-in reaction to this event. For form submissions this prevents a page reload,
	// allowing the JavaScript below to send the request and update the screen in place.
	event.preventDefault();
	// Start without using the result of load audit events.
	void loadAuditEvents();
});
// Listen for “click” events on the page element identified by “close-document-detail” and run the code provided when they happen.
document.getElementById("close-document-detail").addEventListener("click", () => {
	// Update document detail request ID using 1.
	documentDetailRequestId += 1;
	// Hide the page element identified by “document-detail-panel”.
	document.getElementById("document-detail-panel").hidden = true;
	// Run this step if document return focus instanceof html element.
	if (documentReturnFocus instanceof HTMLElement) documentReturnFocus.focus();
});

// Refresh the request status when a person returns to an already open tracking tab.
document.addEventListener("visibilitychange", () => {
	if (!currentUser || document.visibilityState !== "visible") return;
	if (window.location.hash === "#tickets") void loadActionTickets();
	if (window.location.hash === "#requests" && !currentUser.permissions.includes("action_approval.review")) {
		void loadOwnAccessRequests().catch((error) => displayApiError(error, document.getElementById("access-request-message")));
	}
});

// Listen for “hashchange” events on window and run the code provided when they happen.
window.addEventListener("hashchange", () => {
	// Run this step if current user.
	if (currentUser) void routeToCurrentPage();
});

// Initialize.
initialize();
