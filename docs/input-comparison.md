# 换一段比赛录像，V0.1–V0.9 的输出会怎样变？

[V0.1–V0.9 新旧片对比](http://127.0.0.1:8000/#comparison) · [V0.7 原始存档](http://127.0.0.1:8000/#archive) · [汇总数据](../config/input_comparison.json)

本文保留 V0.9 时的基线。当前[示例](http://127.0.0.1:8000/#sample)使用 V1.0，第二个快捷入口移至 6.0 秒。参见[同片两版实测](versions/v1.0.md)。

**新片适合拆解进攻，原片的足球追踪覆盖更好。** 新片连续拍到了右路回传、禁区弧附近起脚和门将接球。V0.5 在新片中有 44 帧直接检出足球，原片有 140 帧。新片射门时漏检，无法从战术板还原射门路线。

## 在本机复盘

启动 [PitchInsight](../README.md#run-v09-locally) 后打开「V0.1–V0.9 历史对比」，选择 V0.9。下面三个时间点是当时按画面手动选取的复盘位置。

| 时间 | 画面 | 复盘问题 |
| --- | --- | --- |
| 3.7 秒 | 球从右路回到禁区外，视频有球框，战术板提示「足球检出 · 禁区外」 | 谁应该向外补位？ |
| 5.6 秒 | 射手起脚，防守队员上抢，追踪器已丢球 | 防守队员能否更早封住射门角度？ |
| 6.7 秒 | 门将俯身接球 | 哪些球员在准备争抢第二点？ |

选择「新旧片对比」可在同一版本下同步查看两段录像，左边为原片，右边为新片。切换版本时保留当前播放时间。两段录像来自不同进攻，时间只按片段起点对齐。V0.7 到 V0.9 的视频展示轨迹导出结果，V0.9 的批注和绘图可在「战术复盘」中操作。

## 两段各 357 帧的实测结果

每段均为 11.9 秒、30 fps、1280 × 588。每次从片段首帧开始，清空追踪器状态。保留对应版本的阈值和规则，使用同一份 YOLO11n 权重。表中足球检出帧按每帧至少一个实际检测结果统计。V0.5 起只统计通过足球追踪器筛选的实际检测，预测单列。

| 版本 | Git 提交 | 原片检出帧 | 新片检出帧 | 该阶段的其他输出，原片 → 新片 |
| --- | --- | ---: | ---: | --- |
| V0.1 基础检测 | `3b6567b` | 174 | 60 | 人员框 5,068 → 5,605 |
| V0.2 草地过滤 | `009ac8a` | 153 | 55 | 人员框 4,018 → 4,106 |
| V0.3 球员追踪 | `7e6d346` | 201 | 77 | 临时编号 61 → 44 |
| V0.4 球队分类 | `548e045` | 201 | 77 | 同时检出两队 355 → 355 帧 |
| V0.5 足球追踪 | `b545319` | 140 | 44 | 预测 82 → 25 帧，无输出 135 → 288 帧 |
| V0.6 禁区投影 | `1b57822` | 140 | 44 | 有效投影 2,843 → 1,837 个，其中足球 100 → 0 个 |
| V0.7 轨迹和热力图 | `9badb71` | 140 | 44 | A 队样本 997 → 421，B 队样本 1,655 → 1,136 |
| V0.8 网页分析 | `2d7d91e` | 140 | 44 | 两次网页分析的检测结果均与对应的 V0.5 CSV 一致 |
| V0.9 战术复盘 | `df2ed14` | 140 | 44 | 两次复盘的投影坐标均与对应的 V0.6 CSV 一致 |

### 单独检查取景的影响

将新片同一时段另做一次全景输入，保留 16:9 画面并缩放到 1280 × 720。V0.5 结果如下。

| 输入 | 直接检出 | 预测 | 无输出 | 直接检出帧占比 |
| --- | ---: | ---: | ---: | ---: |
| 原片禁区镜头 | 140 | 82 | 135 | 39.2% |
| 新片全景 | 7 | 23 | 327 | 2.0% |
| 新片裁切至进攻区域 | 44 | 25 | 288 | 12.3% |

裁切后足球在画面中更大。这个回合直接检出帧数增至全景的 6.3 倍。裁切也移除了部分人员，且改变了缩放比例。两次不同进攻还存在运动、遮挡、球衣和镜头差异，无法用这两段录像推断模型在其他比赛的表现。

### 如何解读差异

- 原 V0.7 存档先追踪整段视频，再截取 74.7–86.6 秒，保留了此前的追踪状态，直接检出 146 帧。本次对比对两段截好的视频分别从零追踪，原片得到 140 帧。存档、原片和原批注均保留。
- 新片的 44 个实际检测和 25 个预测都落在标定的禁区范围外。V0.6 只保留范围内的有效坐标，足球投影计数包含检测和预测。即使视频中有球框，板上也可能只有人员。
- 两组都沿用红白两队、黑衣裁判和蓝衣门将配置。新片中裁判和门将都穿黄色，可能被归为未知或误分。两队同时出现的帧数不能衡量分队准确率。临时编号数也不等于真实球员人数。
- V0.6 和 V0.7 读取前一阶段输出。V0.8 和 V0.9 各自运行网页分析流程，沿用 V0.5 的追踪逻辑。相同的检出帧数符合预期。没有逐帧人工真值，无法据此报告准确率、召回率或追踪身份准确性。

## Reproduce the runs

Use a full Git checkout with the nine revisions above, the [web environment](../README.md#run-v09-locally), FFmpeg and `yolo11n.pt` in the repository root. This run used Python 3.12.0, Ultralytics 8.4.239, PyTorch 2.15.0, OpenCV 5.1.0.95 and FFmpeg 9.0.2. The weights digest is in [input_comparison.json](../config/input_comparison.json).

The replacement source is [dbal0503/Bundesliga, Clips/0bfacc_7.mp4](https://huggingface.co/datasets/dbal0503/Bundesliga/tree/main/Bundesliga/Clips). Place a local copy in `data/Bundesliga-0bfacc_7.mp4`. The original source was 1920 × 1080 at 25 fps. Converting to 30 fps repeats some frames. All counts refer to the converted stream. The full comparison also requires the original local `data/v06_homography_clip.mp4`. Without it, run the replacement command alone. Match videos, model weights, frame logs and notes are excluded from Git.

### Prepare the replacement and its wide control

Run from the repository root with fresh output paths.

```bash
mkdir -p outputs/input_comparison
ffmpeg -n -v error -i data/Bundesliga-0bfacc_7.mp4 -an \
  -vf 'fps=30,crop=960:441:930:224:exact=1,scale=1280:588:flags=lanczos,setsar=1' \
  -frames:v 357 -c:v libx264 -threads 4 -preset medium -crf 16 \
  -pix_fmt yuv420p -movflags +faststart data/bundesliga_penalty.mp4
ffmpeg -n -v error -i data/Bundesliga-0bfacc_7.mp4 -an \
  -vf 'fps=30,scale=1280:720:flags=lanczos,setsar=1' \
  -frames:v 357 -c:v libx264 -threads 4 -preset medium -crf 16 \
  -pix_fmt yuv420p -movflags +faststart outputs/input_comparison/wide.mp4
```

| File | SHA-256 |
| --- | --- |
| Source 0bfacc_7 | `bae1e2e4fd4fd32247562daf8bc3f76f3492841cded880975ec8a7989caae74a` |
| Replacement crop | `95ac4355cc42d699725393fdab813b31736e184251c870d70f8c26ac35d5b982` |
| Full view control | `ddb150d6eccf10da696643bd10290f714b51c9e988b2c70bb8928c66f2ba70fc` |
| Original clip | `81094b249c550c15fdc8e017fab4870cb04932d3706eeddfbf951dff585a6c38` |

Each shot uses a separate calibration. For the [replacement calibration](../config/bundesliga_penalty.json), nine pitch landmarks were labeled on frames 0, 60, 120, 180, 240, 300 and 356. Forward and backward optical flow on static features and a robust affine fit supplied intermediate references every ten frames. The mapper interpolates the resulting 37 keyframes. Fit residuals describe agreement with the chosen landmarks. They do not measure real-world position accuracy.

### Replay the pinned versions

```bash
.venv/bin/python scripts/replay_versions.py data/bundesliga_penalty.mp4 \
  outputs/input_comparison/replacement --calibration config/bundesliga_penalty.json \
  --versions 1 2 3 4 5 6 7 8 9
.venv/bin/python scripts/replay_versions.py data/v06_homography_clip.mp4 \
  outputs/input_comparison/original --calibration config/v06_pitch_calibration.json \
  --versions 1 2 3 4 5 6 7 8 9
.venv/bin/python scripts/replay_versions.py outputs/input_comparison/wide.mp4 \
  outputs/input_comparison/wide --versions 5
.venv/bin/python scripts/compare_inputs.py
```

[replay_versions.py](../scripts/replay_versions.py) loads Python files from fixed commits without modifying the working tree. For V0.1–V0.3 it records each accepted box at the drawing call because those versions produced no CSV. V0.4 and V0.5 write their own logs. V0.6 reads the clip-local V0.5 rows with zero offset. The V0.8 and V0.9 workers receive the matching clip and calibration fingerprints and use the same model directory. No threshold changes were made between inputs.

[compare_inputs.py](../scripts/compare_inputs.py) checks frame counts, frame rates, hashes and web reports. It renders nine H.264 pairs under `outputs/input_comparison/pairs/` and writes `comparison.json` and `sample.json` for inspection. Compare these with the committed [counts](../config/input_comparison.json) and [sample report](../config/bundesliga_sample.json). Restart after generating the files. V1.0 uses [separate outputs](versions/v1.0.md#reproduce) for the interactive samples.

Different encoders or environments can produce different bytes. The V0.9 server uses a camera view for uploads without an exact calibration match. For different footage, run V0.1–V0.5 independently or provide new shot-specific landmarks for later stages. Never reuse coordinates solely because the frame size matches.
