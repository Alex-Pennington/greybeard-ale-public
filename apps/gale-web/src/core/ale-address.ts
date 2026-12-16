// MIL-STD-188-141B A.5.2.4 and A.5.5.4.3. Preserve call order throughout.
export type AleKind = 'individual' | 'group' | 'allcall' | 'anycall';

export function aleKind(to: unknown): AleKind | null {
  if (typeof to !== 'string') return null;
  if (to === '@?@') return 'allcall';
  if (to === '@@?') return 'anycall';
  const members = to.split(',');
  if (new Set(members).size !== members.length ||
      new Set(members.map(a => a.slice(0, 3))).size > 5 ||
      members.reduce((n, a) => n + Math.ceil(a.length / 3), 0) > 12) return null;
  if (members.every(a => /^[A-Z0-9]{1,15}$/.test(a))) return members.length === 1 ? 'individual' : 'group';
  if (members.every(a => /^@[A-Z0-9]@$/.test(a))) return 'allcall';
  if (members.every(a => /^@[@A-Z0-9][A-Z0-9]$/.test(a))) return 'anycall';
  return null;
}
