<script lang="ts">
  import type {MountContext} from './context'

  // The example of a used service: an administrator chooses an application that receives email, and members send it
  // test messages (backend outbox.py). Without a provider the rest of the plugin works as before.
  type Provider = {pluginId: string; name: string}
  type Destination = {destinationId: string; label: string; availability: string}
  type Connection = {provider: string; destination: string; state: string | null; reason: string | null}
  type Message = {id: string; text: string; state: string; code: string | null; mayHaveArrived: boolean}
  const INTERFACE = 'fp.mail.receiver', MAJOR = 1

  let {context}: {context: MountContext} = $props()
  let providers = $state<Provider[]>([])
  let destinations = $state<Destination[]>([])
  let provider = $state('')
  let destination = $state('')
  let connection = $state<Connection | null>(null)
  let messages = $state<Message[]>([])
  let draft = $state('')
  // A repeat after a lost answer must be the same message and the same request, so both keep their ID until they are
  // done or their content changes.
  let pending = {id: '', text: ''}
  let asked = {id: '', provider: '', destination: ''}
  let status = $state<{kind: 'loading' | 'success' | 'error'; text: string} | null>({kind: 'loading', text: 'Loading…'})

  const states: Record<string, string> = {
    requested: 'waits for confirmation in the Administrative Shell', valid: 'ready', paused: 'paused',
    withdrawn: 'withdrawn', unknown: 'no longer exists',
  }

  function fail(text: string) {
    if (!context.signal.aborted) status = {kind: 'error', text}
  }

  async function refresh() {
    ({connection, messages} = await context.request<{connection: Connection | null; messages: Message[]}>(
      '/outbox', {signal: context.signal}))
  }

  async function load() {
    try {
      await refresh()
      status = null
    } catch { return fail('The messages are unavailable. Try again later.') }
    try {
      providers = await context.services?.providers(INTERFACE, MAJOR) ?? []
    } catch { fail('The applications that receive email cannot be listed now.') }
  }

  async function choose() {
    destinations = []
    destination = ''
    const chosen = provider
    if (!chosen || !context.services) return
    try {
      const answer = await context.services.request(chosen, INTERFACE, MAJOR, '/destinations', {signal: context.signal})
      if (!answer.ok) throw new Error()
      const {items} = await answer.json() as {items: Destination[]}
      if (chosen === provider) destinations = items.filter(item => item.availability === 'available')
    } catch { fail('The destinations of this application are unavailable.') }
  }

  async function connect(event: SubmitEvent) {
    event.preventDefault()
    if (asked.provider !== provider || asked.destination !== destination) {
      asked = {id: crypto.randomUUID(), provider, destination}
    }
    try {
      // The platform creates the request, after it has checked this person's right to manage connections. It allows
      // nothing until someone confirms it in the Administrative Shell.
      const answer = await fetch('/api/v1/services/grants', {
        method: 'POST', signal: context.signal, redirect: 'error',
        headers: {'Content-Type': 'application/json', 'X-FP-Organization': context.organization},
        body: JSON.stringify({requestId: asked.id, consumer: context.route.split('/').pop(), provider,
          interface: INTERFACE, major: MAJOR, destinationId: destination, directions: ['call']}),
      })
      if (answer.status === 403) return fail('You may not manage connections between applications.')
      if (!answer.ok) throw new Error()
      const {grantId} = await answer.json() as {grantId: string}
      await context.request('/connection', {
        method: 'PUT', body: JSON.stringify({grantId, provider, destination}), signal: context.signal,
      })
      asked = {id: '', provider: '', destination: ''}
      await refresh()
      status = {kind: 'success', text: 'Requested. Confirm it in the Administrative Shell under Connections.'}
    } catch { fail('The connection could not be requested. Try again later.') }
  }

  async function send(event: SubmitEvent) {
    event.preventDefault()
    if (pending.text !== draft) pending = {id: crypto.randomUUID(), text: draft}
    try {
      await context.request(`/outbox/${pending.id}`, {
        method: 'PUT', body: JSON.stringify({text: draft}), signal: context.signal,
      })
      draft = ''
      pending = {id: '', text: ''}
      await refresh()
      status = {kind: 'success', text: 'Stored. It is sent as soon as the other application takes it.'}
    } catch { fail('The message was not stored. Try again later.') }
  }

  async function decide(message: Message, state: 'queued' | 'discarded') {
    try {
      await context.request(`/outbox/${message.id}/state`, {
        method: 'PUT', body: JSON.stringify({state}), signal: context.signal,
      })
      await refresh()
    } catch { fail('The decision was not stored. Try again later.') }
  }

  load()
</script>

<section class="fp-page">
  <header class="fp-page-header"><h2>Test messages to another application</h2></header>
  {#if status}
    <p class="fp-status" data-kind={status.kind} role={status.kind === 'error' ? 'alert' : 'status'}
       aria-busy={status.kind === 'loading'}>{status.text}</p>
  {/if}
  {#if connection}
    <p>{connection.provider}, {connection.destination}: {states[connection.state ?? ''] ?? 'the state is not known now'}</p>
    <form class="fp-form" onsubmit={send}>
      <label class="fp-field"><span>Message</span>
        <input class="fp-input" bind:value={draft} maxlength="200" required autocomplete="off" /></label>
      <div class="fp-actions"><button class="fp-button" data-variant="primary" type="submit">Send</button></div>
    </form>
  {/if}
  {#if providers.length}
    <form class="fp-form" onsubmit={connect}>
      <label class="fp-field"><span>Application</span>
        <select class="fp-input" bind:value={provider} onchange={choose} required>
          <option value="">Choose</option>
          {#each providers as item (item.pluginId)}<option value={item.pluginId}>{item.name}</option>{/each}
        </select></label>
      <label class="fp-field"><span>Destination</span>
        <select class="fp-input" bind:value={destination} required disabled={!destinations.length}>
          <option value="">Choose</option>
          {#each destinations as item (item.destinationId)}<option value={item.destinationId}>{item.label}</option>{/each}
        </select></label>
      <div class="fp-actions"><button class="fp-button" type="submit">Request connection</button></div>
    </form>
  {:else if status?.kind !== 'loading'}
    <p class="fp-hint">No application that receives email is available to you.</p>
  {/if}
  {#if messages.length}
    <ul>
      {#each messages as message (message.id)}
        <li>
          {message.text}: {message.state}{message.code ? ` (${message.code})` : ''}
          {#if message.mayHaveArrived}It may have arrived already.{/if}
          {#if message.state === 'held'}
            <button class="fp-button" type="button" onclick={() => decide(message, 'queued')}>Try again: {message.text}</button>
            <button class="fp-button" type="button" onclick={() => decide(message, 'discarded')}>Give up: {message.text}</button>
          {/if}
        </li>
      {/each}
    </ul>
  {/if}
</section>
