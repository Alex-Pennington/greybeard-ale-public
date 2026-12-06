const profiles = {
  'codec2-700c': { name: 'Codec2 700C', mode: '1200S', suffix: '.c2' },
  'melpe-600': { name: 'MELPe 600', mode: '600V', suffix: '.melpe' },
  'melpe-1200': { name: 'MELPe 1200', mode: '1200V', suffix: '.melpe' },
  'melpe-2400': { name: 'MELPe 2400', mode: '2400V', suffix: '.melpe' },
} as const;

export function voiceProfile(id: unknown) {
  return typeof id === 'string' && Object.hasOwn(profiles, id)
    ? profiles[id as keyof typeof profiles] : undefined;
}
