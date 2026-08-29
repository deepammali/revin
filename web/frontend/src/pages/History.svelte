<script>
  import { onMount } from "svelte";
  import { getHistory } from "../api.js";

  let history = $state([]);
  let loading = $state(true);

  onMount(async () => {
    try {
      history = await getHistory();
    } catch (e) {
      console.error(e);
    } finally {
      loading = false;
    }
  });

  function statusBadge(status) {
    if (status === "complete") return "badge-success";
    if (status === "failed") return "badge-danger";
    return "badge-warning";
  }

  function extractSlug(url) {
    const match = url?.match(/linkedin\.com\/in\/([^/?]+)/);
    return match ? match[1] : url;
  }
</script>

<div class="page-header">
  <h2>Scrape History</h2>
  <p>{history.length} scrape attempts</p>
</div>

<div class="card">
  {#if loading}
    <div class="empty-state"><div class="loading"></div></div>
  {:else if history.length === 0}
    <div class="empty-state">
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5">
        <circle cx="12" cy="12" r="10" /><polyline points="12 6 12 12 16 14" />
      </svg>
      <p>No scrape history yet</p>
    </div>
  {:else}
    <table>
      <thead>
        <tr>
          <th>Profile</th>
          <th>Status</th>
          <th>Error</th>
          <th>Date</th>
        </tr>
      </thead>
      <tbody>
        {#each history as entry}
          <tr>
            <td>
              <div style="font-size: 14px;">{extractSlug(entry.profile_url)}</div>
              <div class="history-url">{entry.profile_url}</div>
            </td>
            <td>
              <span class="badge {statusBadge(entry.status)}">{entry.status}</span>
            </td>
            <td style="color: var(--danger); font-size: 12px; max-width: 200px; overflow: hidden; text-overflow: ellipsis;">
              {entry.error || entry.failure_reason || "—"}
            </td>
            <td style="color: var(--text-muted); font-size: 12px; white-space: nowrap;">
              {new Date(entry.scraped_at).toLocaleString()}
            </td>
          </tr>
        {/each}
      </tbody>
    </table>
  {/if}
</div>
