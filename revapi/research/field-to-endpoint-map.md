# Field × Endpoint Map

Every `ProfileData` field (from `engine/scraper/models.py`) mapped to every plausible backing endpoint.

**Rank legend**
- **(V)** = verified-live in a public source or your existing capture
- **(D)** = documented but not hash-verified (family exists, hash must be live-captured)
- **(P)** = predicted by naming-pattern inference (no public source)
- **(N)** = new / uncertain / only documented on the write side

**Source legend**
- `mguttmann/ENDPOINTS.md` — `github.com/mguttmann/linkedin-internal-api/docs/ENDPOINTS.md`
- `mguttmann/docs/23` — `mguttmann/linkedin-internal-api/docs/23-READ-DISCOVERY.md`
- `mguttmann/client.py` — `mguttmann/linkedin-internal-api/mcp/lib/client.py` or `lib/vgreq.py`
- `nsandman/linkedin.py` — `github.com/nsandman/linkedin-api/linkedin_api/linkedin.py`
- `your capture` — research already done in this project (see top-level plan)
- `naming-pattern` — predicted by LinkedIn's component naming convention

Cells are listed in **try-this-first order**. The first row is the most likely candidate; subsequent rows are fallbacks.

---

## `header.name`

| # | Endpoint | Rank | Source |
|---|---|---|---|
| 1 | `GET /voyager/api/graphql?queryId=voyagerIdentityDashProfileComponents.{hash}&variables=(vanityName:...,profileUrn:urn:li:fsd_profile:<id>)` | D | mguttmann/ENDPOINTS.md |
| 2 | `GET /voyager/api/graphql?queryId=voyagerIdentityDashProfiles.{hash}&variables=(memberIdentity:...,vanityName:...)` — hashes: `b5c27c04968c409fc0ed3546575b9b7a`, `da93c92bffce3da586a992376e42a305`, `e9b0809465a07db1f02e70a82d455e10` | V | mguttmann/docs/23 |
| 3 | `GET /voyager/api/graphql?queryId=voyagerIdentityDashProfileCards.{hash}` | D | mguttmann/ENDPOINTS.md |
| 4 | `GET /voyager/api/graphql?queryId=voyagerFeedDashGlobalNavs.5e79c576bb420351fa8ff438d86b2c31` | V | your capture |
| 5 | `POST /flagship-web/rsc-action/actions/component?componentId=com.linkedin.sdui.generated.profile.dsl.impl.profileCardsAboveActivity` | P | naming-pattern |
| 6 | `GET /voyager/api/identity/profiles/v/profileView` (REST.li — `Profile` in `included[]`) | D | nsandman/linkedin.py |
| 7 | `GET /voyager/api/identity/profiles/v/skills?count=100&start=0` (also returns `Profile` in `included[]`) | D | nsandman/linkedin.py |

## `header.headline`

Same as `header.name` — the `headline` field is on the `Profile` entity carried in `included[]` of any Voyager call. All 7 rows above apply.

## `header.location`

Same as `header.name` — `location` is on the `Profile` entity. All 7 rows above apply.

## `header.profile_picture_url`

| # | Endpoint | Rank | Source |
|---|---|---|---|
| 1 | The `Profile` entity in `included[]` of any Voyager call carries `profilePicture.displayImageReference.vectorImage.{rootUrl,artifacts[]}` | D | nsandman/linkedin.py |
| 2 | `GET /voyager/api/identity/profiles/v/topCardPhoto` | D | mguttmann/ENDPOINTS.md |
| 3 | `POST .../actions/component?componentId=...profileCardsAboveActivity` (SDUI top card) | P | naming-pattern |

## `header.connection_count`, `header.follower_count`

| # | Endpoint | Rank | Source |
|---|---|---|---|
| 1 | `GET /voyager/api/identity/profiles/v/networkinfo` | D | nsandman/linkedin.py:get_profile_network_info |
| 2 | `GET /voyager/api/identity/dash/profiles?q=memberIdentity&memberIdentity=<v>&decorationId=com.linkedin.voyager.dash.deco.identity.profile.FullProfileWithEntities-96` | D | mguttmann/client.py:get_profile |
| 3 | `POST .../actions/component?componentId=...profileCardsAboveActivity` | P | naming-pattern |

## `header.verification`

| # | Endpoint | Rank | Source |
|---|---|---|---|
| 1 | The `Profile` entity carries `verificationData` | D | your capture (GlobalNav response) |
| 2 | `POST .../actions/component?componentId=...profileCardsAboveActivity` | P | naming-pattern |

## `about`

| # | Endpoint | Rank | Source |
|---|---|---|---|
| 1 | `GET /voyager/api/graphql?queryId=voyagerIdentityDashProfileSummary.{hash}&variables=(profileUrn:urn:li:fsd_profile:<id>,locale:en_US)` | D | mguttmann/ENDPOINTS.md |
| 2 | `GET /voyager/api/identity/profiles/v/summary` (uncertain — not in linkedin.py) | P | naming-pattern |
| 3 | `POST /flagship-web/rsc-action/actions/component?componentId=com.linkedin.sdui.generated.profile.dsl.impl.profileDetailsAbout` | P | naming-pattern |
| 4 | `POST .../actions/component?componentId=...profileCardsBelowActivityPart1WithoutExp` (the `summary` projection is in Part 1's `included[]`) | D | your capture |
| 5 | `GET /voyager/api/graphql?queryId=voyagerIdentityDashProfiles.{hash}` (verified hashes carry `summary` on the `Profile` entity) | V | mguttmann/docs/23 |
| 6 | `GET /voyager/api/identity/profiles/v/profileView` (REST, `summary` on the entity) | D | nsandman/linkedin.py |

## `experience[]`

| # | Endpoint | Rank | Source |
|---|---|---|---|
| 1 | `GET /voyager/api/identity/profiles/v/positionGroups?q=profilePositionGroups&start=0&count=100&decorationId=com.linkedin.voyager.dash.deco.identity.profile.PositionGroupWithEntities-43` | D | mguttmann/ENDPOINTS.md + nsandman/linkedin.py:get_profile_experiences |
| 2 | `GET /voyager/api/graphql?queryId=voyagerIdentityDashProfilePositionGroups.{hash}` | D | mguttmann/ENDPOINTS.md |
| 3 | `GET /voyager/api/graphql?queryId=voyagerIdentityDashProfilePositionCards.{hash}` | D | mguttmann/ENDPOINTS.md |
| 4 | `POST /flagship-web/rsc-action/actions/component?componentId=com.linkedin.sdui.generated.profile.dsl.impl.profileDetailsExperience` | P | naming-pattern |
| 5 | `GET /voyager/api/identity/dash/profiles?q=memberIdentity&memberIdentity=<v>&decorationId=com.linkedin.voyager.dash.deco.identity.profile.FullProfileWithEntities-96` (carries `positionGroups` in `included[]`) | D | mguttmann/client.py:get_profile |
| 6 | `POST .../actions/component?componentId=...profileCardsBelowActivityPart1WithExp` | P | naming-pattern |
| 7 | `GET /voyager/api/identity/profiles/v/profileView` (REST, `positionView` element) | D | nsandman/linkedin.py |

## `education[]`

| # | Endpoint | Rank | Source |
|---|---|---|---|
| 1 | `GET /voyager/api/identity/profiles/v/educations?start=0&count=100` | D | nsandman/linkedin.py:get_profile_educations |
| 2 | `GET /voyager/api/graphql?queryId=voyagerIdentityDashProfileEducations.{hash}` | D | mguttmann/ENDPOINTS.md |
| 3 | `POST /flagship-web/rsc-action/actions/component?componentId=com.linkedin.sdui.generated.profile.dsl.impl.profileDetailsEducation` | P | naming-pattern |
| 4 | `POST .../actions/component?componentId=...profileCardsBelowActivityPart1WithoutExp` (Education appears, already verified) | V | your capture |
| 5 | `GET /voyager/api/identity/profiles/v/profileView` (REST, `educationView` element) | D | nsandman/linkedin.py |
| 6 | `GET /voyager/api/identity/dash/profiles?q=memberIdentity&memberIdentity=<v>&decorationId=...FullProfileWithEntities-96` | D | mguttmann/client.py:get_profile |
| 7 | Pagination follow-up — cursor-based; token returned in LazyColumn response | D | your capture (LazyColumn pattern) |

## `skills[]`

| # | Endpoint | Rank | Source |
|---|---|---|---|
| 1 | `GET /voyager/api/identity/profiles/v/skills?count=100&start=0` | D | nsandman/linkedin.py:get_profile_skills |
| 2 | `GET /voyager/api/graphql?queryId=voyagerIdentityDashProfileSkills.{hash}` | D | mguttmann/ENDPOINTS.md |
| 3 | `POST /flagship-web/rsc-action/actions/component?componentId=com.linkedin.sdui.generated.profile.dsl.impl.profileDetailsSkills` | P | naming-pattern |
| 4 | `POST .../actions/component?componentId=...profileCardsBelowActivityPart2` (Part 2 covers Skills) | P | naming-pattern |
| 5 | `GET /voyager/api/identity/profiles/v/profileView` (REST, `skillView` element) | D | nsandman/linkedin.py |
| 6 | `GET /voyager/api/identity/dash/profiles?q=memberIdentity&memberIdentity=<v>&decorationId=...FullProfileWithEntities-96` | D | mguttmann/client.py:get_profile |

## `honors[]`

| # | Endpoint | Rank | Source |
|---|---|---|---|
| 1 | `GET /voyager/api/identity/profiles/v/honors?start=0&count=100` | D | mguttmann/ENDPOINTS.md |
| 2 | `POST /flagship-web/rsc-action/actions/component?componentId=com.linkedin.sdui.generated.profile.dsl.impl.profileDetailsHonors` | P | naming-pattern |
| 3 | `POST .../actions/component?componentId=...profileCardsBelowActivityPart2` | P | naming-pattern |
| 4 | SDUI write (read counterpart unknown): family `com.linkedin.sdui.requests.profile.saveProfileHonorForm` exists | N | mguttmann/ENDPOINTS.md (write side) |

## `certifications[]`

| # | Endpoint | Rank | Source |
|---|---|---|---|
| 1 | `GET /voyager/api/identity/profiles/v/certifications?start=0&count=100` | D | mguttmann/ENDPOINTS.md |
| 2 | `POST /flagship-web/rsc-action/actions/component?componentId=com.linkedin.sdui.generated.profile.dsl.impl.profileDetailsCertifications` | P | naming-pattern |
| 3 | `POST .../actions/component?componentId=...profileCardsBelowActivityPart1WithoutExp` (Certifications appears, already verified) | V | your capture |
| 4 | `GET /voyager/api/identity/dash/profiles?q=memberIdentity&memberIdentity=<v>&decorationId=...FullProfileWithEntities-96` | D | mguttmann/client.py:get_profile |

## `projects[]`

| # | Endpoint | Rank | Source |
|---|---|---|---|
| 1 | `GET /voyager/api/identity/profiles/v/projects?start=0&count=100` | D | nsandman/linkedin.py:get_profile_projects |
| 2 | `GET /voyager/api/graphql?queryId=voyagerIdentityDashProfileProjects.{hash}` | D | mguttmann/ENDPOINTS.md |
| 3 | `POST /flagship-web/rsc-action/actions/component?componentId=com.linkedin.sdui.generated.profile.dsl.impl.profileDetailsProjects` | P | naming-pattern |
| 4 | ServerRequest `com.linkedin.sdui.requests.profile.fetchProjectsSections` (cardType: `Projects` / `ProjectsDetails`) | D | mguttmann/ENDPOINTS.md (referenced in Part 1) |
| 5 | `POST .../actions/component?componentId=...profileCardsBelowActivityPart1WithoutExp` (Projects appears, already verified) | V | your capture |
| 6 | `GET /voyager/api/identity/dash/profiles?q=memberIdentity&memberIdentity=<v>&decorationId=...FullProfileWithEntities-96` | D | mguttmann/client.py:get_profile |

## `volunteer[]`

| # | Endpoint | Rank | Source |
|---|---|---|---|
| 1 | `GET /voyager/api/identity/profiles/v/volunteerExperiences?start=0&count=100` | D | mguttmann/ENDPOINTS.md |
| 2 | `POST /flagship-web/rsc-action/actions/component?componentId=com.linkedin.sdui.generated.profile.dsl.impl.profileDetailsVolunteerExperience` | P | naming-pattern |
| 3 | `POST .../actions/component?componentId=...profileCardsBelowActivityPart1WithoutExp` (Volunteer appears, already verified) | V | your capture |

## `languages[]`

| # | Endpoint | Rank | Source |
|---|---|---|---|
| 1 | `GET /voyager/api/identity/profiles/v/languages?start=0&count=100` | D | mguttmann/ENDPOINTS.md |
| 2 | `POST /flagship-web/rsc-action/actions/component?componentId=com.linkedin.sdui.generated.profile.dsl.impl.profileDetailsLanguages` | P | naming-pattern |
| 3 | `POST .../actions/component?componentId=...profileCardsBelowActivityPart2` | P | naming-pattern |
| 4 | `GET /voyager/api/identity/dash/profiles?q=memberIdentity&memberIdentity=<v>&decorationId=...FullProfileWithEntities-96` | D | mguttmann/client.py:get_profile |

## `recommendations[]`

| # | Endpoint | Rank | Source |
|---|---|---|---|
| 1 | `GET /voyager/api/identity/profiles/v/recommendations?start=0&count=100&q=receivedRecommendations` | D | nsandman/linkedin.py:get_profile_recommendations |
| 2 | `GET /voyager/api/graphql?queryId=voyagerIdentityDashProfileRecommendations.{hash}` | D | mguttmann/ENDPOINTS.md |
| 3 | `POST /flagship-web/rsc-action/actions/component?componentId=com.linkedin.sdui.generated.profile.dsl.impl.profileDetailsRecommendations` | P | naming-pattern |
| 4 | `POST .../actions/component?componentId=...profileCardsBelowActivityPart2` | P | naming-pattern |
| 5 | `GET /voyager/api/identity/dash/profiles?q=memberIdentity&memberIdentity=<v>&decorationId=...FullProfileWithEntities-96` | D | mguttmann/client.py:get_profile |

## `featured[]`

| # | Endpoint | Rank | Source |
|---|---|---|---|
| 1 | `POST /flagship-web/rsc-action/actions/component?componentId=com.linkedin.sdui.generated.profile.dsl.impl.profileDetailsFeatured` | P | naming-pattern |
| 2 | `GET /voyager/api/graphql?queryId=voyagerIdentityDashProfileFeatured.{hash}` | D | mguttmann/ENDPOINTS.md (family exists) |
| 3 | `GET /voyager/api/identity/profiles/v/featured?start=0&count=100` | P | naming-pattern |
| 4 | SDUI write (read counterpart unknown): family `com.linkedin.sdui.requests.profile.featured.link` / `.media.edit` | N | mguttmann/ENDPOINTS.md (write side) |

## `contact_info.*`

| # | Endpoint | Rank | Source |
|---|---|---|---|
| 1 | `GET /voyager/api/identity/profiles/v/profileContactInfo` | D | nsandman/linkedin.py:get_profile_contact_info |
| 2 | `GET /voyager/api/graphql?queryId=voyagerIdentityDashProfileContactInfo.{hash}` | D | mguttmann/ENDPOINTS.md |
| 3 | `POST /flagship-web/rsc-action/actions/component?componentId=com.linkedin.sdui.requests.profile.contactInfo` (or similar) | P | naming-pattern |

## `recent_activity[]` (posts)

| # | Endpoint | Rank | Source |
|---|---|---|---|
| 1 | `GET /voyager/api/graphql?queryId=voyagerFeedDashProfileUpdates.20c70fe0314184158516a7ec004c0408&variables=(count:<n>,start:0,profileUrn:urn:li:fsd_profile:<id>)` | V | mguttmann/docs/23 |
| 2 | `GET /voyager/api/feed/updates?profileId=<id>&q=memberShareFeed&moduleKey=member-share&count=100&start=<n>` | D | nsandman/linkedin.py:get_profile_updates |
| 3 | `POST /flagship-web/rsc-action/actions/component?componentId=com.linkedin.sdui.generated.profile.dsl.impl.profileCardsActivity` | D | your capture |
| 4 | `POST /flagship-web/rsc-action/actions/component?componentId=com.linkedin.sdui.generated.profile.dsl.impl.profileDetailsActivity` | P | naming-pattern |

## `recent_activity[].comments`

| # | Endpoint | Rank | Source |
|---|---|---|---|
| 1 | ServerRequest `com.linkedin.sdui.requests.profile.loadMainProfileActivityComments` (body: `{vanityName: <v>}`) | V | your capture |
| 2 | `GET /voyager/api/feed/comments?q=comments&updateId=<url-enc urn:li:activity:<id>>` | D | mguttmann/client.py:get_post_comments |

## `recent_activity[].posts` (sub-loader)

| # | Endpoint | Rank | Source |
|---|---|---|---|
| 1 | ServerRequest `com.linkedin.sdui.requests.profile.loadMainProfileActivityPosts` (body: `{vanityName: <v>}`) | P | naming-pattern (mirror of Comments) |
| 2 | `GET /voyager/api/graphql?queryId=voyagerFeedDashProfileUpdates.20c70fe0314184158516a7ec004c0408` (verified hash) | V | mguttmann/docs/23 |

## `recent_activity[].{videos,images,articles,newsletters,events,documents,reactions}` (sub-loaders)

| # | Endpoint | Rank | Source |
|---|---|---|---|
| 1 | ServerRequest `com.linkedin.sdui.requests.profile.loadMainProfileActivity{Videos,Images,Articles,Newsletters,Events,Documents,Reactions}` (body: `{vanityName: <v>}`) | P | naming-pattern (mirror of Comments) |

## `recent_activity[].reactions` (who liked)

| # | Endpoint | Rank | Source |
|---|---|---|---|
| 1 | `GET /voyager/api/voyagerSocialDashReactions?threadUrn=<url-enc urn:li:activity:<id>>&q=reactionType` | D | mguttmann/ENDPOINTS.md + mguttmann/docs/04 |

## `network.connections` (self-only)

| # | Endpoint | Rank | Source |
|---|---|---|---|
| 1 | `GET /voyager/api/relationships/connectionsSummary` | D | mguttmann/client.py:get_connections_summary |

## `invitations` (received, self-only)

| # | Endpoint | Rank | Source |
|---|---|---|---|
| 1 | `GET /voyager/api/relationships/invitationViews?start=0&count=3&includeInsights=true&q=receivedInvitation` | D | nsandman/linkedin.py:get_invitations |
| 2 | `GET /voyager/api/relationships/invitationsSummary` | D | mguttmann/ENDPOINTS.md |

## `who_viewed_my_profile` (self-only)

| # | Endpoint | Rank | Source |
|---|---|---|---|
| 1 | `GET /voyager/api/identity/wvmpCards` | D | nsandman/linkedin.py:get_current_profile_views |

## `interests` (orgs followed, newsletters)

| # | Endpoint | Rank | Source |
|---|---|---|---|
| 1 | `POST /flagship-web/rsc-action/actions/component?componentId=...profileCardsBelowActivityPart5` (Interests/orgs/newsletters, already verified) | V | your capture |
| 2 | Write counterpart: `POST .../actions/server-request?sduiid=com.linkedin.sdui.requests.mynetwork.addaUpdateFollowState` (active/inactive) | D | mguttmann/ENDPOINTS.md (write side) |
| 3 | Newsletter subscription: `POST .../actions/server-request?sduiid=com.linkedin.sdui.publishing.requests.subscribeAction` / `unsubscribeAction` | D | mguttmann/ENDPOINTS.md (write side) |

## `memberRelationship` (self / connection / noConnection)

| # | Endpoint | Rank | Source |
|---|---|---|---|
| 1 | The `Profile` entity in `included[]` of any Voyager call carries `memberRelationship.memberRelationshipUnion` | D | your capture |
| 2 | Any SDUI component payload's `isSelfView: true/false` + `viewerProfileId` | D | your capture |

---

## Coverage summary

| Source | Routes/components confirmed by your capture | Predicted | Hashes verified-live |
|---|---|---|---|
| Your capture | 5 (GlobalNav, Part 1, Part 5, Activity shell, Comments loader) | 0 | 1 (`voyagerFeedDashGlobalNavs.5e79c576bb420351fa8ff438d86b2c31`) |
| mguttmann verified hashes | 0 (their docs) | 14+ in `docs/23` | 19 in `docs/23` |
| nsandman REST docs | 0 (their code) | 10 standard REST endpoints | n/a |
| Predictions (naming-pattern) | 0 | 30+ SDUI components + ServerRequests | n/a |
| **Combined** | **5** | **40+** | **20+** |
