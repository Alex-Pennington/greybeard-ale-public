set -eu
bash build.sh
mkdir -p raw
h=modem/src/m110d/appd_rx.h
sed -i '/const bool moving = strong/a\        if (moving) std::fprintf(stderr, "@local@\\n");
 /const bool tracking = moving_carrier();/a\        if (tracking) std::fprintf(stderr, "@probe@\\n");' "$h"
sed -i 's/sw = c.sweep_start_hz, dir = 1;/sw = c.sweep_start_hz, dir = -1;/' modem/src/channel/appe_channel.h
cmake --build build -j8 --target m110d_rx m110d_chan
cp build/bin/m110d_rx counted
cp build/bin/m110d_chan falling
tar xf fix.tgz -C modem src/channel/appe_channel.h src/m110d/appd_rx.h
touch "$h" modem/src/channel/appe_channel.h
cmake --build build -j8 --target m110d_rx m110d_chan
cmp fix build/bin/m110d_rx
