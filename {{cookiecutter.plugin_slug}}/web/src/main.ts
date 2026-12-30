import {mount as mountComponent, unmount} from 'svelte'
import Greeting from './Greeting.svelte'
{%- if cookiecutter.example == "provides-service" %}
import Records from './Records.svelte'
{%- elif cookiecutter.example == "uses-service" %}
import Outbox from './Outbox.svelte'
{%- endif %}
import type {MountContext, MountHandle} from './context'

// Injected by vite.config.mjs: this module's own CSS, scoped by Svelte to its components.
declare const pluginStyles: string

/** Entry point the Shell calls. Render into `target` only, and undo everything in unmount(). */
export async function mount(target: HTMLElement, context: MountContext): Promise<MountHandle> {
  const document = target.ownerDocument
  const stylesheet = new CSSStyleSheet()
  stylesheet.replaceSync(pluginStyles)
  document.adoptedStyleSheets = [...document.adoptedStyleSheets, stylesheet]
  const detach = () => {
    document.adoptedStyleSheets = document.adoptedStyleSheets.filter(sheet => sheet !== stylesheet)
  }
  try {
{%- if cookiecutter.example == "none" %}
    const instance = mountComponent(Greeting, {target, props: {context}})
    return {async unmount() { try { await unmount(instance) } finally { detach() } }}
{%- else %}
    const instances = [Greeting, {% if cookiecutter.example == "provides-service" %}Records{% else %}Outbox{% endif %}].map(view => mountComponent(view, {target, props: {context}}))
    return {async unmount() { try { await Promise.all(instances.map(view => unmount(view))) } finally { detach() } }}
{%- endif %}
  } catch (error) {
    detach()
    throw error
  }
}
