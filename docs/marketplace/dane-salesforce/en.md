The Salesforce analyst answers questions about data in your org: accounts, contacts, opportunities, cases and reports. It works on the plain Salesforce REST API, with no paid MCP servers. Every user signs in with their own account in the browser, so the agent sees only what that user sees in Salesforce.

## What you get

- the Salesforce REST service with read-only tools: SOQL queries (with further batches), SOSL search, object list and describe, record read, reports, API limits,
- the skill Salesforce data with rules for queries (fields first, always LIMIT, counting on the Salesforce side),
- the agent Salesforce analyst,
- a guide: registering the app in Salesforce, signing in, the first question.

## What you need to set

- in Salesforce, an app in External Client App Manager with the XBPM callback address, the api and refresh_token scopes and PKCE required,
- a browser sign-in credential (OAuth with PKCE, no secret and no certificate): the client id (Consumer Key) and the authorization and token addresses, the guide in the pack gives them step by step,
- your org address (My Domain) in the service.

## Notes

- Every operation is a read. Salesforce itself enforces permissions, sharing and field visibility.
- For a sandbox create a separate credential with the test.salesforce.com addresses.
