Current exchange rates from the National Bank of Poland, always at the same time. XBPM fetches table A from the public NBP API, lays it out as a clear table, shows it in the task result and sends it by email.

## What you get

- an external service for the NBP API (no key and no registration),
- a skill and the NBP rates analyst agent, who builds the table and sends the message,
- the process “NBP rates” with the parameter “Recipient email address”,
- a trigger that starts the process on working days at 12:35, when NBP already has the table,
- a guide that shows the mail settings and leads you to the first run.

## How it works

- The trigger starts the process, which calls the NBP API without any AI.
- The agent turns the response into a table: code, currency name and the average rate in zloty, with the table number and date.
- The table is the task result in XBPM. The same layout goes into the email as an HTML table.

## What you need to set

- in Settings, on the Mail tab: the SMTP server, login details and the sender address,
- the recipient address in the start block of the process,
- the trigger time if 12:35 does not suit you, and turn it on.

The guide included in the package shows each of these places in the application.

## Notes

- NBP publishes table A on working days. On weekends the trigger does not start.
- The agent needs Claude Code (Pro plan or higher) or another agent runner.
