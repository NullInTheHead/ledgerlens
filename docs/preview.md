# Password-protected local preview

Use this when you want to show the interface without opening your existing review desk. It serves a temporary, read-only snapshot on the same computer.

1. Activate the Python 3.13 environment from the [setup guide](../README.md). Run `python -m ledgerlens.preview` from an interactive terminal.
2. At the hidden prompt, enter a new temporary passphrase of at least 16 printable ASCII characters. Use a unique value. Never reuse an account password.
3. Open [127.0.0.1:8765](http://127.0.0.1:8765/) in a private browser window. Sign in as `demo` with that passphrase. Decline any offer to save credentials.
4. Choose an invoice. Focus a field to locate its source, or select **View trace** for measured processing stages. Editing, file uploads, review actions and history are unavailable.
5. Stop the process with Control-C and close the private browser window. Browsers can retain HTTP Basic credentials while a window remains open.

![Three generated invoices and read-only fields in the authenticated preview](preview.png)

## Isolation and limits

Before the server starts, the command generates three synthetic development PDFs in a temporary working directory. It checks document and label digests against the development manifest. It builds a new statement, vocabulary and SQLite desk just for these three invoices. Their matches and decisions can differ from a full 26-document seed. No existing database or invoice folder is opened. The temporary directory is removed before serving. Only the generated HTML, scripts, style, queue, previews and redacted traces are kept in process memory.

The preview checks credentials on every resource. It only serves GET and HEAD responses from that fixed in-memory collection. No path from a request is used for a filesystem lookup. A saved JSON trace is a local download that outlives the preview.

The launcher binds to IPv4 loopback and disables proxy forwarding and HTTP access logs. HTTP Basic sends a reusable credential without transport encryption. Keep it local. Do not forward this port, publish it or reuse this configuration on a remote host. There is no user directory, session management or public login service. The standard desk and public static walkthrough remain separate.

## Verification

`python -m pytest tests/test_preview.py` checks synthetic-only setup, unauthorized reads, credential failures, host checks, cross-site requests and denial of writes with and without a valid passphrase.

The Linux CI job also runs `python tests/smoke_preview.py` against the real interactive command. The harness opens a pseudo-terminal and waits for the prompt with echo disabled. It generates a one-use passphrase in memory and sends it only through that terminal. It checks the loopback address, anonymous challenges, authenticated invoice, image and trace reads, and denial of uploads and reviews. A pre-existing dummy desk in the temporary workspace must remain unchanged. The harness stops the subprocess and removes the workspace. Stop any existing preview on port 8765 before running this check locally.

This verifies the local application on a clean runner. It does not test a remote host, TLS termination or shared accounts.
