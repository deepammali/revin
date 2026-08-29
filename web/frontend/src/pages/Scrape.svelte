<script>
  import { startScrape, getScrapeStatus } from "../api.js";

  let { onComplete } = $props();
  let url = $state("");
  let useCredentials = $state(false);
  let cookieFile = $state("cookies.json");
  let scraping = $state(false);
  let jobId = $state(null);
  let jobStatus = $state(null);
  let error = $state(null);

  async function handleSubmit(e) {
    e.preventDefault();
    if (!url.trim()) return;

    scraping = true;
    error = null;
    jobStatus = null;

    try {
      const res = await startScrape(url, useCredentials, cookieFile);
      jobId = res.job_id;
      pollStatus(res.job_id);
    } catch (e) {
      error = e.message;
      scraping = false;
    }
  }

  async function pollStatus(id) {
    const poll = async () => {
      try {
        const status = await getScrapeStatus(id);
        jobStatus = status;

        if (status.status === "completed") {
          scraping = false;
          onComplete?.();
        } else if (status.status === "failed") {
          error = status.error || "Scrape failed";
          scraping = false;
        } else {
          setTimeout(poll, 1000);
        }
      } catch (e) {
        error = e.message;
        scraping = false;
      }
    };
    poll();
  }
</script>

<div class="page-header">
  <h2>Scrape Profile</h2>
  <p>Enter a LinkedIn profile URL to scrape</p>
</div>

<div class="card" style="max-width: 600px;">
  <form onsubmit={handleSubmit}>
    <div class="form-group">
      <label for="url">LinkedIn Profile URL</label>
      <input
        id="url"
        class="form-input"
        type="url"
        placeholder="https://www.linkedin.com/in/username/"
        bind:value={url}
        disabled={scraping}
      />
    </div>

    <div class="form-group">
      <label for="cookies">Cookie File</label>
      <input
        id="cookies"
        class="form-input"
        type="text"
        placeholder="cookies.json"
        bind:value={cookieFile}
        disabled={scraping}
      />
    </div>

    <div class="form-group">
      <div class="form-check">
        <input
          type="checkbox"
          id="use-creds"
          bind:checked={useCredentials}
          disabled={scraping}
        />
        <label for="use-creds">Use credentials from .env instead of cookies</label>
      </div>
    </div>

    <button class="btn btn-primary" type="submit" disabled={scraping || !url.trim()}>
      {#if scraping}
        <span class="loading"></span> Scraping...
      {:else}
        Start Scrape
      {/if}
    </button>
  </form>

  {#if error}
    <div style="margin-top: 16px; padding: 12px; background: rgba(239, 68, 68, 0.1); border-radius: var(--radius); color: var(--danger); font-size: 13px;">
      {error}
    </div>
  {/if}

  {#if jobId && jobStatus}
    <div style="margin-top: 20px; padding-top: 16px; border-top: 1px solid var(--border);">
      <div style="font-size: 12px; color: var(--text-muted); margin-bottom: 8px;">
        Job: {jobId}
      </div>
      <div style="font-size: 13px;">
        Status:
        <span class="badge {jobStatus.status === 'completed' ? 'badge-success' : jobStatus.status === 'failed' ? 'badge-danger' : 'badge-warning'}">
          {jobStatus.status}
        </span>
      </div>
      {#if jobStatus.status === "running"}
        <div style="margin-top: 8px; font-size: 12px; color: var(--text-muted);">
          Scrapying {jobStatus.url}...
        </div>
      {/if}
      {#if jobStatus.status === "completed" && jobStatus.profile}
        <div style="margin-top: 12px;">
          <button class="btn btn-ghost" onclick={onComplete}>View Profiles →</button>
        </div>
      {/if}
    </div>
  {/if}
</div>
