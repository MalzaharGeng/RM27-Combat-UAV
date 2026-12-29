# v2.6.0：基地装甲板与下视视场角

在 v2.5.0 的 a09/b04 视觉惯性构建上增加传统灯条识别、双目定位和分层重投影。原场地、旧标签和运行记录保持可复查。这里的安装步骤面向已有 f04 冻结依赖的 **WSL Ubuntu 26.04**，不是裸系统的一键安装。

## 准备

先按[基线构建说明](../README.md)用 `--release-v2-5-0` 准备带有 `.rm27-sitl-version` 文件的独立 v2.5.0 目录。需要原版的 f04 场地、PX4、ROS 2、ORB、标定和历史证据路径，以及 Python 3、NumPy、OpenCV、trimesh 和 GNU patch。原始证据中的绝对路径须能解析，先检查 v2.5.0 能正常运行。安装器拒绝覆盖已有目标。

在 Git 仓库根目录运行，按实际情况调整 V250：

```bash
TOOLS="$PWD/experiments/hpad_joint_20261123/relaunch_sitl_20261130/vio_light"
F04="$HOME/drone_sim/experiments/hpad_joint_20261123"
V250="$F04/relaunch_sitl_v250"
RUN="$F04/relaunch_sitl_v260"
python3 -B "$TOOLS/v260/prepare.py" "$V250" "$RUN"
bash "$TOOLS/v260/test.sh" "$RUN"
bash "$TOOLS/v260/qualify.sh" "$RUN"
```

安装器校验并复用 v2.5.0 的构建和冻结证据，因此安装后仍须保留 V250。它在 RUN 内生成单独的场景，核对场景差异仅限静态视觉标记，重新检查碰撞、去程、返程、掉头和 H 台净空。按新路径生成场景及航线指纹。若失败，请检查报错并改用一个新目录。首次资格检查需要 WSLg，显式进入停桨检查流程，生成本机的独立记录，不复用历史通过结果。

## 启动

```bash
bash "$TOOLS/run_debug.sh" "$RUN" armor_check01 --check
bash "$TOOLS/run_debug.sh" "$RUN" armor_run01
RM27_DOWN_FOV=100 bash "$TOOLS/run_debug.sh" "$RUN" armor_fov100_01
```

运行号必须唯一。默认无头，使用 `RM27_VIO_DEBUG_VIEWER=1` 可打开 ORB Viewer。下视水平视场角支持 75、90（默认）、100、160 度。每轮生成独立世界，只改下视相机水平视场角；内参由 CameraInfo 提供。完整任务先运行匹配的无动力检查，核对参数、预览源码和视场角后才进入飞行。结果看 `$RUN/evidence/direct_f04_continuous_live_<运行号>/continuous_audit.json`。

## 识别范围

- 8 块静态小装甲板，16 根自发光灯条。定位锚点为红方正面板，已知位置和倾角。单目在先验附近找灯条，按颜色、形状和相对几何配对，校正端点后用基地模板和双目一致性拒绝误匹配。
- 复用已有姿态，只解平移。导航先验辅助搜索，位姿求解不读取仿真真值。灯条间距 129.2 mm、长 55 mm，按仿真模型补偿 1.2 mm 厚度；悬停容差 60 mm。不是任意装甲板的通用识别器。
- 运行目录中的 `f04_armor_config.py` 为参数表。双目日志见 `board_camera_observations.jsonl`，异步预览见 `armor_preview.json` 和 `armor_last_valid.json`，默认 5 Hz。待机与板前阶段以外没有新图像。可视化客户端在 [debug-station 分支](https://github.com/MalzaharGeng/RM27-Combat-UAV/tree/debug-station/tools/debug_station)。
- 实现参考 [sp_vision_25](https://github.com/Kuroneko-avi/sp_vision_25/tree/41fe28b56093ae75116be14a372a8c2e46fbb0bd) 的几何筛选和 [corner](https://github.com/Kuroneko-avi/corner/tree/bacc53bde78d5bd7516acfa33e5d1e3f29463c4d) 的端点定义与补偿思路。实机镜头、灯条轮廓及曝光需要重新验证。

[五轮飞行与视场角对照](../../../../../docs/verification/f04_20261229_v260/README.md)
