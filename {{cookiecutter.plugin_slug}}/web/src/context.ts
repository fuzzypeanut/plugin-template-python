// The Shell mount contract (mount API 1.x). Mirrors MountContext in the FuzzyPeanut TypeScript SDK
// (components/sdk-typescript/src/index.ts); the Shell supplies these values when it mounts the module.
export interface MountContext {
  /** Current organization ID. */
  organization: string
  /** The signed-in member. */
  user: Readonly<{actorId: string}>
  /** This plugin's API route prefix, e.g. /api/v1/plugins/<plugin id>. */
  route: string
  /** Application-relative workspace location. */
  location?: string
  /** Subscribe to optional capability bindings; absence means unavailable. Returns an unsubscribe function. */
  subscribeOptionalCapabilities?: (listener: (bindings: Readonly<Record<string, string>>) => void) => () => void
  /** Navigate within this application. */
  navigate?: (relativePath: string) => boolean
  /** Aborted when the module is unmounted. Attach all work to it. */
  signal: AbortSignal
  /** Same-origin JSON request to this plugin's own API, relative to `route`. Throws {status, code} on failure. */
  request: <T>(relativePath: string, options?: RequestInit) => Promise<T>
}

export interface MountHandle {
  unmount(): void | Promise<void>
}
