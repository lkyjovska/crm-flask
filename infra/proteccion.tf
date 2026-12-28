resource "github_branch_protection" "main" {
  repository_id = github_repository.crm.node_id
  pattern       = "main"

  # La protección también se aplica a la administradora.
  enforce_admins = true

  allows_force_pushes = false
  allows_deletions    = false

  # Pull request obligatoria, sin necesidad de que nadie la apruebe.
  required_pull_request_reviews {
    required_approving_review_count = 0
  }

  # Nombres de los trabajos de .github/workflows/ci.yml. La revisión con Claude
  # no está en la lista, así que no bloquea.
  required_status_checks {
    strict   = false # no obliga a actualizar la rama con main antes de fusionar
    contexts = ["lint", "tests", "dependencias", "secretos", "imagen"]
  }
}
