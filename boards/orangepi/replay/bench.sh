#!/bin/bash
set -eo pipefail
p=$(dirname "$(realpath "$0")")
root=$(realpath "$p/../..")
a="$root/algorithms-v2.5.0"
exec 9>"$root/logs/preflight/vio_test.lock"
flock -n 9
[[ "$(id -u)" == 0 && "$(awk 'NR==1{print $3}' /proc/self/uid_map)" == 1 ]]
ip link set lo up
[[ "$1" =~ ^[a-z0-9_]+$ && "$3" =~ ^(mono|rgb)$ ]]
export RM27_BIND="${4:-1}"
test "$(ip -o link show up | cut -d: -f2 | xargs)" = lo
source /opt/ros/humble/setup.bash
export RM27_REPLAY_ISOLATED=1 ROS_LOCALHOST_ONLY=1 ROS_DOMAIN_ID=91 RMW_IMPLEMENTATION=rmw_fastrtps_cpp FASTRTPS_DEFAULT_PROFILES_FILE="$a/config/loopback.xml"
export LD_LIBRARY_PATH="$a/lib:$LD_LIBRARY_PATH" PYTHONPATH="$a/ros:$PYTHONPATH" OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1
cd "$p"
sha256sum --strict --quiet -c baseline.sha256
sha256sum --strict --quiet -c inputs.sha256
mkdir "$p/logs/$1"
cd "$p/logs/$1"
trap 'echo $? >status' EXIT
ip -br addr show up >interfaces.txt
"$a/rm27-algo" with-gray python3 -Bu "$p/bench.py" "$2" "$3"
