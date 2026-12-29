#!/usr/bin/env bash
set -euo pipefail
cd "$(realpath "$1")"
[[ $(cat .rm27-sitl-version) == v2.6.0 ]]
export PYTHONDONTWRITEBYTECODE=1
source "$HOME/drone_sim/env.sh"
set +u
source "$HOME/px4_ws_201/install/setup.bash"
source "$HOME/harrier_apriltag_ws/install/local_setup.bash"
export PYTHONPATH="/opt/ros/lyrical/opt/gz_transport_vendor/lib/python:/opt/ros/lyrical/opt/gz_msgs_vendor/lib/python:$PYTHONPATH"
python3 -B -m unittest test_f04_reference_robustness
python3 -B -m unittest discover -s . -p 'test_continuous*.py'
