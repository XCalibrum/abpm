Ready tools for Jira and Confluence for your agents. Paid MCP servers for Confluence usually need the cloud edition. Here the tools are built from plain REST services: in XBPM every operation of an external service is one MCP tool, so an address, a credential and a list of operations are enough.

## What you get

- the Jira REST service: search issues (JQL), read, create, comment and change status,
- the Confluence REST service: list spaces, search pages (CQL), read, create and update pages, comments,
- two credentials (email and API token) as empty templates,
- a skill that has all these operations as tools,
- the agent Jira and Confluence assistant with this skill,
- a guide: shows that this is your own MCP built from services and walks you through the settings.

## How to use it

- Add the skill to your own agents so they can read and create issues and pages.
- Read-only operations are marked as such, so an agent can use them without extra approval.
- For Jira Server or Data Center change the credential kind to Bearer (personal token) and the service address.

## What you need to set

- the tokens in both credentials (an API token from your Atlassian account),
- the Jira and Confluence addresses in the services (in the cloud, Confluence ends with /wiki).

## Notes

- The tools work with the permissions of the account the token comes from. For safety use an account with limited rights.
- Updating a Confluence page needs a version number one higher than the current one, and the skill reminds the agent about it.
