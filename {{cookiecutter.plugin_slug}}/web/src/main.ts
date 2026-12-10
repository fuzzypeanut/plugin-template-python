import {mount as mountComponent, unmount} from 'svelte'
import Greeting from './Greeting.svelte'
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
    const instance = mountComponent(Greeting, {target, props: {context}})
    return {async unmount() { try { await unmount(instance) } finally { detach() } }}
  } catch (error) {
    detach()
    throw error
  }
}
