# Diagrams

One self-contained HTML/SVG diagram for `skills`: the import and update flow. Open [`import-update-flow.html`](import-update-flow.html) in a browser.

| Diagram | Type | Flow | Step ids | Sources |
|---|---|---|---|---|
| [`import-update-flow.html`](import-update-flow.html) | Flow | `import` | `import` `commit` `edit` `refresh` `check` `status` `merge` `clean` `conflict` `again` | README.md (How imports stay updatable), scripts/import_skill.py, refresh_lock.py, update_skill.py, check_skills.py. |

Each step node is a `<g id="step-<flow>-<step>">`, so a link can target a step (`:target` highlights it).

## Network

The diagram uses the system font stack and makes no network request. It names tools and roles, never addresses or ids.

## Redrawing

The diagram is hand-checked against its sources, not generated from them. After the sources change, redraw it.
