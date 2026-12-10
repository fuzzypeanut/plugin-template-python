<script lang="ts">
  import type {MountContext} from './context'

  type Greeting = {message: string; revision: number; updatedAt: string | null}

  let {context}: {context: MountContext} = $props()
  let greeting = $state<Greeting | null>(null)
  let draft = $state('')
  let status = $state<{kind: 'loading' | 'success' | 'error'; text: string} | null>({kind: 'loading', text: 'Loading…'})
  let saving = $state(false)

  function problem(error: unknown): string {
    const status = (error as {status?: number})?.status
    if (status === 403) return 'You do not have permission to use this app.'
    if (status === 400) return 'Enter 1 to 200 characters without line breaks.'
    return 'The greeting service is unavailable. Try again later.'
  }

  async function load() {
    try {
      greeting = await context.request<Greeting>('/greeting', {signal: context.signal})
      draft = greeting.message
      status = null
    } catch (error) {
      if (!context.signal.aborted) status = {kind: 'error', text: problem(error)}
    }
  }

  async function save(event: SubmitEvent) {
    event.preventDefault()
    saving = true
    try {
      greeting = await context.request<Greeting>('/greeting', {
        method: 'PUT', body: JSON.stringify({message: draft}), signal: context.signal,
      })
      draft = greeting.message
      status = {kind: 'success', text: 'Greeting saved.'}
    } catch (error) {
      if (!context.signal.aborted) status = {kind: 'error', text: problem(error)}
    } finally {
      saving = false
    }
  }

  load()
</script>

<!-- Public CSS 0.3 classes (fp-*) come from the Shell's tokens.css; they follow the member's theme and density. -->
<section class="fp-page plugin-greeting">
  <header class="fp-page-header">
    <h1>{greeting?.message ?? 'Hello'}</h1>
  </header>

  {#if status}
    <p class="fp-status" data-kind={status.kind} role={status.kind === 'error' ? 'alert' : 'status'}
       aria-busy={status.kind === 'loading'}>{status.text}</p>
  {/if}

  {#if greeting}
    <form class="fp-form fp-focused" onsubmit={save}>
      <label class="fp-field">
        <span>Your greeting</span>
        <input class="fp-input" bind:value={draft} maxlength="200" required autocomplete="off" />
      </label>
      <p class="fp-hint">Only you can see this greeting. It is saved for this organization.</p>
      <div class="fp-actions">
        <button class="fp-button" data-variant="primary" type="submit" disabled={saving}>Save</button>
      </div>
    </form>
  {/if}
</section>

<style>
  /* Scope custom styles to the app's own root and use semantic tokens, never raw colors. */
  .plugin-greeting h1 {
    overflow-wrap: anywhere;
  }
</style>
