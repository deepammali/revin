<script>
  import { onMount } from "svelte";
  import { getStats } from "../api.js";

  let { onNavigate } = $props();
  let stats = $state(null);
  let loading = $state(true);

  onMount(async () => {
    try {
      stats = await getStats();
    } catch (e) {
      console.error(e);
    } finally {
      loading = false;
    }
  });
</script>

<div class="page-header">
  <h2>Dashboard</h2>
  <p>LinkedIn scraper overview</p>
</div>

{#if loading}
  <div class="empty-state"><div class="loading"></div></div>
{:else if stats}
  <div class="stats-grid">
    <div class="stat-card">
      <div class="stat-value">{stats.total_profiles}</div>
      <div class="stat-label">Total Profiles</div>
    </div>
    <div class="stat-card success">
      <div class="stat-value">{stats.successful}</div>
      <div class="stat-label">Successful</div>
    </div>
    <div class="stat-card danger">
      <div class="stat-value">{stats.failed}</div>
      <div class="stat-label">Failed</div>
    </div>
    <div class="stat-card warning">
      <div class="stat-value">{stats.partial}</div>
      <div class="stat-label">Partial</div>
    </div>
    <div class="stat-card">
      <div class="stat-value">{stats.total_scrapes}</div>
      <div class="stat-label">Total Scrapes</div>
    </div>
  </div>

  <div class="card">
    <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 16px;">
      <h4 style="font-size: 14px; font-weight: 600;">Quick Actions</h4>
    </div>
    <div style="display: flex; gap: 10px;">
      <button class="btn btn-primary" onclick={() => onNavigate("scrape")}>
        New Scrape
      </button>
      <button class="btn btn-ghost" onclick={() => onNavigate("profiles")}>
        View Profiles
      </button>
      <button class="btn btn-ghost" onclick={() => onNavigate("history")}>
        View History
      </button>
    </div>
  </div>
{/if}
