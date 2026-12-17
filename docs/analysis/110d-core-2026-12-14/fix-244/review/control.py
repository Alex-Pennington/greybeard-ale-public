# Positive control for the stderr counters on a swept burst.
exec(open('check.py').read().split('group=sys.argv')[0])
burst['run']('screen',10,35001,15,'awgn','long',0,20,63.275)
