const isMac = /Mac|iPhone|iPad/.test(navigator.userAgent);

/** The key that starts a shortcut on this computer, as people read it. */
export const MOD = isMac ? '⌘' : 'Ctrl ';
