// The checker behind calls.guard.test.ts. It parses a screen or frame source file with the
// TypeScript compiler and lists every core call that changes something but is not inside an
// `act` function passed to ask(). Test-only: nothing in the app imports it.
//
// It follows `api` and nothing else, so `api` may appear only where it can be followed (W1
// review leftover 1). Every reference to api (the name `api`, `x.api`, `x['api']`) must sit in
// one of these places, or it is refused:
//  - the object of a direct call: api.name(...);
//  - an argument to a function declared in a guarded file, whose parameter there is named api
//    (resolved by the type checker; a callback, a lib function or anything it can't resolve is
//    refused);
//  - the dependency list of a React hook imported from 'react' (useEffect, useLayoutEffect,
//    useCallback, useMemo), which nothing reads;
//  - the value of a declaration named api, or the target of an assignment;
//  - a property named api in an object literal, only in the frame root that builds the frame's
//    context (App.tsx).
// Beside that: no parameter by another name may be typed Api (by name, or by the checker), no
// parameter may be typed any, the string 'api' may only index (x['api']), and, where the
// program holds core/api.ts, no other expression may have the type Api outside App.tsx.

import ts from 'typescript';
import { dirname, join, resolve } from 'node:path';
import { CHANGING, DIRECT, KEY_CHANGES, PROTECTED, PROTECTED_WHEN, READ_ONLY, READ_ONLY_UNLESS, READ_WHEN_TRUE, TRAFFIC, TRAFFIC_UNLESS_SAID, TRAFFIC_UNLESS_TRUE, TRAFFIC_WHEN, UNASKED } from './calls';
import { CORE_CALLS } from './api';

export interface Violation {
  file: string;
  line: number;
  what: string;
}

const CALLS = new Set<string>(CORE_CALLS);
const CHANGE = new Set<string>(CHANGING);
const READ = new Set<string>(READ_ONLY);
const TRAFFIC_CALLS = new Set<string>(TRAFFIC);
const PROTECTED_CALLS = new Set<string>(PROTECTED);
/** Timers and the microtask queue: a call they hold runs after the question has closed (W3, N1). */
export const SCHEDULERS = new Set(['setTimeout', 'setInterval', 'queueMicrotask', 'requestAnimationFrame', 'requestIdleCallback', 'setImmediate']);
/**
 * W3 review N1: what defers work past the act or check it was started in. Inside an act or a
 * check, a property of these names is refused (a listener, a promise's then, catch or finally),
 * along with every scheduler.
 */
export const DEFERRERS = new Set([...SCHEDULERS, 'addEventListener', 'then', 'catch', 'finally', 'postMessage', 'waitAsync']);
/**
 * W3 review N2: names the guard reads as plainly off (isOff) or that a value test could lean on.
 * No guarded file may declare or bind one, so the name always means the global. (`false` is a
 * keyword and can never be bound.)
 */
export const NO_SHADOW = new Set(['undefined', 'NaN', 'Infinity']);
/** W4 review N1: callbacks the browser runs later, made inside an act or check. */
export const OBSERVERS = new Set(['MutationObserver', 'IntersectionObserver', 'ResizeObserver', 'PerformanceObserver']);
/** W4 review N1: ways out of the box other than the core's socket, refused anywhere in a guarded file. */
export const NETWORK = new Set(['fetch', 'XMLHttpRequest', 'EventSource', 'sendBeacon']);
/** W4 review N1: the global objects a name could be looked up on at run time. */
export const GLOBALS = new Set(['window', 'globalThis', 'self', 'document', 'top', 'parent', 'frames']);
/** W4 review N1: reflection that reads a property by a name the guard can't see. */
export const REFLECT = new Set(['get', 'apply', 'construct', 'getOwnPropertyDescriptor', 'getOwnPropertyDescriptors']);
/**
 * W4 re-check: code made from text, other threads, and loads the guard can't read. Refused
 * anywhere in a guarded file, even where the CSP would block them at run time.
 */
export const CODE_FROM_TEXT = new Set(['eval', 'Function', 'Worker', 'SharedWorker', 'Image']);
/** W4 re-check: markup written as text (scripts and handlers ride in it) and new windows. */
export const MARKUP = new Set(['innerHTML', 'outerHTML', 'insertAdjacentHTML', 'write', 'writeln', 'open']);
/** Files that own the frame context: they build it (App.tsx) or hand it out (state/context.ts). */
export const FRAME_CTX_OWNERS = ['App.tsx', 'state/context.ts'] as const;

/** The one file that builds the frame's context and the Confirmer's deps: it may put api in an object. */
export const CONTEXT_OWNERS = ['App.tsx'] as const;
/**
 * gale-key's send contract (calls.ts KEY_CHANGES): key_prepare, key_confirm and key_cancel are made
 * by the Confirmer around the question itself, and nowhere else (a screen never makes them).
 */
export const KEY_OWNERS = ['confirm/controller.ts'] as const;
/** React hooks whose second argument is a dependency list nothing reads. */
const DEP_HOOKS = new Set(['useEffect', 'useLayoutEffect', 'useCallback', 'useMemo']);

/** Strip what changes nothing at run time: (x), x!, x as T, <T>x, x satisfies T. */
export function unwrap(e: ts.Expression): ts.Expression {
  for (;;) {
    if (ts.isParenthesizedExpression(e) || ts.isNonNullExpression(e) || ts.isAsExpression(e) || ts.isTypeAssertionExpression(e) || ts.isSatisfiesExpression(e)) e = e.expression;
    else return e;
  }
}

/** The outermost of (x), x!, x as T, <T>x, x satisfies T around `e`. */
function wrapped(e: ts.Node): ts.Node {
  let n = e;
  for (;;) {
    const p = n.parent;
    if (p && (ts.isParenthesizedExpression(p) || ts.isNonNullExpression(p) || ts.isAsExpression(p) || ts.isTypeAssertionExpression(p) || ts.isSatisfiesExpression(p)) && p.expression === n) n = p;
    else return n;
  }
}

/** A property's key as written, normalised: `send`, 'send', ["send"] all read `send`. null: computed, can't tell. */
export function keyOf(name: ts.PropertyName | undefined): string | null {
  if (!name) return null;
  if (ts.isIdentifier(name) || ts.isPrivateIdentifier(name)) return name.text;
  if (ts.isStringLiteralLike(name) || ts.isNumericLiteral(name)) return name.text;
  if (ts.isComputedPropertyName(name)) {
    const e = unwrap(name.expression);
    if (ts.isStringLiteralLike(e) || ts.isNumericLiteral(e)) return e.text;
  }
  return null;
}

/** The object literal passed straight to ask(...) whose `act` (or another of `parts`) holds `node`, or null. */
// gale-key (2026-11-26): a burst send's `write` is its act (confirm/controller.ts runs it, before the
// key question with a core that has the key calls, else after the y), so it is guarded the same way.
function askOf(node: ts.Node, parts: readonly string[] = ['act', 'write']): ts.ObjectLiteralExpression | null {
  for (let n: ts.Node | undefined = node.parent; n; n = n.parent) {
    if (
      (ts.isPropertyAssignment(n) || ts.isMethodDeclaration(n)) &&
      parts.includes(keyOf(n.name) ?? '') &&
      ts.isObjectLiteralExpression(n.parent) &&
      ts.isCallExpression(n.parent.parent) &&
      ts.isIdentifier(n.parent.parent.expression) && n.parent.parent.expression.text === 'ask' &&
      n.parent.parent.arguments[0] === n.parent
    ) {
      return n.parent;
    }
  }
  return null;
}

/**
 * The last word an object literal has on `key`: the value's node, 'absent', or 'unknown' when a
 * spread, a computed key, a shorthand or a method comes at or after it (any of those could set
 * it), or when the argument is not an object literal at all (W3, N1: a later spread wins).
 */
export function lastWord(arg: ts.Expression | undefined, key: string): ts.Expression | 'absent' | 'unknown' {
  if (!arg) return 'absent';
  const o = unwrap(arg);
  if (!ts.isObjectLiteralExpression(o)) return 'unknown';
  let w: ts.Expression | 'absent' | 'unknown' = 'absent';
  for (const p of o.properties) {
    if (ts.isSpreadAssignment(p)) {
      w = 'unknown';
      continue;
    }
    const k = keyOf(p.name);
    if (k === null) {
      w = 'unknown';
      continue;
    }
    if (k !== key) continue;
    w = ts.isPropertyAssignment(p) ? p.initializer : 'unknown';
  }
  return w;
}

/** A value that is plainly off: false, undefined, void x, or a choice between such values. */
export function isOff(e: ts.Expression): boolean {
  const u = unwrap(e);
  if (u.kind === ts.SyntaxKind.FalseKeyword) return true;
  if (ts.isIdentifier(u) && u.text === 'undefined') return true;
  if (ts.isVoidExpression(u)) return true;
  if (ts.isConditionalExpression(u)) return isOff(u.whenTrue) && isOff(u.whenFalse);
  return false;
}

/** Does the ask() literal say gate: 'traffic', as a plain string literal, with nothing after it that could change it? */
function hasTrafficGate(o: ts.ObjectLiteralExpression): boolean {
  const w = lastWord(o, 'gate');
  if (typeof w === 'string') return false;
  const u = unwrap(w);
  return ts.isStringLiteralLike(u) && u.text === 'traffic';
}

/** Does the ask() literal say, in `field`, as a plain string or template, why its act is not traffic? */
function saysNotTraffic(o: ts.ObjectLiteralExpression, field: string): boolean {
  const w = lastWord(o, field);
  if (typeof w === 'string') return false;
  const u = unwrap(w);
  return (ts.isStringLiteralLike(u) && u.text.trim() !== '') || ts.isTemplateExpression(u);
}

/** Does the ask() literal carry its own check, with nothing after it that could take it away? */
function hasCheck(o: ts.ObjectLiteralExpression): boolean {
  const w = lastWord(o, 'check');
  return typeof w !== 'string' && !isOff(w);
}

/** The name of the nearest function around `node`: its declared name, or the const it is assigned to. */
export function enclosingFunctionName(node: ts.Node): string | null {
  for (let n: ts.Node | undefined = node.parent; n; n = n.parent) {
    if (ts.isFunctionDeclaration(n) || ts.isMethodDeclaration(n)) return n.name && ts.isIdentifier(n.name) ? n.name.text : null;
    if (ts.isArrowFunction(n) || ts.isFunctionExpression(n)) {
      const p = n.parent;
      return p && ts.isVariableDeclaration(p) && ts.isIdentifier(p.name) ? p.name.text : null;
    }
  }
  return null;
}

/** Is `file` (absolute, or relative to src/) one of `owners` (paths relative to src/)? */
export function ownsFile(file: string, owners: readonly string[]): boolean {
  const f = file.replace(/\\/g, '/');
  return owners.some((o) => f === o || f === `src/${o}` || f.endsWith(`/src/${o}`));
}

/**
 * Is the field there and anything but plainly off (isOff)? Read in order (lastWord): a spread or a
 * computed key at or after its last word counts as there, and a non-literal argument counts as there.
 */
function fieldOn(arg: ts.Expression | undefined, key: string): boolean {
  const w = lastWord(arg, key);
  if (w === 'absent') return false;
  if (w === 'unknown') return true;
  return !isOff(w);
}

/** An object literal of only these fields, at least one, each the literal false (the W3 OFF lane). */
export function offOnly(arg: ts.Expression | undefined, fields: readonly string[]): boolean {
  if (!arg) return false;
  const o = unwrap(arg);
  if (!ts.isObjectLiteralExpression(o) || o.properties.length === 0) return false;
  return o.properties.every((p) => ts.isPropertyAssignment(p) && fields.includes(keyOf(p.name) ?? '') &&
    unwrap(p.initializer).kind === ts.SyntaxKind.FalseKeyword);
}

/** Is the field's last word the literal true, with nothing after it? */
function literalTrue(arg: ts.Expression | undefined, key: string): boolean {
  const w = lastWord(arg, key);
  return typeof w !== 'string' && unwrap(w).kind === ts.SyntaxKind.TrueKeyword;
}

/** `api`, or anything ending in `.api` or `['api']` (useFrame().api, ctx.api), through (), !, as. */
function isApi(e: ts.Expression): boolean {
  const u = unwrap(e);
  if (ts.isIdentifier(u)) return u.text === 'api';
  if (ts.isPropertyAccessExpression(u)) return u.name.text === 'api';
  if (ts.isElementAccessExpression(u)) {
    const a = unwrap(u.argumentExpression);
    return ts.isStringLiteralLike(a) && a.text === 'api';
  }
  return false;
}

/** Does the argument carry the field? A spread, a computed key or a non-literal counts as yes. */
function objectHas(arg: ts.Expression | undefined, key: string): boolean {
  if (!arg) return false;
  const o = unwrap(arg);
  if (!ts.isObjectLiteralExpression(o)) return true; // can't see inside: assume it does
  return o.properties.some((p) => {
    if (ts.isSpreadAssignment(p)) return true;
    const k = keyOf(p.name);
    return k === null || k === key;
  });
}

/** Inside a type (a TypeNode or an interface/type alias): no value flows there. */
function inType(n: ts.Node): boolean {
  for (let p: ts.Node | undefined = n.parent; p; p = p.parent) {
    if (ts.isTypeNode(p) || ts.isInterfaceDeclaration(p) || ts.isTypeAliasDeclaration(p)) return true;
    if (ts.isExpression(p) && !ts.isIdentifier(p)) return false;
    if (ts.isStatement(p) || ts.isSourceFile(p)) return false;
  }
  return false;
}

/** An identifier that names something (a declaration, a property key, a member name), not a value read. */
function isNameOnly(id: ts.Identifier): boolean {
  const p = id.parent;
  if (!p) return true;
  if (ts.isPropertyAccessExpression(p) && p.name === id) return true;
  if (ts.isQualifiedName(p)) return true;
  if ((ts.isVariableDeclaration(p) || ts.isParameter(p) || ts.isBindingElement(p) || ts.isFunctionDeclaration(p) ||
    ts.isFunctionExpression(p) || ts.isClassDeclaration(p) || ts.isClassExpression(p) || ts.isMethodDeclaration(p) ||
    ts.isPropertyDeclaration(p) || ts.isPropertySignature(p) || ts.isMethodSignature(p) || ts.isPropertyAssignment(p) ||
    ts.isGetAccessorDeclaration(p) || ts.isSetAccessorDeclaration(p) || ts.isEnumMember(p) || ts.isEnumDeclaration(p) ||
    ts.isInterfaceDeclaration(p) || ts.isTypeAliasDeclaration(p) || ts.isImportClause(p) || ts.isNamespaceImport(p) ||
    ts.isImportSpecifier(p) || ts.isLabeledStatement(p) || ts.isJsxAttribute(p) || ts.isTypeParameterDeclaration(p)) &&
    (p as { name?: ts.Node }).name === id) return true;
  if (ts.isBindingElement(p) && p.propertyName === id) return true;
  if (ts.isImportSpecifier(p) && p.propertyName === id) return true;
  if ((ts.isBreakStatement(p) || ts.isContinueStatement(p)) && p.label === id) return true;
  if (ts.isJsxOpeningElement(p) || ts.isJsxSelfClosingElement(p) || ts.isJsxClosingElement(p)) return true;
  return false;
}

/** The nodes that read api: the name api, x.api and x['api'], not inside a type. */
function apiRef(n: ts.Node): boolean {
  if (ts.isIdentifier(n)) return n.text === 'api' && !isNameOnly(n) && !inType(n);
  if (ts.isPropertyAccessExpression(n)) return n.name.text === 'api' && !inType(n);
  if (ts.isElementAccessExpression(n)) return isApi(n) && !inType(n);
  return false;
}

/** A guard over a program: its shared types and which files it guards. */
export interface GuardProgram {
  program: ts.Program;
  types?: { api: ts.Type | null; ctx: ts.Type | null };
  /** Is this file (absolute path) one the guard checks? Only a function declared in one may take api. */
  guarded: (absFile: string) => boolean;
}

const checkers = new WeakMap<ts.Program, ts.TypeChecker>();
function checkerOf(p: ts.Program): ts.TypeChecker {
  let c = checkers.get(p);
  if (!c) {
    c = p.getTypeChecker();
    checkers.set(p, c);
  }
  return c;
}

/** The type core/api.ts exports as Api, when the program holds that file. */
function apiTypeOf(g: GuardProgram): ts.Type | null {
  const sf = g.program.getSourceFiles().find((f) => f.fileName.replace(/\\/g, '/').endsWith('/src/core/api.ts'));
  if (!sf) return null;
  const c = checkerOf(g.program);
  const mod = c.getSymbolAtLocation(sf);
  const sym = mod?.exports?.get('Api' as ts.__String);
  return sym ? c.getDeclaredTypeOfSymbol(sym) : null;
}

function isCtxType(t: ts.Type, ctx: ts.Type): boolean {
  return t === ctx || (t.isUnionOrIntersection() && t.types.some((x) => isCtxType(x, ctx)));
}

function isApiType(t: ts.Type, api: ts.Type): boolean {
  return t === api || (t.isUnionOrIntersection() && t.types.some((x) => isApiType(x, api)));
}

/** The callee's declaration, when it is a function with a body (not a callback type, not lib). */
function calleeDecl(g: GuardProgram, call: ts.CallExpression | ts.NewExpression): ts.SignatureDeclaration | null {
  const sig = checkerOf(g.program).getResolvedSignature(call);
  const d = sig?.declaration;
  if (!d || ts.isJSDocSignature(d)) return null;
  if (!(ts.isFunctionDeclaration(d) || ts.isMethodDeclaration(d) || ts.isArrowFunction(d) || ts.isFunctionExpression(d) || ts.isConstructorDeclaration(d))) return null;
  if (!d.body) return null;
  return g.guarded(resolve(d.getSourceFile().fileName)) ? d : null;
}

/** Is `id` (a hook's callee) React's own hook, imported from 'react' under its own name? */
function reactHook(g: GuardProgram, callee: ts.Expression): boolean {
  if (!ts.isIdentifier(callee) || !DEP_HOOKS.has(callee.text)) return false;
  const sym = checkerOf(g.program).getSymbolAtLocation(callee);
  const d = sym?.declarations?.[0];
  if (!d || !ts.isImportSpecifier(d)) return false;
  if ((d.propertyName ?? d.name).text !== callee.text) return false;
  const imp = d.parent.parent.parent;
  return ts.isImportDeclaration(imp) && ts.isStringLiteral(imp.moduleSpecifier) && imp.moduleSpecifier.text === 'react';
}

/** Why this reference to api can't be followed, or null when it can (see the head of the file). */
function apiUseProblem(g: GuardProgram, file: string, ref: ts.Node): string | null {
  const u = wrapped(ref);
  const p = u.parent;
  if (!p) return 'api used where the check cannot follow it';
  // api.name(...), and x.api.name(...) through the ref x.api itself.
  if (ts.isPropertyAccessExpression(p) && p.expression === u) {
    if (p.name.text === 'api' || p.name.text === 'transport') return null; // x.api is a ref of its own; transport has its own refusal
    const callee = p.parent && ts.isCallExpression(p.parent) && p.parent.expression === p;
    return callee ? null : `api.${p.name.text} used other than as a direct call: the check can't follow it`;
  }
  if (ts.isElementAccessExpression(p) && p.expression === u) {
    const a = unwrap(p.argumentExpression);
    if (ts.isStringLiteralLike(a) && a.text === 'api') return null; // x.api['api']: a ref of its own
    return 'api[...] hides its calls from this check: use api.name(...)';
  }
  if ((ts.isCallExpression(p) || ts.isNewExpression(p)) && p.arguments?.includes(u as ts.Expression)) {
    const i = p.arguments.indexOf(u as ts.Expression);
    const d = calleeDecl(g, p);
    if (!d) return 'api passed to a function the check cannot follow (not one declared in a guarded file): pass it only to a function whose parameter is named api';
    const param = d.parameters[i] ?? null;
    if (!param || param.dotDotDotToken || !ts.isIdentifier(param.name) || param.name.text !== 'api') {
      return 'api passed to a parameter not named api: the check follows only api.name(...)';
    }
    return null;
  }
  if (ts.isArrayLiteralExpression(p)) {
    const c = p.parent;
    if (c && ts.isCallExpression(c) && c.arguments[1] === p && reactHook(g, c.expression)) return null;
    return 'api inside an array hides its calls from this check: use api.name(...)';
  }
  if (ts.isVariableDeclaration(p) && p.initializer === u) {
    if (ts.isIdentifier(p.name) && p.name.text === 'api') return null;
    if (ts.isIdentifier(p.name)) return `"${p.name.text}" is a second name for api: the check follows only api.name(...)`;
    return 'destructuring api hides its calls from this check: use api.name(...)';
  }
  if ((ts.isParameter(p) || ts.isBindingElement(p) || ts.isPropertyDeclaration(p)) && p.initializer === u) {
    const n = ts.isPropertyDeclaration(p) ? keyOf(p.name) : ts.isIdentifier(p.name) ? p.name.text : null;
    return n === 'api' ? null : 'api as the default of another name: the check follows only api.name(...)';
  }
  if (ts.isBinaryExpression(p) && p.operatorToken.kind >= ts.SyntaxKind.FirstAssignment && p.operatorToken.kind <= ts.SyntaxKind.LastAssignment) {
    if (p.left === u) return null; // a value assigned to api is followed as api
    if (ts.isIdentifier(unwrap(p.left)) && (unwrap(p.left) as ts.Identifier).text === 'api') return null;
    return 'api assigned to another name: the check follows only api.name(...)';
  }
  if (ts.isShorthandPropertyAssignment(p) || (ts.isPropertyAssignment(p) && p.initializer === u)) {
    if (keyOf(p.name) === 'api' && ownsFile(file, CONTEXT_OWNERS)) return null;
    return keyOf(p.name) === 'api'
      ? 'api put into an object: only the frame root (App.tsx) builds the context that carries it'
      : 'api put into an object under another name: the check follows only api.name(...)';
  }
  if (ts.isSpreadAssignment(p) || ts.isSpreadElement(p)) return 'api spread into another object: the check follows only api.name(...)';
  return 'api used where the check cannot follow it (returned, chosen between, joined or wrapped): use api.name(...)';
}


// ---- N1 (W2 review leftovers): where ask comes from, timers in acts, the frame context ------

/** Is this call useFrame(), the frame context's own hook (resolved to state/context.ts, or unresolved: tsc fails the build then)? */
function isUseFrameCall(g: GuardProgram, e: ts.Node): boolean {
  const u = ts.isExpression(e) ? unwrap(e) : e;
  if (!ts.isCallExpression(u) || !ts.isIdentifier(unwrap(u.expression))) return false;
  const callee = unwrap(u.expression) as ts.Identifier;
  if (callee.text !== 'useFrame') return false;
  const c = checkerOf(g.program);
  let sym = c.getSymbolAtLocation(callee);
  if (!sym) return true;
  if (sym.flags & ts.SymbolFlags.Alias) sym = c.getAliasedSymbol(sym);
  const d = sym.declarations?.[0];
  if (!d) return true;
  return d.getSourceFile().fileName.replace(/\\/g, '/').endsWith('/src/state/context.ts');
}

/** The symbol an identifier names, through an import alias. */
function symbolOf(g: GuardProgram, id: ts.Identifier): ts.Symbol | undefined {
  const c = checkerOf(g.program);
  let sym = c.getSymbolAtLocation(id);
  if (sym && sym.flags & ts.SymbolFlags.Alias) {
    try {
      sym = c.getAliasedSymbol(sym);
    } catch {
      return sym;
    }
  }
  return sym;
}

/**
 * Why this `ask` (an identifier) is not the frame's own, or null when it is. The frame's ask is
 * `const { ask } = useFrame()`, or a parameter named ask (no default, no rest) of a function
 * declared in a guarded file, whose every caller passes it the frame's ask (checked at each call).
 * An ask the type checker cannot resolve at all is left to tsc, which fails the build on it.
 */
function askProblem(g: GuardProgram, id: ts.Identifier): string | null {
  const c = checkerOf(g.program);
  const raw = c.getSymbolAtLocation(id);
  if (!raw) return null;
  if (raw.flags & ts.SymbolFlags.Alias) return 'ask imported from a module: ask comes only from the frame context (useFrame)';
  const d = raw.valueDeclaration ?? raw.declarations?.[0];
  if (!d) return null;
  const file = resolve(d.getSourceFile().fileName);
  if (ts.isBindingElement(d)) {
    const prop = d.propertyName ? keyOf(d.propertyName) : ts.isIdentifier(d.name) ? d.name.text : null;
    const pattern = d.parent;
    const decl = pattern.parent;
    if (prop === 'ask' && !d.dotDotDotToken && !d.initializer && ts.isObjectBindingPattern(pattern) &&
      ts.isVariableDeclaration(decl) && decl.initializer && isUseFrameCall(g, decl.initializer)) return null;
    return 'ask taken from something other than useFrame(): ask comes only from the frame context';
  }
  if (ts.isParameter(d)) {
    if (!ts.isIdentifier(d.name) || d.name.text !== 'ask' || d.initializer || d.dotDotDotToken) return 'a parameter that gives ask a default or collects it: ask comes only from the frame context';
    if (!g.guarded(file)) return 'ask from a function outside the guarded files';
    return null;
  }
  return 'ask declared here: a screen may not define its own ask; it comes only from the frame context (useFrame)';
}

/** Is `d` a function, declared in a guarded file, with a parameter named ask? The index of that parameter, or -1. */
function askParamIndex(g: GuardProgram, d: ts.Node | undefined): number {
  if (!d) return -1;
  let fn: ts.Node = d;
  if (ts.isVariableDeclaration(d) && d.initializer) fn = unwrap(d.initializer);
  if (!(ts.isFunctionDeclaration(fn) || ts.isArrowFunction(fn) || ts.isFunctionExpression(fn) || ts.isMethodDeclaration(fn))) return -1;
  if (!g.guarded(resolve(fn.getSourceFile().fileName))) return -1;
  return fn.parameters.findIndex((p) => ts.isIdentifier(p.name) && p.name.text === 'ask');
}

/** Is `node` inside an act passed to ask()? (the act's own body, at any depth) */
function inAct(node: ts.Node): boolean {
  return askOf(node) !== null;
}

/** W3 review N1: is `node` inside an act or a check passed to ask()? Both run inside the question's flight. */
function inActOrCheck(node: ts.Node): boolean {
  return askOf(node, ['act', 'write', 'check']) !== null;
}

/** Is `fn` the act or check of an ask() literal itself (its value, or its method)? */
function isActOrCheckFn(fn: ts.Node): boolean {
  const p = wrapped(fn).parent;
  if (ts.isMethodDeclaration(fn)) return ['act', 'write', 'check'].includes(keyOf(fn.name) ?? '') && askOf(fn.body ?? fn, ['act', 'write', 'check']) !== null;
  return !!p && ts.isPropertyAssignment(p) && p.initializer === wrapped(fn) && ['act', 'write', 'check'].includes(keyOf(p.name) ?? '') && askOf(fn, ['act', 'write', 'check']) !== null;
}

function isAsyncFn(n: ts.Node): boolean {
  return (ts.isArrowFunction(n) || ts.isFunctionExpression(n) || ts.isFunctionDeclaration(n) || ts.isMethodDeclaration(n)) &&
    !!ts.getModifiers(n as ts.FunctionLikeDeclaration & ts.HasModifiers)?.some((m) => m.kind === ts.SyntaxKind.AsyncKeyword);
}

/** A type a promise could hide in: anything with a then, any or unknown, or a union holding one. */
function thenable(c: ts.TypeChecker, t: ts.Type): boolean {
  if (t.flags & (ts.TypeFlags.Any | ts.TypeFlags.Unknown)) return true;
  if (t.isUnion()) return t.types.some((x) => thenable(c, x));
  return c.getPropertyOfType(t, 'then') !== undefined;
}

/** A type with call signatures (any and unknown don't count here). */
function hasCalls(t: ts.Type): boolean {
  if (t.isUnion() || t.isIntersection()) return t.types.some(hasCalls);
  return t.getCallSignatures().length > 0;
}

/** A computed read that is then called (x[k](...)). */
function callableAny(n: ts.Node): boolean {
  const w = wrapped(n);
  const p = w.parent;
  return !!p && ts.isCallExpression(p) && p.expression === w;
}

/** A value that can be called, or one the checker can't type (any, unknown): a raw request could hide there. */
function callable(t: ts.Type): boolean {
  if (t.flags & (ts.TypeFlags.Any | ts.TypeFlags.Unknown)) return true;
  if (t.isUnion() || t.isIntersection()) return t.types.some(callable);
  return t.getCallSignatures().length > 0;
}

/** Is the promise from this call awaited where it is made (await, or handed straight back by return)? */
function awaitedHere(call: ts.Node): boolean {
  const w = wrapped(call);
  const p = w.parent;
  if (!p) return false;
  if (ts.isAwaitExpression(p)) return true;
  if (ts.isReturnStatement(p) && p.expression === w) return true;
  return ts.isArrowFunction(p) && p.body === w;
}

/** W4 review N1: does this node, or anything in it, start work that runs later? (a timer, a listener, then/catch/finally, a new Promise or observer, an on* handler) */
function defersIn(n: ts.Node): ts.Node | null {
  let hit: ts.Node | null = null;
  const walk = (x: ts.Node) => {
    if (hit) return;
    const name = accessName(x);
    if ((ts.isIdentifier(x) && SCHEDULERS.has(x.text) && !isNameOnly(x)) || (name !== null && DEFERRERS.has(name)) ||
      (ts.isNewExpression(x) && newsLater(x)) || onHandler(x)) {
      hit = x;
      return;
    }
    ts.forEachChild(x, walk);
  };
  walk(n);
  return hit;
}

/** new Promise, or a new observer (the browser calls it back later). */
function newsLater(x: ts.NewExpression): boolean {
  const e = unwrap(x.expression);
  const n = ts.isIdentifier(e) ? e.text : accessName(e);
  return n === 'Promise' || (n !== null && OBSERVERS.has(n));
}

/** x.onsomething = ..., an event handler the browser calls later. */
function onHandler(x: ts.Node): boolean {
  if (!ts.isBinaryExpression(x) || x.operatorToken.kind < ts.SyntaxKind.FirstAssignment || x.operatorToken.kind > ts.SyntaxKind.LastAssignment) return false;
  const n = accessName(unwrap(x.left));
  return n !== null && /^on[a-z]{2,}$/.test(n);
}

/** The nearest function around `node` (arrow, expression, declaration, method), or null. */
function nearestFn(node: ts.Node): ts.Node | null {
  for (let n: ts.Node | undefined = node.parent; n; n = n.parent) {
    if (ts.isArrowFunction(n) || ts.isFunctionExpression(n) || ts.isFunctionDeclaration(n) || ts.isMethodDeclaration(n) ||
      ts.isGetAccessorDeclaration(n) || ts.isSetAccessorDeclaration(n) || ts.isConstructorDeclaration(n)) return n;
  }
  return null;
}

/**
 * W4 re-check: the inStore(api, training, () => <node>) call whose arrow's whole body is `node`,
 * with inStore resolved to src/confirm/store.ts and `training` passed by that name (a parameter or
 * x.training), or null.
 */
function inStoreCall(g: GuardProgram, node: ts.Node): ts.CallExpression | null {
  const w = wrapped(node);
  const arrow = w.parent;
  if (!arrow || !ts.isArrowFunction(arrow) || arrow.body !== w || arrow.parameters.length) return null;
  const a = wrapped(arrow);
  const c = a.parent;
  if (!c || !ts.isCallExpression(c) || c.arguments.length !== 3 || c.arguments[2] !== a) return null;
  const callee = unwrap(c.expression);
  if (!ts.isIdentifier(callee) || callee.text !== 'inStore') return null;
  const sym = symbolOf(g, callee);
  const d = sym?.valueDeclaration ?? sym?.declarations?.[0];
  if (!d || !d.getSourceFile().fileName.replace(/\\/g, '/').endsWith('/src/confirm/store.ts')) return null;
  // W4 re-check: exactly k.training, k the frame's keypress (no paren, cast, literal or local).
  const t = c.arguments[1];
  return ts.isPropertyAccessExpression(t) && t.name.text === 'training' && ts.isIdentifier(t.expression) && keypressRef(g, t.expression) ? c : null;
}

/** Is this type the frame's Keypress (state/context.ts)? */
function isKeypressType(t: ts.Type): boolean {
  const sym = t.aliasSymbol ?? t.getSymbol();
  const d = sym?.declarations?.[0];
  return !!sym && sym.name === 'Keypress' && !!d && d.getSourceFile().fileName.replace(/\\/g, '/').endsWith('/src/state/context.ts');
}

/**
 * W4 re-check: is `id` the frame's keypress? Either a parameter of type Keypress (an action's
 * run, or a function that hands one on) with no default, never assigned; or `shown` taken from
 * useFrame() by that name, never assigned. Anything else (a literal, a cast, a value read from
 * the status, a local) is not.
 */
function keypressRef(g: GuardProgram, id: ts.Identifier): boolean {
  const c = checkerOf(g.program);
  const sym = c.getSymbolAtLocation(id);
  const d = sym?.valueDeclaration ?? sym?.declarations?.[0];
  if (!sym || !d) return false;
  const assigned = (): boolean => {
    let hit = false;
    const walk = (n: ts.Node) => {
      if (hit) return;
      if (ts.isBinaryExpression(n) && n.operatorToken.kind >= ts.SyntaxKind.FirstAssignment && n.operatorToken.kind <= ts.SyntaxKind.LastAssignment) {
        const l = unwrap(n.left);
        if (ts.isIdentifier(l) && c.getSymbolAtLocation(l) === sym) hit = true;
      }
      ts.forEachChild(n, walk);
    };
    walk(d.getSourceFile());
    return hit;
  };
  if (ts.isParameter(d)) {
    if (d.initializer || d.dotDotDotToken || !ts.isIdentifier(d.name)) return false;
    if (!isKeypressType(c.getTypeAtLocation(d))) return false;
    return !assigned();
  }
  if (ts.isBindingElement(d) && ts.isIdentifier(d.name) && d.name.text === 'shown' && (!d.propertyName || keyOf(d.propertyName) === 'shown') && !d.initializer && !d.dotDotDotToken) {
    const decl = d.parent.parent;
    return ts.isVariableDeclaration(decl) && !!decl.initializer && isUseFrameCall(g, decl.initializer) && !assigned();
  }
  return false;
}

/** Is `n` a value read (not a declaration's name, not inside a type)? */
function valueRef(n: ts.Identifier): boolean {
  return !isNameOnly(n) && !inType(n);
}

/** Is `n` (wrapped) the callee of a call or new? */
function isCallee(n: ts.Node): boolean {
  const w = wrapped(n);
  const p = w.parent;
  return !!p && (ts.isCallExpression(p) || ts.isNewExpression(p)) && p.expression === w;
}

/** The literal name a property access or a literal element access reads, else null. */
function accessName(n: ts.Node): string | null {
  if (ts.isPropertyAccessExpression(n)) return n.name.text;
  if (ts.isElementAccessExpression(n)) {
    const a = unwrap(n.argumentExpression);
    return ts.isStringLiteralLike(a) ? a.text : null;
  }
  return null;
}

/** The type state/context.ts exports as FrameCtx, when the program holds that file. */
function ctxTypeOf(g: GuardProgram): ts.Type | null {
  const sf = g.program.getSourceFiles().find((f) => f.fileName.replace(/\\/g, '/').endsWith('/src/state/context.ts'));
  if (!sf) return null;
  const c = checkerOf(g.program);
  const mod = c.getSymbolAtLocation(sf);
  const sym = mod?.exports?.get('FrameCtx' as ts.__String);
  return sym ? c.getDeclaredTypeOfSymbol(sym) : null;
}

/**
 * Why this use of the frame context can't be followed, or null when it can (W3, N1). The context
 * is read by name only: ctx.api, ctx['api'], const { api, ask } = useFrame() with plain keys, or
 * a second name for the whole context. Refused: a computed index (ctx['a' + 'pi']), a spread or
 * rest, and passing it to anything but a function declared in a guarded file (Object.values,
 * Reflect.get, Object.entries and the like).
 */
function ctxUseProblem(g: GuardProgram, n: ts.Node): string | null {
  const u = wrapped(n);
  const p = u.parent;
  if (!p) return null;
  if (ts.isPropertyAccessExpression(p) && p.expression === u) return null;
  if (ts.isElementAccessExpression(p) && p.expression === u) {
    const a = unwrap(p.argumentExpression);
    return ts.isStringLiteralLike(a) || ts.isNumericLiteral(a) ? null : 'a computed index into the frame context hides what it reads: use ctx.name';
  }
  if (ts.isVariableDeclaration(p) && p.initializer === u) {
    if (ts.isIdentifier(p.name)) return null;
    if (ts.isObjectBindingPattern(p.name)) {
      for (const el of p.name.elements) {
        if (el.dotDotDotToken) return 'a rest element takes the whole frame context unseen: name each part';
        if (el.propertyName && keyOf(el.propertyName) === null) return 'a computed key into the frame context hides what it reads: name each part';
      }
      return null;
    }
    return 'the frame context destructured as an array: name each part';
  }
  if ((ts.isCallExpression(p) || ts.isNewExpression(p)) && p.arguments?.includes(u as ts.Expression)) {
    return calleeDecl(g, p) ? null : 'the frame context passed to a function the check cannot follow (Object.values, Reflect.get and the like): use ctx.name';
  }
  if (ts.isBinaryExpression(p) && p.operatorToken.kind === ts.SyntaxKind.EqualsToken && p.right === u && ts.isIdentifier(unwrap(p.left))) return null;
  if (ts.isSpreadAssignment(p) || ts.isSpreadElement(p)) return 'the frame context spread into another object: use ctx.name';
  if (ts.isForInStatement(p) || ts.isForOfStatement(p)) return 'the frame context walked by its keys: use ctx.name';
  if (ts.isExpressionStatement(p) || ts.isVoidExpression(p)) return null;
  return 'the frame context used where the check cannot follow it (returned, chosen between, put in an object or array): use ctx.name';
}

export function checkSourceFile(g: GuardProgram, sf: ts.SourceFile, file: string = sf.fileName): Violation[] {
  const out: Violation[] = [];
  const at = (n: ts.Node, what: string) => out.push({ file, line: sf.getLineAndCharacterOfPosition(n.getStart(sf)).line + 1, what });
  const owner = ownsFile(file, CONTEXT_OWNERS);
  const apiType = owner ? null : g.types ? g.types.api : apiTypeOf(g);

  const ctxOwner = ownsFile(file, FRAME_CTX_OWNERS);
  const ctxType = ctxOwner ? null : g.types ? g.types.ctx : ctxTypeOf(g);

  const visit = (node: ts.Node) => {
    // N1: ask() comes only from the frame context. A call to ask must be the frame's own.
    if (ts.isCallExpression(node) && ts.isIdentifier(node.expression) && node.expression.text === 'ask' && !owner) {
      const why = askProblem(g, node.expression);
      if (why) at(node, why);
    }
    // N1: no screen defines an ask of its own (App.tsx builds the frame's).
    if (!owner && (ts.isVariableDeclaration(node) || ts.isFunctionDeclaration(node) || ts.isClassDeclaration(node) || ts.isImportSpecifier(node) || ts.isImportClause(node)) &&
      node.name && ts.isIdentifier(node.name) && node.name.text === 'ask') {
      at(node, 'a screen may not define its own ask: it comes only from the frame context (useFrame)');
    }
    if (!owner && ts.isBindingElement(node) && ts.isIdentifier(node.name) && node.name.text === 'ask') {
      const pattern = node.parent;
      const prop = node.propertyName ? keyOf(node.propertyName) : 'ask';
      const fromFrame = prop === 'ask' && !node.dotDotDotToken && !node.initializer && ts.isVariableDeclaration(pattern.parent) &&
        !!pattern.parent.initializer && isUseFrameCall(g, pattern.parent.initializer);
      if (!fromFrame) at(node, 'ask taken from something other than useFrame(): ask comes only from the frame context');
    }
    if (!owner && ts.isParameter(node) && ts.isIdentifier(node.name) && node.name.text === 'ask' && (node.initializer || node.dotDotDotToken)) {
      at(node, 'a parameter that gives ask a default or collects it: ask comes only from the frame context');
    }
    // N1: a call to a guarded function with a parameter named ask passes it the frame's ask, by name.
    if ((ts.isCallExpression(node) || ts.isNewExpression(node)) && node.arguments) {
      const d = calleeDecl(g, node);
      const i = d ? d.parameters.findIndex((p) => ts.isIdentifier(p.name) && p.name.text === 'ask') : -1;
      if (i >= 0) {
        const a = node.arguments[i] ? unwrap(node.arguments[i]) : undefined;
        if (!a || !ts.isIdentifier(a) || a.text !== 'ask') at(node, 'a function that asks takes the frame\'s ask, passed as ask: nothing else may stand in for it');
        else if (!owner) {
          const why = askProblem(g, a);
          if (why) at(node, why);
        }
      }
    }
    // N1: a function that asks is only called directly, so every caller is checked above.
    if (ts.isIdentifier(node) && !isNameOnly(node) && !inType(node)) {
      const p = wrapped(node).parent;
      const callee = p && (ts.isCallExpression(p) || ts.isNewExpression(p)) && p.expression === wrapped(node);
      const exported = p && (ts.isExportSpecifier(p) || ts.isExportAssignment(p));
      if (!callee && !exported) {
        const sym = symbolOf(g, node);
        const d = sym?.valueDeclaration ?? sym?.declarations?.[0];
        if (askParamIndex(g, d) >= 0) at(node, 'a function that asks may only be called directly: passed on, it could be called with another ask');
      }
    }
    // N1: nothing in an act is put off to a timer or the microtask queue, where it would run
    // after the question closed and the route was checked.
    if (inAct(node) && (
      (ts.isIdentifier(node) && SCHEDULERS.has(node.text) && !isNameOnly(node)) ||
      (ts.isPropertyAccessExpression(node) && SCHEDULERS.has(node.name.text)) ||
      (ts.isElementAccessExpression(node) && ts.isStringLiteralLike(unwrap(node.argumentExpression)) && SCHEDULERS.has((unwrap(node.argumentExpression) as ts.StringLiteralLike).text))
    ) && !(ts.isPropertyAccessExpression(node.parent) && node.parent.name === node)) {
      at(node, 'a timer or the microtask queue inside an act: what it holds runs after the question closed; do it in the act itself');
    }
    // W3 review N1: nothing started in an act or a check runs after it: no listener, no then,
    // catch or finally, no new Promise, no async function inside it, and every promise a call
    // gives back is awaited where it is made.
    if (inActOrCheck(node)) {
      const name = accessName(node);
      if (name !== null && DEFERRERS.has(name) && !SCHEDULERS.has(name)) {
        at(node, `.${name} inside an act or check: what it holds runs after the question closed; await the call itself`);
      }
      if (name !== null && SCHEDULERS.has(name) && !inAct(node)) {
        at(node, 'a timer or the microtask queue inside a check: what it holds runs after the question closed');
      }
      if (ts.isIdentifier(node) && SCHEDULERS.has(node.text) && valueRef(node) && !inAct(node) &&
        !(ts.isPropertyAccessExpression(node.parent) && node.parent.name === node)) {
        at(node, 'a timer or the microtask queue inside a check: what it holds runs after the question closed');
      }
      if (ts.isNewExpression(node)) {
        const e = unwrap(node.expression);
        if ((ts.isIdentifier(e) && e.text === 'Promise') || accessName(e) === 'Promise') {
          at(node, 'new Promise inside an act or check: what it holds can run after the question closed');
        } else if (newsLater(node)) {
          at(node, 'an observer made inside an act or check: the browser calls it after the question closed');
        }
      }
      if (onHandler(node)) at(node, 'an on* handler set inside an act or check: the browser calls it after the question closed');
      // W4 re-check: .call, .apply or .bind on a function inside an act or check: the guard follows
      // a helper only when it is called by name.
      if (ts.isPropertyAccessExpression(node) && ['call', 'apply', 'bind'].includes(node.name.text) &&
        hasCalls(checkerOf(g.program).getTypeAtLocation(node.expression))) {
        at(node, `.${node.name.text} on a function inside an act or check: call it by name, so the guard can follow it`);
      }
      // W4 review N1: a function declared in a guarded file, called here, is followed: one that
      // defers work is refused at the call (a helper can't hide a timer from the act).
      if ((ts.isCallExpression(node) || ts.isNewExpression(node))) {
        const seen = new Set<ts.Node>();
        const deferring = (call: ts.CallExpression | ts.NewExpression, depth: number): boolean => {
          const d = calleeDecl(g, call) as ts.FunctionLikeDeclaration | null;
          if (!d || !d.body || seen.has(d) || depth > 8) return false;
          seen.add(d);
          if (defersIn(d.body)) return true;
          let inner = false;
          const walk = (x: ts.Node) => {
            if (inner) return;
            if ((ts.isCallExpression(x) || ts.isNewExpression(x)) && deferring(x, depth + 1)) inner = true;
            else ts.forEachChild(x, walk);
          };
          walk(d.body);
          return inner;
        };
        if (deferring(node, 0)) at(node, 'this calls a function that starts work running later (a timer, listener, then, observer or handler): inside an act or check, do it in the act itself');
      }
      if (isAsyncFn(node) && !isActOrCheckFn(node)) {
        at(node, 'an async function inside an act or check: called, it can run on after the question closed; await each call in the act itself');
      }
      if (ts.isCallExpression(node) && !awaitedHere(node) && thenable(checkerOf(g.program), checkerOf(g.program).getTypeAtLocation(node))) {
        at(node, 'a call whose promise is not awaited inside an act or check: what it does runs after the question closed; await it');
      }
    }
    // W3 review N1: a timer is only ever called by its own name, never put under another
    // (const later = setTimeout), so the act check above sees every one.
    if (!isCallee(node) && (
      (ts.isIdentifier(node) && SCHEDULERS.has(node.text) && valueRef(node) && !(ts.isPropertyAccessExpression(node.parent) && node.parent.name === node)) ||
      ((ts.isPropertyAccessExpression(node) || ts.isElementAccessExpression(node)) && SCHEDULERS.has(accessName(node) ?? ''))
    )) {
      at(node, 'a timer under another name: call setTimeout and the like only by name, so a question can see them');
    }
    if (ts.isBindingElement(node) && SCHEDULERS.has(keyOf((node.propertyName ?? node.name) as ts.PropertyName) ?? '')) {
      at(node, 'a timer taken out under another name: call setTimeout and the like only by name');
    }
    // W4 re-check: a Keypress parameter is fed only the frame's keypress, handed on by name.
    if ((ts.isCallExpression(node) || ts.isNewExpression(node)) && node.arguments) {
      const d = calleeDecl(g, node);
      if (d) {
        d.parameters.forEach((p, i) => {
          if (!isKeypressType(checkerOf(g.program).getTypeAtLocation(p))) return;
          const a = node.arguments![i];
          if (!a || !ts.isIdentifier(a) || !keypressRef(g, a)) at(a ?? node, "a keypress is the frame's, handed on by name: no literal, cast or value of its own");
        });
      }
    }
    // W4 re-check: only the frame (App.tsx) makes a keypress; elsewhere Keypress may only type a parameter.
    if (!ctxOwner && ts.isTypeReferenceNode(node) && ts.isIdentifier(node.typeName) && node.typeName.text === 'Keypress' &&
      !(ts.isParameter(node.parent) && node.parent.type === node)) {
      at(node, 'a keypress is made only by the frame: Keypress may only type a parameter here');
    }
    // W4 re-check: nothing writes a keypress's training.
    if (ts.isBinaryExpression(node) && node.operatorToken.kind >= ts.SyntaxKind.FirstAssignment && node.operatorToken.kind <= ts.SyntaxKind.LastAssignment &&
      accessName(unwrap(node.left)) === 'training') {
      at(node, 'training assigned: the keypress is the frame\'s, as it was taken');
    }
    // W4 re-check: eval, Function, x.constructor (the road to Function), workers and Image, by any route.
    if ((ts.isIdentifier(node) && CODE_FROM_TEXT.has(node.text) && valueRef(node) && !(ts.isPropertyAccessExpression(node.parent) && node.parent.name === node)) ||
      ((ts.isPropertyAccessExpression(node) || ts.isElementAccessExpression(node)) && !inType(node) && (CODE_FROM_TEXT.has(accessName(node) ?? '') || accessName(node) === 'constructor'))) {
      at(node, `${ts.isIdentifier(node) ? node.text : accessName(node)}: code made from text, another thread or a load the guard can't read; not in a screen or frame file`);
    }
    // W4 re-check: no markup as text (innerHTML, outerHTML, insertAdjacentHTML, document.write) and no window.open.
    {
      const n = (ts.isPropertyAccessExpression(node) || ts.isElementAccessExpression(node)) && !inType(node) ? accessName(node) : null;
      const o = n !== null ? unwrap((node as ts.PropertyAccessExpression | ts.ElementAccessExpression).expression) : null;
      const onGlobal = o !== null && ts.isIdentifier(o) && GLOBALS.has(o.text);
      if (n !== null && (['innerHTML', 'outerHTML', 'insertAdjacentHTML'].includes(n) || (onGlobal && MARKUP.has(n)))) {
        at(node, `${n}: markup as text, or a new window, is not for a screen or frame file`);
      }
      if (ts.isIdentifier(node) && node.text === 'open' && valueRef(node) && isCallee(node) && !checkerOf(g.program).getSymbolAtLocation(node)?.declarations?.some((x) => g.guarded(resolve(x.getSourceFile().fileName)))) {
        at(node, 'open(): a new window is not for a screen or frame file');
      }
    }
    // W4 re-check: import() only of a literal relative path (the dev-only lazy screen); never a name or a URL.
    if (ts.isCallExpression(node) && node.expression.kind === ts.SyntaxKind.ImportKeyword) {
      const a = node.arguments[0] ? unwrap(node.arguments[0]) : undefined;
      if (!a || !ts.isStringLiteralLike(a) || !/^\.\.?\//.test(a.text)) at(node, 'import() of anything but a literal relative path loads code the guard can\'t read');
    }
    // W4 re-check: a load by a src (an image beacon, a script): no .src assigned, no setAttribute('src').
    if (ts.isBinaryExpression(node) && node.operatorToken.kind >= ts.SyntaxKind.FirstAssignment && node.operatorToken.kind <= ts.SyntaxKind.LastAssignment &&
      ['src', 'href', 'action', 'srcset'].includes(accessName(unwrap(node.left)) ?? '')) {
      at(node, `.${accessName(unwrap(node.left))} assigned: a load the guard can't follow; not in a screen or frame file`);
    }
    if (ts.isCallExpression(node) && accessName(unwrap(node.expression)) === 'setAttribute') {
      const a = node.arguments[0] ? unwrap(node.arguments[0]) : undefined;
      if (!a || !ts.isStringLiteralLike(a) || ['src', 'href', 'action', 'srcset'].includes(a.text.toLowerCase())) at(node, "setAttribute of a src, href or action (or a name it can't read): a load the guard can't follow");
    }
    // W4 re-check: anything named request, called after a cast or a paren, whatever its type.
    if (ts.isCallExpression(node)) {
      const c = unwrap(node.expression);
      if ((ts.isIdentifier(c) && c.text === 'request') || accessName(c) === 'request') {
        if (c !== node.expression) at(node, 'a raw request() through a cast bypasses the call list');
        else if (ts.isIdentifier(c)) at(node, 'a function named request bypasses the call list');
      }
    }
    // W4 review N1: no way out of the box but the core's socket: fetch, XMLHttpRequest, EventSource, sendBeacon.
    if ((ts.isIdentifier(node) && NETWORK.has(node.text) && valueRef(node) && !(ts.isPropertyAccessExpression(node.parent) && node.parent.name === node)) ||
      ((ts.isPropertyAccessExpression(node) || ts.isElementAccessExpression(node)) && NETWORK.has(accessName(node) ?? '') && !inType(node))) {
      at(node, `${ts.isIdentifier(node) ? node.text : accessName(node)} reaches outside the call list: talk to the core only through api.name(...)`);
    }
    // W4 review N1: a global looked up by a name the guard can't read (window[k], globalThis[a + b]).
    if (ts.isElementAccessExpression(node) && !inType(node)) {
      const o = unwrap(node.expression);
      const k = unwrap(node.argumentExpression);
      if (ts.isIdentifier(o) && GLOBALS.has(o.text) && !ts.isStringLiteralLike(k) && !ts.isNumericLiteral(k)) {
        at(node, `${o.text}[...] by a computed name hides what it reads: name it`);
      } else if (!ts.isStringLiteralLike(k) && !ts.isNumericLiteral(k) && (callableAny(node) || hasCalls(checkerOf(g.program).getTypeAtLocation(node)))) {
        at(node, 'a function read by a computed name hides what it calls: call it by name');
      }
    }
    // W4 review N1: reflection reads a property by a name the guard can't follow.
    if (ts.isPropertyAccessExpression(node) && REFLECT.has(node.name.text)) {
      const o = unwrap(node.expression);
      if (ts.isIdentifier(o) && (o.text === 'Reflect' || (o.text === 'Object' && node.name.text.startsWith('getOwnPropertyDescriptor')))) {
        at(node, `${o.text}.${node.name.text} reads by a name the guard can't follow: read it by name`);
      }
    }
    // W3 review N1: no screen or frame file opens a socket of its own.
    if ((ts.isIdentifier(node) && node.text === 'WebSocket' && valueRef(node) && !(ts.isPropertyAccessExpression(node.parent) && node.parent.name === node)) ||
      ((ts.isPropertyAccessExpression(node) || ts.isElementAccessExpression(node)) && accessName(node) === 'WebSocket' && !inType(node))) {
      at(node, 'a WebSocket of its own bypasses the call list: talk to the core only through api.name(...)');
    }
    // W3 review N2: undefined, NaN and Infinity always mean the globals here.
    if (ts.isIdentifier(node) && NO_SHADOW.has(node.text) && isNameOnly(node) && !inType(node) && node.parent &&
      !ts.isPropertyAccessExpression(node.parent) && !ts.isPropertyAssignment(node.parent) && !ts.isPropertySignature(node.parent) &&
      !ts.isPropertyDeclaration(node.parent) && !ts.isMethodDeclaration(node.parent) && !ts.isMethodSignature(node.parent) &&
      !ts.isGetAccessorDeclaration(node.parent) && !ts.isSetAccessorDeclaration(node.parent) && !ts.isEnumMember(node.parent) &&
      !ts.isJsxAttribute(node.parent) && !ts.isLabeledStatement(node.parent) && !ts.isQualifiedName(node.parent) &&
      !(ts.isBindingElement(node.parent) && node.parent.propertyName === node) &&
      !(ts.isImportSpecifier(node.parent) && node.parent.propertyName === node)) {
      at(node, `${node.text} declared here: the guard reads it as the global, so no file it checks may bind the name`);
    }
    // The context and API checks often ask for the same expression type.
    let nodeType: ts.Type | undefined;
    // N1: the frame context is read by name only (W2 review: ctx['a'+'pi'], Object.values(useFrame()), Reflect.get(ctx, ...)).
    if (!ctxOwner) {
      const isCtx = isUseFrameCall(g, node) || (ctxType !== null && (
        (ts.isIdentifier(node) && !isNameOnly(node) && !inType(node)) || ts.isPropertyAccessExpression(node) || ts.isElementAccessExpression(node) || ts.isCallExpression(node) || ts.isAwaitExpression(node)
      ) && !(ts.isIdentifier(node) && ts.isParameter(node.parent)) && !(ts.isPropertyAccessExpression(node.parent) && node.parent.name === node) &&
        isCtxType(nodeType = checkerOf(g.program).getTypeAtLocation(node), ctxType));
      if (isCtx) {
        const why = ctxUseProblem(g, node);
        if (why) at(node, why);
      }
    }
    // The raw transport is never touched from a screen or the frame.
    if (ts.isPropertyAccessExpression(node) && ts.isIdentifier(node.name) && node.name.text === 'transport') {
      at(node, 'the raw transport (api.transport) is not for screens');
    }
    // Every read of api sits where the check can follow it.
    if (apiRef(node)) {
      const why = apiUseProblem(g, file, node);
      if (why) at(node, why);
    }
    // A renamed destructuring or import of api.
    if (ts.isBindingElement(node) && keyOf(node.propertyName as ts.PropertyName | undefined) === 'api' && !(ts.isIdentifier(node.name) && node.name.text === 'api')) {
      at(node, 'api destructured under another name: the check follows only api.name(...)');
    }
    if (ts.isImportSpecifier(node) && node.propertyName && node.propertyName.text === 'api' && node.name.text !== 'api') {
      at(node, 'api imported under another name: the check follows only api.name(...)');
    }
    // The string 'api' only indexes (ctx['api']): Reflect.get(ctx, 'api') and the like are refused.
    if (ts.isStringLiteralLike(node) && node.text === 'api') {
      const p = wrapped(node).parent;
      const indexes = p && ts.isElementAccessExpression(p) && unwrap(p.argumentExpression) === node;
      const key = p && (ts.isComputedPropertyName(p) || ((ts.isPropertyAssignment(p) || ts.isPropertySignature(p)) && p.name === node));
      const typeLike = inType(node) || (p && (ts.isImportDeclaration(p) || ts.isExportDeclaration(p)));
      if (!indexes && !key && !typeLike) at(node, "the name 'api' as a string hides api from this check: use api.name(...)");
    }
    // Parameters: one that is api by another name, or typed any, could carry api unseen.
    if (ts.isParameter(node)) {
      const named = ts.isIdentifier(node.name) && node.name.text === 'api';
      if (node.type && ts.isTypeReferenceNode(node.type) && ts.isIdentifier(node.type.typeName) && node.type.typeName.text === 'Api' && !named) {
        at(node, 'an Api parameter must be named api, so the check can follow it');
      } else if (node.type && node.type.kind === ts.SyntaxKind.AnyKeyword) {
        at(node, 'a parameter typed any could carry api unseen: give it its real type');
      } else if (apiType && !named && isApiType(checkerOf(g.program).getTypeAtLocation(node), apiType)) {
        at(node, 'a parameter that takes api must be named api, so the check can follow it');
      }
    }
    // Where the program has the real Api type: no other expression may hold it (outside App.tsx).
    if (apiType && !apiRef(node) && (
      (ts.isIdentifier(node) && !isNameOnly(node) && !inType(node)) || ts.isPropertyAccessExpression(node) || ts.isElementAccessExpression(node) ||
      ts.isCallExpression(node) || ts.isNewExpression(node) || ts.isConditionalExpression(node) || ts.isBinaryExpression(node) || ts.isAwaitExpression(node)
    ) && !(ts.isIdentifier(node) && ts.isParameter(node.parent))) {
      const isCallee = node.parent && (ts.isCallExpression(node.parent) || ts.isNewExpression(node.parent)) && node.parent.expression === node;
      if (!isCallee && isApiType(nodeType ?? checkerOf(g.program).getTypeAtLocation(node), apiType)) {
        at(node, 'this holds api under a form the check cannot follow: use api.name(...)');
      }
    }
    // W3 review N1: a raw request, x.request or x['request'], read or called, anywhere. A row's
    // request id (RESENDS) is a string and passes; anything callable, or that the checker can't
    // type, is refused.
    if ((ts.isPropertyAccessExpression(node) || ts.isElementAccessExpression(node)) && accessName(node) === 'request' && !inType(node) &&
      callable(checkerOf(g.program).getTypeAtLocation(node))) {
      at(node, 'a raw request() bypasses the call list');
    }
    if (ts.isBindingElement(node) && keyOf((node.propertyName ?? node.name) as ts.PropertyName) === 'request' &&
      callable(checkerOf(g.program).getTypeAtLocation(node))) {
      at(node, 'a raw request() taken out bypasses the call list');
    }
    if (ts.isCallExpression(node) && ts.isPropertyAccessExpression(node.expression) && isApi(node.expression.expression)) {
      const name = node.expression.name.text;
      let call: string | null = null;
      if (name === 'call') {
        const a0 = node.arguments[0] ? unwrap(node.arguments[0]) : undefined;
        if (!a0 || !ts.isStringLiteralLike(a0)) at(node, 'api.call with a name that is not a literal');
        else call = a0.text;
      } else if (CALLS.has(name)) {
        call = name;
      } else {
        at(node, `api.${name} is not in the call list (src/core/calls.ts)`);
      }
      if (call !== null) {
        const arg = name === 'call' ? node.arguments[1] : node.arguments[0];
        const unless = (READ_ONLY_UNLESS as Record<string, string>)[call];
        // W3: route_rerun and purge read only with dry_run's last word the literal true.
        const readWhen = (READ_WHEN_TRUE as Record<string, string>)[call];
        const dry = readWhen !== undefined && literalTrue(arg, readWhen);
        const changes = !dry && (CHANGE.has(call) || (unless !== undefined && objectHas(arg, unless)) || (!READ.has(call) && unless === undefined));
        const unasked = (UNASKED as Record<string, { field: string; only: string }>)[call];
        const ask = askOf(node);
        // W4 review N1: a change in an act is made at the act's own top level, never in a callback
        // (forEach, map, reduce and the like), which could be run late or more than once.
        if (changes && ask) {
          const fn = nearestFn(node);
          if (fn && !isActOrCheckFn(fn)) at(node, `${call} inside a callback in an act: make each change at the act's own level (a for loop with await)`);
        }
        if (changes && !ask) {
          // The one change made without a question (calls.ts UNASKED), only by the one function
          // named for it, and only through api.name(...) so the name is seen.
          // W4 re-check: every change made at once goes through confirm/store.ts inStore, as the
          // body of the arrow handed to it, with the keypress's `training`.
          const viaStore = inStoreCall(g, node);
          const allowed = unasked !== undefined && name !== 'call' && objectHas(arg, unasked.field) &&
            enclosingFunctionName(viaStore ?? node) === unasked.only;
          // A DIRECT call (calls.ts) acts at once, only in a file that owns it, through
          // api.name(...), and never with its traffic field (qsl with send is asked).
          const direct = (DIRECT as Record<string, { files: readonly string[]; onlyOff?: readonly string[] }>)[call];
          const tf = (TRAFFIC_WHEN as Record<string, string>)[call];
          const owned = direct !== undefined && name !== 'call' && ownsFile(file, direct.files);
          // W3 OFF lane: a direct call that may only turn things OFF carries nothing but those
          // fields, each the literal false: no spread, no other key, no value it can't read.
          const offOk = !direct?.onlyOff || offOnly(arg, direct.onlyOff);
          const directOk = owned && offOk && !(tf !== undefined && fieldOn(arg, tf));
          if (owned && !offOk) at(node, `${call} at once may only turn ${direct!.onlyOff!.join(' or ')} OFF: an object of those fields, each the literal false, and nothing else`);
          else if (Object.hasOwn(KEY_CHANGES, call) && name !== 'call' && ownsFile(file, KEY_OWNERS)) { /* the Confirmer's own key ops */ }
          else if (!allowed && !directOk) at(node, `${call} changes something: call it only inside an act passed to ask()`);
          else if (!viaStore) at(node, `${call} at once goes through inStore(api, training, () => api.${name}(...)) (confirm/store.ts): the store at the keypress is checked first`);
        }
        const whenField = (TRAFFIC_WHEN as Record<string, string>)[call];
        const unlessTrue = (TRAFFIC_UNLESS_TRUE as Record<string, string>)[call];
        // Review N7: form_submit is traffic unless its ask says why not (calls.ts TRAFFIC_UNLESS_SAID).
        const said = (TRAFFIC_UNLESS_SAID as Record<string, string>)[call];
        const traffic = TRAFFIC_CALLS.has(call) || (whenField !== undefined && fieldOn(arg, whenField)) ||
          (unlessTrue !== undefined && !literalTrue(arg, unlessTrue)) || (said !== undefined && !(ask && saysNotTraffic(ask, said)));
        if (said !== undefined && changes && ask && !hasCheck(ask)) {
          at(node, `${call} runs the form's call at once: the ask() around it must carry a check (the core's form_check inside the question)`);
        }
        if (traffic && ask && !hasTrafficGate(ask)) {
          at(node, `${call} queues traffic: the ask() around it must say gate: 'traffic'`);
        }
        // W3: a field that turns an automatic sender on (bbs_set machine_mode, routing) is protected.
        const guarded = (PROTECTED_WHEN as Record<string, readonly string[]>)[call] ?? [];
        const on = guarded.filter((f) => fieldOn(arg, f));
        if (on.length && ask && !hasTrafficGate(ask)) {
          at(node, `${call} ${on.join(' and ')} ON is protected: the ask() around it must say gate: 'traffic' (or the field's last word must be false or undefined)`);
        }
        // W3: a protected bulk delete (purge) asks with its dry run read in its own check.
        if (PROTECTED_CALLS.has(call) && changes && ask && !hasCheck(ask)) {
          at(node, `${call} is protected: the ask() around it must carry a check that reads the dry run inside the question's own flight`);
        }
      }
    }
    ts.forEachChild(node, visit);
  };
  visit(sf);
  return out;
}

// ---- programs ------------------------------------------------------------------------------

const SRC = resolve(dirname(new URL(import.meta.url).pathname), '..');
const APP_ROOT = resolve(SRC, '..');

/** The compiler options of tsconfig.app.json (strict, the app's lib and JSX). */
export function appOptions(): ts.CompilerOptions {
  const cfg = ts.readConfigFile(join(APP_ROOT, 'tsconfig.app.json'), ts.sys.readFile);
  const parsed = ts.parseJsonConfigFileContent(cfg.config, ts.sys, APP_ROOT);
  return { ...parsed.options, noEmit: true, incremental: false, tsBuildInfoFile: undefined };
}

/** Parsed files that never change between programs (lib, node_modules, the app's own sources). */
const cache = new Map<string, ts.SourceFile>();

function host(options: ts.CompilerOptions, planted: Map<string, string>): ts.CompilerHost {
  const h = ts.createCompilerHost(options, true);
  const base = { getSourceFile: h.getSourceFile, fileExists: h.fileExists, readFile: h.readFile };
  h.fileExists = (f) => planted.has(resolve(f)) || base.fileExists.call(h, f);
  h.readFile = (f) => planted.get(resolve(f)) ?? base.readFile.call(h, f);
  h.getSourceFile = (f, lang, onError, fresh) => {
    const p = planted.get(resolve(f));
    if (p !== undefined) return ts.createSourceFile(f, p, lang, true, f.endsWith('x') ? ts.ScriptKind.TSX : ts.ScriptKind.TS);
    const hit = cache.get(f);
    if (hit && !fresh) return hit;
    const sf = base.getSourceFile.call(h, f, lang, onError, fresh);
    if (sf) cache.set(f, sf);
    return sf;
  };
  return h;
}

/** Is this absolute path one of the files the guard covers (screens, frame, confirm, state, App.tsx)? */
export function guardedPath(abs: string): boolean {
  const r = abs.replace(/\\/g, '/');
  const s = SRC.replace(/\\/g, '/');
  return ['screens', 'frame', 'confirm', 'state'].some((d) => r.startsWith(`${s}/${d}/`)) || r === `${s}/App.tsx`;
}

/** One program over the guarded files (and whatever they import), for the real-file check. */
export function guardProgram(files: readonly string[]): GuardProgram {
  const options = appOptions();
  const program = ts.createProgram({ rootNames: files.map((f) => resolve(f)), options, host: host(options, new Map()) });
  // Bind the shared checker and resolve both exports once, before the first file's test.
  const g = { program, guarded: guardedPath };
  return { ...g, types: { api: apiTypeOf(g), ctx: ctxTypeOf(g) } };
}

/**
 * Check a planted source: one program holding `source` at `file` (relative paths are taken
 * under src/ when they start with src/, else under the app). The planted file is guarded; so
 * is any real guarded file it imports.
 */
export function checkSource(file: string, source: string, others: Record<string, string> = {}): Violation[] {
  // A planted name the compiler would not load (direct.ts.bak) is planted with .ts after it; the
  // ownership checks still see `file` as written.
  const named = file.startsWith('/') ? file : resolve(APP_ROOT, file);
  const abs = /\.tsx?$/.test(named) ? named : `${named}.ts`;
  const options = appOptions();
  // `others`: more planted files the first may import (paths as for `file`). They are guarded
  // only where a real file there would be.
  const planted = new Map([[abs, source], ...Object.entries(others).map(([f, s]) => [f.startsWith('/') ? f : resolve(APP_ROOT, f), s] as [string, string])]);
  const program = ts.createProgram({ rootNames: [abs], options, host: host(options, planted) });
  const sf = program.getSourceFile(abs);
  if (!sf) throw new Error(`no source for ${file}`);
  return checkSourceFile({ program, guarded: (f) => f === abs || guardedPath(f) }, sf, file);
}
