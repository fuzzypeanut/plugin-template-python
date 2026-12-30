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
  /**
   * Contextual actions 1.0.0: the Shell renders the actions other applications contribute to one of this
   * application's own extension points into `element`. `values` is called at the moment of a click. Returns the
   * function that removes the menu. Absent when the Shell offers no contextual actions.
   */
  actions?: {
    mount(element: HTMLElement, options: {point: string; values: () => Readonly<Record<string, string>>}): () => void
    /** The applications that offer this member an action on a point, once each. Returns an unsubscribe function. */
    subscribeProviders?: (point: string, listener: (providers: readonly string[]) => void) => () => void
  }
  /** A one-shot contextual action this application contributed and the member chose. The values are untrusted input. */
  action?: Readonly<{handler: string; values: Readonly<Record<string, string>>}>
  /**
   * Other applications that provide an interface this application consumes, with this member's own access. Absent when
   * the platform does not offer it, and in a dialog of another application. See contracts/services/v1.md, "In the
   * member's browser".
   */
  services?: {
    /** The providers of an interface that this application consumes, for this member, read now. */
    providers(interfaceId: string, major: number): Promise<{pluginId: string; name: string; version: string}[]>
    /** One operation that the interface marks for browsers. Names a plugin, never an address. */
    request(pluginId: string, interfaceId: string, major: number, path: string,
      options?: RequestInit & {maxBytes?: number}): Promise<Response>
  }
  /** Aborted when the module is unmounted. Attach all work to it. */
  signal: AbortSignal
  /** Same-origin JSON request to this plugin's own API, relative to `route`. Throws {status, code} on failure. */
  request: <T>(relativePath: string, options?: RequestInit) => Promise<T>
}

export interface MountHandle {
  unmount(): void | Promise<void>
}
