# Security policy

## Reporting a vulnerability

Do not open a public issue for vulnerabilities involving API keys, path traversal, authentication bypass, arbitrary code execution, or build sandbox escapes. Contact the maintainers privately (Ghazi Zubair Khan Developers Team) with:

- affected version or commit,
- a minimal reproduction,
- the impact you believe it has.

You will get an acknowledgement and a remediation plan. Please allow time for a fix before disclosure.

## Security model

### Trust boundaries

- **User code is untrusted.** Static analysis never imports or executes it.
- **AI providers are external.** Only the file you explicitly ask to fix or convert, plus its issue metadata, is sent to the provider you configure.
- **Builds are the only execution path.** Gradle/Flutter subprocesses run in a per-build copy, with CPU, file-size and file-descriptor limits, a timeout, and a killed process group on failure.
- **Preview runs in the browser.** Project HTML/JS is served inside an iframe with `allow-scripts allow-same-origin` (needed for screenshots). It does not run on the server.

### Secrets

- AI API keys are encrypted at rest with AES-GCM using `CODEDOCTOR_SECRET`.
- Keys are never returned by the API; the UI only sees a masked value and `has_key`.
- Set `CODEDOCTOR_API_TOKEN` to require a bearer token on every `/api` route except `/api/health`.
- Use a strong, unique `CODEDOCTOR_SECRET`; changing it makes previously stored keys unreadable.

### Filesystem

- Every project path goes through `safe_relative` and `resolve_path`. Traversal outside the project root is rejected.
- ZIP imports skip symlinks, absolute names and `..` entries, and enforce entry/size limits.
- Uploads are capped by `CODEDOCTOR_MAX_UPLOAD_MB`; extracted projects by `CODEDOCTOR_MAX_PROJECT_MB`.

### Known trade-offs

1. **Preview is same-origin by design.** Screenshots use `html2canvas` against the iframe document, which requires same-origin access. A malicious uploaded project could therefore attempt to interact with the app origin in your browser. Do not preview untrusted projects on a shared multi-user deployment; use a dedicated instance, and consider disabling the preview route if that risk is unacceptable.
2. **Builds run on the server.** This is intentional: a real APK cannot be produced without a real toolchain. Run CodeDoctor AI on a machine or container dedicated to builds, limit its network access, and do not co-locate unrelated secrets.
3. **SQLite is single-node.** It is appropriate for a personal or team instance. Use backups of `CODEDOCTOR_DATA_DIR`.

## Deployment checklist

- [ ] Set a long random `CODEDOCTOR_SECRET`.
- [ ] Set `CODEDOCTOR_API_TOKEN` if the instance is reachable by others.
- [ ] Restrict `CODEDOCTOR_CORS_ORIGINS` to your real frontend origin.
- [ ] Terminate TLS in front of the app and set `--proxy-headers`.
- [ ] Run as a non-root user (the provided image does).
- [ ] Mount a persistent volume at `/data` and back it up.
- [ ] Keep the Android SDK, Gradle, JDK and Python dependencies patched.
- [ ] Isolate the build host; do not mount host secrets into it.
- [ ] Rotate AI keys and the server secret if a leak is suspected.

## Supported versions

Security fixes are applied to the latest `main` branch. There are no long-term support branches at this time.
