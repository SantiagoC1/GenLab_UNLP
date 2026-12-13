/**
 * Whether the person left the side menu collapsed to icons. It is kept per user in localStorage;
 * if the storage is not available (private mode, blocked) the menu is simply expanded.
 */
const KEY_PREFIX = 'genlab.sidebar-collapsed:'

export function readSidebarCollapsed(userKey: string): boolean {
  try {
    return localStorage.getItem(KEY_PREFIX + userKey) === '1'
  } catch {
    return false
  }
}

export function saveSidebarCollapsed(userKey: string, collapsed: boolean): void {
  try {
    localStorage.setItem(KEY_PREFIX + userKey, collapsed ? '1' : '0')
  } catch {
    // Nothing to do: the choice only lasts until the page is reloaded.
  }
}
