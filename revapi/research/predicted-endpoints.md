# Predicted Endpoints (per Detail Route)

The 12 detail routes a user can navigate to on a LinkedIn profile. For each, the predicted backing endpoint(s), expected payload, and notes.

For each route, the table lists candidate backing endpoints in **try-first order**. The first row is most likely; subsequent rows are fallbacks. Rank legend:

- **(V)** verified-live in your existing capture
- **(D)** documented in public sources (mguttmann / nsandman)
- **(P)** predicted by naming-pattern (no public source)
- **(N)** new / uncertain

---

## 1. `/in/<v>/details/education/`

| # | Endpoint | Rank | Notes |
|---|---|---|---|
| 1 | `GET /voyager/api/identity/profiles/v/educations?start=0&count=100` | D | Documented REST endpoint; cleanest if it still works. |
| 2 | `GET /voyager/api/graphql?queryId=voyagerIdentityDashProfileEducations.{hash}&variables=(profileUrn:urn:li:fsd_profile:<id>)` | D | GraphQL variant; hash must be live-captured. |
| 3 | `POST /flagship-web/rsc-action/actions/component?componentId=com.linkedin.sdui.generated.profile.dsl.impl.profileDetailsEducation` | P | SDUI detail page component. |

**Expected response shape:** list of education records with `schoolName`, `degreeName`, `fieldOfStudy`, `startDate`, `endDate`, `grade`, `activities`, `educationId`.

---

## 2. `/in/<v>/details/certifications/`

| # | Endpoint | Rank | Notes |
|---|---|---|---|
| 1 | `GET /voyager/api/identity/profiles/v/certifications?start=0&count=100` | D | Documented but not in `linkedin.py` — uncertain if deprecated. |
| 2 | `POST /flagship-web/rsc-action/actions/component?componentId=com.linkedin.sdui.generated.profile.dsl.impl.profileDetailsCertifications` | P | SDUI detail page. |
| 3 | Part 1 `profileCardsBelowActivityPart1WithoutExp` (already verified; lazy-load continuation) | V | The detail page may just render the same component with a fuller pagination. |

**Expected response shape:** certifications with `name`, `authority`, `companyName`, `issueDate`, `expirationDate`, `credentialId`, `url`, `media`.

---

## 3. `/in/<v>/details/projects/`

| # | Endpoint | Rank | Notes |
|---|---|---|---|
| 1 | `GET /voyager/api/identity/profiles/v/projects?start=0&count=100` | D | Documented REST. |
| 2 | `GET /voyager/api/graphql?queryId=voyagerIdentityDashProfileProjects.{hash}` | D | GraphQL. |
| 3 | `POST /flagship-web/rsc-action/actions/component?componentId=com.linkedin.sdui.generated.profile.dsl.impl.profileDetailsProjects` | P | SDUI. |
| 4 | ServerRequest `com.linkedin.sdui.requests.profile.fetchProjectsSections` (cardType: `Projects` / `ProjectsDetails`) | D | Strong evidence from Part 1 capture. |
| 5 | Part 1 component (already verified) | V | The detail page may just be the same component on a different route. |

**Expected response shape:** projects with `title`, `description`, `startDate`, `endDate`, `contributors[]`, `url`, `associatedWith`.

---

## 4. `/in/<v>/details/volunteer-experience/`

| # | Endpoint | Rank | Notes |
|---|---|---|---|
| 1 | `GET /voyager/api/identity/profiles/v/volunteerExperiences?start=0&count=100` | D | Documented REST. |
| 2 | `POST /flagship-web/rsc-action/actions/component?componentId=com.linkedin.sdui.generated.profile.dsl.impl.profileDetailsVolunteerExperience` | P | SDUI. |
| 3 | Part 1 component (already verified) | V | Likely same component. |

**Expected response shape:** volunteer experiences with `role`, `companyName`, `cause`, `startDate`, `endDate`, `description`.

---

## 5. `/in/<v>/details/skills/`

| # | Endpoint | Rank | Notes |
|---|---|---|---|
| 1 | `GET /voyager/api/identity/profiles/v/skills?count=100&start=0` | D | **Most-documented** endpoint in the project — cleanest to verify. |
| 2 | `GET /voyager/api/graphql?queryId=voyagerIdentityDashProfileSkills.{hash}` | D | GraphQL. |
| 3 | `POST /flagship-web/rsc-action/actions/component?componentId=com.linkedin.sdui.generated.profile.dsl.impl.profileDetailsSkills` | P | SDUI. |
| 4 | Part 2 component (predicted) | P | Skills likely Part 2. |

**Expected response shape:** skills with `name`, `endorsementCount`, `endorsedByViewer`, `skillId`, plus optional `endorsements[]` (recommender URN, profile).

---

## 6. `/in/<v>/details/experience/`

| # | Endpoint | Rank | Notes |
|---|---|---|---|
| 1 | `GET /voyager/api/identity/profiles/v/positionGroups?q=profilePositionGroups&start=0&count=100&decorationId=com.linkedin.voyager.dash.deco.identity.profile.PositionGroupWithEntities-43` | D | Documented REST with the version-numbered decorationId. |
| 2 | `GET /voyager/api/graphql?queryId=voyagerIdentityDashProfilePositionGroups.{hash}` | D | GraphQL — family exists in `mguttmann/ENDPOINTS.md`. |
| 3 | `GET /voyager/api/graphql?queryId=voyagerIdentityDashProfilePositionCards.{hash}` | D | Alternate GraphQL. |
| 4 | `POST /flagship-web/rsc-action/actions/component?componentId=com.linkedin.sdui.generated.profile.dsl.impl.profileDetailsExperience` | P | SDUI. |
| 5 | Part 1 WithExp component (predicted) | P | `profileCardsBelowActivityPart1WithExp` |
| 6 | `GET /voyager/api/identity/profiles/v/profileView` (REST, returns `positionView` element) | D | Legacy. |

**Expected response shape:** `PositionGroup[]` with `title`, `companyName`, `startDate`, `endDate`, `description`, `location`, `employmentType`, `positionGroupUrn`.

---

## 7. `/in/<v>/details/honors/`

| # | Endpoint | Rank | Notes |
|---|---|---|---|
| 1 | `GET /voyager/api/identity/profiles/v/honors?start=0&count=100` | D | Documented REST. |
| 2 | `POST /flagship-web/rsc-action/actions/component?componentId=com.linkedin.sdui.generated.profile.dsl.impl.profileDetailsHonors` | P | SDUI. |
| 3 | Part 2 component (predicted) | P | Honors probably Part 2. |

**Expected response shape:** honors with `title`, `issuer`, `issueDate`, `description`.

---

## 8. `/in/<v>/details/languages/`

| # | Endpoint | Rank | Notes |
|---|---|---|---|
| 1 | `GET /voyager/api/identity/profiles/v/languages?start=0&count=100` | D | Documented REST. |
| 2 | `POST /flagship-web/rsc-action/actions/component?componentId=com.linkedin.sdui.generated.profile.dsl.impl.profileDetailsLanguages` | P | SDUI. |
| 3 | Part 2 component (predicted) | P | Languages probably Part 2. |

**Expected response shape:** languages with `name`, `proficiency`.

---

## 9. `/in/<v>/details/recommendations/`

| # | Endpoint | Rank | Notes |
|---|---|---|---|
| 1 | `GET /voyager/api/identity/profiles/v/recommendations?start=0&count=100&q=receivedRecommendations` | D | Documented REST. |
| 2 | `GET /voyager/api/graphql?queryId=voyagerIdentityDashProfileRecommendations.{hash}` | D | GraphQL. |
| 3 | `POST /flagship-web/rsc-action/actions/component?componentId=com.linkedin.sdui.generated.profile.dsl.impl.profileDetailsRecommendations` | P | SDUI. |
| 4 | Part 2 component (predicted) | P | Recommendations probably Part 2. |

**Expected response shape:** recommendations with `recommender`, `recommendationText`, `relationship`, `createdDate`.

---

## 10. `/in/<v>/details/about/`

| # | Endpoint | Rank | Notes |
|---|---|---|---|
| 1 | `GET /voyager/api/graphql?queryId=voyagerIdentityDashProfileSummary.{hash}&variables=(profileUrn:urn:li:fsd_profile:<id>,locale:en_US)` | D | GraphQL — family exists, no verified hash in `docs/23`. |
| 2 | `GET /voyager/api/identity/profiles/v/summary` | P | Naming-pattern (uncertain). |
| 3 | `POST /flagship-web/rsc-action/actions/component?componentId=com.linkedin.sdui.generated.profile.dsl.impl.profileDetailsAbout` | P | SDUI. |
| 4 | `GET /voyager/api/graphql?queryId=voyagerIdentityDashProfiles.{hash}` (About is on the `Profile` entity) | V | mguttmann/docs/23 has verified hashes. |

**Expected response shape:** `summary` (long text), `specialties`.

---

## 11. `/in/<v>/details/featured/`

| # | Endpoint | Rank | Notes |
|---|---|---|---|
| 1 | `POST /flagship-web/rsc-action/actions/component?componentId=com.linkedin.sdui.generated.profile.dsl.impl.profileDetailsFeatured` | P | SDUI. |
| 2 | `GET /voyager/api/graphql?queryId=voyagerIdentityDashProfileFeatured.{hash}` | D | GraphQL family exists. |
| 3 | `GET /voyager/api/identity/profiles/v/featured?start=0&count=100` | P | REST (uncertain). |

**Expected response shape:** featured items with `featuredItemUrn`, `sectionType` (post/article/link/media), `content` (the post text or media metadata).

---

## 12. `/in/<v>/details/activities/recent/`

| # | Endpoint | Rank | Notes |
|---|---|---|---|
| 1 | `GET /voyager/api/graphql?queryId=voyagerFeedDashProfileUpdates.20c70fe0314184158516a7ec004c0408&variables=(count:<n>,start:0,profileUrn:urn:li:fsd_profile:<id>)` | V | mguttmann/docs/23 — **verified-live hash**. |
| 2 | `GET /voyager/api/feed/updates?profileId=<id>&q=memberShareFeed&moduleKey=member-share&count=100&start=<n>` | D | Legacy REST fallback. |
| 3 | `POST /flagship-web/rsc-action/actions/component?componentId=com.linkedin.sdui.generated.profile.dsl.impl.profileDetailsActivity` | P | SDUI. |

**Expected response shape:** activity items with `updateUrn`, `actor`, `commentary`, `socialContent`, `reactionCount`, `commentCount`, `postedAt`.

---

## Bonus: contact-info overlay

### `/in/<v>/overlay/contact-info/`

| # | Endpoint | Rank | Notes |
|---|---|---|---|
| 1 | `GET /voyager/api/identity/profiles/v/profileContactInfo` | D | Documented REST. |
| 2 | `GET /voyager/api/graphql?queryId=voyagerIdentityDashProfileContactInfo.{hash}` | D | GraphQL. |

**Expected response shape:** `emailAddress`, `phoneNumbers[]`, `twitterHandles[]`, `websites[]`, `birthDate`, etc.

---

## Bonus: recent-activity composite page

### `/in/<v>/recent-activity/`

| # | Endpoint | Rank | Notes |
|---|---|---|---|
| 1 | `POST /flagship-web/rsc-action/actions/component?componentId=com.linkedin.sdui.generated.profile.dsl.impl.profileCardsActivity` (same as the in-profile Activity component) | D | your capture — verified. |
| 2 | `GET /voyager/api/graphql?queryId=voyagerFeedDashProfileUpdates.20c70fe0314184158516a7ec004c0408` | V | alternative; mguttmann/docs/23. |

---

## SDUI componentId naming pattern

All SDUI detail components in the `profileDetails*` family follow:

```
com.linkedin.sdui.generated.profile.dsl.impl.profileDetails<Section>
```

| Detail route | Predicted componentId |
|---|---|
| education | `profileDetailsEducation` |
| certifications | `profileDetailsCertifications` |
| projects | `profileDetailsProjects` |
| volunteer-experience | `profileDetailsVolunteerExperience` |
| skills | `profileDetailsSkills` |
| experience | `profileDetailsExperience` |
| honors | `profileDetailsHonors` |
| languages | `profileDetailsLanguages` |
| recommendations | `profileDetailsRecommendations` |
| about | `profileDetailsAbout` |
| featured | `profileDetailsFeatured` |
| activities/recent | `profileDetailsActivity` (predicted; may be `profileActivity` instead) |

## "Part" components (the in-profile section loaders)

These are the multi-part loaders that show sections on the main profile page (not the detail pages).

| Part | componentId | What it covers (verified/predicted) |
|---|---|---|
| Above activity | `profileCardsAboveActivity` | **predicted** — top card (header, name, headline, location, current position, connection count, photo) |
| Part 1 (no exp) | `profileCardsBelowActivityPart1WithoutExp` | **verified** — Education, Certifications, Projects, Volunteer |
| Part 1 (with exp) | `profileCardsBelowActivityPart1WithExp` | **predicted** — adds Experience |
| Part 2 | `profileCardsBelowActivityPart2` | **predicted** — Skills, Honors, Languages, Recommendations |
| Part 3 | `profileCardsBelowActivityPart3` | **predicted** — About, Featured, Analytics |
| Part 4 | `profileCardsBelowActivityPart4` | **predicted** — Activity top |
| Part 5 | `profileCardsBelowActivityPart5` | **verified** — Interests, Orgs, Newsletters |
| Part 6 | `profileCardsBelowActivityPart6` | **predicted** — "People also viewed" / similar |
| Activity | `profileCardsActivity` | **verified** — Activity component with Posts/Comments/Videos/... tabs |
