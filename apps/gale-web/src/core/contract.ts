// The core's contract at run time, for tests and the harness only (no screen imports this file):
// conform() checks a reply against src/core/core-api.json the way appliance-core's
// tests/test_core_api.cpp checks the core's own replies. A field the reply has and the contract
// does not declare, a required field it lacks, or a field of the wrong type is an error.
import contract from './core-api.json' with { type: 'json' };
import type { ContractCommand } from './core-api.gen';

interface TypeSpec { fields?: Record<string, string>; optional?: string[]; open?: boolean }
interface CommandSpec { class: 'read' | 'change'; change_when?: string[]; reply?: TypeSpec }
const TYPES = contract.types as unknown as Record<string, TypeSpec>;
const COMMANDS = contract.commands as unknown as Record<string, CommandSpec>;

function trimParens(t: string): string {
  t = t.trim();
  while (t.startsWith('(') && t.endsWith(')')) {
    let d = 0;
    let whole = true;
    for (let i = 0; i < t.length; i++) {
      d += t[i] === '(' ? 1 : t[i] === ')' ? -1 : 0;
      if (d === 0 && i < t.length - 1) whole = false;
    }
    if (!whole) break;
    t = t.slice(1, -1);
  }
  return t;
}
function alternatives(t: string): string[] {
  const out: string[] = [];
  let d = 0;
  let start = 0;
  for (let i = 0; i < t.length; i++) {
    if (t[i] === '(') d++;
    else if (t[i] === ')') d--;
    else if (t[i] === '|' && d === 0) {
      out.push(t.slice(start, i));
      start = i + 1;
    }
  }
  out.push(t.slice(start));
  return out;
}

function object(v: Record<string, unknown>, spec: TypeSpec, path: string, errs: string[]): void {
  const fields = spec.fields ?? {};
  const opt = new Set(spec.optional ?? []);
  for (const [k, x] of Object.entries(v)) {
    if (!(k in fields)) {
      if (!spec.open) errs.push(`${path}.${k}: a field the contract does not declare`);
      continue;
    }
    check(x, fields[k], `${path}.${k}`, errs);
  }
  for (const k of Object.keys(fields)) if (!opt.has(k) && !(k in v)) errs.push(`${path}.${k}: required by the contract, missing`);
}

function check(v: unknown, type: string, path: string, errs: string[]): void {
  const t = trimParens(type);
  const alts = alternatives(t);
  if (alts.length > 1) {
    let best: string[] | null = null;
    for (const a of alts) {
      const e: string[] = [];
      check(v, a, path, e);
      if (!e.length) return;
      if (!best || e.length < best.length) best = e;
    }
    for (const e of best!) errs.push(`${e} (as one of ${t})`);
    return;
  }
  if (t.endsWith('[]')) {
    if (!Array.isArray(v)) return void errs.push(`${path}: not a list (${t})`);
    v.forEach((x, i) => check(x, t.slice(0, -2), `${path}[${i}]`, errs));
    return;
  }
  if (t === 'any') return;
  if (t === 'null') return void (v !== null && errs.push(`${path}: not null`));
  if (t === 'string') return void (typeof v !== 'string' && errs.push(`${path}: not a string`));
  if (t === 'number') return void (typeof v !== 'number' && errs.push(`${path}: not a number`));
  if (t === 'bool') return void (typeof v !== 'boolean' && errs.push(`${path}: not a bool`));
  const spec = TYPES[t];
  if (!spec) return void errs.push(`${path}: the contract names no type ${t}`);
  if (!v || typeof v !== 'object' || Array.isArray(v)) return void errs.push(`${path}: not an object (${t})`);
  object(v as Record<string, unknown>, spec, path, errs);
}

/** The reply's breaks of the contract, [] when it conforms or the command declares no reply. */
export function conform(cmd: ContractCommand | string, reply: Record<string, unknown>): string[] {
  const spec = COMMANDS[cmd]?.reply;
  if (!spec) return [];
  const errs: string[] = [];
  object(reply, spec, cmd, errs);
  return errs;
}

/** The commands whose reply the contract declares. */
export const DECLARED_REPLIES = Object.keys(COMMANDS).filter((c) => COMMANDS[c].reply) as ContractCommand[];
