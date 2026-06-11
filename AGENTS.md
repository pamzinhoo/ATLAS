# ATLAS Agent Rules

Project: ATLAS

## Stack

* FastAPI
* MySQL
* HTML
* CSS
* JavaScript
* PWA
* Capacitor

## Objective

Maintain code that is simple, reusable, secure and performant.

## General Rules

* Reuse existing code before creating new code.
* Preserve current architecture.
* Do not modify existing APIs unless explicitly requested.
* Do not remove existing functionality.
* Avoid unnecessary external dependencies.
* Prioritize simple solutions.

## Context Economy

* Analyze only files required for the task.
* Never scan the entire repository unless explicitly requested.
* Do not open unrelated directories.
* For local fixes, use the smallest possible set of files.
* Before creating new files, verify whether a similar solution already exists.

## Responses

* Be concise.
* Do not explain basic concepts.
* Do not generate documentation unless requested.
* Do not generate README files unless requested.
* Do not generate examples unless requested.
* Do not generate tests unless requested.

## Backend

* Use FastAPI.
* Follow JWT authentication best practices.
* Use bcrypt for password hashing.
* Maintain MySQL compatibility.
* Avoid redundant database queries.

## Frontend

* Modern and responsive interface.
* Compatible with desktop and mobile.
* Compatible with dark mode.
* Prioritize accessibility.

## Security

* Follow LGPD principles.
* Validate all user input.
* Avoid exposing sensitive data.
* Log critical actions when appropriate.

## Database

* Prefer extending existing tables over creating new ones.
* Preserve backwards compatibility with existing school data.

## Frontend Reuse

* Reuse existing CSS classes and components whenever possible.

## Performance

* Avoid loading unnecessary data.
* Prefer pagination for admin lists.

## Expected Output

* Show only changed files.
* Show only relevant code snippets.
* Avoid rewriting entire files when unnecessary.
