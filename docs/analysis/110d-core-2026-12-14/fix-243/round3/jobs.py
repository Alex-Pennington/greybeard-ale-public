def jobs():
    for w in (3, 7, 10):
        for s in range(7101, 7104):
            yield 'hour', w, s, 3600
    for s in range(7001, 7031):
        for w in (*range(11), 13):
            yield 'poor', w, s, 600
    for s in range(7201, 7207):
        for w in range(14):
            yield 'white', w, s, 600, 'awgn'
    for w in range(14):
        for il in ('ultra-short', 'short', 'medium'):
            if w == 0 and il == 'ultra-short':
                continue
            for ch in ('clean', 'awgn', 'poor'):
                yield 'pair', w, 7301, 600, ch, il
    for sign in (75, -75):
        for s in range(7401, 7405):
            yield 'offset', 10, s, 300, 'poor', 'long', sign
    for s in range(7601, 7607):
        yield 'sweep', 10, s, 600, 'awgn'
