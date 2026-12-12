# API reference

Base URL: `/api`. If `CODEDOCTOR_API_TOKEN` is set, every route except `/api/health` requires:

```
Authorization: Bearer <token>
```

Interactive docs are available at `/docs` (OpenAPI at `/openapi.json`).

## System

| Method | Path | Description |
| --- | --- | --- |
| GET | `/health` | Liveness probe. |
| GET | `/meta` | Version, language list, build types, toolchain snapshot, limits, AI readiness. |
| GET | `/stats` | Project/scan/build/conversion counters, severity totals, recent projects. |
| GET | `/history?project_id=` | Restore points, builds, conversions and screenshots. |
| GET | `/languages` | Detected languages with Monaco modes. |
| GET | `/conversions/matrix` | Deterministic and AI-recommended conversion pairs. |

## Projects

| Method | Path | Description |
| --- | --- | --- |
| GET | `/projects` | List projects. |
| POST | `/projects` | Create a project with optional inline files. |
| POST | `/projects/import` | Upload a ZIP archive (`multipart/form-data`). |
| GET | `/projects/{id}` | Project metadata, file list and tree. |
| DELETE | `/projects/{id}` | Delete a project and its stored files. |
| POST | `/projects/{id}/upload` | Merge a ZIP into an existing project. |
| GET | `/projects/{id}/files` | File list and tree. |
| GET | `/projects/{id}/file/{path}` | Read a text file with detected language. |
| PUT | `/projects/{id}/file/{path}` | Write a file (creates a restore point). |
| POST | `/projects/{id}/files` | Create a file. |
| DELETE | `/projects/{id}/file/{path}` | Delete a file. |
| GET | `/projects/{id}/download` | Download the project as a ZIP. |
| GET | `/projects/{id}/raw/{path}` | Serve an asset for the preview iframe. |
| GET | `/projects/{id}/versions` | List restore points. |
| POST | `/projects/{id}/versions/{version}/restore` | Restore a snapshot. |

## Analysis

| Method | Path | Description |
| --- | --- | --- |
| POST | `/scan/inline` | Analyze a code snippet (`filename`, `content`, optional `store`). |
| POST | `/projects/{id}/scan` | Analyze every supported file and persist the issues. |
| GET | `/projects/{id}/issues?severity=&status=` | List stored issues with counts. |
| GET | `/issues/{id}` | Read one issue. |
| POST | `/issues/{id}/fix` | Generate a fix (`mode: deterministic | ai`, optional instruction). |
| POST | `/issues/{id}/accept` | Apply a proposed fix after re-analysis; creates a restore point. |
| POST | `/projects/{id}/autofix/preview` | Build verified fixes per file without writing. |
| POST | `/projects/{id}/autofix/apply` | Apply accepted per-file proposals. |

## Conversion

| Method | Path | Description |
| --- | --- | --- |
| POST | `/convert` | Convert `filename`/`code` to `target`; falls back to AI when configured. |
| GET | `/conversions?project_id=` | Conversion history. |
| GET | `/conversions/{id}` | Stored conversion with notes and limitations. |

## AI settings

| Method | Path | Description |
| --- | --- | --- |
| GET | `/settings/ai` | Provider, base URL, model, masked key, presets, readiness. |
| POST | `/settings/ai` | Save provider config; the key is encrypted at rest. |
| DELETE | `/settings/ai` | Clear the provider and key. |
| POST | `/settings/ai/test` | Verify the endpoint and list models. |
| POST | `/ai/fix` | Direct file-level AI correction with diff and verification. |

## Preview and screenshots

| Method | Path | Description |
| --- | --- | --- |
| GET | `/projects/{id}/preview?theme=` | JSON with the injected HTML, entry point and warnings. |
| GET | `/projects/{id}/preview/html?theme=` | The same document served as HTML for the iframe. |
| POST | `/projects/{id}/screenshots` | Upload a PNG/JPEG screenshot (`file`, optional `label`). |
| GET | `/projects/{id}/screenshots` | List screenshots. |
| GET | `/screenshots/{id}/file` | Download a screenshot. |

## Builds

| Method | Path | Description |
| --- | --- | --- |
| GET | `/builds/toolchain` | Java/Gradle/SDK/Flutter discovery and build types. |
| POST | `/projects/{id}/builds` | Queue a build (`build_type`, `release`). Returns `202`. |
| GET | `/projects/{id}/builds` | Builds for a project. |
| GET | `/builds?limit=` | Recent builds. |
| GET | `/builds/{id}` | Build status, progress, error, artifact metadata. |
| GET | `/builds/{id}/logs` | Full build log. |
| GET | `/builds/{id}/apk` | Download the APK (404 when the build produced none). |
| WS | `/ws/builds/{id}` | Stream log chunks and status updates. |
