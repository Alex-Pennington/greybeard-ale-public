def jobs():
    for s in range(20000, 20012):
        for w in (*range(11), 13):
            yield 'poor', w, s, 600
    for s in range(20012, 20014):
        for w in (1, 2, 4, 6):
            yield 'hour', w, s, 3600
    for s in range(20014, 20022):
        for w in range(1, 5):
            yield 'below', w, s, 600
