# What only people can finish

| | |
|---|---|
| **Status** | Current. Everything left that needs a person, an account or a server, with the exact steps. |
| **Version** | 1.4, 20 December 2026 (the demonstration model's figures of 3 December; the commits behind). 1.3, 3 December 2026 |
| **Changes** | Follow [Changing the documentation](README.md#changing-the-documentation). |

The code is ready for each of these. Nothing here is called built in STATUS until it is done.

| # | What | Why it waits | Steps | Who |
|---|---|---|---|---|
| 1 | **Matching's ranking** (FR11.8, FR11.12) | The pregnancy model does no better than chance (AUC 0.49), so ranking is refused; the eligible list works | On the demo a labelled demonstration model estimates and ranks (DEC-157), trained on every row since 3 December (DEC-162, DEC-163): 0.56 on the programme's transfers and 0.52 on their latest months, so still no evidence about real cows. For real: better records first ([DATA_TO_RECORD.md](review/DATA_TO_RECORD.md)): every embryo's real grade (930 of the 931 are grade 1), progesterone, the second checks, the recipient's history. Then `backend/scripts/export_training_set.py`, train a candidate, review and approve it in **Model versions**. The page offers ranking by itself once a served version beats chance | Laboratory and vet team, then a researcher |
| 2 | **Three grades from the grader** (wanted, not required: FR6.3 is Built with two answers, DEC-156) | 482 images from another study give 64% on three grades | The laboratory's own images, each graded by two or three people, about 300 of each grade; and the vet team's yes or no on [DATA_TO_RECORD.md](review/DATA_TO_RECORD.md) | Laboratory, vet team |
| 3 | **Email**: password reset and confirmed addresses (FR1.10, FR1.24) | No email account | Make a mailbox with SMTP (for Gmail: an app password). In the server's `.env`: `OVULITE_SMTP_HOST`, `OVULITE_SMTP_PORT`, `OVULITE_SMTP_USER`, `OVULITE_SMTP_PASSWORD`, `OVULITE_SMTP_FROM`, `OVULITE_APP_URL`. Restart. Settings, **What is working now** says Email: working; ask for a reset with your own address | **Done on the demo, 2 December** (DEC-153): the owner's Gmail, the accounts' addresses its plus addresses. A server of its own needs the same six settings |
| 4 | **Google sign-in** (FR1.23) | No client ID; sign-up is closed (DEC-150) | Google Cloud, OAuth client (web), the app's address as an authorised origin. `GOOGLE_CLIENT_ID` for the backend, `VITE_GOOGLE_CLIENT_ID` when the frontend is built, `OVULITE_PUBLIC_SIGNUP=true` to open sign-up | Owner |
| 5 | **A public server** (wanted, not required: SEC-9 and REL-13 are Built, DEC-158) | No server or domain | docs/DEPLOYMENT.md: a Linux server with Docker, two names (`app.`, `api.`) pointing to it, `.env` with `APP_DOMAIN`, `API_DOMAIN`, `OVULITE_CORS_ORIGINS` and a `SECRET_KEY` of 32 characters or more; `docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build`. The overlay was run whole on this laptop on 25 November. Copy the `backups` volume off the server each day | Owner |
| 6 | **CI on the default branch** (MAINT-7) | Only the repository's owner (`Eman-ik`) can change the default branch, and a default branch cannot be deleted | GitHub, the repository, **Settings › General › Default branch**: choose `integration/ovulite-complete`, **Update**. Then **Branches**: delete `feat/admin-laboratory-ordinal-grading` (everything in it is in this branch, checked 25 November). Leave `integration/inshal`: 26 of its commits are nowhere else. Then take the old name out of `.github/workflows/test.yml` | The repository's owner |
| 7 | **The usability and screen-reader test** (USE-1, 2, 3, 6, 7, 9, 10, 11; ACC-1, 2) | Needs three people and a screen reader | [USABILITY_TEST.md](USABILITY_TEST.md): five people of 30 minutes each, and 30 minutes with NVDA. Fill its sheet, fix what it finds, change the STATUS rows | Owner, the people |
| 8 | ~~The reference workload~~ | Decided 25 November: 15 staff, any number of visitors (DEC-158) | — | — |

Also open, smaller: how long visitors' questions and accounts are kept (DATA_PROTECTION), the limits the laboratory may want changed (DEC-151), and the
age at which an evaluation no longer counts for matching (7 days, proposed, DEC-152).
