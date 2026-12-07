# Google Calendar and Drive integration

Google is optional and is connected separately for each authenticated Company
X account. The database user and role come from the P3 session; a Google email
address never determines a Company X role. The OAuth authorization-code
callback is bound to that P3 session and uses the configured local redirect:

`http://127.0.0.1:8000/google/oauth/callback`

## Current status

- Calendar reads use the connected user's primary calendar. The assistant can
  prepare an event draft, checks for overlaps, and waits for a separate
  confirmation click before creating it. The server stores the exact parameters
  and binds the approval to the current P3 user and connected Google identity.
  Approval expires ten minutes after the draft is stored. The app does not edit or delete
  events. Guest invitations are sent only when exact email addresses were
  supplied in the user's prompt and the confirmation button is clicked.
- The backend stores Google access and refresh tokens encrypted. They are
  never returned by an API route. No Google access token is sent to or used by
  browser JavaScript. The Documents page uses a server-side chooser to list,
  search, select, and remove Google Docs without Google Picker.
- The backend verifies each selected file through the server-stored Google
  connection before binding it to that connection's Google subject. Reads and
  search recheck the same binding and current Google access. Revision
  `20261113_0008` added identity binding without deleting old rows. Existing
  rows with no proven identity remain hidden.
- Listing any Doc in Drive requires the restricted OAuth scope
  `https://www.googleapis.com/auth/drive.readonly`. Existing connections made
  with the narrower `drive.file` scope must reconnect and approve this new
  permission. P3 sends file metadata to the browser and reads content only for
  Docs the user adds to P3.
- Google Docs retrieval is a live, on-demand RAG path: P3 reads only files the
  user selected, ranks overlapping text chunks and title matches, and sends a
  bounded excerpt to the configured model. It does not keep a second copy of
  document content or an embeddings index. Calendar data is fetched only for
  Calendar questions. In this local project the assistant uses Ollama; if an
  administrator changes the provider to OpenAI, prompt and retrieved content
  would leave the computer.

Automated Google OAuth tests use mocks. They do not verify a live OAuth
exchange, token refresh/revocation, Calendar API call, or Google Docs export.

## Google Cloud setup

Use a local demo Google Cloud project. Do not publish the application, submit
it for Google verification, or enable paid services as part of this setup.

1. Enable **Google Calendar API** and **Google Drive API**. The app exports
   Docs through Drive API `files.export`; it does not call Google Docs API.
2. Configure the Google Auth consent screen for the three test accounts. If
   the audience is in testing mode, add each test account as a test user. Keep
   it in testing mode; do not publish or submit for verification. External
   apps in Testing use seven-day refresh tokens for these scopes. Reconnect
   Google when access expires. [Google OAuth token expiration guidance](https://developers.google.com/identity/protocols/oauth2#expiration)
3. Create an OAuth client with type **Web application** and add this exact
   authorized redirect URI:

   `http://127.0.0.1:8000/google/oauth/callback`

4. The server OAuth scopes are `openid`, `email`,
   `https://www.googleapis.com/auth/calendar.events.owned`, and
   `https://www.googleapis.com/auth/drive.readonly`. The Calendar scope lets
   Google APIs see, create, change, and delete events on calendars the user
   owns, but P3 exposes only reads and user-confirmed event creation. Add the
   scope in Google Auth Platform **Data Access**. Existing read-only Calendar
   connections must reconnect and approve it before event creation works. The
   Documents chooser can list Docs throughout the connected user's Drive; only
   Docs explicitly added to P3 are opened by P3. Add `drive.readonly` in Data
   Access as well as in the server code. Google classifies `drive.readonly` as
   restricted; public release requires Google's restricted-scope verification,
   and server-side storage or transmission of restricted data can require a
   security assessment.

Google's current documentation describes the server OAuth flow, Calendar
scopes, Drive scope requirements, and Drive export here:
[OAuth web-server flow](https://developers.google.com/identity/protocols/oauth2/web-server),
[Calendar scopes](https://developers.google.com/workspace/calendar/api/auth),
[Drive scope guidance](https://developers.google.com/workspace/drive/api/guides/api-specific-auth),
[Drive `files.export`](https://developers.google.com/workspace/drive/api/reference/rest/v3/files/export).

## Local settings

The group can share one Google Cloud project and OAuth web client. Each member
sets the client values in their ignored `.env` for the native profile or
`.env.compose` for Docker Demo. Share the secret through a secure channel.

```dotenv
GOOGLE_CLIENT_ID=your-web-client-id
GOOGLE_CLIENT_SECRET=your-web-client-secret
```

Do not replace the existing PostgreSQL or `SESSION_SECRET` settings. Restart
**P3: Run application** from VS Code Run and Debug after changing OAuth
credentials. Older Picker key and project-number values are unused by P3.

## Connecting the three accounts

For each Google test account, sign into the corresponding Company X account
first, then use **Connect Google** in Calendar. Complete Google's consent
screen yourself. Each P3 user gets one separate Google connection. To connect
three accounts, repeat this process while signed into each intended P3 user.
The backend binds the Google `sub` to that P3 database user; it never infers a
role or account from the Google email address. Calendar reads work after the
connection succeeds. When the Drive status asks for **Grant Drive access**, use
it to approve the new read-only Drive scope. Afterward, **Choose a document
from your Drive** opens the server-side chooser. Search by name, add Docs to
P3, and use **Remove** to stop including a Doc in P3. Refresh the chooser to
see newly created Drive Docs.

The Calendar page reads the connected user's primary calendar. To create
events, reconnect Google and approve the owned-calendar event permission. If a
grant is expired or revoked, reconnect from the page. **Disconnect** removes that P3
user's connection and selected-file references and asks Google to revoke the
refresh token. If Google cannot confirm revocation, remove Company X from that
Google account's third-party connections.

## Publish a company document for CEO access

In **Documents**, add a Google Doc to your private selection. Select
**Import for CEO** beside that file and confirm. P3 stores a text snapshot
in the Company X library. The publisher and administrators can open,
download, or ask the assistant about that copy using its full title.
For example, ask “Summarize the imported Synthetic onboarding packet.”

Bob can read the snapshot through P3 using his own account. The original
Drive file and other private selections stay with their respective Google
accounts. Support and Employee permissions for built-in documents stay
role-scoped. The publisher can import again to refresh the copy or
select **Withdraw import** from the library to remove it. A published copy
stays available after disconnecting Google until the publisher withdraws it.

## Assistant privacy controls

Assistant tool calling sends the user's current prompt and any authorized tool
results to the selected provider. Google content is excluded unless its own
setting is enabled. These settings default to false for a new installation:

```dotenv
ASSISTANT_GOOGLE_DOCS_ENABLED=false
ASSISTANT_GOOGLE_CALENDAR_ENABLED=false
```

Live assistant calls require `ASSISTANT_LIVE_ENABLED=true`. The current local
provider is Ollama, and Google content is processed on the same computer after
the server fetches it from Google. Google Docs retrieval uses only files
previously selected by the user and still bound to the currently connected
Google identity. Search reads a bounded set of selected Docs on the backend and
sends only relevant excerpts to the configured provider.

Calendar context and event drafting are available only when the local
`ASSISTANT_GOOGLE_CALENDAR_ENABLED` setting is true and the current P3 user has
a Google connection. A calendar-related question is read deterministically
before model synthesis: vague upcoming-event questions use the next 30 days;
an explicit ISO date range uses that range, up to 93 days. The provider gets at
most 10 event summaries, while the Google read itself is capped at 50 events.
No model call is made when the selected range has no events. Scheduling
requests can still produce a draft, checked for overlaps; the app never writes
it until the user confirms the event card. Guest email invitations are sent
only after that click. A read-only OAuth grant can display events but must be
upgraded by reconnecting before an event can be created.

## Dedicated-account acceptance run

Use an isolated P3 database migrated to the current head and the Google Cloud
Web application configured for the callback shown above. Leave existing
development Google connections in place. Only the account owners should use
their dedicated Company X Google identities to consent, revoke access, or
remove disposable resources. Use separate browser profiles for Bob, Michael
and John so the identity selected on Google's consent screen is explicit.

1. In native P3, enable local Ollama and separately enable the two Google
   context flags. Sign in as Bob and connect Bob's dedicated Google account
   through **Calendar**. Repeat as Michael and John in their own profiles.
   Verify each connection label against its dedicated account. Keep client
   secrets and account credentials in the owner's local configuration.
2. In each dedicated Google account, create a disposable Google Doc with a
   distinctive synthetic title and fact. Use P3's **Documents** chooser to
   select its matching file. Read and summarize it, and verify that the other
   P3 accounts' private selections are separate. If testing **Import for CEO**,
   publish a disposable snapshot from John and verify Bob can read only the
   shared P3 copy. Withdraw the snapshot afterward.
3. In each account, check the P3 Calendar against a synthetic event in that
   account's primary Google Calendar. Draft a new 30-minute event with no
   guests. Check the title, local time, duration and absence of an event before
   confirmation. Confirm once, then verify the result independently in that
   account's Google Calendar. Remove the disposable event in Google Calendar.
4. For one dedicated account, revoke Company X in Google's account settings
   and test after the access token expires. Verify that only that account gets
   the reconnect state. Reauthorize if needed, then test **Disconnect** and
   verify that the account's private selections clear.

Google Docs remain read-only in P3. Creating the disposable Google fixture in
Google Docs prepares a test of P3 selection and reading. Authoring from the
P3 assistant saves an internal Company X document in PostgreSQL.
