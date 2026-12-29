#!/bin/bash
set -e
cd "$(dirname "$0")/sim"
source "$HOME/drone_sim/env.sh"
set +u
source "$HOME/px4_ws_201/install/setup.bash"
source "$HOME/harrier_apriltag_ws/install/local_setup.bash"
export PYTHONPATH="/opt/ros/lyrical/opt/gz_transport_vendor/lib/python:/opt/ros/lyrical/opt/gz_msgs_vendor/lib/python:$PYTHONPATH"
case "$1" in
 all) python3 -B -m unittest test_f04_reference_robustness -v || exit 1; pattern='test_continuous*.py';;
 tag) pattern='test_continuous_*tag*.py';;
 tof) pattern='test_continuous_tof*.py';;
 guard) pattern='test_continuous_vio_guard.py';;
 turn) pattern='test_continuous_turn_recovery.py';;
 *) exit 2;;
esac
python3 -B -m unittest discover -s . -p "$pattern" -v
