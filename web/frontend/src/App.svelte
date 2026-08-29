<script>
  import Dashboard from "./pages/Dashboard.svelte";
  import Profiles from "./pages/Profiles.svelte";
  import ProfileDetail from "./pages/ProfileDetail.svelte";
  import Scrape from "./pages/Scrape.svelte";
  import History from "./pages/History.svelte";

  let currentView = $state("dashboard");
  let currentId = $state(null);

  function navigate(view, id = null) {
    currentView = view;
    currentId = id;
  }
</script>

<div class="app">
  <nav class="sidebar">
    <div class="sidebar-header">
      <h1>LinkedIn Scraper</h1>
      <p>Dashboard</p>
    </div>

    <button
      class="nav-item"
      class:active={currentView === "dashboard"}
      onclick={() => navigate("dashboard")}
    >
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
        <rect x="3" y="3" width="7" height="7" /><rect x="14" y="3" width="7" height="7" />
        <rect x="3" y="14" width="7" height="7" /><rect x="14" y="14" width="7" height="7" />
      </svg>
      Dashboard
    </button>

    <button
      class="nav-item"
      class:active={currentView === "profiles"}
      onclick={() => navigate("profiles")}
    >
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
        <path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2" />
        <circle cx="12" cy="7" r="4" />
      </svg>
      Profiles
    </button>

    <button
      class="nav-item"
      class:active={currentView === "scrape"}
      onclick={() => navigate("scrape")}
    >
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
        <circle cx="11" cy="11" r="8" /><path d="m21 21-4.3-4.3" />
      </svg>
      Scrape
    </button>

    <button
      class="nav-item"
      class:active={currentView === "history"}
      onclick={() => navigate("history")}
    >
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
        <circle cx="12" cy="12" r="10" /><polyline points="12 6 12 12 16 14" />
      </svg>
      History
    </button>
  </nav>

  <main class="main">
    {#if currentView === "dashboard"}
      <Dashboard onNavigate={navigate} />
    {:else if currentView === "profiles"}
      <Profiles onSelect={(id) => navigate("profile", id)} />
    {:else if currentView === "profile"}
      <ProfileDetail profileId={currentId} onBack={() => navigate("profiles")} />
    {:else if currentView === "scrape"}
      <Scrape onComplete={() => navigate("profiles")} />
    {:else if currentView === "history"}
      <History />
    {/if}
  </main>
</div>
