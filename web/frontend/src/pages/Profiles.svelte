<script>
  import { onMount } from "svelte";
  import { getProfiles, deleteProfile } from "../api.js";

  let { onSelect } = $props();
  let profiles = $state([]);
  let loading = $state(true);
  let searchName = $state("");
  let searchCompany = $state("");
  let searchLocation = $state("");

  async function loadProfiles() {
    loading = true;
    try {
      profiles = await getProfiles({
        name: searchName,
        company: searchCompany,
        location: searchLocation,
      });
    } catch (e) {
      console.error(e);
    } finally {
      loading = false;
    }
  }

  onMount(loadProfiles);

  function handleSearch(e) {
    e.preventDefault();
    loadProfiles();
  }

  async function handleDelete(id, name) {
    if (!confirm(`Delete profile "${name}"?`)) return;
    try {
      await deleteProfile(id);
      profiles = profiles.filter((p) => p.id !== id);
    } catch (e) {
      alert(e.message);
    }
  }

  function statusBadge(status) {
    if (status === "complete") return "badge-success";
    if (status === "failed") return "badge-danger";
    return "badge-warning";
  }
</script>

<div class="page-header">
  <h2>Profiles</h2>
  <p>{profiles.length} stored profiles</p>
</div>

<form class="toolbar" onsubmit={handleSearch}>
  <input
    class="form-input"
    type="text"
    placeholder="Search by name..."
    bind:value={searchName}
  />
  <input
    class="form-input"
    type="text"
    placeholder="Search by company..."
    bind:value={searchCompany}
  />
  <input
    class="form-input"
    type="text"
    placeholder="Search by location..."
    bind:value={searchLocation}
  />
  <button class="btn btn-primary" type="submit">Search</button>
</form>

<div class="card">
  {#if loading}
    <div class="empty-state"><div class="loading"></div></div>
  {:else if profiles.length === 0}
    <div class="empty-state">
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5">
        <path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2" />
        <circle cx="12" cy="7" r="4" />
      </svg>
      <p>No profiles stored yet</p>
    </div>
  {:else}
    <table>
      <thead>
        <tr>
          <th>Name</th>
          <th>Headline</th>
          <th>Location</th>
          <th>Status</th>
          <th>Scraped</th>
          <th></th>
        </tr>
      </thead>
      <tbody>
        {#each profiles as profile}
          <tr>
            <td>
              <button class="profile-link" onclick={() => onSelect(profile.id)}>
                {profile.name || "Unknown"}
              </button>
            </td>
            <td style="color: var(--text-muted); font-size: 13px;">
              {profile.headline || "—"}
            </td>
            <td style="color: var(--text-muted); font-size: 13px;">
              {profile.location || "—"}
            </td>
            <td>
              <span class="badge {statusBadge(profile.status)}">{profile.status}</span>
            </td>
            <td style="color: var(--text-muted); font-size: 12px;">
              {new Date(profile.scraped_at).toLocaleDateString()}
            </td>
            <td>
              <button
                class="btn btn-danger"
                style="padding: 4px 8px; font-size: 11px;"
                onclick={() => handleDelete(profile.id, profile.name)}
              >
                Delete
              </button>
            </td>
          </tr>
        {/each}
      </tbody>
    </table>
  {/if}
</div>
