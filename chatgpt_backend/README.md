# WP-HW3 ChatGPT-like Backend

A complete Django + Django REST Framework backend for the Web Programming HW3 assignment. It implements a ChatGPT-like service with JWT authentication, projects, conversations, messages, file attachments, AI models, custom assistants, subscription plans, account linking/switching, user isolation, DRF throttling, tests, and Swagger/OpenAPI documentation.

## Tech stack

- Django
- Django REST Framework
- djangorestframework-simplejwt
- drf-spectacular
- SQLite

## Quick start

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_data
python manage.py createsuperuser
python manage.py test
python manage.py runserver
```

Swagger UI:

```text
http://127.0.0.1:8000/api/docs/
```

OpenAPI schema:

```text
http://127.0.0.1:8000/api/schema/
```

## Default seed data

Run this command after migrations:

```bash
python manage.py seed_data
```

It creates:

- AI models: `GPT-3.5`, `GPT-4`, `Claude-3`
- Plans: `Free`, `Premium Monthly`
- Public assistants: `General Assistant`, `Translator`, `Coding Helper`

## Main endpoints

### Auth

| Method | URL | Description |
|---|---|---|
| POST | `/api/auth/register/` | Register user and receive JWT tokens |
| POST | `/api/auth/login/` | Login using username/email + password |
| GET | `/api/auth/profile/` | View profile |
| PATCH | `/api/auth/profile/` | Edit profile |
| POST | `/api/auth/link-account/` | Link another account by its username/email and password |
| GET | `/api/auth/linked-accounts/` | List linked accounts |
| POST | `/api/auth/switch/` | Switch to linked account and receive new JWT tokens |

### Subscriptions

| Method | URL | Description |
|---|---|---|
| GET | `/api/subscription/status/` | Current plan and daily quota |
| GET | `/api/subscription/plans/` | Active subscription plans |
| POST | `/api/subscription/purchase/` | Mock purchase and upgrade/downgrade user |

### Core resources

| Method | URL | Description |
|---|---|---|
| GET/POST | `/api/projects/` | List/create projects |
| GET/PATCH/DELETE | `/api/projects/<project_id>/` | Read/update/delete project |
| GET | `/api/projects/<project_id>/conversations/` | List project conversations |
| GET/POST | `/api/conversations/` | List/create conversations |
| GET/PATCH/DELETE | `/api/conversations/<conversation_id>/` | Read/update/soft-delete conversation |
| GET/POST | `/api/assistants/` | List/create assistants |
| GET/PATCH/DELETE | `/api/assistants/<assistant_id>/` | Read/update/delete assistant |
| GET | `/api/models/` | List active AI models |
| POST/PATCH/DELETE | `/api/models/` and `/api/models/<id>/` | Admin-only AI model write operations |

### Messages and files

| Method | URL | Description |
|---|---|---|
| GET | `/api/conversations/<conversation_id>/messages/` | Paginated conversation history |
| POST | `/api/conversations/<conversation_id>/messages/` | Send a user message and receive a mock assistant response |
| GET/PATCH/DELETE | `/api/messages/<message_id>/` | Read/edit/delete a user-authored message |
| GET | `/api/messages/<message_id>/attachments/` | List uploaded files for a message |

`POST /api/conversations/<conversation_id>/messages/` accepts JSON or `multipart/form-data`:

```json
{
  "content": "Explain RESTful API design."
}
```

Multipart upload fields:

- `content`: message text
- `file`: one uploaded file
- `files`: multiple uploaded files, if supported by the client

## Access control and validation rules

- Users can only view or mutate their own projects, conversations, messages, and private assistants.
- Public assistants are visible to all authenticated users, but normal users cannot edit them.
- Only staff/admin users can create, edit, or delete AI models.
- Normal users can only read active AI models.
- Free users cannot use premium models such as GPT-4.
- Conversation deletion is soft-delete: its status becomes `deleted`, and it disappears from normal lists.
- Project deletion marks its conversations as `deleted` before deleting the project.
- Cross-user references are rejected: a user cannot create a conversation under another user's project or use another user's private assistant.

## Subscription and throttling behavior

- Free users: 50 user messages per day.
- Premium users: unlimited mock messages and access to all active AI models.
- Daily quota enforcement is implemented as a DRF throttle class: `FreeUserDailyMessageThrottle`.

## Tests

The project contains more than 10 backend tests in `core/tests.py`. Run:

```bash
python manage.py test
```

The tests cover registration, login, profile editing, CRUD access isolation, admin-only model changes, custom assistant visibility, premium model validation, message creation, quota throttling, file uploads, account linking/switching, subscription purchase, soft-delete, and cross-reference validation.

## Example workflow

1. Register:

```bash
curl -X POST http://127.0.0.1:8000/api/auth/register/ \
  -H "Content-Type: application/json" \
  -d '{"username":"fatemeh","email":"fatemeh@example.com","password":"StrongPass123"}'
```

2. Use the returned access token:

```bash
export TOKEN="paste-access-token-here"
```

3. List models:

```bash
curl -H "Authorization: Bearer $TOKEN" http://127.0.0.1:8000/api/models/
```

4. Create a conversation:

```bash
curl -X POST http://127.0.0.1:8000/api/conversations/ \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"title":"First chat","ai_model":1}'
```

5. Send a message:

```bash
curl -X POST http://127.0.0.1:8000/api/conversations/1/messages/ \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"content":"Hello backend"}'
```


