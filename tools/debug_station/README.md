# RM27 Flight Lab v1.5.0 · 无人机仿真调试中心

Flight Lab 是 [RM27-CUAV](https://github.com/MalzaharGeng/RM27-Combat-UAV) 的本地调试工具。Windows 提供控制台，WSL 运行仿真、参数校验和离线诊断。调试中心独立编号，当前适配 **SITL v2.6.0**。

[安装与启动](#安装与启动) · [从旧版升级](#从旧版升级) · [离线诊断](#离线诊断)

## 安装与启动

1. 在 Windows 检出本分支，使用 WSL Ubuntu-26.04 默认用户。按 [v2.6.0 安装说明](../../experiments/hpad_joint_20261123/relaunch_sitl_20261130/vio_light/v260/README.md) 准备独立运行目录，完成测试与 `qualify.sh`。工作站写入的是这个目录的参数，建议单独准备调试副本。保留上游 v2.5.0 构建。
2. 在 WSL 终端进入仓库根目录，确认 `python3 -c 'import psutil, pyulog'` 可用，然后安装后端。目录已存在时安装器会停止，防止覆盖历史和参数。不要从 Windows 直接编辑 WSL 内的运行文件。
3. Windows 安装 Python 3.11+ 并让 `pythonw.exe` 可在 PATH 中找到。在资源管理器双击 [launch.cmd](windows/launch.cmd)，使用 Edge 应用窗口或默认浏览器。启动器仅监听 Windows 本机，按需通过 WSL 标准输入输出通信，无需公网服务。

```bash
RUN="$HOME/drone_sim/experiments/hpad_joint_20261123/relaunch_sitl_v260"
python3 -B tools/debug_station/wsl/setup.py "$RUN"
bash ~/rm27-station-v260/verify.sh all
```

## 从旧版升级

先结束当前任务并关闭窗口。在 Windows 更新本分支的代码后，从 WSL 进入同一仓库根目录运行：

~~~bash
python3 -B tools/debug_station/wsl/setup.py --upgrade
~~~

升级默认安装目录 `~/rm27-station-v260` 内的调度、诊断和校验程序，保留原仿真目录、运行记录、参数版本和方案。安装器先备份，校验失败时恢复。升级后重新打开 [launch.cmd](windows/launch.cmd)。前端和后端请使用同一版本。

## 一轮调试怎么做

- **仿真控制台**：选择下视水平视场角（75°、90°、100°、160°）和无头或 Viewer。先点“无动力检查”，再点“启动完整仿真”。完整任务还会自行生成匹配的停桨记录。控制台的轨迹为 Gazebo 真值 ENU，PX4 位置为局部 NED，两者坐标轴不同。
- **装甲板重投影**：在板前定位阶段显示同曝光左右目。绿色四角表示整板范围，紫框标灯条，黄圈和青色十字分别为补偿后的观测和重投影。六层标记可独立切换，RMS 只在下方显示。无任务时可点“查看示例”。[识别方法与局限](../../experiments/hpad_joint_20261123/relaunch_sitl_20261130/vio_light/v260/README.md#识别范围)
- **参数工作台**：可调项共 100 个，其中装甲板相关 58 个。点源码行号核对，修改后预览差异，再应用。保存前自动备份并执行模块测试，失败时自动恢复。调整后的完整飞行效果仍需另跑一次。保存方案只存草稿。
- **日志诊断**：打开「运行记录 → 诊断」，选择无动力预检或完整任务。关闭窗口不会停掉正在运行的仿真；需停止时点「停止本轮」。

## 离线诊断

![复飞未离地的诊断依据和飞行阶段](diagnosis.png)

- 诊断只在仿真结束后读取日志。新任务结束后自动生成报告，历史任务首次查看时计算。分析器不联网，不修改控制参数或飞行审计结果。
- 先读退出条件和证据。示例中目标升高 1.253 m，真值高度几乎不变，四路电机输出较高。仅凭指令不能确认实际推力或卡滞原因，需复核接触和动力。
- 点击阶段或「查看故障曲线」定位故障前 5 秒、后 3 秒。滚轮缩放，拖动平移，点击锁定时刻，双击恢复全程。选择「查看此刻日志」核对采样。
- 成功轮对比按已有机体、SITL 版本、任务、下视角、Viewer 模式和模型指纹筛选。旧记录缺字段时会提示；没有合适的成功轮则不做比较。
- 需要电机曲线时，在 WSL 的 Python 3 环境安装 `pyulog`；缺少 ULog 时相应数据不可用。报告、曲线缓存和导出的 JSON 保存在本机运行目录。

![复飞阶段的相对高度与电机指令同步曲线](curves.png)

## 本地文件

- [Windows 窗口与前端](windows)；窗口日志、浏览器配置和临时连接状态只在本地生成。
- [WSL 调度与参数管理](wsl)；安装到 `~/rm27-station-v260`，其中 `sim` 指向安装时指定的仿真目录。历史任务、参数快照和方案分别保存在 `runs/`、`versions/` 和 `profiles/`。
- [主线构建与历史版本](https://github.com/MalzaharGeng/RM27-Combat-UAV/tree/master) · [装甲板与下视精降验证](../../docs/verification/f04_20261229_v260/README.md)
