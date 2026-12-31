Ready tools for Jira and Confluence for your agents. Here the tools are built from plain REST services: in XBPM every operation of an external service is one MCP tool, so an address, a credential and a list of operations are enough.

## What you get

- the Jira REST service: list projects and issue types, search issues (JQL), read, create, comment and change status,
- the Confluence REST service: list spaces, search pages (CQL), read, create and update pages, comments,
- two credentials (email and API token) as empty templates,
- a skill that has all these operations as tools,
- the agent Jira and Confluence assistant with this skill,
- a guide: shows that this is your own MCP built from services and walks you through the settings.

## How to use it

- Add the skill to your own agents so they can read and create issues and pages.
- Read-only operations are marked as such, so an agent can use them without extra approval.
- The package works with Jira and Confluence in Atlassian Cloud. Server and Data Center use different API addresses.

## What you need to set

- the tokens in both credentials (an API token from your Atlassian account),
- the Jira and Confluence addresses in the services (in the cloud, Confluence ends with /wiki).

## Changes in version 1.1

- Confluence moved to API v2. The old addresses answer with error 410.
- Jira search returns the title, status and assignee, not just identifiers.
- New operations: list projects and issue types of a project.
- Import does not overwrite existing items. To move from 1.0, first delete the agent, skill, guide and both services (credentials can stay), then import the package.

## Notes

- The tools work with the permissions of the account the token comes from. For safety use an account with limited rights.
- Updating a Confluence page needs a version number one higher than the current one, and the skill reminds the agent about it.
