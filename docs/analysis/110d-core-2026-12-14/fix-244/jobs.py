import random


def jobs():
    for s, start in enumerate((-75, 75, 64.025, -39.17, 7.19, 46.33), 8001):
        yield 'hour', 10, s, 3600, 'awgn', 'long', 0, 20, start
    rng = random.Random(244)
    for s in range(8010, 8070):
        yield 'random', 10, s, 180, 'awgn', 'long', 0, 20, rng.uniform(-75, 75)
    for i, length in enumerate((1, 3, 5, 6, 7, 20, 32)):
        for j, start in enumerate((-75, 71.1, 17.23)):
            yield 'length', 10, 8070+3*i+j, 180, 'awgn', 'long', 0, length, start
    for i, sign in enumerate((75, -75)):
        for s in range(8101+4*i, 8105+4*i):
            yield 'offset', 10, s, 300, 'poor', 'long', sign
    for i, rate in enumerate((10, 11, 12, 14, 16)):
        yield 'limit', 10, 8110+i, 3600, 'awgn', 'long', 0, 20, 0, rate
    pairs = []
    for s in range(8201, 8231):
        for w in (*range(11), 13):
            pairs.append(('poor', w, s, 600))
    for s in range(8301, 8307):
        for w in range(14):
            pairs.append(('white', w, s, 600, 'awgn'))
    for w in range(14):
        for il in ('ultra-short', 'short', 'medium'):
            if w or il != 'ultra-short':
                for ch in ('clean', 'awgn', 'poor'):
                    pairs.append(('pair', w, 8401, 600, ch, il))
    rng.shuffle(pairs)
    yield from pairs
