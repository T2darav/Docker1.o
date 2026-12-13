# GitHub setup

One-time settings that make the workflows in `.github/workflows/` safe to rely on.

## 1. Bootstrap AWS (once per AWS account)

```sh
cd infra/terraform/bootstrap
terraform init && terraform apply -var github_repository=<owner>/<repo> -var project=<project>
```

Outputs the state bucket and one deploy role ARN per environment. GitHub Actions assumes
those roles with OIDC; no AWS keys are stored in GitHub.

Then pin provider checksums for every platform your team uses, and commit the lock files:

```sh
for dir in infra/terraform/bootstrap infra/terraform/app; do
  terraform -chdir=$dir providers lock -platform=linux_amd64 -platform=darwin_arm64 -platform=windows_amd64
done
```

## 2. Environments (Settings > Environments)

Create `staging` and `production`, each with these variables:

| Variable | Value |
|---|---|
| `AWS_REGION` | e.g. `us-east-1` |
| `AWS_DEPLOY_ROLE_ARN` | That environment's role from the bootstrap output |
| `APP_URL` | `https://<domain_name>` from its tfvars |

On `production`, add **Required reviewers** (the release approvers) and restrict
deployment branches to `main`.

## 3. Protect `main` (Settings > Rules > Rulesets, target the default branch)

- Require a pull request, 1 approval, dismiss stale approvals, require review from Code
  Owners. GitHub doesn't let authors approve their own PRs, so while one person owns the
  repository, set approvals to 0 and leave Code Owner review off.
- Require status checks to pass, and the branch to be up to date: `api`, `web`, `e2e`,
  `terraform`.
- Public repository, or private with GitHub Code Security: also require `dependency-review`,
  `codeql (python)`, `codeql (javascript-typescript)` and `codeql (actions)`. Otherwise CI
  skips those jobs, so don't require them.
- Block force pushes and deletions.

## 4. Turn on deploys (Settings > Secrets and variables > Actions > Variables)

Add this repository variable last. Until it exists, pushes to `main` run the checks only,
so a new repository stays green before AWS is set up.

| Variable | Value |
|---|---|
| `PROJECT` | Same as the Terraform `project` (prefixes ECR repos, ECS clusters, secrets) |

## 5. Security (Settings > Advanced Security)

Turn on Dependabot alerts (free on every plan). Dependabot version updates are configured
in `.github/dependabot.yml`. Secret scanning and push protection are free on public
repositories; a private one needs GitHub Secret Protection.
