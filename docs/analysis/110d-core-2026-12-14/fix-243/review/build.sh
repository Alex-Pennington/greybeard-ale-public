set -eu
mkdir modem
tar xf fix.tgz -C modem
cmake -S modem -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build -j8 --target m110d_rx m110d_tx m110d_chan
cp build/bin/m110d_rx fix
cp modem/src/m110d/appd_rx.h fix.h
cp base.h modem/src/m110d/appd_rx.h
cmake --build build -j8 --target m110d_rx
cp build/bin/m110d_rx base
cp fix.h modem/src/m110d/appd_rx.h
