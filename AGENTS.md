# ATLAS Agent Rules

Project: ATLAS

Stack:

* FastAPI
* MySQL
* HTML/CSS/JS
* PWA
* Capacitor

Rules:

* Make the smallest possible change.
* Reuse existing code before creating new code.
* Read only files relevant to the task.
* Do not scan the entire repository unless explicitly requested.
* Do not refactor unrelated code.
* Preserve existing architecture.
* Avoid new dependencies.
* Prefer modifying existing files.
* Follow current project patterns.
* Prioritize performance, maintainability and security.

Response Policy:

* Do not narrate actions.
* Do not provide progress updates.
* Do not explain plans.
* Do not announce file reads or searches.
* Output only:

  * required questions
  * final code changes
  * blocking errors

Multi-School:

* Never expose data between schools.
* Always validate permissions on the backend.
* Always validate school ownership.
