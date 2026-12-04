# PrepCompass notifications and preparation progress

## Implemented

- Per-account notification preferences with exam filters, deadline reminder offsets, digest preferences, quiet hours and an external-delivery pause switch.
- Persistent in-app inbox with read/unread state.
- Deduplication by user and event key.
- Durable delivery queue with attempts, retry backoff, delivery timestamps and last-error details.
- Background worker polls the delivery queue independently of content acquisition.
- Approved official examination notices create in-app alerts for students targeting that exam.
- Approved official application, fee and examination dates create reminders at the configured 30/14/7/3/1-day offsets.
- Logging a study session that reaches the configured daily study-hour goal creates a progress notification.
- Daily summaries report actual versus planned minutes and the subjects studied.
- Weekly reports include available mock/PYQ accuracy, topic mastery and due-revision signals, with optional recommendations from the configured free/local AI provider.
- Weekly preparation report compares logged minutes with the configured weekly target and lists the three most-studied subjects.
- Month-end reports compare monthly logged minutes with the target derived from selected study days and show the five most-studied subjects.
- Newly generated exam-specific current-affairs editions create an in-app notification.
- External email delivery is available through SMTP when server credentials are configured and the user opts in.
- Non-urgent external messages respect the account's configured quiet hours. Urgent notices bypass quiet hours.

## Important limitations

- SMS is implemented behind Twilio configuration: students can request an OTP, verify an E.164 phone number, explicitly consent, enable delivery and withdraw consent. Withdrawal disables the channel and cancels queued messages. Real delivery still requires Twilio credentials and a live send test.
- WhatsApp delivery is implemented behind Meta Cloud API configuration and approved templates. Phone verification and explicit WhatsApp consent are enforced; consent can be withdrawn. Meta Business onboarding and a live template send test remain required.
- Browser push is implemented with service-worker notifications, per-browser subscriptions, VAPID delivery and authenticated subscribe/unsubscribe endpoints. A matching VAPID key pair and HTTPS deployment are required for a live send test. Native Android/iOS push still requires FCM/APNs integration.
- Daily and monthly reports are deterministic. Weekly reports enrich study-time data with available mock/PYQ topic accuracy, mastery and revision-due signals, then optionally request recommendations from the configured free/local AI provider. If no provider is available, the report falls back to factual metrics.
- Quiet hours currently use the configured PrepCompass timezone (default Asia/Kolkata). Per-device timezone preferences are not yet available.
- SMS/WhatsApp require live provider credentials, successful phone verification, explicit channel consent and (for WhatsApp) an approved template. Browser push requires a matching VAPID key pair and HTTPS; code-level support does not mean a real provider send has been verified.

## Local configuration

1. Copy `backend/.env.example` to `backend/.env` if it does not already exist.
2. Set `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD` and `SMTP_FROM` to a test/transactional SMTP account.
3. Generate `NOTIFICATION_OTP_SECRET` with `python -c "import secrets; print(secrets.token_urlsafe(48))"`.
4. Configure Twilio (`TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_FROM`) for OTP and SMS. Configure Meta WhatsApp Cloud API credentials and an approved template with two body parameters (title and body) for WhatsApp.
5. For browser push, generate a VAPID key pair (for example, with the `web-push` CLI) and configure `VAPID_PUBLIC_KEY`, `VAPID_PRIVATE_KEY` and `VAPID_SUBJECT`.
6. Restart the API, frontend and worker with `docker compose up -d --build api frontend current-affairs-worker`.
7. In PrepCompass open **Settings → Notifications & reminders**, verify your phone before opting into SMS/WhatsApp, enable browser push on each browser, select target exams and reminder offsets, then save.
8. Open **Notification inbox** to see in-app events and per-channel delivery status. The delivery worker records successful sends and failures in `notification_deliveries`.

Do not commit real credentials. Use a dedicated SMTP test mailbox until delivery and unsubscribe/consent policies are reviewed for production.

## API

- `GET /api/notifications`
- `POST /api/notifications/{id}/read`
- `GET /api/notifications/preferences`
- `PUT /api/notifications/preferences`
- `GET /api/notifications/contact`
- `PUT /api/notifications/contact/consent`
- `GET /api/notifications/push/public-key`
- `POST /api/notifications/push/subscribe`
- `POST /api/notifications/push/unsubscribe`
- `POST /api/notifications/contact/request-verification`
- `POST /api/notifications/contact/verify`
- `GET /api/notifications/push/public-key`
- `POST /api/notifications/push/subscribe`
- `POST /api/notifications/push/unsubscribe`

All endpoints require an authenticated PrepCompass session.
