# Security

Run MicroForge and MicroBench on trusted inputs or in an external sandbox. A temporary workspace isolates candidate files from one another. It provides no OS isolation. Verification commands run candidate code as your account, with access to your environment, filesystem, and network. Commands may spawn child processes. Use a disposable account, container, or VM for untrusted verification.

The model proposes declarative path-checked edits. It does not choose shell commands. The runtime sends selected files to an HTTP loopback server and blocks redirects and proxies. Use a server you control and check whether it logs prompts or forwards them. Curate the repository to exclude secrets. Review patches and trace files before sharing.

After public repository setup, use the host's private vulnerability reporting channel when available. Until then, report issues privately to the project owner. Include a minimal reproduction and omit credentials and private repository content.
