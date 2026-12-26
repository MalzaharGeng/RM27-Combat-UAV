#!/usr/bin/env bash
set -eo pipefail
. /etc/os-release
if [[ "$(uname -m)" != aarch64 || "$VERSION_CODENAME" != jammy ]]; then
  echo "Expected ARM64 Ubuntu 22.04 (Jammy)" >&2
  exit 1
fi
sudo apt-get update
if ! apt-cache show ros-humble-ros-base >/dev/null 2>&1; then
  echo "Configure the official ROS 2 Humble apt repository first (see README)." >&2
  exit 1
fi
sudo apt-get install -y build-essential cmake ninja-build git git-lfs pkg-config \
 python3-dev python3-numpy python3-opencv python3-yaml python3-setuptools python3-empy \
 libopencv-dev libeigen3-dev libboost-serialization-dev libssl-dev libxxhash-dev \
 libgl1-mesa-dev libegl1-mesa-dev libglew-dev libepoxy-dev libx11-dev libxkbcommon-dev \
 libpng-dev libjpeg-dev libtiff-dev liblz4-dev libzstd-dev libglvnd-dev \
 ros-humble-ros-base ros-humble-ament-cmake ros-humble-rosidl-default-generators \
 ros-humble-rmw-fastrtps-cpp ros-humble-rosgraph-msgs ros-humble-sensor-msgs \
 ros-humble-geometry-msgs ros-humble-std-msgs ros-humble-rclpy ros-humble-rclcpp \
 iproute2 util-linux
python3 -c 'import cv2,numpy,yaml; print("OpenCV",cv2.__version__)'
unshare -Urn ip link set lo up
