#!/usr/bin/env node
// Fails the build when dist/ could reach any host but the core (spec section 0: "grep dist/
// for http:// and https:// outside 127.0.0.1; fail on any hit").
//
// Every file is read as bytes and scanned as text in each encoding the build can produce
// (latin1 over the raw bytes, UTF-8, UTF-16LE and UTF-16BE), then again with JavaScript, JSON
// and HTML escapes undone ("https:\/\/", "\u0068ttps://", "&#x2F;"). Each URL found is
// parsed, not matched by eye:
//  - http(s): none at all. The app is served from its own origin and uses relative paths;
//    the spec needs no http URL inside dist/ (the kiosk's http://127.0.0.1:4101/ is in its
//    systemd unit, not here).
//  - ws(s): exactly ws://127.0.0.1:4101 (the core's WebSocket), no user-info;
//  - any other scheme followed by // (ftp://, file://, ...): a hit;
//  - a scheme a browser would still read as one: "https:\\host" (backslashes) and
//    "https:host" (no slashes);
//  - a protocol-relative "//host" in url(...), import(...), from "...", src=, href=, srcset=,
//    fetch(...), sendBeacon(...) and the like, or any string literal "//name.tld...";
//  - a scheme glued together at run time: "https:" + "//", "ht" + "tps://" and the like.
//
// Not chased: URLs computed at run time (Array.join, template literals, String.fromCharCode,
// atob). The Content-Security-Policy in index.html (vite.config.ts) blocks every connection
// but ws://127.0.0.1:4101 and every script, style, font and image but the app's own, so such
// a URL could be built but not used.
//
// Allowed, and nothing else:
//  - the W3C XML namespace names React DOM compares element namespaces against (identifiers
//    in the DOM standard, never fetched; removing them breaks rendering);
//  - in dist/OFL.txt only (that exact path), the licence's own reference to its FAQ
//    (http://scripts.sil.org/OFL): the licence goes out verbatim, and a text file is never
//    fetched or run.
//
// Usage: node scripts/check-offline.mjs [dir]   (default dist). Exit 0 clean, 1 on a hit,
// 2 when the directory is missing or empty.

import { readdirSync, readFileSync, statSync } from 'node:fs';
import { join, relative, sep } from 'node:path';
import ts from 'typescript';

export const ALLOWED = new Set([
  'http://www.w3.org/1999/xhtml',
  'http://www.w3.org/2000/svg',
  'http://www.w3.org/1998/Math/MathML',
  'http://www.w3.org/1999/xlink',
  'http://www.w3.org/XML/1998/namespace',
  'http://www.w3.org/2000/xmlns/',
]);

/**
 * The stub core never ships (review N11): its station constant (src/core/stub.ts STUB_STATION),
 * its practice tone and its capture_audio marker (src/core/stub-radio.ts STUB_AUDIO_MARK). Any of
 * them in dist/ means the stub was built in, and the build fails.
 */
export const STUB_MARKERS = ['AAM491', 'practice tone', 'gale-web stub capture_audio'];

/** Keyed by the path relative to dist/, with '/' separators. */
export const ALLOWED_IN_FILE = { 'OFL.txt': new Set(['http://scripts.sil.org/OFL']) };

export const CORE_WS = { protocol: 'ws:', hostname: '127.0.0.1', port: '4101' };

// scheme://rest: the scheme is any URL scheme; rest runs to a delimiter a URL can't hold raw.
const SCHEME_URL = /\b([a-z][a-z0-9+.-]{1,15}):\/\/[^\s"'`<>()\\{}|^\[\];,]*/gi;
const PROTOCOL_RELATIVE = [
  /url\(\s*["']?\s*(\/\/[^)"'\s]+)/gi,
  /import\s*\(\s*["'`](\/\/[^"'`]+)/gi,
  /\bfrom\s*["'`](\/\/[^"'`]+)/gi,
  /\b(?:src|href|action|poster|data|srcset|imagesrcset|formaction|ping|background|manifest)\s*=\s*["']?(\/\/[^"'\s>,]+)/gi,
  /\bsrcset\s*=\s*["'][^"']*?[\s,](\/\/[^"'\s,]+)/gi,
  /@import\s+["'](\/\/[^"']+)/gi,
  /\b(?:fetch|sendBeacon|open|WebSocket|EventSource|Worker|SharedWorker|importScripts|Request|Image|Audio|URL)\s*\(\s*["'`](\/\/[^"'`]+)/gi,
  // any string literal that starts with //name.tld: a host, however it is used
  /["'`](\/\/(?:[a-z0-9-]+\.)+[a-z]{2,}(?:[:/?#][^"'`\s]*)?)["'`]/gi,
];
// A scheme a browser still reads as one: backslashes for slashes, or no slashes at all.
const BENT_SCHEME = /\b(?:https?|wss?|ftp):(?:\/)*\\+[^\s"'`<>]*/gi;
const BARE_SCHEME = /\b(?:https?|wss?|ftp):(?![\/\\])[a-z0-9[][^\s"'`<>]*/gi;

/**
 * Minified code may name a variable ws or http, and React's bundle has `{case ws:return 1;`, a
 * switch label, not a URL (W1). Only that exact shape is let through (W1 review leftover 2):
 * the keyword `case` in lower case, at the start of a statement (right after `{`, `}`, `;` or
 * `:`), one space, the scheme as the label, `:`, then a statement that does not read as a host
 * (a name not followed by `.`, `/`, `\`, `@`, `:`, `?` or `#`). So `xcase ws:`, `CASE ws:` and
 * `case ws:evil.example` all still fail.
 *
 * W2 review N4: the shape alone is not enough, because a string can say it too
 * (`"a;case ws:evil"`). So the exception holds only where `code` says the scheme is a real
 * identifier token of the program (codeIdentifiers): never inside a string, a template, a
 * regular expression or a comment. With no `code` (a file that is not JavaScript) it never holds.
 *
 * The same minifier also names a constant ws, and a ternary then reads `a===ws:b.c===...`: the
 * scheme token right after a comparison operator (===, !==, == or !=), then `:` and an identifier
 * that `.` or an operator follows (a comparison branch of a conditional expression, not a URL).
 * The same code-token test applies. Every other bare scheme is still a hit: `ws:host`,
 * `wss:evil.example`, a string that says it, `?ws:host` with no comparison before it.
 */
export function isSwitchLabel(text, index, code = null) {
  if (!code || !code.has(index)) return false;
  const before = text.slice(Math.max(0, index - 6), index);
  if (/(?:===|!==|==|!=)$/.test(before)) {
    const rest = text.slice(index).replace(/^[a-z]+:/i, '');
    return /^[A-Za-z_$][\w$]*(?:\.[A-Za-z_$][\w$]*)*[=!<>+\-*%&|^?,;)\]}]/.test(rest);
  }
  if (!/[{};:]case $/.test(before)) return false;
  const after = text.slice(index).replace(/^[a-z]+:/i, '');
  return /^[A-Za-z_$][\w$]*(?![\w$.\/\\@:?#])/.test(after);
}

const SCHEME_NAMES = new Set(['http', 'https', 'ws', 'wss', 'ftp']);

/**
 * Where JavaScript `text` has an identifier token named like a scheme (http, https, ws, wss,
 * ftp): the set of their start offsets. Parsed by the TypeScript compiler, so string literals,
 * templates, regular expressions and comments are never identifiers. Only these are code.
 */
export function codeIdentifiers(text) {
  const out = new Set();
  if (!/\b(?:https?|wss?|ftp):/i.test(text)) return out;
  const sf = ts.createSourceFile('x.js', text, ts.ScriptTarget.Latest, false, ts.ScriptKind.JS);
  const walk = (n) => {
    if (ts.isIdentifier(n) && SCHEME_NAMES.has(n.text.toLowerCase())) out.add(n.getStart(sf));
    ts.forEachChild(n, walk);
  };
  walk(sf);
  return out;
}

const JS_FILE = /\.(?:m|c)?js$/i;
// A scheme split across string literals: "https:" + "//", "http" + "s://", "ws" + "://".
const SPLIT_SCHEME = /\b(h(?:t(?:t(?:p(?:s)?)?)?)?|w(?:s(?:s)?)?)(:?\/{0,2})["'`]\s*\+\s*["'`]([a-z]*:?\/{0,2})/gi;

function unescape(text) {
  return text
    .replace(/\\u\{([0-9a-f]{1,6})\}/gi, (_, h) => String.fromCodePoint(parseInt(h, 16)))
    .replace(/\\u([0-9a-f]{4})/gi, (_, h) => String.fromCharCode(parseInt(h, 16)))
    .replace(/\\x([0-9a-f]{2})/gi, (_, h) => String.fromCharCode(parseInt(h, 16)))
    .replace(/&#x([0-9a-f]+);?/gi, (_, h) => String.fromCodePoint(parseInt(h, 16)))
    .replace(/&#([0-9]+);?/g, (_, d) => String.fromCodePoint(parseInt(d, 10)))
    .replace(/&colon;/gi, ':')
    .replace(/&sol;/gi, '/')
    .replace(/\\\//g, '/');
}

/** Why `raw` is not allowed, or null when it is. */
export function urlProblem(raw, file = '') {
  if (ALLOWED.has(raw)) return null;
  if (ALLOWED_IN_FILE[file]?.has(raw)) return null;
  let u;
  try {
    u = new URL(raw);
  } catch {
    return 'not a URL that parses';
  }
  if (u.username || u.password) return 'user-info in the URL';
  if (u.protocol === 'http:' || u.protocol === 'https:') return u.hostname === '127.0.0.1' ? 'http to 127.0.0.1: the app uses relative paths' : 'outside host';
  if (u.protocol === 'ws:' || u.protocol === 'wss:') {
    const core = u.protocol === CORE_WS.protocol && u.hostname === CORE_WS.hostname && u.port === CORE_WS.port;
    return core ? null : 'WebSocket other than ws://127.0.0.1:4101';
  }
  return `scheme ${u.protocol}`;
}

function* files(dir) {
  for (const name of readdirSync(dir)) {
    const p = join(dir, name);
    if (statSync(p).isDirectory()) yield* files(p);
    else yield p;
  }
}

function utf16be(bytes) {
  const even = Buffer.from(bytes.subarray(0, bytes.length - (bytes.length % 2)));
  return even.swap16().toString('utf16le');
}

/**
 * Each decoding of the bytes, then each with escapes undone. `pair` ties an escaped text to the
 * decoding it came from; an escaped text is not what a parser reads.
 */
function texts(bytes) {
  const out = [bytes.toString('latin1'), bytes.toString('utf8'), bytes.toString('utf16le'), utf16be(bytes)];
  return [...out.map((text, pair) => ({ text, escaped: false, pair })), ...out.map((t, pair) => ({ text: unescape(t), escaped: true, pair }))];
}

/** A switch label as found, with what comes before it: how an escaped text is matched to its raw one. */
const labelKey = (text, index, url) => `${text.slice(Math.max(0, index - 6), index)}${url}`;

/** Every problem in one file's bytes. `file` is its path relative to dist/. */
export function scanBytes(bytes, file = '') {
  const hits = new Map();
  const hit = (url, why) => hits.set(`${why}: ${url.slice(0, 120)}`, { url: url.slice(0, 120), why });
  // N4: labels the raw decodings let through, by decoding: an escaped text may let through only
  // as many of the same label as its raw text did, as real tokens.
  const labels = new Map();
  for (const { text, escaped, pair } of texts(bytes)) {
    for (const m of STUB_MARKERS) if (text.includes(m)) hit(m, 'the stub core is in the build');
    // N4: the switch-label exception is weighed only against JavaScript's own tokens, in the
    // bytes as a parser reads them. Undoing escapes can close a string early ("\u0022"), so a
    // label an escaped text gains that its raw text did not have is a hit.
    let code = null;
    const codeOf = () => (code ??= JS_FILE.test(file) && !escaped ? codeIdentifiers(text) : new Set());
    if (!labels.has(pair)) labels.set(pair, new Map());
    const passed = labels.get(pair);
    const label = (index, url) => {
      const key = labelKey(text, index, url);
      if (!escaped) {
        if (!isSwitchLabel(text, index, codeOf())) return false;
        passed.set(key, (passed.get(key) ?? 0) + 1);
        return true;
      }
      const left = passed.get(key) ?? 0;
      if (left <= 0) return false;
      passed.set(key, left - 1);
      return true;
    };
    for (const m of text.matchAll(SCHEME_URL)) {
      const why = urlProblem(m[0], file);
      if (why) hit(m[0], why);
    }
    for (const re of PROTOCOL_RELATIVE) for (const m of text.matchAll(re)) hit(m[1], 'protocol-relative URL');
    for (const m of text.matchAll(BENT_SCHEME)) hit(m[0], 'scheme with backslashes');
    for (const m of text.matchAll(BARE_SCHEME)) if (!label(m.index, m[0])) hit(m[0], 'scheme without slashes');
    for (const m of text.matchAll(SPLIT_SCHEME)) {
      const joined = `${m[1]}${m[2]}${m[3]}`.toLowerCase();
      if (/^(https?|wss?):\/\//.test(joined)) hit(m[0], 'scheme built from pieces');
    }
  }
  return [...hits.values()];
}

export function scan(dir) {
  const hits = [];
  let count = 0;
  for (const f of files(dir)) {
    count++;
    const rel = relative(dir, f).split(sep).join('/');
    for (const h of scanBytes(readFileSync(f), rel)) hits.push({ file: rel, ...h });
  }
  return { count, hits };
}

if (import.meta.url === `file://${process.argv[1]}`) {
  const dir = process.argv[2] ?? 'dist';
  let res;
  try {
    res = scan(dir);
  } catch (e) {
    console.error(`check-offline: cannot read ${dir}: ${e.message}`);
    process.exit(2);
  }
  if (res.count === 0) {
    console.error(`check-offline: ${dir} is empty`);
    process.exit(2);
  }
  if (res.hits.length) {
    for (const h of res.hits) console.error(`check-offline: ${h.file}: ${h.why}: ${h.url}`);
    console.error(`check-offline: FAIL, ${res.hits.length} problem(s) in ${dir}/`);
    process.exit(1);
  }
  console.log(`check-offline: ok, ${res.count} files in ${dir}/, no outside URL`);
}
