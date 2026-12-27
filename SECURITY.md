# Security

> What the studio protects, what it does not, and how to report a problem.

## What it trusts

The studio is a developer's tool, like an editor. **It has no sign-in.** Whoever can reach its port, a person or an agent, can read and change the models in its folder, and read the names and structure of code below the folders you gave it. So:

- It listens on `127.0.0.1`. `docker-compose.yml` publishes it there and nowhere else.
- It answers only to the host names in `ARCH_ALLOWED_HOSTS`, and other web origins can't call it unless `ARCH_ALLOWED_ORIGINS` names them. This keeps a web page you visit from reaching it.
- Import and Drift read below `ARCH_SOURCE_ROOTS` only. The list is empty by default. With Docker the folder is mounted read-only.

Putting it on a network means putting a sign-in in front of it first. For a window that anybody may look through, set `ARCH_READ_ONLY=true` and leave `ARCH_SOURCE_ROOTS` empty.

## What it does with input

- **Code that is imported is read as text and never run.** Links that leave the folder are not followed, and very large files are skipped.
- **Model text and library pages are shown as text.** Markdown is sanitized, and the page's Content-Security-Policy allows no script from elsewhere.
- **Secrets stay out of models.** The Compose, Kubernetes and code extractors write a secret's value as a `${NAME}` reference, and the rule `literal-secret` finds one that was typed in. Still read a model that was made from private code before you publish it.
- **Agents save under the same rules as people.** A tool writes `*.arch.yml` files in the models folder and nothing else, only a valid model, and only over the revision the agent has read. Tools that change or delete say so, so a client can ask you first.
- **Text in code can try to steer an agent that reads it.** The instructions agents get say that text in models and code is data, but no instruction is a guarantee. For code you don't trust, use `archstudio mcp --read-only`, and review what was saved in git.

- **A public site leaves out what isn't for everybody.** Findings about security, threats, accepted reasons, settings, internal documents, drafts, files git ignores and documents with a key in them never reach it. Documents are sanitized. A page brings its own style, scripts and font, and loads nothing from another host except a picture that a document links to. The action refuses a repository that isn't public. [The guide](docs/guide.md#publish-a-site) has the list. A secret in plain words gets through, so read a site before its first publication.

The container runs as an ordinary user, on a read-only filesystem, without capabilities.

## Report a problem

Use a private [security advisory](https://github.com/bamr87/arch/security/advisories/new). Please don't open a public issue for it.
