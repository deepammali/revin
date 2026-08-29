<script>
  import { onMount } from "svelte";
  import { getProfile, deleteProfile } from "../api.js";

  let { profileId, onBack } = $props();
  let profile = $state(null);
  let loading = $state(true);

  onMount(async () => {
    try {
      profile = await getProfile(profileId);
    } catch (e) {
      console.error(e);
    } finally {
      loading = false;
    }
  });

  async function handleDelete() {
    if (!confirm(`Delete "${profile?.header?.name}"?`)) return;
    try {
      await deleteProfile(profileId);
      onBack();
    } catch (e) {
      alert(e.message);
    }
  }
</script>

{#if loading}
  <div class="empty-state"><div class="loading"></div></div>
{:else if !profile}
  <div class="empty-state"><p>Profile not found</p></div>
{:else}
  <div class="page-header">
    <button class="btn btn-ghost" onclick={onBack} style="margin-bottom: 16px;">
      ← Back
    </button>
  </div>

  <div class="profile-detail">
    <div class="card" style="margin-bottom: 20px;">
      <div class="profile-header">
        <div class="profile-avatar">
          {#if profile.header.profile_picture_url}
            <img src={profile.header.profile_picture_url} alt={profile.header.name} />
          {:else}
            {profile.header.name?.charAt(0) || "?"}
          {/if}
        </div>
        <div class="profile-info">
          <h3>{profile.header.name || "Unknown"}</h3>
          <div class="headline">{profile.header.headline || "No headline"}</div>
          <div class="location">{profile.header.location || "No location"}</div>
        </div>
      </div>

      <div class="actions">
        <a
          class="btn btn-ghost"
          href={profile.profile_url}
          target="_blank"
          rel="noopener"
        >
          Open on LinkedIn
        </a>
        <button class="btn btn-danger" onclick={handleDelete}>Delete</button>
      </div>
    </div>

    {#if profile.about}
      <div class="card section">
        <h4>About</h4>
        <div class="about-text">{profile.about}</div>
      </div>
    {/if}

    {#if profile.experience?.length > 0}
      <div class="card section">
        <h4>Experience ({profile.experience.length})</h4>
        {#each profile.experience as exp}
          <div class="experience-item">
            <div class="title">{exp.title || "Unknown"}</div>
            <div class="company">{exp.company || ""}</div>
            <div class="dates">
              {exp.start_date || ""}{exp.end_date ? ` — ${exp.end_date}` : ""}
              {exp.duration ? ` · ${exp.duration}` : ""}
            </div>
            {#if exp.description}
              <div class="description">{exp.description}</div>
            {/if}
          </div>
        {/each}
      </div>
    {/if}

    {#if profile.education?.length > 0}
      <div class="card section">
        <h4>Education ({profile.education.length})</h4>
        {#each profile.education as edu}
          <div class="education-item">
            <div class="title">{edu.school || "Unknown"}</div>
            <div class="company">
              {edu.degree || ""}{edu.field_of_study ? `, ${edu.field_of_study}` : ""}
            </div>
            <div class="dates">
              {edu.start_date || ""}{edu.end_date ? ` — ${edu.end_date}` : ""}
            </div>
          </div>
        {/each}
      </div>
    {/if}

    {#if profile.skills?.length > 0}
      <div class="card section">
        <h4>Skills ({profile.skills.length})</h4>
        <div class="skills-list">
          {#each profile.skills as skill}
            <span class="skill-tag">{skill.name || skill}</span>
          {/each}
        </div>
      </div>
    {/if}

    {#if profile.recommendations?.length > 0}
      <div class="card section">
        <h4>Recommendations ({profile.recommendations.length})</h4>
        {#each profile.recommendations as rec}
          <div class="experience-item">
            <div class="title">{rec.recommender_name || "Anonymous"}</div>
            <div class="company">
              {rec.recommender_title || ""}{rec.recommender_company ? ` at ${rec.recommender_company}` : ""}
            </div>
            {#if rec.text}
              <div class="description">"{rec.text}"</div>
            {/if}
          </div>
        {/each}
      </div>
    {/if}

    <div class="card section">
      <h4>Metadata</h4>
      <div style="display: grid; grid-template-columns: 1fr 1fr; gap: 12px; font-size: 13px;">
        <div><span style="color: var(--text-muted);">Status:</span> {profile.status}</div>
        <div><span style="color: var(--text-muted);">Duration:</span> {profile.scrape_duration_ms}ms</div>
        <div><span style="color: var(--text-muted);">Scraped:</span> {new Date(profile.scraped_at).toLocaleString()}</div>
        <div><span style="color: var(--text-muted);">Updated:</span> {new Date(profile.updated_at).toLocaleString()}</div>
      </div>
      {#if profile.extracted_fields?.length > 0}
        <div style="margin-top: 12px;">
          <span style="color: var(--text-muted); font-size: 12px;">Extracted fields: </span>
          {#each profile.extracted_fields as field, i}
            <span class="badge badge-success">{field}</span>
          {/each}
        </div>
      {/if}
      {#if profile.warnings?.length > 0}
        <div style="margin-top: 12px;">
          <span style="color: var(--text-muted); font-size: 12px;">Warnings: </span>
          {#each profile.warnings as warning}
            <span class="badge badge-warning">{warning}</span>
          {/each}
        </div>
      {/if}
    </div>
  </div>
{/if}
