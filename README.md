# RM27-CUAV · Harrier 无人机自主导航

![Harrier V2 四旋翼与 Team Combat 队标，背景为 RMUC 2027 赛场](docs/images/harrier_v2_team_combat.webp)

RM27-CUAV 面向 RoboMaster 2027，让 Harrier 四旋翼在没有卫星定位的室内赛场自主往返。无人机从 H 台起飞，在基地装甲板前悬停，降落停桨后沿用原地图复飞，最后返回 H 台精准降落。

## 系统拓扑

![前视双目和 IMU 为 ORB-SLAM3 提供输入，PX4 融合视觉位姿。任务控制结合装甲板、AprilTag 和 ToF 观测向 PX4 发送指令，并根据飞行状态调整航线。](docs/images/rm27_topology.svg)

- **去程定位**：ORB-SLAM3 结合双目图像与惯性数据估计位姿。接近基地时，双目相机识别装甲板灯条，修正悬停位置。
- **返航精降**：前视相机识别 AprilTag，引导飞机接近 H 台；下视相机接力对中，ToF 测距辅助控制下降高度。

## 运行与验证

v2.6.0 已在 PX4 与 Gazebo 中完成五轮往返仿真。Orange Pi Zero 3W 上的验证使用录制数据回放，尚未进行实机闭环飞行验证。

[仿真安装与启动](experiments/hpad_joint_20261123/relaunch_sitl_20261130/vio_light/v260/README.md) · [调试中心](https://github.com/MalzaharGeng/RM27-Combat-UAV/tree/debug-station/tools/debug_station) · [系统架构与源码](docs/ARCHITECTURE.md) · [仿真报告](docs/verification/f04_20261229_v260/README.md) · [板端回放](https://github.com/MalzaharGeng/RM27-Combat-UAV/blob/实机验证/boards/orangepi/replay/README.md)
