# Repository publication checklist

## Private GitHub repository

The project is packaged with source, migrations, locked Python dependencies, CI, a Docker build and documentation. No GitHub repository has been created or updated. Open the extracted `nile-market` folder and initialize Git there, not in its parent, so GitHub sees `README.md` and `.github/` at the repository root. Use a **private** repository while the rights below are unresolved. Do not upload the ZIP/TXT in place of the extracted project files.

```sh
git init -b main
git add .
git status --short --ignored
git diff --cached --stat
```

Review the staged paths before committing. `.env`, `.walkthrough/`, mail, database/media, credentials and dependency caches must not be staged. `.env.example`, the Python lock file and the GitHub Actions workflow are intentional. Add the remote URL shown by your own private GitHub repository. No account-specific URL is supplied here.

## Before changing visibility to public

| Material | Provenance and action |
| --- | --- |
| Application source and Nile Market identity | Supplied for this project. The root `LICENSE` is a rights notice, not an open-source license. Confirm ownership and select an appropriate redistribution license before public release. |
| Hero and original electronics art | `frontend/static/market/img/{hero,wave,pebble,pulse,drift}.webp` derives from the supplied concept references. Confirm redistribution rights or replace with cleared artwork. Inherited storefront screenshots can contain that same artwork. |
| Walkthrough product and platform art | The three phone SVGs are locally drawn concept artwork, not official product photos. The product name and illustrative Visa, Mastercard, Google Play and App Store marks do not imply affiliation, certification, payment enablement or an app listing. Confirm permitted use or replace them with generic content before public distribution, including in screenshots or video. |
| Inter and Cairo | Each vendored font is accompanied by its SIL Open Font License 1.1 notice under `frontend/static/market/fonts/`. Keep the licenses with the font files. |
| Additional illustrations and icons | Baseline vector illustrations under `frontend/static/market/img/demo/` and `frontend/static/market/icons.svg` are part of the delivered design. Their SVGs are local and contain no third-party network imports; confirm redistribution scope in the owner’s review. |
| Dependency and operations files | Preserve dependency notices as applicable. Keep any provider and runtime credentials out of Git. Only rotatable secrets managed outside the repository should be used for deployment. |

See the original [intake audit](../PROJECT_AUDIT.md) for the identity of the supplied references. The exact-look ZIP does not replace art to silently change that design.

## Before a live deployment

Follow [deployment](../DEPLOYMENT.md), [testing](../TESTING.md) and the [security audit](../SECURITY_AUDIT.md) with a fresh production database, actual owner-approved inventory and policies, HTTPS and backups. Set up staff MFA at the production identity boundary, verified SMTP, and payments in the provider's test mode before considering live processing. The walkthrough is intentionally not a deployed checkout, and no provider transactions were performed in its verification.
