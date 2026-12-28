# El repositorio ya existe: se importa, no se crea.
import {
  to = github_repository.crm
  id = "crm-flask"
}

resource "github_repository" "crm" {
  name         = "crm-flask"
  description  = "CRM de la clínica veterinaria Huellas con Flask y Supabase"
  homepage_url = "https://crm-huellas.vercel.app"

  # Lo que sigue copia los ajustes que ya tenía en GitHub. Hay que escribirlos:
  # si faltan, el proveedor aplica sus valores por defecto y los cambiaría.
  visibility  = "public"
  is_template = false
  archived    = false

  has_issues      = true
  has_projects    = true
  has_wiki        = true
  has_discussions = false

  allow_merge_commit     = true
  allow_squash_merge     = true
  allow_rebase_merge     = true
  allow_auto_merge       = false
  allow_update_branch    = false
  delete_branch_on_merge = false

  merge_commit_title          = "MERGE_MESSAGE"
  merge_commit_message        = "PR_TITLE"
  squash_merge_commit_title   = "COMMIT_OR_PR_TITLE"
  squash_merge_commit_message = "COMMIT_MESSAGES"

  # Si alguien quita este bloque del código, prevent_destroy deja de actuar.
  # Con esto, en ese caso el repositorio se archivaría en lugar de borrarse.
  archive_on_destroy = true

  lifecycle {
    prevent_destroy = true
  }
}
