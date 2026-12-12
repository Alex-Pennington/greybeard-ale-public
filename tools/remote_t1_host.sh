#!/bin/bash
# Run once on a fresh c-8 with the two archives in /scratch.
set -eu
cd /scratch
# The DO image's UFW drops locally generated multicast arriving on eth0.
ip route replace 239.192.85.0/24 dev lo
export DEBIAN_FRONTEND=noninteractive
apt-get install -y cmake g++ make git libsqlite3-dev libssl-dev zlib1g-dev libexpat1-dev \
    pkg-config python3-numpy python3-scipy >apt.log
if ! command -v npm >/dev/null; then
    apt-get install -y npm >>apt.log
fi
# Playwright rejects the image's Node 18. Keep Node 22 on PATH for later shells too.
npm install --global --prefix /usr/local node@22 --no-audit --no-fund >node.log 2>&1
hash -r
node -e 'process.exit(Number(process.versions.node.split(".")[0] !== "22"))'

mkdir -p ale
tar xzf ale.tgz -C ale
if [ -d melpe ]; then
    mkdir -p ale/third_party/melpe
    cp -a melpe/. ale/third_party/melpe/
fi
tar xzf core.tgz
(
    cd ale/apps/gale-web
    npm ci --no-audit --no-fund >/scratch/npm.log 2>&1
    node_modules/.bin/playwright install-deps chromium >/scratch/deps.log 2>&1
)
cmake -S src/appliance-core -B build -DCMAKE_BUILD_TYPE=Release >build.log
cmake --build build -j8 --target appliance-core >>build.log
