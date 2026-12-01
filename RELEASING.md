# Releasing ExpiryLens

Releases are built only by GitHub Actions when a version tag `vX.Y.Z` is pushed
(`.github/workflows/build.yml`). Pushing commits builds nothing.

## Keys

| Key | Where | Used for |
|---|---|---|
| Ed25519 update key, fingerprint `ba057a8e9d07b084` | private: `keys-backup/update.key` (never committed) and secret `EXPIRYLENS_UPDATE_KEY`; public: `server/update.pub` (committed, baked into the image and embedded in `deploy.py`) | signs `release.json` and `expirylens-server-X.Y.Z.zip` |
| Android keystore `keys-backup/expirylens-release.p12` (PKCS12, RSA 4096, alias `expirylens`), certificate SHA-256 `ea29fce0905d27de621e433d31626a46bdea11fe22092004855002e312c9a64f` | secrets `EXPIRYLENS_KEYSTORE_BASE64`, `EXPIRYLENS_KEYSTORE_PASSWORD`, `EXPIRYLENS_KEY_PASSWORD` (same value), `EXPIRYLENS_KEY_ALIAS`; `android/release-cert.sha256` (committed) | signs `ExpiryLens.apk`; Android only accepts updates signed with the same certificate |

Set the secrets once (PowerShell, GitHub CLI authenticated, from the repository folder):

```powershell
$repo = 'Leproide/ExpiryLens'; $k = 'keys-backup'
cmd /c "gh secret set EXPIRYLENS_UPDATE_KEY --repo $repo < `"$k\update.key`""
$b64 = [Convert]::ToBase64String([IO.File]::ReadAllBytes("$k\expirylens-release.p12"))
gh secret set EXPIRYLENS_KEYSTORE_BASE64 --repo $repo --body $b64; Remove-Variable b64
gh secret set EXPIRYLENS_KEY_ALIAS --repo $repo --body expirylens
gh secret set EXPIRYLENS_KEYSTORE_PASSWORD --repo $repo   # prompts: keys-backup/keystore-password.txt
gh secret set EXPIRYLENS_KEY_PASSWORD --repo $repo        # same value
gh secret list --repo $repo
```

Rotating the update key: `python tools/release_sign.py keygen --dir <new private folder>`, replace
`server/update.pub` and `TRUSTED_PUB` in `deploy.py` (a test checks they match), update the secret.
Existing installations trust the old key until they get a new image (`deploy.py update`, whose
`.expirylens/update.pub` must also list the new key) — publish one release signed with the old key
that ships the new key first.

## Publishing a version

1. Bump `server/version.py` and `versionCode`/`versionName` in `android/app/build.gradle.kts` (same version).
   If `server/requirements.txt` changed, regenerate the hash-pinned lock (installations
   install it by themselves): `pip-compile --generate-hashes --allow-unsafe --strip-extras --no-header -o server/requirements.lock server/requirements.txt`
   and check it with `pip-audit -r server/requirements.lock`.
2. Update `CHANGELOG.md`, commit and push.
3. Tag and push the tag:

   ```sh
   git tag -s vX.Y.Z -m "ExpiryLens X.Y.Z"
   git push origin vX.Y.Z
   ```

The workflow runs the tests, checks tag/versions/secrets, builds and verifies the signed APK
(package, version, certificate), pushes the image `ghcr.io/leproide/expirylens` (amd64, arm64),
packs and signs the server package, writes and signs `release.json` (image digest, package,
APK and `deploy.py` hashes), verifies both signatures with `server/update.pub` alone and
publishes the release.

After the first publication make the GHCR package public: GitHub → Packages → `expirylens` →
Package settings → Change visibility → Public.

## Manual checks

```sh
python tools/release_sign.py id --pub server/update.pub
python tools/release_sign.py verify --pub server/update.pub --package expirylens-server-X.Y.Z.zip
python tools/release_sign.py verify --pub server/update.pub --manifest release.json
apksigner verify --print-certs ExpiryLens.apk
```

A defective release that is already installed is fixed by publishing a higher version
(downgrades are refused by design); the console also offers *Restore previous version*.
