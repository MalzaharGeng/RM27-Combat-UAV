#!/usr/bin/env bash
set -eo pipefail
module=$(dirname "$(realpath "$0")")
cd "$module"
test "$(uname -m)" = aarch64 || { echo "Requires ARM64"; exit 1; }
test -r /opt/ros/humble/setup.bash
cmp VERSION runtime/VERSION
python3 -c 'import numpy, cv2, yaml'
sha256sum --strict --quiet -c SHA256SUMS
mkdir -p out
cd out
exec 8>build.lock
flock -n 8
tar -xzf "$module/rm27-board-src-r1.tar.gz"
cp "$module/src/ORBmatcher.cc" sources/orb_b04/src/
export JOBS=${JOBS:-1}


cmake -G Ninja -S sources/pangolin -B build/pango -DCMAKE_INSTALL_PREFIX="$PWD/deps" -DCMAKE_BUILD_TYPE=Release -DBUILD_EXAMPLES=OFF -DBUILD_PANGOLIN_PYTHON=OFF -DBUILD_TESTS=OFF -DBUILD_TOOLS=OFF
cmake --build build/pango --parallel "${JOBS:-2}"
cmake --install build/pango

source /opt/ros/humble/setup.bash
cmake -G Ninja -S sources/px4_msgs -B build/msgs -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX="$PWD/deps" -DBUILD_TESTING=OFF
cmake --build build/msgs --parallel "${JOBS:-2}"
cmake --install build/msgs
cmake -G Ninja -S sources/apriltag -B build/tag -DCMAKE_INSTALL_PREFIX="$PWD/deps" -DCMAKE_INSTALL_LIBDIR=lib -DCMAKE_BUILD_TYPE=Release -DBUILD_EXAMPLES=OFF -DBUILD_PYTHON_WRAPPER=ON -DPython3_EXECUTABLE=/usr/bin/python3 '-DCMAKE_INSTALL_RPATH=$ORIGIN/../..'
cmake --build build/tag --parallel "${JOBS:-2}"
cmake --install build/tag

set -eo pipefail
export Pangolin_DIR="$PWD/deps/lib/cmake/Pangolin"
cmake -G Ninja -S sources/orb_b04 -B build/orb -DCMAKE_BUILD_TYPE=Release \
 -DORB_SLAM3_BUILD_DATASET_EXAMPLES=OFF -DORB_SLAM3_BUILD_CAMERA_EXAMPLES=OFF \
 -DORB_SLAM3_WITH_PX4=OFF -DORB_SLAM3_NATIVE_ARCH=OFF \
 -DPangolin_DIR="$Pangolin_DIR" -DCMAKE_BUILD_WITH_INSTALL_RPATH=ON \
 '-DCMAKE_INSTALL_RPATH=$ORIGIN' -DCMAKE_EXPORT_COMPILE_COMMANDS=ON
cmake --build build/orb --target ORB_SLAM3 --parallel "${JOBS:-2}"

a=$PWD/algorithms-v2.5.0
r=$PWD/releases/$(cat "$module/VERSION")
mkdir -p "$a" "$r" tuning logs/preflight data/replay
cp -a "$module/runtime/." "$a/"
cp "$module/src/tag_observer.py" "$a/python/"
cp "$module"/{replay-opt,bench.sh,bench.py,metrics.py,inputs.sha256,att.csv,frozen.json} "$r/"
cp "$module"/tuning/{rm27-tune,tune.py,sensor_probe.py,README.md} tuning/
if ! test -f tuning/params.json; then cp "$module/tuning/params.json" tuning/; fi
chmod +x "$a/rm27-algo" tuning/rm27-tune "$r/replay-opt" "$r/bench.sh"
tar -xzf "$module/data/runtime-assets.tar.gz" -C "$a"
mkdir -p "$a"/{hangar_front_tag,python/evidence/direct_f04_stage2_review_20261203}
ln -sfn ../../snapshot "$a/python/evidence/direct_f04_cruise3_design_20261202"
ln -sfn ../../../snapshot/return_geometry.json "$a/python/evidence/direct_f04_stage2_review_20261203/return_board_height_geometry.json"
ln -sfn ../assets/6f7f258a9f474308aab0a60c20e7dad8243bb9add46ea1b3ac5dfd15d0270ef7 "$a/hangar_front_tag/rm27_hangar_front_tag.sdf"
tar -xzf "$module/data/viba2yaw01-replay-r1.tar.gz" -C data/replay
if ! test -f data/replay/viba2yaw01-mono8/images.raw; then
 python3 "$module/decode.py" "$PWD/data/replay"
fi
(cd "$r" && sha256sum --quiet --strict -c inputs.sha256)

source /opt/ros/humble/setup.bash
a=$PWD/algorithms-v2.5.0
mkdir -p "$a"/{lib,ros,bin,python}
cp -a deps/lib/lib{px4_msgs*,pango*,apriltag*}.so* "$a/lib/"
cp -a deps/local/lib/python3.10/dist-packages/px4_msgs "$a/ros/"
cp deps/lib/python3.10/site-packages/apriltag*.so "$a/python/"
cp build/orb/lib/{libORB_SLAM3.so,libDBoW2.so} build/orb/Thirdparty/g2o/lib/libg2o.so "$a/lib/"
export CMAKE_PREFIX_PATH="$PWD/deps:${CMAKE_PREFIX_PATH:-}"
export AMENT_PREFIX_PATH="$PWD/deps:${AMENT_PREFIX_PATH:-}"
cmake -G Ninja -S "$module" -B build/nodes -DCMAKE_BUILD_TYPE=Release -DPangolin_DIR="$PWD/deps/lib/cmake/Pangolin"
cmake --build build/nodes --parallel "${JOBS:-2}"

(cd "$a" && find . -type f ! -name SHA256SUMS ! -name '*.pyc' -print0 | sort -z | xargs -0 sha256sum > SHA256SUMS)
(cd "$r"
 sha256sum ../../algorithms-v2.5.0/bin/* ../../algorithms-v2.5.0/lib/libORB_SLAM3.so ../../algorithms-v2.5.0/python/tag_observer.py ../../algorithms-v2.5.0/config/sitl/RM27_Harrier_IMU_Stereo_baseline.yaml bench.sh bench.py att.csv frozen.json >baseline.sha256
 cmp -s ../../tuning/params.json frozen.json || echo "Tuning has changed; restore the frozen parameters before running replay-opt."
)
"$a/rm27-algo" deps
"$a/rm27-algo" check
./tuning/rm27-tune show
echo "Replay: $r/replay-opt"
