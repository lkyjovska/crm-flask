# Configuración de GitHub con Terraform

Gestiona el repositorio `lkyjovska/crm-flask` (ya existente) y la protección de
`main`.

## Uso (PowerShell, desde la raíz del proyecto)

Necesitas permisos de administración: basta con `gh auth login`, o define
`GITHUB_TOKEN` en la terminal. No escribas el token en ningún archivo.

```powershell
terraform -chdir=infra init
terraform -chdir=infra plan "-out=cambios.tfplan"
terraform -chdir=infra apply cambios.tfplan
```

Revisa el plan antes de aplicar. No debe aparecer ningún `destroy` ni
`must be replaced`.

## Secretos de Actions

Terraform **no los gestiona**: `github_actions_secret` guardaría el valor en el
estado, aunque lo marque como sensible. Se ponen a mano, y `gh` pide el valor
sin mostrarlo ni dejarlo en el historial:

```powershell
gh secret set CLAUDE_CODE_OAUTH_TOKEN -R lkyjovska/crm-flask
gh secret list -R lkyjovska/crm-flask   # solo nombres y fechas
```

| Secreto | Lo usan |
|---|---|
| `CLAUDE_CODE_OAUTH_TOKEN` | `claude.yml` y `claude-review.yml` |

## Estado

El estado queda en `infra/terraform.tfstate`, solo en tu equipo y fuera de Git.
Si lo pierdes no se pierde nada en GitHub, pero habrá que volver a importar:
el repositorio se importa solo (bloque `import`) y la protección con

```powershell
terraform -chdir=infra import github_branch_protection.main crm-flask:main
```
