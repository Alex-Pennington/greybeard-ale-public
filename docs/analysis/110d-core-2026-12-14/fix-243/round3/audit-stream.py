"""Check both generated messages, including the extra Poor seeds."""
import run

# Import the review case list without running any channel or decoder.
namespace = {}
exec(open('stream.py').read().split('with ThreadPoolExecutor')[0], namespace)
for w, n, eom, fading, s in namespace['todo']:
    for i in range(2):
        data = run.random.Random(243000000 + s*2 + i).randbytes(n)
        assert data == run.clear_marker(data), (s, i)
print('232 pairs scanned, no EOM collision')
