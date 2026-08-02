# Dataset Schema Analysis

## Scope

This repo is a starter for the HackerRank Orchestrate challenge "Message Notification Router". The code entrypoints are currently empty, so the real substance is in `dataset/`.

The goal is to route each incoming WhatsApp message into one of three actions:

- `notify`
- `digest`
- `mute`

The output file must contain:

- `message_id`
- `action`
- `message_type`
- `reason`
- `confidence`
- `evidence_message_ids`

## Repository State

- `code/main.py` is empty.
- `code/evaluation/main.py` is empty.
- The challenge therefore depends entirely on the dataset and the final prediction logic you add.

## High-Level Data Model

The dataset describes a personalized notification system with five main layers:

1. Incoming messages to score.
2. User behavior and notification preferences.
3. Group metadata and per-user group membership signals.
4. Business sender metadata and user-business history.
5. Historical messages, reactions, and media files for retrieval and evidence.

The tables are strongly linked by `user_id`, `group_id`, `business_id`, `sender_user_id`, `message_id`, and media IDs.

## File-by-File Schema Notes

| File | Main role | Key columns | Inferred types | Notes |
|---|---|---|---|---|
| `messages.csv` | Target set to predict | `message_id`, `user_id`, `conversation_type`, `group_id`, `business_id`, `sender_user_id`, `created_at`, `message_text`, `media_type`, `media_id`, `forwarded_count` | IDs, categorical, datetime, text, integer | This is the only file requiring predictions. It mixes personal, group, and business messages. |
| `sample_messages.csv` | Solved examples | Same input columns plus output columns | Mixed | Best reference for label style, `reason` tone, and confidence calibration. |
| `users.csv` | User notification profile | `user_id`, `do_not_disturb_window`, `messages_opened_30d`, `messages_replied_30d`, `notifications_dismissed_30d`, `messages_reported_30d` | ID, time window string, integers | Captures user-level responsiveness and tolerance for interruptions. |
| `groups.csv` | Group-level metadata | `group_id`, `group_name`, `group_type`, `member_count`, `admin_count`, `created_at`, `messages_30d` | ID, categorical, integer, date | Useful for distinguishing family, society, school, coworker, marketplace, and other group contexts. |
| `group_members.csv` | User-group relationship table | `group_id`, `user_id`, `role`, `joined_at`, `messages_sent_30d`, `messages_read_30d`, `replies_sent_30d`, `notifications_dismissed_30d`, `group_muted_by_user` | Composite key, role, date, integers, binary flag | This is one of the strongest personalization tables. It shows how each user behaves inside each group. |
| `business_accounts.csv` | Business sender metadata | `business_id`, `display_name`, `brand_name`, `category`, `verified`, `official_domain`, `domain_used_by_sender`, `account_age_days`, `messages_sent_30d`, `user_reports_30d`, `domain_used_by_sender_age_days` | IDs, categorical, binary, integer | Lets you separate trusted verified senders from suspicious lookalikes and spoofed domains. |
| `user_business_history.csv` | User-business relationship history | `user_id`, `business_id`, `why_user_knows_account`, `last_activity_at`, `allows_promotions`, `promotions_opted_out_at`, `activity_count_180d`, `messages_opened_30d`, `messages_dismissed_30d`, `messages_replied_30d`, `last_reply_at` | Composite key, datetime, categorical, integers, binary-like | Critical for deciding whether a promotional or transactional message is relevant for a given user. |
| `message_history.csv` | Historical messages for retrieval | `message_id`, `user_id`, `conversation_type`, `group_id`, `business_id`, `sender_user_id`, `created_at`, `message_text`, `media_type`, `media_id`, `forwarded_count` | Same structure as `messages.csv` | This is the main retrieval source for evidence selection and pattern matching. |
| `message_events.csv` | User reaction history | `user_id`, `message_id`, `message_opened`, `message_replied`, `reaction_time_minutes`, `notification_dismissed`, `muted_after_message`, `message_reported` | Composite key, binary flags, numeric latency | Provides the behavioral label attached to historical messages. Very useful for learning what the user considered important, annoying, or risky. |
| `images.csv` | Image media lookup | `image_id`, `file_path` | ID, path | Used when `media_type = image`. The file itself must be inspected for OCR / poster / screenshot content. |
| `voice_notes.csv` | Voice note media lookup | `voice_note_id`, `file_path` | ID, path | Used when `media_type = voice`. The audio file itself must be inspected for ASR/transcription content. |
| `daily_notification_summary.csv` | Daily load pressure | `user_id`, `date`, `notifications_sent`, `notifications_dismissed` | ID, date, integers | Useful for notification fatigue and overload signals. |
| `output.csv` | Submission template | Same output schema as required | Mixed | Must contain one row per `message_id` in `messages.csv`. |

## Detailed Table Observations

### `messages.csv`

Observed value patterns:

- `conversation_type` takes at least `personal`, `group`, and `business`.
- `media_type` can be empty, `image`, or `voice`.
- `forwarded_count` is numeric and often `0`, but higher values appear for chain-like or broadcast-style content.
- `message_text` may be a full paragraph, a short prompt, or empty for voice-note rows.
- `created_at` is timestamped to the minute, which is useful for quiet hours and urgency.

Interpretation:

- Personal messages often include direct asks, pickup coordination, or scam/social engineering attempts.
- Group messages span family, society, school, coworker, marketplace, and community contexts.
- Business messages include legitimate service updates, promotions, payment reminders, and phishing-like lookalikes.

### `sample_messages.csv`

This file shows the expected output tone:

- `notify` is used for urgent, event, personal, or important business updates.
- `reason` is short, human-readable, and explains why the message should interrupt now or be deferred.
- `evidence_message_ids` points to one or more historical messages, usually semicolon-separated when there is more than one useful reference.

### `users.csv`

Observed columns define per-user notification tolerance:

- `do_not_disturb_window` is a local time range string such as `22:00-07:00`.
- `messages_opened_30d` and `messages_replied_30d` measure engagement.
- `notifications_dismissed_30d` and `messages_reported_30d` measure annoyance or safety sensitivity.

Interpretation:

- Higher open and reply counts suggest a user who tolerates or values notifications.
- Higher dismiss and report counts suggest a user who should receive more aggressive digesting or muting.

### `groups.csv`

Observed `group_type` values include family, society, school_group, coworker, marketplace, friends, alumni, extended_family, college_faculty, tech_community, safety, finance_help, real_estate, and more.

Interpretation:

- `member_count`, `admin_count`, and `messages_30d` help estimate group importance and noise level.
- Society and school groups often carry time-sensitive operational updates.
- Marketplace and forwarded-heavy groups often skew toward promotions or spam-like content.

### `group_members.csv`

This is a high-signal personalization table.

Useful fields:

- `role` identifies admins versus ordinary members.
- `messages_sent_30d`, `messages_read_30d`, and `replies_sent_30d` show engagement in the group.
- `notifications_dismissed_30d` shows how often the user ignores that group.
- `group_muted_by_user` is a direct mute indicator.

Interpretation:

- Admin messages in active utility groups deserve more weight.
- A muted group with low reply history should default toward digest or mute unless there is direct urgency.

### `business_accounts.csv`

Useful business signals:

- `verified` is a major trust feature.
- `official_domain` versus `domain_used_by_sender` exposes spoofing or lookalike risk.
- `account_age_days` and `domain_used_by_sender_age_days` suggest legitimacy versus fresh phishing infrastructure.
- `user_reports_30d` is a direct abuse signal.

Interpretation:

- Verified accounts with matching official domains are usually safer.
- Low-verified or unverified accounts with mismatched domains should be treated as risky, especially when they ask for OTPs, PINs, links, or urgent action.

### `user_business_history.csv`

This table is the main relevance bridge between a business sender and a recipient.

Useful fields:

- `why_user_knows_account` gives a semantic reason for the relationship.
- `last_activity_at` and `last_reply_at` show recency.
- `allows_promotions` and `promotions_opted_out_at` tell you whether promotional messages should be welcomed or suppressed.
- `activity_count_180d`, `messages_opened_30d`, `messages_dismissed_30d`, and `messages_replied_30d` quantify the relationship strength.

Interpretation:

- Transactional businesses tied to recent activity should lean toward `notify` or `digest` depending on urgency.
- Promotional senders with opt-out history should lean toward `mute` or `digest`.

### `message_history.csv`

This mirrors `messages.csv` and is the retrieval pool for evidence.

Useful usage:

- Find repeated templates, repeated scam phrasings, repeated utility updates, and repeated group notices.
- Match on sender, group, business, and message semantics to support the `reason` and `evidence_message_ids` fields.

### `message_events.csv`

This is the behavioral label layer for historical messages.

Useful signals:

- `message_opened = 1` means the user saw it.
- `message_replied = 1` means the user considered it important enough to answer.
- `reaction_time_minutes` shows urgency or delay.
- `notification_dismissed = 1`, `muted_after_message = 1`, and `message_reported = 1` are negative feedback signals.

Interpretation:

- Messages that were opened quickly and replied to are strong candidates for future `notify` examples.
- Messages that were dismissed, muted, or reported are strong candidates for `digest` or `mute`, depending on risk.

### `images.csv`

- Maps `image_id` to a file path under `dataset/media/images/`.
- Image messages should be treated as multimodal; the image itself may contain posters, flyers, screenshots, QR codes, or scam visuals.

### `voice_notes.csv`

- Maps `voice_note_id` to a file path under `dataset/media/audio/`.
- Voice-note messages need transcription or speech understanding before routing.

### `daily_notification_summary.csv`

This file helps model notification fatigue.

Useful usage:

- Compare a message against the user's recent notification volume.
- Down-rank low-importance messages when the user is already overloaded.

### `output.csv`

The submission template is blank and must be filled with one prediction per incoming message.

The required output semantics are:

- `notify`: interrupt now
- `digest`: useful but can wait
- `mute`: low-value, repetitive, unwanted, suspicious, or unsafe

## Relationship and Join Graph

Primary join keys:

- `messages.user_id -> users.user_id`
- `messages.group_id -> groups.group_id`
- `messages.group_id + messages.user_id -> group_members.group_id + group_members.user_id`
- `messages.business_id -> business_accounts.business_id`
- `messages.user_id + messages.business_id -> user_business_history.user_id + user_business_history.business_id`
- `messages.message_id -> message_history.message_id` for historical retrieval
- `messages.message_id -> message_events.message_id` for reaction history
- `messages.media_id -> images.image_id` when `media_type = image`
- `messages.media_id -> voice_notes.voice_note_id` when `media_type = voice`
- `daily_notification_summary.user_id -> users.user_id`

Conceptual join graph:

```mermaid
graph TD
  M[messages.csv] --> U[users.csv]
  M --> G[groups.csv]
  M --> GM[group_members.csv]
  M --> BA[business_accounts.csv]
  M --> UB[user_business_history.csv]
  M --> MH[message_history.csv]
  MH --> ME[message_events.csv]
  M --> IMG[images.csv]
  M --> VN[voice_notes.csv]
  U --> DNS[daily_notification_summary.csv]
```

## Value Patterns and Practical Distributions

Based on the visible rows, the dataset is not flat. It has a few clear skews:

- Group tables are dominated by operational, high-volume spaces like society, school, coworker, marketplace, and family chats.
- Business tables include both trusted verified senders and suspicious lookalike or unverified desks.
- History tables contain many repeated templates and recurring operational notices, which makes retrieval very valuable.
- Reaction data has strong binary outcomes, with open/reply versus dismiss/mute/report providing a clean behavioral contrast.
- `forwarded_count` is especially useful because forwards often correlate with spam, rumors, or low-trust viral content.

## What This Means for Modeling

The best first-pass router should combine:

1. Rule-based safety detection for scams, OTP requests, suspicious links, and spoofed businesses.
2. Personalization using user, group, and business history.
3. Retrieval over historical messages and reaction events.
4. Media understanding for image posters and voice notes.
5. Confidence calibration that is higher for obvious cases and lower for ambiguous cases.

## Recommended Feature Buckets

- User tolerance: opens, replies, dismissals, reports, do-not-disturb window.
- Group importance: group type, admin role, mute state, activity volume.
- Business trust: verification, domain match, account age, reports, user relationship strength.
- Message urgency: direct mention, deadlines, same-day updates, payment/booking status, forwarded count.
- Safety risk: OTP/PIN requests, suspicious domains, payment links, QR codes, urgent verification language.
- Media cues: OCR from image posters/screenshots, ASR from voice notes.

## Bottom Line

This is a personalized multimodal routing problem, not a generic spam filter. The strongest signals come from relationships and history, then from sender trust, then from the actual message content and media.

The next logical implementation step is to build a deterministic scoring pipeline that:

- classifies message intent,
- retrieves matching historical evidence,
- applies user- and sender-specific adjustments,
- and writes `output.csv` in the required format.

## EDA Results On The Real CSVs

This section summarizes the actual dataset after scanning the CSV files in `dataset/`.

### Table Sizes

| File | Rows | Columns |
|---|---:|---:|
| `messages.csv` | 110 | 11 |
| `sample_messages.csv` | 30 | 16 |
| `users.csv` | 54 | 6 |
| `groups.csv` | 23 | 7 |
| `group_members.csv` | 401 | 9 |
| `business_accounts.csv` | 110 | 11 |
| `user_business_history.csv` | 106 | 11 |
| `message_history.csv` | 412 | 11 |
| `message_events.csv` | 412 | 8 |
| `images.csv` | 20 | 2 |
| `voice_notes.csv` | 13 | 2 |
| `daily_notification_summary.csv` | 756 | 4 |
| `output.csv` | 110 | 6 |

### Key Distributions

#### `messages.csv`

- `conversation_type`
  - `group`: 63 rows, 57.3%
  - `business`: 30 rows, 27.3%
  - `personal`: 17 rows, 15.5%
- `media_type`
  - `image`: 15 rows, 65.2% of media-bearing rows
  - `voice`: 8 rows, 34.8% of media-bearing rows

Note: `media_type` is present on 23 rows total; the remaining 87 are text-only.

#### `groups.csv`

`group_type` is highly fragmented, which is useful because group semantics matter:

- `society`: 3 rows, 13.0%
- `family`: 2 rows, 8.7%
- 18 other group types appear once each, including `school_group`, `coworker`, `marketplace`, `friends`, `alumni`, `extended_family`, `college_faculty`, `tech_community`, `local_food`, `book_club`, `dance_class`, `caregiving`, `sports`, `finance_help`, `safety`, `investment_tips`, `real_estate`, and `college_students`.

#### `business_accounts.csv`

The business catalog is dominated by transactional senders:

- `bank`: 18 rows, 16.4%
- `telecom`: 9 rows, 8.2%
- `payments`: 9 rows, 8.2%
- `food_delivery`: 9 rows, 8.2%
- `travel`: 6 rows, 5.5%
- `fintech`: 5 rows, 4.5%
- `healthcare`: 4 rows, 3.6%
- `ecommerce`: 4 rows, 3.6%
- `fashion`: 3 rows, 2.7%
- `quick_commerce`: 3 rows, 2.7%
- Many smaller categories appear once or twice, including `ride_booking`, `logistics`, `airline`, `credit_card`, `retail`, `events`, `grocery`, `education`, `real_estate`, `utilities`, `cinema`, `cloud_security`, `fitness_wellness`, `finance`, `restaurant_dining`, `security`, and `cashback_rewards`.

#### Trust / Behavior Signals

- `business_accounts.verified`: 84 verified rows, 76.4%; 26 unverified rows, 23.6%.
- `group_members.role`: 357 `member` rows, 89.0%; 44 `admin` rows, 11.0%.
- `group_members.group_muted_by_user`: 33 muted rows, 8.2%.
- `user_business_history.allows_promotions`: 18 allowed, 17.0%; 88 disallowed, 83.0%.
- `message_events.message_opened`: 278 opened, 134 not opened.
- `message_events.message_replied`: 153 replied, 259 not replied.
- `message_events.notification_dismissed`: 134 dismissed, 278 not dismissed.

### Data Quality Check

Most missing values are structurally expected, not random corruption.

- `messages.csv`
  - `group_id`: 47 missing, expected for personal/business messages.
  - `business_id`: 80 missing, expected for personal/group messages.
  - `sender_user_id`: 30 missing, expected for business messages.
  - `message_text`: 8 missing, mainly voice-note rows.
  - `media_type` / `media_id`: 87 missing, because most messages are text-only.
- `sample_messages.csv`
  - Missing values follow the same structural pattern as `messages.csv`.
- `business_accounts.csv`
  - `official_domain`: 5 missing.
  - `domain_used_by_sender`: 1 missing.
- `user_business_history.csv`
  - `promotions_opted_out_at`: 92 missing, which is normal for users who never opted out.
  - `last_reply_at`: 42 missing, which is normal for inactive relationships.
- `message_events.csv`
  - `reaction_time_minutes`: 134 missing, which aligns with rows that were not opened or had no measurable reaction latency.

Interpretation:

- The dataset is internally consistent.
- Missingness is mostly conditional on conversation type or user behavior, so it should be modeled as signal rather than blindly imputed.

### Cardinalities And Join Keys

Observed unique counts show where the joins are dense and where the model can personalize:

- `messages.user_id`: 32 unique users in the target set.
- `messages.group_id`: 17 unique group targets.
- `messages.business_id`: 22 unique business targets.
- `messages.sender_user_id`: 13 unique individual senders.
- `message_history.message_id`: 412 unique historical messages.
- `group_members.group_id + user_id`: 401 unique membership pairs.
- `user_business_history.user_id + business_id`: 106 unique relationship pairs.
- `message_events.user_id + message_id`: 412 unique reaction rows, exactly aligned with `message_history` by message ID.

This makes `message_history.csv` and `message_events.csv` especially valuable for retrieval-based evidence selection.

### Representative Examples

#### Incoming messages

- `msg_023`: verified business message from `business_002` about a card/payment update.
- `msg_091`: personal message asking for a 6-digit login code, which is a strong scam / social-engineering pattern.
- `msg_090`: personal coordination message about a package mix-up, low urgency.
- `msg_048`: group message asking users to scan a QR code and pay immediately, high-risk scam-like content.
- `msg_040`: forwarded family-group chain message with a blessing / virality pattern.
- `msg_005`: group message about holding a blue denim jacket for pickup, a practical personal coordination case.

#### Groups

- `group_001`: Mehra Family, a small family chat.
- `group_002`: Green Acres Society Notices, a high-volume society channel.
- `group_003`: International School Parents Group, a school operational channel.

#### Businesses

- `business_001`: Amazon India, verified ecommerce delivery sender.
- `business_051`: Bank of America, verified bank sender.
- `business_011`: Myntra, verified fashion sender.
- `business_061`: Grab, verified ride-booking sender.

#### Historical messages

- `message_0107`: delivery failure message asking for a reattempt fee and OTP, clearly risky.
- `message_0029`: society maintenance reminder, operational and time-bound.
- `message_0231`: personal pickup message about a kurta set, low-risk coordination.
- `message_0080`: chain-style positivity / forward message with high forwarded count.

### Practical Takeaways

- Group chats are the largest share of the target set, so group-specific importance and mute history will matter a lot.
- Business traffic is mostly transactional, but the long tail contains spoofed or risky senders, so domain trust matters.
- Media-bearing messages are a minority, but they are likely high-value because image posters and voice notes often encode urgency, event details, or scams.
- Historical reactions give a clean supervision signal for likely `notify` versus `digest` versus `mute` decisions.

### Next Modeling Implication

The strongest baseline should combine:

1. conversation-type rules,
2. user fatigue / DND awareness,
3. group membership and mute history,
4. business trust and user-business recency,
5. retrieval from `message_history.csv` plus `message_events.csv`,
6. OCR / ASR for image and voice messages.