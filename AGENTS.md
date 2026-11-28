# Contributor Rules

- Treat production footage, databases, credentials, settings, screenshots, and raw model responses as private, even in a private repository. Share synthetic fixtures or manually reviewed summaries only.
- Use repository-relative paths, `pathlib`, and local environment configuration. Never commit developer-specific paths or real account identifiers. Keep missing hardware and OS services explicit.
- Keep Windows capture and desktop integrations behind platform interfaces. Do not infer Linux runtime support from imports or synthetic tests.
- Do not auto-download models, upload media, push, release, or change licensing without authorization. Keep evidence local and report what was actually verified.
- Use narrow branches and reviewable PRs; run relevant offline tests first. Preserve existing work and do not use force-push to reconcile histories.

## SIGNAL MCP (Development Knowledge Access)

- Development agents should use the SIGNAL MCP server (`signal-mcp`) to retrieve project knowledge, research evidence, validation results, and Supervisor protocols where appropriate.
- MCP is an optional development capability, not a requirement for running SIGNAL.
- Prefer MCP tools over manual file searching when retrieving research artifacts or validation results.
- MCP is read-only. It does not modify files, execute commands, or provide model inference.
- Configuration: `.kilo/kilo.jsonc` (project-scoped). Disable by setting `"enabled": false`.
- Server location: `tools/signal_mcp/server.py`. Dependencies isolated in `tools/signal_mcp/.venv/`.
- Documentation: `docs/SIGNAL-MCP.md`.

- Before development, fetch `origin` and inspect branch status, local changes and incoming history. If offline, inspect the cached remote refs and report the limitation. Use an appropriate `work/*` branch; never develop or push directly on `main` during ordinary work.
- Preserve other developers' changes. Do not automatically merge conflicts, force-push, stash, reset, discard changes or stage unrelated work. If changes overlap and cannot be separated safely, stop before staging them.
- After a coherent task and relevant validation, inspect the diff, stage only that task's files, inspect the staged diff, then invoke `python -B scripts/collab_sync.py complete -m "Meaningful task summary"` using the local Python interpreter. Do the routine Git handoff yourself for authorized development rather than asking the developer to run it. Do not override an explicit no-commit or no-upload instruction.
- Report the branch, commit hash and push status. If offline, keep the local commit and report pending synchronization. If auditing or divergence blocks publication, report the blocker without bypassing safeguards.
- Keep automatic worktree updates inside an explicitly idle checkout. Never enable idle updates during coding-agent work, builds or tests. Integrate into `main` through reviewed PRs only.
