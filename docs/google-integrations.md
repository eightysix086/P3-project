# Google Calendar and Drive setup

The Google integration is optional. The app does not simulate a connection: if
OAuth credentials are absent, Calendar and Documents show that Google is not
configured. No AI model or AI action is involved.

## Verification status

Automated tests use mocks to verify that OAuth callbacks with mismatched,
expired, cross-user, or replayed state are rejected, and that mocked successful
responses result in encrypted token storage; they do not contact Google.
Successful OAuth exchange, token refresh/revocation, Calendar access, Picker,
Drive document retrieval, and account isolation have not been verified end to
end against a live Google account.

## Configure a Google Cloud project

1. In Google Cloud Console, create or select a local demo project.
2. Enable **Google Calendar API**, **Google Drive API**, and **Google Picker API**.
3. In **Google Auth Platform**, configure the consent screen and audience for
   the accounts you will use. If the app is in testing, add each Google account
   as a test user. Publish and complete Google verification only if your
   organization or intended audience requires it. The app requests:
   - `openid`
   - `email`
   - `https://www.googleapis.com/auth/calendar.events.owned.readonly`
   - `https://www.googleapis.com/auth/drive.file`
4. Create an OAuth client with application type **Web application**. Add this
   exact authorized redirect URI and JavaScript origin:

   `http://127.0.0.1:8000/google/oauth/callback`

   `http://127.0.0.1:8000`

5. Create a Google API key for Picker. Restrict the key to the local web origin
   `http://127.0.0.1:8000/*` and `https://docs.google.com/*`. Google Picker is
   rendered in a `docs.google.com` frame, so it needs both website restrictions.
   Under API restrictions, allow **Google Picker API** and **Google Drive API**.
   Also note the Google Cloud **project number** (not the project ID); Picker
   uses it as its app ID.

## Add local credentials safely

Use VS Code Explorer to open the existing ignored `.env` file locally. Add or
update these four names there; keep the values on this workstation and do not
paste them into chat, frontend files, or source control:

```dotenv
GOOGLE_CLIENT_ID=your-web-client-id
GOOGLE_CLIENT_SECRET=your-web-client-secret
GOOGLE_PICKER_API_KEY=your-restricted-picker-api-key
GOOGLE_PROJECT_NUMBER=your-cloud-project-number
```

Do not replace the existing PostgreSQL or session settings. `.env.example`
lists the variable names with blank Google values and is safe to commit.
Restart **P3: Run application** after local configuration changes.

## What the connection can access

- Each P3 account authorizes its own Google account. The backend stores its
  Google subject and encrypted OAuth tokens in a row keyed by that P3 database
  user. Token encryption uses AES-GCM with a key derived from the existing
  local `SESSION_SECRET`; rotating that secret requires reconnecting Google.
- Access and refresh tokens from the server-side OAuth flow stay encrypted on
  the backend. The Google Picker flow receives a separately minted, short-lived
  `drive.file` access token in browser memory because Picker requires one to
  browse private files. It is not written to browser storage. This is the
  limited browser-token exception approved for this demo.
- Calendar uses `calendar.events.owned.readonly`, which limits access to events
  on calendars the user owns. The app reads the primary calendar and cannot
  create, edit, or delete events.
- Drive uses `drive.file`. A P3 user can open only a Google Doc they selected
  through Picker while connected. The selected file reference is scoped to the
  authenticated P3 database user, and the backend checks both the P3 document
  permission and file ownership before exporting the document as plain text.
  The Picker receives a short-lived access token scoped only to `drive.file`;
  it exists in browser memory while Picker is open. No Google file is created,
  edited, shared, or deleted.
- Local synthetic documents use database role grants. The backend enforces
  those grants for listing, search, details, and downloads; browser filtering
  is not used as an authorization boundary.

The OAuth authorization state is bound to the signed P3 session and expires
after ten minutes. OAuth callbacks are not written to the local Uvicorn access
log. API responses containing connection state or content use `no-store`.
Disconnect removes this P3 user's saved Drive selections and encrypted token
row, then asks Google to revoke the refresh token. If Google cannot confirm
revocation, the local connection is still removed; remove Company X from the
Google Account's third-party connections to revoke access manually.

## First connection

Start the app through VS Code's **P3: Run application** profile, sign in to a
P3 account, then choose **Connect Google** from Calendar or Documents. After
consent, the app returns to Calendar. Choose **Connect Google** separately for
each P3 user if each user should have their own Google connection. The
Documents page's **Choose from Drive** button opens Picker after a connection
is established. Only Google Docs are supported for viewing. If consent is
canceled, the app reports that no connection was made. If Google expires or
revokes access, the app offers a reconnect action.

The local redirect URI is intentionally bound to `127.0.0.1:8000`; use the
VS Code app profile rather than Live Server or `localhost` for the OAuth flow.

## Google references

- [OAuth 2.0 for web server applications](https://developers.google.com/identity/protocols/oauth2/web-server)
- [Google Calendar API scopes](https://developers.google.com/workspace/calendar/api/auth)
- [Google Picker web integration and API key restrictions](https://developers.google.com/workspace/drive/picker/guides/web-picker)
- [Google token revocation](https://developers.google.com/identity/openid-connect/reference#revocation_endpoint)
