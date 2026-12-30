<script lang="ts">
  import type {MountContext} from './context'

  // The example of a provided service: records that a mail application delivered (backend module mail_receiver).
  type MailRecord = {id: string; destination: string; test: boolean; subject: string; sender: string; messages: number; incomplete: boolean}
  type Destination = {destinationId: string; label: string; availability: 'available' | 'unavailable'}

  let {context}: {context: MountContext} = $props()
  let records = $state<MailRecord[]>([])
  let destinations = $state<Destination[]>([])
  let status = $state<{kind: 'loading' | 'error'; text: string} | null>({kind: 'loading', text: 'Loading…'})

  function failed() {
    if (!context.signal.aborted) status = {kind: 'error', text: 'The records are unavailable. Try again later.'}
  }

  async function load() {
    try {
      const {signal} = context
      const [listed, offered] = await Promise.all([
        context.request<{records: MailRecord[]}>('/mail-records', {signal}),
        context.request<{items: Destination[]}>('/mail-receiver/destinations', {signal}),
      ])
      records = listed.records
      destinations = offered.items
      status = null
    } catch { failed() }
  }

  async function toggle(destination: Destination) {
    try {
      const changed = await context.request<Destination>(`/mail-destinations/${destination.destinationId}`, {
        method: 'PUT', body: JSON.stringify({open: destination.availability !== 'available'}), signal: context.signal,
      })
      destinations = destinations.map(item => item.destinationId === changed.destinationId ? changed : item)
    } catch { failed() }
  }

  load()
</script>

<section class="fp-page">
  <header class="fp-page-header"><h2>Records from email</h2></header>
  {#if status}
    <p class="fp-status" data-kind={status.kind} role={status.kind === 'error' ? 'alert' : 'status'}
       aria-busy={status.kind === 'loading'}>{status.text}</p>
  {/if}
  {#each destinations as destination (destination.destinationId)}
    <p>
      {destination.label}: {destination.availability === 'available' ? 'accepts email' : 'closed'}
      <button class="fp-button" type="button" onclick={() => toggle(destination)}>
        {destination.availability === 'available' ? 'Close' : 'Open'} {destination.label}
      </button>
    </p>
  {/each}
  {#if records.length}
    <!-- Everything here comes from outside. It is shown as text, and the sender is not verified. -->
    <table class="fp-table">
      <thead><tr><th scope="col">Subject</th><th scope="col">Sender (not verified)</th><th scope="col">Destination</th><th scope="col">Messages</th></tr></thead>
      <tbody>
        {#each records as record (record.id)}
          <tr>
            <td>{record.test ? 'Test: ' : ''}{record.subject || 'No subject'}{record.incomplete ? ' (parts of the message are missing here)' : ''}</td>
            <td>{record.sender || 'Unknown'}</td><td>{record.destination}</td><td>{record.messages}</td>
          </tr>
        {/each}
      </tbody>
    </table>
  {:else if !status}
    <p class="fp-hint">No email has arrived yet. An administrator connects a mail application to a destination.</p>
  {/if}
</section>
