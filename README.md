# RM27-CUAV · Harrier 无人机自主导航

![Harrier V2 四旋翼与 Team Combat 队标，背景为 RMUC 2027 赛场](docs/images/harrier_v2_team_combat.webp)

RM27-CUAV 面向 RoboMaster 2027，让 Harrier 四旋翼在没有卫星定位的室内赛场自主往返。无人机从 H 台起飞，在基地装甲板前悬停，降落停桨后沿用原地图复飞，最后返回 H 台精准降落。

## 系统拓扑

![程序拓扑：视觉惯性定位与装甲板定位支持任务调度，航线控制和机库精降向 PX4 发送飞行指令。板前悬停后的撞击任务为预留分支。](docs/images/rm27_topology.svg)

## 运行与验证

v2.6.0 已在 PX4 与 Gazebo 中完成五轮往返仿真。Orange Pi Zero 3W 上的验证使用录制数据回放，尚未进行实机闭环飞行验证。

## 常用链接

- **仿真与调试**：[安装与启动](experiments/hpad_joint_20261123/relaunch_sitl_20261130/vio_light/v260/README.md) · [调试中心](https://github.com/MalzaharGeng/RM27-Combat-UAV/tree/debug-station/tools/debug_station) · [离线测试与日志复算](docs/OPERATIONS.md)
- **架构与源码**：[系统架构](docs/ARCHITECTURE.md) · [ORB-SLAM3](https://github.com/MalzaharGeng/ORB_SLAM3) · [PX4 源码与构建](docs/PX4_SOURCE.md)
- **机体与场景**：[Harrier 模型](rm27_sim/models/drone_harrier/) · [相机、H 台与 AprilTag 布局](docs/HARRIER_HANGAR.md)
- **仿真验证**：[v2.6.0 往返飞行报告](docs/verification/f04_20261229_v260/README.md) · [历次验证记录](docs/verification/README.md) · [版本历史](docs/VERSIONS.md)
- **香橙派回放**：[编译与运行](https://github.com/MalzaharGeng/RM27-Combat-UAV/blob/实机验证/boards/orangepi/replay/README.md) · [板端测试报告](https://github.com/MalzaharGeng/RM27-Combat-UAV/blob/实机验证/boards/orangepi/replay/REPORT.md)
