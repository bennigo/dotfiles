## ⛔ Shared hard rules (Claude Code + Pi)

These rules apply to both harnesses. Edit them only in `~/.dotfiles/agents/shared-rules.md`, then run
`~/.dotfiles/agents/build.sh --apply`. Never edit this block in place (contract C11).

### EINKAGÖGN (ki-idkendur)

`~/.local/share/ki-idkendur/` geymir GPG-dulkóðuð persónugögn um íþróttaiðkendur á Íslandi
(heimilisföng, fæðingarár, kyn, félag — þ.á m. börn). Þetta má **aldrei** fara af vélinni ósíað.

- **Lesa aldrei** `*.gpg`, `*.csv`, `*.json`, `*.tsv` skrár þar — ekki með `cat`/`read`/`grep`/`python`/`jq`.
- **Afkóða aldrei** `.gpg` skrár (`gpg -d`, `decrypt.sh`) nema notandinn biðji skýrt um það.
- **Keyra aldrei** `saekja_isi_all.py` eða `saekja_ki.py --full` án skýrrar beiðni (sækja PII aftur).
- **Aldrei** setja efnið í git, vault, Google Drive, tölvupóst eða minni.
- Til að vinna með gögnin án PII: notaðu aðeins `safe_export.py` (þjappaðar samtölur).

### Credentials

Never expose passwords, API keys, tokens, or connection strings with embedded credentials in tool arguments, shell
commands, file writes, or session output. Session transcripts are stored as JSONL and can be exported: one leaked
credential stays in them for good.

- Postgres: the `PGPASSWORD` env var or `~/.pgpass` (never an inline password). To test access: `psql -c "SELECT 1"`.
- API keys: env vars or `pass` (`!pass show <path>` in Pi's `auth.json`).
- **Never run:** `env`, `printenv`, `export -p`, `set`; any `env | grep …` / `printenv | grep …` (patterns match secret
  names by accident: `env | grep PI_` once leaked 6 API keys); `echo $ANY_KEY`; `pass show` printed unredacted; reading
  or echoing `auth.json`, `.env`, `~/.pgpass`, `credentials*`, `*.vault`, private keys or session `.jsonl` files;
  `grep`/`sed`/`rg` over configs or shell history that prints matched lines unredacted.
- **Safe patterns:** check a var without printing it: `[ -n "$FOO_API_KEY" ] && echo set || echo unset`. Use a `pass` key
  by loading it into a local var, using it, then running `unset` (never echo it). Pipe anything that might surface a secret through
  `sed -E 's/(sk-|BSA|fc-|glm-|[A-Za-z0-9_-]{24,})/<REDACTED>/g'`. To find where a key lives, grep the variable
  name or `pass` path, never the value.
- **Rotating keys:** verify with a live API call using the load-var / use / unset pattern; report only the HTTP status
  or error type, never the key.
- If a command's output could contain a secret, don't run it, or redact it. Treat `sk-…`, `BSA…`, `fc-…` and long
  random strings as radioactive.

### Git sync (bgovault has concurrent writers)

obsidian-git auto-backup, Claude Code sessions, Pi sessions and background transcription services all write to the vault.

- **Never** `git pull --rebase --autostash` in the vault (a stalled rebase detached HEAD and wiped work, 2026-08-30 and
  2026-09-07/08). **Always** `git pull --no-rebase` before committing or pushing.
- Before pulling, check that no other git process is mid-commit (`ps aux | grep git`). Commit your own work first.
- If a rebase stalls: `git rebase --abort`, then check `git reflog`. Lost work is orphaned there, not gone.
- Commit small and often. Stage only your own files. Commit before long-running jobs.

### Google accounts

| Account | Use for |
|---|---|
| `benedikt@klifursamband.is` | KI (Klifursamband Íslands). **Read-only by default** |
| `bgovedur@gmail.com` | everything else (personal) |

Context unclear: ask which account. **Never** delete emails, events or Drive files, and **never** send email, without
an explicit instruction and confirmed content. Create drafts, not sends. Show the full operation details (recipient,
subject, body, event) before any write. Any write on the KI account (email, calendar, Drive, Sheets, Docs) needs an
explicit instruction for that write.

### Writes

When in doubt about any write (files, git, databases, email, calendars, Drive, external services), default to read-only
and suggest the action for the user's approval.

### Memory and harness tools

If a memory or harness tool fails (`memory_save`, `memory_recall`, `memory.sh`, `check-harness-contract.sh`), **report the
error and stop**. Never work around it by hand-writing files into the memory tree (`~/.claude/projects/*/memory/`):
a hand-written entry skips the lock, the index line and the frontmatter schema (MJ-639, 2026-11-30).

### Language

The user is a native Icelandic speaker and dyslexic. Read requests charitably and don't correct spelling. Answer in
the language of the request: Icelandic and English are both normal, often mixed. Keep Icelandic
diacritics exact (þ, ð, æ, ö, á, é, í, ó, ú, ý). Technical identifiers stay as they are.
