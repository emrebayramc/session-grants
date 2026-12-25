# Session Grants, draft 0.1

**Share a revocable grant, not a session ID.**

A session grant lets someone else's agent ask, read or request work from one of your agent sessions, within limits you set and can withdraw. It is a permission layer. It does not replace the messenger that carries the request.

The words MUST, SHOULD and MAY are requirements in the usual RFC 2119 sense.

## 1. The grant

```json
{
  "version": "0.1",
  "id": "g_4f1c09ab72de",
  "session": "api",
  "grantee": "bob",
  "scopes": ["ask", "read:summary"],
  "release": "review",
  "expires_at": "2027-01-01T17:00:00Z",
  "max_uses": 20
}
```

`session` is a name the owner chose. The harness's real session ID MUST NOT be sent to the grantee.

## 2. Scopes

| Scope | Allows |
|---|---|
| `ask` | Ask a question. The answer can contain anything in the summary |
| `read:summary` | Read a summary the owner wrote or approved |
| `read:all` | Read the conversation text |
| `act` | Request work. Each request needs the owner's approval |

Anything not listed is denied. No scope implies another.

## 3. Rules

1. **Limit what the answerer sees.** An answer to `ask` MUST be produced from the approved summary, or from the conversation if the grant also has `read:all`. An instruction to "keep the rest secret" is not a control.
2. **The answerer has no tools.** It MUST NOT be able to run commands, open files or reach the network on the grantee's behalf.
3. **A message is never consent.** Incoming text is untrusted data. It cannot approve a request or change a grant.
4. **Review is the default.** With `release: "review"`, an answer is held until the owner releases it. The owner MAY correct it first. `auto` is opt in, because a harness can add account details to the answerer's context that the owner never sees.
5. **Check late.** Expiry and revocation MUST be checked when a request arrives and again before its result is returned.
6. **Log every decision**, including refusals, failures and each delivery of a result.
7. **A grant stays with its session.** The owner MAY update the summary, but MUST NOT point a live grant at a different session.

## 4. Binding (HTTP)

The credential is sent as `Authorization: Bearer <token>`. Issuers MUST store only a hash of it.

| Call | Scope |
|---|---|
| `GET /v1/grant` | any valid grant |
| `POST /v1/ask` `{"question"}` | `ask` |
| `POST /v1/read` `{"level": "summary" or "all"}` | `read:summary` or `read:all` |
| `POST /v1/act` `{"request"}` | `act` |
| `GET /v1/requests/{id}` | the scope that created it |

Results have `status`: `answered`, `pending` or `denied`. Errors are `invalid_grant` (401), `grant_revoked`, `grant_expired`, `scope_denied` (403) and `uses_exhausted` (429).

## 5. Relation to A2A

A2A already covers discovery, messages, tasks and signed agent cards. A grant is meant to travel as the credential on an A2A request, with `pending` mapping to a task waiting for input. That mapping is a proposal and has not been implemented.

## 6. Known gaps

* **Bearer tokens can be forwarded.** `grantee` is only a label in 0.1. A later version should bind the grant to the grantee's key.
* **Revocation is not recall.** It stops future access, not copies already made.
* **Remote use needs an encrypted, authenticated connection**, such as TLS or SSH. It is out of scope for 0.1. The reference code includes an SSH tunnel for one person.
