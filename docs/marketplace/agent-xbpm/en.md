An agent that knows the XBPM Builder tools and can create data and configuration on your instruction. You talk to it in plain language, it asks for details, builds step by step and finally tells you what you still need to set yourself.

## What you get

- the skill “Building in XBPM” with the full set of scopes: services, MCP servers, skills, knowledge, agents, processes, triggers, objects, pages, guides and packages,
- the agent “XBPM builder” with this skill,
- a guide: choosing the model the agent works on and the first conversation.

## What it can do

- propose an object layout and create it together with a page for entering records,
- build a service from an API description, an agent with ready skills and a process that ties them together,
- prepare a guide for users or a package to move to another installation.

## Safety

- The agent works with your permissions and will not do anything you could not do by hand.
- It never gets passwords or tokens: you fill in the credentials yourself.
- It does not turn triggers on until you ask.

## Model runner

- The simplest is Claude Code (Pro plan or higher) installed on the XBPM server.
- You can also pick GitHub Copilot CLI or any model from an OpenAI compatible server (for example a local Ollama). The guide shows where to set it.
