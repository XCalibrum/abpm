The Salesforce developer agent works on a source-format project and drives the org through the Salesforce CLI. It does not get arbitrary sf commands: the administrator gives it a fixed list of commands with every parameter checked, and deployment accepts test orgs only.

## What you get

- six local sf commands: org list, metadata list, metadata retrieve, deployment validation with tests, deployment to a test org (alias with the sbx_ prefix), Apex tests with coverage,
- the knowledge source Salesforce project (the project folder),
- a skill with the order of work and Salesforce best practices (with sharing, USER_MODE, bulk operations, bulk tests, Permission Set instead of profiles),
- the agent Salesforce developer,
- a first run guide.

## What you need to set

- the Salesforce CLI (sf) on the XBPM server and test orgs signed in on the account the API runs under, for example sf org login web --alias sbx_dev,
- the project folder in the knowledge source and the same working folder in the commands (Settings, System, Local commands).

## Notes

- Importing the package and local commands need the administrator role. Before import the preview shows the full line of every command.
- The agent also has a shell for git in the project folder, so do not sign in to production in sf on this server.
