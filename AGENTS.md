# Twiggy Genie development workflow

The owner authorized publishing completed project changes to [the public repository](https://github.com/jonnalagaddalakshmisaimadhu/twiggy-genie) on `main` through final submission.

1. Check the working tree and remote before editing. Preserve existing work and genuine history. Never backdate, fabricate commits or force-push.
2. Test each completed module and relevant regressions using the [project instructions](README.md). Fix failures before publishing. Record actual outcomes and important limitations.
3. Stage only the intended module and its tests or documentation. Review the staged diff and run `git diff --cached --check` and `gitleaks git --staged --redact`. Verify ignore coverage and keep real credentials, environment files, raw datasets, dependencies, local reports and temporary artifacts private. Only the sanitized `.env.example` belongs in Git.
4. Make a meaningful current commit for each completed module. Scan history with `gitleaks git --redact --log-opts="--all"`. Stop publication on unresolved findings. Keep any actual secret out of logs and report the need for rotation.
5. Verify the push URL is `https://github.com/jonnalagaddalakshmisaimadhu/twiggy-genie.git`, fetch the remote and check for intervening changes. Push normally with `git push origin main`. Compare `git rev-parse HEAD` with `git ls-remote origin refs/heads/main` and report the verified result.

Publication authority covers this repository. The participant handles competition submission personally.
