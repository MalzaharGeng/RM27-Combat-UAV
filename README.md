# RM27 Flight Lab v1.5.0 · 无人机仿真调试中心

在 Windows 上启动和调试 [RM27-CUAV](https://github.com/MalzaharGeng/RM27-Combat-UAV) 的 PX4 / Gazebo 仿真。调试中心独立编号，当前适配 **SITL v2.6.0**。

[安装与启动](tools/debug_station/README.md#安装与启动) · [从旧版升级](tools/debug_station/README.md#从旧版升级) · [使用指南](tools/debug_station/README.md) · [仿真验证](docs/verification/f04_20261229_v260/README.md)

## 离线日志诊断

![Flight Lab 的诊断概览、判断依据和飞行时间线](tools/debug_station/diagnosis.png)

仿真结束后，在「运行记录 → 诊断」查看首次异常、判断依据和排查建议。点击飞行阶段可查看同步曲线、对照成功轮或定位原始日志。分析在本机完成，飞行期间不增加诊断采样。

## 其他功能

- **仿真控制台**：运行无动力预检或完整往返任务，查看航迹和定位状态。
- **装甲板重投影**：分层查看双目图像、灯条端点和重投影误差。
- **参数工作台**：预览修改、运行回归测试、保存方案与回滚。

[Windows 前端](tools/debug_station/windows) · [WSL 后端](tools/debug_station/wsl) · [返回项目主页](https://github.com/MalzaharGeng/RM27-Combat-UAV/tree/master)
