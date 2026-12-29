# RM27 Flight Lab · 无人机仿真调试中心

这个分支在 [RM27-CUAV v2.6.0](https://github.com/MalzaharGeng/RM27-Combat-UAV/tree/v2.6.0) 上提供 Windows 调试界面。Windows 管理窗口，WSL 运行 PX4、Gazebo 和视觉算法。可以启动完整往返、实时核对基地装甲板、调整识别参数和复查任务结果。

![调试中心控制台：任务进度、往返航迹、定位状态与落点误差](tools/debug_station/console.png)

图为开发时保留的控制台截图，页脚显示当时的 v2.5.0，分支安装使用 v2.6.0。截图中的 1.96 mm 是该次任务的落点误差，不是板前定位精度或多轮均值。

## 安装与启动

1. 在 Windows 检出本分支，使用 WSL Ubuntu-26.04 默认用户。按 [v2.6.0 安装说明](experiments/hpad_joint_20261123/relaunch_sitl_20261130/vio_light/v260/README.md) 准备独立运行目录，完成测试与 `qualify.sh`。工作站写入的是这个目录的参数，建议单独准备调试副本。保留上游 v2.5.0 构建。
2. 在 WSL 终端进入仓库根目录，确认 `python3 -c 'import psutil'` 可用，然后安装后端。目录已存在时安装器会停止，防止覆盖历史和参数。不要从 Windows 直接编辑 WSL 内的运行文件。
3. Windows 安装 Python 3.11+ 并让 `pythonw.exe` 可在 PATH 中找到。在资源管理器双击 [launch.cmd](tools/debug_station/windows/launch.cmd)，使用 Edge 应用窗口或默认浏览器。启动器仅监听 Windows 本机，按需通过 WSL 标准输入输出通信，无需公网服务。

```bash
RUN="$HOME/drone_sim/experiments/hpad_joint_20261123/relaunch_sitl_v260"
python3 -B tools/debug_station/wsl/setup.py "$RUN"
bash ~/rm27-station-v260/verify.sh all
```

## 一轮调试怎么做

- **仿真控制台**：选择下视水平视场角（75°、90°、100°、160°）和无头或 Viewer。先点“无动力检查”，再点“启动完整仿真”。完整任务还会自行生成匹配的停桨记录。控制台的轨迹为 Gazebo 真值 ENU，PX4 位置为局部 NED，两者坐标轴不同。
- **装甲板重投影**：在板前定位阶段显示同曝光左右目。绿色四角表示整板范围，紫框标灯条，黄圈和青色十字分别为补偿后的观测和重投影。六层标记可独立切换，RMS 只在下方显示。无任务时可点“查看示例”。[识别方法与局限](https://github.com/MalzaharGeng/RM27-Combat-UAV/tree/master#装甲板识别从两根灯条到机体位置)
- **参数工作台**：可调项共 100 个，其中装甲板相关 58 个。点源码行号核对，修改后预览差异，再应用。保存前自动备份并执行模块测试，失败时自动恢复。调整后的完整飞行效果仍需另跑一次。保存方案只存草稿。
- **日志诊断与运行记录**：区分停桨与飞行阶段。先读首个失败原因，再按曝光查看 `board_camera_observations.jsonl` 和 `nested_observations.jsonl`。最终结论以 `continuous_audit.json` 为准。关闭窗口不会停掉正在运行的仿真；需停止时点“停止本轮”。

## 本地文件

- [Windows 窗口与前端](tools/debug_station/windows)；窗口日志、浏览器配置和临时连接状态只在本地生成。
- [WSL 调度与参数管理](tools/debug_station/wsl)；安装到 `~/rm27-station-v260`，其中 `sim` 指向安装时指定的仿真目录。历史任务、参数快照和方案分别保存在 `runs/`、`versions/` 和 `profiles/`。
- [主线构建与历史版本](https://github.com/MalzaharGeng/RM27-Combat-UAV/tree/master) · [装甲板与下视精降验证](docs/verification/f04_20261229_v260/README.md)
