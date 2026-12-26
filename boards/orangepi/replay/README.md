# 板端回放验证

[RM27 Combat 无人机自主导航系统（RM27-CUAV）](../../../README.md)

分支：`实机验证`。板端版本：`v2.5.0-1.6.1`，其中前段对应 WSL 基线，后段为板端版本号。末位记录诊断及构建修改，中间位记录算法与数据通路的变更。见[优化版本记录](REPORT.md)。算法基线：[v2.5.0](https://github.com/MalzaharGeng/RM27-Combat-UAV/tree/v2.5.0)。[试验记录](REPORT.md) · [逐轮数据](results.csv) · [板端调参](tuning/README.md) · [分段测试](runtime/README.md)

本目录用于在香橙派上编译和复测双目惯性定位、辅助双目定位与前视 AprilTag。输入为 Gazebo 录制的双目图像、IMU 和姿态。回放在独立网络命名空间内运行，仅启用回环接口。无需启动 WSL、Gazebo 或 PX4。本阶段未接入实机相机、IMU 和飞控。

重编后三轮原速回放：均温 85 至 <90 °C 的一轮为 12.46 Hz，≥90 °C 的两轮平均 10.14 Hz。三轮均收齐 IMU，BA2 完成 1/3，未达到 20 Hz。详见[按时间和温度分组的运行记录](REPORT.md)。

## 1. 环境与下载

试验平台为 Orange Pi Zero 3W（系统标识 orangepizero3w），ARM64、sun60iw2、4 GB 内存，CPU 0–5 为 Cortex-A55，6–7 为 Cortex-A76。系统为 Ubuntu 22.04 Jammy，GCC 11、Python 3.10、OpenCV 4.5.4、ROS 2 Humble。建议预留 10 GB 以上磁盘空间与 2 GB 交换空间。编译使用普通用户，默认单任务。首次安装需联网。

先按 [ROS 2 Humble 官方说明](https://docs.ros.org/en/humble/Installation/Ubuntu-Install-Debs.html) 配置 Ubuntu 软件源和 ROS 2 apt 源。以下命令仅检出板端目录。两个大文件由 Git LFS 管理，不能用网页下载的指针文件代替。

```bash
sudo apt-get update
sudo apt-get install -y git git-lfs
git lfs install
git clone --branch 实机验证 --single-branch --depth 1 --filter=blob:none --sparse https://github.com/MalzaharGeng/RM27-Combat-UAV.git
cd RM27-Combat-UAV
git sparse-checkout set boards/orangepi/replay
git lfs pull --include="boards/orangepi/replay/data/*"
cd boards/orangepi/replay
sha256sum -c SHA256SUMS
```

## 2. 编译及自检

```bash
bash install-deps.sh
bash build.sh
```

构建目录为本目录下的 `out/`，不使用旧板的安装目录或历史目标文件。构建脚本先解包源码，在本地编译 Pangolin、PX4 消息子集、AprilTag 和 ORB-SLAM3，再解包场景、词典与录包，编译灰度缓存、播放器和两个定位节点。结束前运行动态库检查、单元测试、Tag 样例及离线判定用例。参数文件仅在首次安装时初始化。

脚本要求系统支持非特权用户与网络命名空间。若 `unshare -Urn` 失败，应先检查内核配置和系统策略。若校验报错，先检查 Git LFS 下载是否完整。若解码中断，检查 `out/data/replay/viba2yaw01-mono8/`，把未完成的目录移走后再编译。

## 3. 原速回放

以下命令均在 `boards/orangepi/replay` 执行。每轮使用不同编号，也可省略编号让程序按时间生成。

```bash
r=out/releases/v2.5.0-1.6.1
./"$r"/replay-opt run01 1
cat "$r/logs/run01/summary.json"
python3 quality.py out/data/replay/evaluation "$r/logs/run01"
```

退出码 3 表示至少一项性能检查不通过，仍可读取结果。退出码 0 表示程序、输入完整性、定位输出和时序检查通过，轨迹精度另行评估。半速诊断可用 `./"$r"/replay-opt slow01 0.5`，频率按录包源时间计算，不作为原速验收结果。

如需分析初始化，设置以下两个日志路径，再启动新一轮。日志按关键帧源时间记录。

```bash
r=out/releases/v2.5.0-1.6.1
HAR_KF_TRACE="$PWD/$r/logs/run02/keyframes.csv" \
ORB_INIT_METRICS="$PWD/$r/logs/run02/init.csv" \
./"$r"/replay-opt run02 1
```

## 4. 参数与程序入口

| 命令或路径 | 用途 |
|---|---|
| `out/tuning/rm27-tune show` | 查看当前分段测试参数 |
| `out/tuning/rm27-tune undo` | 恢复上一次调参前的配置 |
| `out/algorithms-v2.5.0/rm27-algo check` | 检查安装文件、航线几何、Tag 和离线判定 |
| `out/algorithms-v2.5.0/rm27-algo deps` | 检查 ROS 2、消息和 ARM64 动态库 |
| `out/tuning/params.json` | 可调参数；冻结回放要求内容与 `frozen.json` 一致 |
| `out/data/replay/evaluation/` | 轨迹评分真值和历史对照，不作为跟踪器输入 |

本目录保留仿真相机标定、9.80 m/s² 重力和惯性优化先验。换用实物传感器前需重新标定相机内外参、IMU 噪声与时间偏移。

## 5. 源码与数据

- `src/`：原生 C++ 播放器、双目和 VIO 节点、前向 Tag 适配、NEON 匹配实现。构建时使用 `src/ORBmatcher.cc` 覆盖源码包内的标量版本。
- `rm27-board-src-r1.tar.gz`：板端源码快照，含 v2.5.0 的 LocalMapping、G2oTypes 和 ImuTypes 修改，DBoW2、g2o、Sophus、Pangolin、AprilTag、灰度缓存、消息定义及桥接数据结构。未启用飞控控制接口。源码解压至 `out/sources/`；修改第三方代码应更新源包与校验值，直接修改解压目录会在下次构建被覆盖。
- `runtime/`、`tuning/`：算法脚本、场景校验、传感器观测及参数工具。历史场景文件中的上游路径只作索引，由 `resources.py` 按摘要匹配本地资源。
- `data/runtime-assets.tar.gz`：ORB 词典、场景资源、几何快照与测试图。校验值见 [SHA256SUMS](SHA256SUMS)。
- `data/viba2yaw01-replay-r1.tar.gz`：双目 PNG、IMU、时间索引、录制配置及评分数据。`decode.py` 逐张核验后按左、右顺序生成 Mono8 文件，约 1.20 GB。`att.csv` 取自同一录制。
- ORB-SLAM3 及本目录对其源码的修改按 GPL-3.0-or-later 提供，见 [许可文本](COPYING)。其他第三方组件保留源包中的许可与版权声明。
