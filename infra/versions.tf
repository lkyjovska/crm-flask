terraform {
  required_version = "~> 1.17.3"

  required_providers {
    github = {
      source  = "integrations/github"
      version = "6.13.0"
    }
  }
}

# Sin token en el código: el proveedor usa la variable de entorno GITHUB_TOKEN
# o, si no está, la sesión de GitHub CLI (gh auth token).
provider "github" {
  owner = "lkyjovska"
}
