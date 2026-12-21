---
name: video-depth-pose
description: 把人物动作视频转换为单目深度、COCO 骨架和合成控制视频。适用于动作参考和关键点提取，不用于普通剪辑或真实三维绑定。
---

# 视频深度与姿态转换

使用本目录的脚本。先确认主角及可见范围，保留输入文件，给每次转换使用独立输出目录。脚本按最大人物选择目标，多人交错时先判断是否需要裁切。

在本目录执行 python scripts/check_environment.py。缺依赖时先核对当前解释器和可用环境。ready 只表示所列 Python 包可发现，另查权重、视频可读性和需要保留音频时的 FFmpeg。Windows 拖放入口会在缺包时尝试安装依赖。

本地权重位于 `CODEX_DESIGN_LOCAL` 下的 `模型/video-depth-pose/`，包括 `depth-anything-v2-small/` 与 `yolo11n-pose.pt`。新设备先复制权重并设置该用户环境变量，缺少权重时原有模型加载器可能请求下载。离线使用前先确认文件存在。

执行 python scripts/convert_video.py "输入视频" --output-dir "输出目录"。默认 15 fps，草稿可用 --fps 8 --max-side 720，快速动作可用 --fps 24 --max-side 1280。要求保留音频时加 --keep-audio。保持原始比例、方向和时长。

## 读取结果

核对 depth.mp4（暖色近）、pose.mp4（黑底骨架）、depth_pose.mp4（合成控制）、comparison.mp4（左右对照）、preview_contact_sheet.jpg 和 validation_report.json。检查 success、时长与帧数，抽看快速动作、交叉遮挡和重新入画处。人物切换或明显错位时说明问题，不能仅凭报告通过交付。

- pose_detection_rate 低于 0.70 时先找漏检帧，检查人物占比、遮挡和多人干扰。必要时裁切或小幅调整 --person-conf，比较漏检和误检。
- 已检测到人但关节缺失时才尝试降低 --keypoint-conf；错误连线多时适度提高。关节绘制阈值不能解决人体漏检。
- 每次只改变与故障相关的参数，保留原结果。说明单目相对深度和二维骨架无法完整表达手指、表情、衣物或道具。
