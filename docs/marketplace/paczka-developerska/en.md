A production line from a Jira issue to a merge request. Every 5 minutes XBPM checks Jira, and when there is something to do, the Senior developer agent works on the issue in your local repository and opens a merge request to main.

## What you get

- two MCP servers: Jira (Atlassian) and GitHub,
- a knowledge source with the directory of your Git repository (you enter the path on your disk),
- the skill “Jira issue to merge request” with access to both MCP servers and the repository,
- the Senior developer agent, who cares about code quality and security,
- the process “Jira tasks”, which creates a task object, hands the work to the agent and records what exactly was done,
- a trigger every 5 minutes and an external service for Jira, so that checking alone costs no tokens,
- the object “Developer task” with the history of the agent’s work,
- a guide that walks you through the whole setup.

## How it works

- The 5 minute trigger starts the process.
- The process asks Jira with a plain REST request, without AI. When nothing is waiting, it ends at once and costs nothing.
- When there is an issue, a task is created in XBPM, and the agent branches off main, creates feature/KEY, makes the change, runs the tests, commits and pushes the branch.
- The agent opens a merge request to main and adds a comment with the link in Jira.
- The task description in XBPM gets a summary of what was done and how.

## Two separate credentials

- The MCP servers (Jira and GitHub) use their own tokens, each with a separate credential.
- The REST service for Jira has a third credential of its own (email and API token). This way you can give it narrower permissions than the agent.

## What you need to set

- the tokens in the three credentials,
- the path to the repository in the knowledge source,
- the Jira address in the service and the project key in the JQL query in the process,
- turn the trigger on once a trial on a single issue works.

The guide included in the package shows each of these steps in order.

## Notes

- The agent works directly on your repository, so start with a trial project. It never works on main and never uses force push.
- Unclear issues are left with a question in Jira instead of guessing.
- You need Claude Code (Pro plan or higher) or another agent runner.
