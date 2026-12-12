// The stub core's guide (W4), in the real core's shapes (appliance-core 76390b1 src/guide.cpp
// handle, checked against the running core: see the README, "Against the real core"). Dev and
// tests only: a production build has no stub. Its pages are the core's own (src/core/core-guide,
// a copy of the core's guide/ folder); gale-web itself holds no guide text and draws `lines`.

import type { CoreReply, CoreRequest } from './types';

interface Page {
  id: string;
  title: string;
  kind: string;
  screens: string[];
  help: string;
  keys: { key: string; what: string }[];
  text: string;
  example: string;
  see: string[];
  written: string;
  source?: string;
}

/**
 * The core's own guide pages (appliance-core guide/*.page), copied by scripts/core-guide.mjs sync
 * and compared with the core's by its check. Alex, 2026-12-06: "Delete, stub reads core". A screen
 * the core has no page for gets found: false and the MAIN page, as the core's guide_help does.
 */
export const CORE_PAGES: Record<string, string> = import.meta.glob('./core-guide/*.page', { query: '?raw', import: 'default', eager: true });

/** Forms and message types the stub makes pages from (FORM-<id>, TYPE-<id>). */
const FORMS: [string, string][] = [['SETUP', 'Practice station form'], ['CARD_SAVE', 'Practice card form'], ['KEYMASTER', 'Practice keymaster form'],
  ['BUNDLE_LOAD', 'Practice bundle form'], ['SCHEDULE', 'Practice schedule form'], ['KEY_OPEN', 'Practice key tape form'],
  // The practice forms of stub-forms.ts.
  ['CARD_SEND', 'Practice send-your-card form'], ['CARD_CHECK', 'Practice card check form'], ['BOOK', 'Practice station book form'],
  ['BUNDLE_SEND', 'Practice bundle send form'], ['BACKUP', 'Practice backup form'], ['NET_TAPE', 'Practice key tape form'], ['WX_NET', 'Practice changed form']];
const TYPES: [string, string][] = [['GENADMIN_SIMPLE', 'Practice general admin'], ['FREE_FORM', 'Practice free form']];

/** The core's page parser, as much of it as the pages use (guide.cpp parse). */
export function parsePage(text: string): Page | { error: string } {
  const p: Page = { id: '', title: '', kind: 'screen', screens: [], help: '', keys: [], text: '', example: '', see: [], written: text };
  const lines = text.replace(/\r/g, '').split('\n');
  for (let i = 0; i < lines.length; i++) {
    const l = lines[i];
    const [word, ...rest] = l.trim().split(/\s+/);
    const tail = l.trim().slice(word.length).trim();
    if (!word || word.startsWith(';')) continue;
    if (word === 'PAGE') p.id = tail.toUpperCase();
    else if (word === 'TITLE') p.title = tail;
    else if (word === 'KIND') p.kind = tail;
    else if (word === 'SCREENS') p.screens = rest.map((x) => x.toUpperCase());
    else if (word === 'HELP') p.help = tail;
    else if (word === 'KEY') p.keys.push({ key: rest[0] ?? '', what: rest.slice(1).join(' ') });
    else if (word === 'SEE') p.see = rest.map((x) => x.toUpperCase());
    else if (word === 'BEGIN_TEXT' || word === 'BEGIN_EXAMPLE') {
      const body: string[] = [];
      for (i++; i < lines.length && lines[i].trim() !== 'END'; i++) body.push(lines[i]);
      if (word === 'BEGIN_TEXT') p.text = body.join('\n');
      else p.example = body.join('\n');
    } else return { error: `line ${i + 1}: unknown word ${word}` };
  }
  if (!/^[A-Z0-9_-]+$/.test(p.id)) return { error: 'the page needs a PAGE line with its id (letters, digits, - and _)' };
  if (/^(FORM|TYPE)-/.test(p.id)) return { error: `${p.id} is made from its template: open the form or message type instead` };
  if (!p.title) return { error: 'the page needs a TITLE' };
  // The core's check is the compose one; a practice stand-in: a number with a decimal point and 3 or more places.
  if (/\b\d+\.\d{3,}\b/.test(text)) return { error: 'a page may not hold a frequency' };
  return p;
}

function made(kind: 'form' | 'type', id: string, title: string): Page {
  const pid = `${kind === 'form' ? 'FORM' : 'TYPE'}-${id}`;
  return {
    id: pid, title, kind, screens: kind === 'form' ? [pid] : [], help: '', keys: [], text: `Practice text made from the ${kind} ${id}.`, example: '',
    see: kind === 'form' ? [] : ['MSG-COMPOSE'], written: '', source: `${kind === 'form' ? 'form' : 'message type'} ${id}`,
  };
}

/** The page laid out as the core does (guide.cpp lines_of), without its 78-column wrap. */
function linesOf(p: Page, training: boolean): string[] {
  const L: string[] = [];
  if (training) L.push('TRAINING: practice traffic only. Nothing here goes on the air.');
  L.push(p.title, '='.repeat(Math.min(p.title.length, 78)), '', ...p.text.split('\n'));
  if (p.keys.length) {
    const w = Math.max(...p.keys.map((k) => k.key.length));
    L.push('', 'Keys:', ...p.keys.map((k) => `  ${k.key.padEnd(w + 2)}${k.what}`));
  }
  if (p.example) L.push('', 'Example:', ...p.example.split('\n'));
  if (p.see.length) L.push('', `See also: ${p.see.join(', ')}`);
  return L;
}

function write(p: Page, origin: string, training: boolean): Record<string, unknown> {
  return {
    id: p.id, title: p.title, kind: p.kind, help: p.help, screens: p.screens, keys: p.keys, text: p.text, example: p.example, see: p.see, origin,
    ...(p.source ? { source: p.source } : {}), lines: linesOf(p, training),
  };
}

export interface GuideCtx {
  training: boolean;
  /** The station has its call and keys. */
  callSet: boolean;
  /** The operator has sent a message of their own. */
  sentOwn: boolean;
}

export class StubGuide {
  /** Pages written on the box: id -> text. They win over the built-in one until reset. */
  edited = new Map<string, string>();
  /** Questions answered so far: the practice question_id. */
  private asked = 0;
  /** The conversations the practice runner has started (help_ask `thread`). */
  private threads = new Set<string>();

  private builtIn(): Map<string, Page> {
    const m = new Map<string, Page>();
    for (const t of Object.values(CORE_PAGES)) {
      const p = parsePage(t);
      if (!('error' in p)) m.set(p.id, p);
    }
    return m;
  }

  private entries(): { p: Page; origin: string }[] {
    const all = this.builtIn();
    const out = new Map<string, { p: Page; origin: string }>();
    for (const [id, p] of all) out.set(id, { p, origin: 'built in' });
    for (const [id, text] of this.edited) {
      const p = parsePage(text);
      if ('error' in p) continue;
      out.set(id, { p, origin: all.get(id)?.written === text ? 'built in' : 'edited here' });
    }
    return [...out.values()].sort((a, b) => (a.p.id < b.p.id ? -1 : 1));
  }

  private find(id: string): { p: Page; origin: string } | null {
    const u = id.toUpperCase();
    if (u.startsWith('FORM-')) {
      const f = FORMS.find(([x]) => `FORM-${x}` === u);
      return f ? { p: made('form', f[0], f[1]), origin: 'built in' } : null;
    }
    if (u.startsWith('TYPE-')) {
      const t = TYPES.find(([x]) => `TYPE-${x}` === u);
      return t ? { p: made('type', t[0], t[1]), origin: 'built in' } : null;
    }
    return this.entries().find((e) => e.p.id === u) ?? null;
  }

  private steps(c: GuideCtx) {
    const s = [
      ['SETUP', 'Give the box your call', 'SETUP', 'FORM-SETUP'], ['CARD', 'Show your card to your keymaster', 'CARD_SAVE', 'FORM-CARD_SAVE'],
      ['KEYMASTER', 'Choose whose authority you take', 'KEYMASTER', 'FORM-KEYMASTER'], ['CHANNELS', 'Enter your channels', 'BUNDLE_LOAD', 'FORM-BUNDLE_LOAD'],
      ['SCHEDULE', 'Know when your nets meet', 'SCHEDULE', 'FORM-SCHEDULE'], ['KEYS', 'Load your key tape', 'KEY_OPEN', 'FORM-KEY_OPEN'],
      ['FIRST', 'Send your first message', '', 'MSG-COMPOSE'],
    ];
    return s.map(([id, title, form, screen], i) => ({
      n: i + 1, id, title, form, screen, how: `Practice: how to do ${id}.`, done: id === 'SETUP' ? c.callSet : id === 'FIRST' ? c.sentOwn : false,
    }));
  }

  handle(req: CoreRequest, c: GuideCtx): CoreReply {
    const s = (k: string) => (req[k] === undefined ? '' : String(req[k]));
    const t = c.training;
    switch (req.cmd) {
      case 'guide_list':
        return {
          ok: true, training: t,
          pages: [
            ...this.entries().map((e) => ({ id: e.p.id, title: e.p.title, kind: e.p.kind, origin: e.origin, screens: e.p.screens })),
            ...FORMS.map(([id, title]) => ({ id: `FORM-${id}`, title, kind: 'form', origin: 'built in', screens: [`FORM-${id}`] })),
            ...TYPES.map(([id, title]) => ({ id: `TYPE-${id}`, title, kind: 'type', origin: 'built in', screens: [] })),
          ],
        };
      case 'guide_get':
      case 'guide_help': {
        const asked = (req.cmd === 'guide_get' ? s('id') : s('screen')).toUpperCase();
        if (!asked) return { ok: false, error: req.cmd === 'guide_get' ? 'name the page (id)' : 'name the screen (screen)' };
        let e = req.cmd === 'guide_get' ? this.find(asked) : null;
        if (req.cmd === 'guide_help') {
          if (asked.startsWith('FORM-')) e = this.find(asked);
          e = e ?? this.entries().find((x) => x.p.screens.includes(asked)) ?? this.find(asked);
        }
        if (!e) {
          const main = this.find('MAIN')!;
          return { ok: true, found: false, asked, training: t, page: write(main.p, 'built in', t) };
        }
        const out: CoreReply = { ok: true, found: true, asked, training: t, page: write(e.p, e.origin, t) };
        if (req.cmd === 'guide_help' && s('type')) {
          const ty = this.find(`TYPE-${s('type')}`);
          if (ty) out.type = write(ty.p, 'built in', t);
        }
        return out;
      }
      case 'guide_start': {
        const steps = this.steps(c);
        const next = steps.find((x) => !x.done);
        const start = this.find('START')!;
        return {
          ok: true, training: t, done: steps.filter((x) => x.done).length, of: steps.length, steps,
          ...(next ? { next: next.id, next_title: next.title, next_screen: next.screen } : { next: '', next_title: 'Every step is done' }),
          page: write(start.p, start.origin, t),
        };
      }
      case 'guide_page_get': {
        const id = s('id').toUpperCase();
        if (/^(FORM|TYPE)-/.test(id)) return { ok: false, error: `${id} is made from its template: open the form or message type instead` };
        const e = this.find(id);
        if (!e) return { ok: false, error: `no page ${id}` };
        return { ok: true, id: e.p.id, origin: e.origin, text: e.p.written, training: t };
      }
      case 'guide_page_put': {
        const text = s('text').endsWith('\n') ? s('text') : `${s('text')}\n`;
        const p = parsePage(text);
        if ('error' in p) return { ok: false, error: p.error };
        const old = this.find(p.id);
        if (old && old.p.written === text) return { ok: true, id: p.id, result: 'same', training: t };
        this.edited.set(p.id, text);
        return { ok: true, id: p.id, result: old ? 'replaced' : 'added', training: t };
      }
      case 'guide_page_reset': {
        const id = s('id').toUpperCase();
        const had = this.edited.delete(id);
        return { ok: true, id, reset: had, training: t };
      }
    }
    return { ok: false, error: `unknown guide call ${req.cmd}` };
  }

  /**
   * help_ask (#167), in the real core's shapes (docs/api.md, help_ask): the runner's answer as it
   * came. `status` is what the test wants the practice runner to say: `answered` (a fixed answer
   * that highlights one real element of the screen it was asked from), `not-reachable` or `refused`
   * (both with no lines, as the core gives them; the words are the language sheet's).
   */
  ask(req: CoreRequest, status: HelpStatus): CoreReply {
    const question = req.question === undefined ? '' : String(req.question).trim();
    if (!question) return { ok: false, error: 'name the question (question)' };
    const bad = { ok: false, error: 'screen is not the JSON text of {id, lines, elements}' };
    let snap: { id?: unknown; lines?: unknown; elements?: unknown };
    try {
      snap = JSON.parse(String(req.screen ?? ''));
    } catch {
      return bad;
    }
    if (!snap || typeof snap !== 'object' || typeof snap.id !== 'string' || !Array.isArray(snap.lines) || !Array.isArray(snap.elements)) return bad;
    // A follow-up (the protocol's threads): `thread` continues a conversation, one the stub does not know
    // starts a new one; `choice` (1 to 9) needs the thread, and `question` then holds the choice's label.
    const thread = req.thread === undefined ? '' : String(req.thread);
    const choice = req.choice === undefined ? 0 : Number(req.choice);
    if (req.choice !== undefined && (!Number.isInteger(choice) || choice < 1 || choice > 9)) return { ok: false, error: 'choice is a number from 1 to 9' };
    if (choice && !thread) return { ok: false, error: 'a choice needs the thread of the answer it was picked from (thread)' };
    const base = { ok: true, version: '1', question_id: `practice-${++this.asked}` };
    if (status !== 'answered') return { ...base, status, lines: [], ...(thread ? { thread } : {}) };
    const mine = this.threads.has(thread) ? thread : `practice-thread-${this.threads.size + 1}`;
    this.threads.add(mine);
    const ids = (snap.elements as { testid?: unknown }[]).map((e) => String(e?.testid ?? '')).filter(Boolean);
    // One real element of that screen: its title when it has one, else the first.
    const pick = ids.find((x) => /-title$/.test(x)) ?? ids[0];
    const marks = pick ? { highlights: [{ testid: pick, step: 1 }] } : {};
    if (choice) {
      return { ...base, status: 'answered', thread: mine, lines: [`Practice answer for choice ${choice}: ${question}.`, pick ? 'The part to look at is outlined.' : 'Nothing on this screen to point at.'], ...marks };
    }
    // An unclear question (the stub says: one with "mode" in it) gets three choices.
    if (/mode/i.test(question)) {
      return {
        ...base, status: 'answered', thread: mine, lines: ['Which do you mean?'],
        choices: [{ n: 1, label: 'The radio mode' }, { n: 2, label: 'The message mode' }, { n: 3, label: 'The station mode' }],
      };
    }
    return {
      ...base, status: 'answered', thread: mine,
      lines: [`Practice answer for ${snap.id}.`, pick ? 'The part to look at is outlined.' : 'Nothing on this screen to point at.'],
      ...marks,
    };
  }
}

/** What the practice help runner says (the stub's `helpStatus`; the protocol's answer.status). */
export type HelpStatus = 'answered' | 'not-reachable' | 'refused';
