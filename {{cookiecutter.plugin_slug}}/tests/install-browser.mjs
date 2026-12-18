// Run by tests/install.sh in the platform's browser test image, after the platform's own `suite-browser.mjs enroll`
// enrolled the first administrator (/state/account.json, /state/session.json). With /state/install.json (the
// test-only values tools/release.sh dry-run wrote), the administrator, in the Administrative Shell only:
//   1. adds the plugin's local directory source, trusted by its index key fingerprint;
//   2. trusts the publisher key for the plugin's namespace, by its fingerprint;
//   3. installs the plugin with one confirmation, allowing members to use it, and waits until it is installed.
// Then, in the workspace Shell: the plugin's route answers through the Gateway and stores data in the plugin's
// provisioned database; for an application, its signed module mounts and shows that data.
import assert from 'node:assert/strict'
import {createHmac, randomUUID} from 'node:crypto'
import {readFile} from 'node:fs/promises'
import {chromium} from 'playwright-core'

const origin = process.env.FP_APP_ORIGIN
const admin = process.env.FP_ADMIN_ORIGIN
const organization = process.env.FP_ORGANIZATION
const plugin = JSON.parse(await readFile('/state/install.json', 'utf8'))
const account = JSON.parse(await readFile('/state/account.json', 'utf8'))
const pass = text => console.log('PASS ' + text)

// Chromium aborts a navigation with ERR_NETWORK_CHANGED while Docker attaches containers on the test host.
async function open(page, url) {
  for (let attempt = 1; ; attempt++) {
    try {
      return await page.goto(url)
    } catch (error) {
      if (attempt >= 5 || !String(error?.message).includes('net::ERR_NETWORK_CHANGED')) throw error
      await new Promise(resolve => setTimeout(resolve, 2000))
    }
  }
}
function totp(input) {
  const alphabet = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ234567'
  const bits = input.toUpperCase().replace(/[^A-Z2-7]/g, '').split('').map(c => alphabet.indexOf(c).toString(2).padStart(5, '0')).join('')
  const secret = Buffer.from((bits.match(/.{8}/g) || []).map(value => parseInt(value, 2)))
  const time = Buffer.alloc(8)
  time.writeBigUInt64BE(BigInt(Math.floor(Date.now() / 30_000)))
  const hash = createHmac('sha1', secret).update(time).digest()
  return String((hash.readUInt32BE(hash[19] & 15) & 0x7fffffff) % 1_000_000).padStart(6, '0')
}
// Each authenticator code is accepted once; enrollment used the current one, so wait for the next interval.
async function freshCode(key) {
  await new Promise(resolve => setTimeout(resolve, 30_000 - Date.now() % 30_000 + 500))
  return totp(key)
}

const browser = await chromium.launch({args: ['--no-sandbox']})
const failures = []
try {
  const shellContext = await browser.newContext({ignoreHTTPSErrors: true, viewport: {width: 1440, height: 900}, reducedMotion: 'reduce'})
  const shell = await shellContext.newPage()
  shell.setDefaultTimeout(30000)
  shell.on('pageerror', error => failures.push(error.message))
  await open(shell, admin)
  await shell.getByLabel('Sign-in name').fill(account.login)
  await shell.getByLabel('Password', {exact: true}).fill(account.password)
  await shell.getByLabel('Verification code').fill(await freshCode(account.key))
  const signedIn = shell.waitForResponse(response => response.url().endsWith('/api/v1/auth/local/login'))
  await shell.getByRole('button', {name: 'Sign in', exact: true}).click()
  assert.equal((await signedIn).status(), 200)
  const nav = shell.getByRole('navigation', {name: 'Workspace'})
  const organizations = nav.getByRole('combobox', {name: 'Organization'})
  if (await organizations.count()) await organizations.selectOption(organization)

  await nav.getByRole('button', {name: 'Sources', exact: true}).click()
  await shell.getByLabel('Source name').fill(plugin.source)
  await shell.getByLabel('Source address').fill(`file:///sources/${plugin.source}/`)
  await shell.getByLabel('Index key fingerprint (SHA-256)').fill(plugin.indexFingerprint)
  await shell.keyboard.press('Enter')
  const sourceDialog = shell.getByRole('dialog', {name: 'Add source'})
  await sourceDialog.getByText(plugin.indexFingerprint, {exact: true}).waitFor()
  await sourceDialog.getByRole('button', {name: 'Confirm source change'}).click()
  await shell.getByRole('status').filter({hasText: `Added source ${plugin.source}.`}).waitFor()
  pass(`the Administrative Shell added the source ${plugin.source}, trusted by its index key fingerprint`)

  await nav.getByRole('button', {name: 'Publishers', exact: true}).click()
  await shell.getByLabel('Key ID').fill(plugin.keyId)
  await shell.getByLabel('Publisher', {exact: true}).fill(plugin.publisher)
  await shell.getByLabel('Namespace').fill(plugin.namespace)
  await shell.getByLabel('Public key (Ed25519, base64url)').fill(plugin.publisherKey)
  await shell.getByLabel('Key fingerprint (SHA-256)').fill(plugin.publisherFingerprint)
  await shell.getByRole('button', {name: 'Review publisher'}).click()
  const trustDialog = shell.getByRole('dialog', {name: 'Trust publisher'})
  await trustDialog.getByText(plugin.publisherFingerprint, {exact: true}).waitFor()
  await trustDialog.getByRole('checkbox').check()
  await trustDialog.getByRole('button', {name: 'Trust publisher'}).click()
  await shell.getByRole('status').filter({hasText: `Trusted ${plugin.publisher} for ${plugin.namespace}.`}).waitFor()
  pass(`the Administrative Shell trusted the publisher key ${plugin.keyId} for ${plugin.namespace} by its fingerprint`)

  await nav.getByRole('button', {name: 'Available plugins', exact: true}).click()
  const install = shell.getByRole('table', {name: 'Available plugins'})
    .getByRole('button', {name: `Install ${plugin.name} ${plugin.version}`, exact: true})
  try {
    await install.waitFor({timeout: 180_000})
  } finally {
    await shell.screenshot({path: '/evidence/available.png'})
  }
  await install.click()
  const dialog = shell.getByRole('dialog', {name: 'Review plugin installation'})
  const architecture = dialog.getByLabel('Architecture')
  if (await architecture.count()) await architecture.selectOption(plugin.architecture)
  await dialog.getByText(`${plugin.pluginId}.use`, {exact: true}).waitFor({timeout: 120_000})
  if (plugin.frontend) await dialog.getByLabel('Allow the signed frontend to run in the application Shell').check()
  await dialog.getByLabel(`Allow members to open ${plugin.name}`).check()
  await dialog.getByLabel('Group').selectOption('members')
  await dialog.getByRole('button', {name: 'Confirm installation'}).click()
  await dialog.waitFor({state: 'hidden'})
  const row = shell.getByRole('table', {name: 'Installation progress'}).getByRole('row').filter({hasText: plugin.pluginId})
  try {
    await row.getByText('Installed').waitFor({timeout: 600_000})
  } finally {
    await shell.screenshot({path: '/evidence/install.png'})
  }
  pass(`one confirmation installed ${plugin.pluginId} ${plugin.version} for ${plugin.architecture}: fetched, verified, admitted, provisioned, enrolled and activated by the platform`)
  await shellContext.close()

  const context = await browser.newContext({ignoreHTTPSErrors: true, viewport: {width: 1440, height: 900},
    reducedMotion: 'reduce', storageState: '/state/session.json'})
  const call = async (method, path, data) => {
    const headers = {'X-FP-Organization': organization, Origin: origin}
    if (method !== 'GET') headers['Idempotency-Key'] = randomUUID()
    const response = await context.request.fetch(`${origin}/api/v1/plugins/${plugin.pluginId}${path}`, {method, data, headers})
    assert.equal(response.status(), 200, `${method} ${path}: ${response.status()} ${await response.text()}`)
    return response.json()
  }
  assert.equal((await call('GET', '/greeting')).message, 'Hello, world!')
  const message = 'Installed from a signed source'
  assert.equal((await call('PUT', '/greeting', {message})).revision, 1)
  assert.equal((await call('GET', '/greeting')).message, message)
  pass(`${plugin.frontend ? 'the application route' : 'the provider capability route'} answered through the Gateway after Authorization allowed the member, and kept data in its provisioned database`)

  if (plugin.frontend) {
    const tab = await context.newPage()
    tab.setDefaultTimeout(30000)
    tab.on('pageerror', error => failures.push(error.message))
    const loaded = tab.waitForResponse(response => response.url().endsWith(`/api/v1/plugins/${plugin.pluginId}/greeting`), {timeout: 60000})
    await open(tab, `${origin}/apps/${encodeURIComponent(organization)}/${plugin.pluginId}`)
    assert.equal((await loaded).status(), 200)
    try {
      await tab.getByRole('heading', {name: message}).waitFor()
      await tab.getByLabel('Your greeting').waitFor()
    } finally {
      await tab.screenshot({path: '/evidence/application.png'})
    }
    pass('the signed frontend module mounted in the workspace Shell and showed the greeting from the plugin route')
  }
  await context.close()
  assert.deepEqual(failures, [], 'no page errors')
} finally {
  await browser.close()
}
