#!/bin/bash
# Run inside the container: copy the kit in and build the capture tool.
unset http_proxy https_proxy HTTP_PROXY HTTPS_PROXY
mkdir -p /work/code /work/out
cp -r /kit/lib.py /kit/xs /kit/ushell /kit/ax.py /kit/keeper.py /kit/run_vd.py /kit/pages /kit/capture /work/code/
cd /work/code || exit 1
chmod +x xs ushell
sed -i 's/\r$//' xs ushell ./*.py
cd capture && CARGO_TARGET_DIR=/work/target cargo build --release 2>&1 | tail -2
mkdir -p /work/code/bin
cp /work/target/release/capture /work/code/bin/
ls -la /work/code/bin | tail -1
