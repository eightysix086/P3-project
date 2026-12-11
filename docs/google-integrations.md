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

## Create Google Docs through the assistant

Asking the assistant to create a document now prepares a Google Docs ticket by default. The ticket shows the exact title and text, the bound Google account, and the destination **My Drive root**. Use **Approve & execute** after reviewing it, or **Decline**. To keep the document entirely in P3, explicitly ask for an internal document in the Company X library.

The backend claims the approval once before contacting Google. Drive creates a native Google Doc in My Drive and assigns it a private app property for the ticket ID. P3 checkpoints that file ID, writes the approved text using the Google Docs API, and then verifies Drive ownership, folder, and exact Docs text. Only a verified file is added to the owner’s private selections. P3 uses the existing live Drive export for reading and summarization. Manual edits are therefore visible on future reads where the current Google grant still permits access.

A Google API timeout or an incomplete write does not return the ticket to pending. A safe read can reconcile an uncertain creation against its private ticket property. P3 never sends a second create or insert request for the same approval. An incomplete result with a recorded file ID shows **Inspect Google Doc**, so the owner can inspect it in My Drive. P3 preserves incomplete files for inspection and applies company sharing only after verifying the file and approved content.

## Google Cloud setup

Use a local demo Google Cloud project. Do not publish the application, submit
it for Google verification, or enable paid services as part of this setup.

1. In the Google Cloud project used by the local OAuth client, enable **Google Docs API** (`docs.googleapis.com`) and keep **Google Drive API** (`drive.googleapis.com`) and **Google Calendar API** enabled. Drive creates the file, the Docs API writes and verifies the text, and Drive exports current text for authorized retrieval. [Enable Google Workspace APIs](https://developers.google.com/workspace/guides/enable-apis)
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
5. Under Google Auth Platform **Data Access**, add `https://www.googleapis.com/auth/drive.file` for creation. P3 requests this extra scope only when the user selects **Grant Google Doc creation access**. Google must explicitly return the grant. An existing read-only token cannot authorize creation. The narrow scope covers files used with this app. P3 adds no full-Drive write scope. [Google Docs OAuth scopes](https://developers.google.com/workspace/docs/api/auth)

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
see newly created Drive Docs. To create a Doc through P3, choose **Grant Google Doc creation access** on the Documents page or pending ticket. Sign in to the same dedicated Google account and approve the additional consent. After returning, reopen the pending ticket if it is still within its approval window. Repeat for John or Michael only when testing with their own dedicated Google account.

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

The earlier acceptance run covered existing Drive selections and read-only export. For the new write test, grant creation access, prepare an assistant ticket, and verify in the dedicated Google account that the file appears only after approval. Edit the disposable document in Google Docs and ask P3 for a fresh summary to check the live retrieval path.

## Company documents and external permissions

The Company documents catalogue uses verified P3 creation records to identify native Google Docs. Files that a user selects from Drive stay in that user's private list unless a separate company workflow applies. **Import for CEO** publishes a separate internal snapshot when the file owner chooses to do so.

A new creation ticket shows the company reader when that Google account is connected. Approval creates the file in the requester's My Drive and grants Google reader access on that file to the dedicated company administrator bound in the ticket. The owner can also prepare a company share for a previously created Google Doc. P3 checks ownership and the original creation reference before changing the permission. Google readers must still pass Google’s own file permission checks using their own P3 connection. [Google Drive sharing and permissions](https://developers.google.com/workspace/drive/api/guides/manage-sharing)

Each active P3 account needs a distinct Google identity. If the connection screen reports a conflict, connect the account holder's own dedicated Google account. P3 preserves the existing record and Google ownership of files previously created with the conflicting connection.

## Request temporary access to a registered Google Doc

The document owner can use **Copy request reference** on a registered Google Doc. A connected employee can submit that reference and a reason under **Access requests**. Pending or declined requests carry no read grant. The existing administrator queue shows the exact document, requester and eight-hour permission. The employee cannot activate a Google request themselves.

After the administrator approves, P3 checks that the original file owner and the requester still have their bound Google connections. It uses the owner's file-scoped grant to request one Google `reader` permission for the requester with a native expiration. If Google confirms the permission and its expiration, P3 records the same expiry. The requester then opens or summarizes the company file through their own Google connection. P3 rechecks the local grant and Google access when it reads the file and when it reopens document-backed chat history. Other employees' registered company files go through the Company X catalogue. They cannot be selected as private files to bypass that check.

Google account eligibility determines whether the provider can set an expiration. The dedicated demo account returned `cannotSetExpiration` during the live test. Company X records the administrator's decision, reports that the grant failed, and leaves employee access closed. The internal eight-hour approval workflow remains available for eligible internal Company X documents. [Google Drive API expiration](https://developers.google.com/workspace/drive/api/guides/manage-sharing#set_an_expiration_date) · [Google account eligibility](https://support.google.com/drive/answer/7166529)
