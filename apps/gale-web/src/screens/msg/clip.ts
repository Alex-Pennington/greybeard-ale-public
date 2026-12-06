// The app's own paste buffer (coordinator ruling on W1, point 6). MSG-VIEW's y (copy groups)
// always puts the groups here, as well as on the system clipboard when that takes them, which
// in the kiosk it may not. Compose's Ctrl+Shift+V pastes from here. In memory only, like
// gale-term's own clipboard (tools/gale_term.py copy_groups and v).

let buffer = '';

export function setClip(text: string): void {
  buffer = text;
}

export function getClip(): string {
  return buffer;
}
