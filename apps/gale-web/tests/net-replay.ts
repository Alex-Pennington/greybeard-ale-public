import type { CoreReply, CoreRequest } from '../src/core/types';

export function recording(text: string) {
  const lines = text.trimEnd().split('\n');
  return lines.filter((_, index) => index % 2 === 0).map((line, index) => ({
    request: JSON.parse(line) as CoreRequest,
    reply: JSON.parse(lines[2 * index + 1]) as CoreReply,
  }));
}

export function matchingReplies(pairs: ReturnType<typeof recording>, request: CoreRequest) {
  return pairs.filter(({ request: wire }) => {
    const keys = new Set([...Object.keys(wire), ...Object.keys(request)]);
    return [...keys].every((key) => wire[key] === request[key]);
  }).map(({ reply }) => reply);
}
