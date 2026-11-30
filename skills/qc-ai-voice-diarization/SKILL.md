---
name: qc-ai-voice-diarization
description: qc-ai 门诊语音病历 ASR 说话人分离（s2s pyannote/Whisper）：Web 端与桌面端双遍方案均已落地（桌面 0a37afc 开关 + a125da8 录音双遍重转/并行归档），含实现坑与剩余第 2~6 步路线。用于排查"分离无响应/标签丢失"或继续做 LLM 角色/声纹/双声道时。
---

# qc-ai 语音说话人分离（diarization）知识与坑

设计文档：`~/workspace/dongfang/his/voice-emr-diarization-optimization.md`（6 步方案）。

## 架构现状

- **s2s 服务** `s2s/hf-realtime-voice/server.py`：`_diarize_and_transcribe` 返回 `{speaker, start, end, text}[]` segments + `SPEAKER_00: 文本` 格式的 text。文件转写接口参数：`diarize / num_speakers / min_speakers / max_speakers`。
- **qc-server 网关** `app/api/v1/endpoints/asr.py`：Form 参数 `enable_diarization`（默认 False），`num_speakers>0` 时透传。
- **实时链路（两端一致）永不分离**——低延迟优先，开关只影响文件导入/停止后重转，这是有意决策，不要"优化"掉。

## 双遍方案落地状态（第 1 步已全量完成，Web + 桌面）

### Web 端（qc-web-vue3，commit `3755c06`）

- `realtimeAsr.ts`：`keepRecordingWav` 流式留存 PCM、停止封 WAV（≥1.5s 生效），`getRecordingWav()` 取出。
- **坑**：该类 constructor 的 options 类型是 `Required<Pick<...>>` 联合——加新选项必须同时加进 Pick 列表，否则类型不匹配。
- 失败/过短时保留预览稿（降级不硬切）。

### 桌面端（code-qc-client-vue3，`0a37afc` 开关 + `a125da8` 录音双遍，安装包 0.1.260813 已发布）

历史坑（已修复，勿回退）：桌面端曾**主动擦除**说话人信息——`asrText.ts` 的 `stripAsrMetaPrefix` 正则剥掉 `[SPEAKER_00]`/`SPEAKER_00:` 前缀、`main.js` 文件导入写死不分离。现状：

- 语音面板"区分说话人"开关（localStorage `his.voiceMr.diarization`，默认关）。开→导入转写 `enable_diarization=true + num_speakers=2`（医患双人先验），稿子保留 `说话人N：` 标签（首现顺序稳定编号）；关→历史剥离行为。
- 录音停止自动二次转写：`voice-mr-retranscribe` IPC 用留存的 WAV 走带分离转写替换预览稿。
- 效率设计（用户点名"要提高效率"）：二次转写与 HIS 归档（finalize→audio archive）**并行**；复用本地已落盘 WAV 不重新上传；<3s 录音跳过分离（pyannote 冷启动开销大于价值）；`voiceBusy` 纳入 retranscribing 防重入，新转写/窗口关闭自动 abort 上一次。

### 实现坑（复用必看）

- **正则空白**：`asrText.ts` 的 `mapAsrSpeakerLabels` 前后空白只许 `[ \t]*`，**禁用 `\s*`**——`\s` 会吞掉换行导致跨行标签错乱。
- **桌面端测试锁源码**：`test/vue_assistant_review.test.js` 有源码断言测试（曾断言"恒 false"），改语音行为必须同步更新；先跑 `npm test` 看哪条锁行为。
- TS 行为测试用 `loadTypeScriptModule`（test 文件头，`ts.transpileModule` 转 CJS）可直接调导出函数。
- IPC 载荷：`voice-mr-import-audio` / `voice-mr-retranscribe` 新增字段要在渲染层与 `main.js` 主进程两侧同步透传。
- **块作用域 + 无执行级覆盖**：`main.js` 的 `voice-mr-import-audio` handler 里，try 块内 `const` 声明的载荷（rendererPayload）出块引用直接 ReferenceError——2026-08-16 用户实测"导入失败：rendererPayload is not defined"（修复 `edf6026`），当时 173 个测试全绿没拦住（该 handler 路径只有源码断言、没有执行级测试）。改这些 handler 后必须手动走一遍"导入音频"真路径，并注意把跨 try/catch 使用的变量声明提到块外。
- **导入完成应自动生成病历（2026-08-21）**：自动触发只能放在两条“文件导入成功且
  `formatImportedAsrText` 返回有效文本”的渲染层路径（Electron
  `importAudioThroughDesktop` 与浏览器回退 `importAudioFile`）中，写入
  `voiceTranscript` 后直接复用 `generateVoiceMedicalRecord()`；不得监视 transcript
  全局自动生成，否则会误触发实时录音、恢复历史与停止后的说话人二次转写。原生成入口的
  HIS 模板/患者/epoch 校验、`voiceGenerationVersion` 取消与 `voiceGenerating` 防重入
  必须保留；importGeneration 不匹配、取消、失败或空文本一律不触发。

## s2s 双检出与实时流式延迟（2026-08-18 修复）

- **双检出**：本机 7860 服务实际跑在 `~/workspace/s2s`；`~/workspace/dongfang/his/qc-ai/s2s` 是仓库副本。**改 server.py 必须两边同步**（diff 确认一致后 cp），只改仓库副本对线上服务无效。
- **拉活管理者已变更（2026-09-24）**：s2s-web(7860) 与 OCR 两件套(8111/8002) 已移交 `~/workspace/s2s/services.sh` 独家管理（启停用 `services.sh start|stop|restart|status asr`）。watchdog `com.zhushuaijiang.s2s.watchdog` 仍每 60s 巡检，但 `~/workspace/s2s/.watchdog/managed-by-services-sh` 让位标记存在时**不再拉活**这三件——kill 后没人自动拉起属预期，别再等 watchdog；要还给 watchdog 就删该标记（详见项目 memory local-ai-services-unified）。
- **实时流式延迟坑（已修）**：`/v1/ws/transcribe` 原实现是"每个 256ms chunk 都对整个累积窗口（最长 30s）全量重转一遍 Whisper"，推理追不上音频到达速度，chunk 积压、越说越慢，20s 音频停止后要 ~29s 才 done。修复：攒够 `ASR_STREAM_INFER_INTERVAL_SECONDS`（默认 2s，首段 1s 快速出字）有声音频才整体重转一次；`end` 消息对尾段兜底解码一次再 done。实测首段 ~1.9s、稳态 ~2s 一刷、停止即 done（~0.3s）。
- 客户端 `voiceMrChunkMs` 在 Vue3 链路是死配置（只 legacy/renderer.js 用），别被误导。
- 快速验证脚本思路：websockets 直连 `ws://127.0.0.1:7860/v1/ws/transcribe`，发 440Hz 正弦 PCM（RMS 过 VAD 门限即可），量首 segment 时间与 end→done 耗时。

## 通用隐患（回归必查）

`_diarize_and_transcribe` 把每个说话人轮次**物理裁剪后单独送 Whisper**——跨轮上下文与热词 prompt 断裂，医疗术语识别可能退化。回归时对比整段转写质量；若退化，改成"整段转写 + 按分离时间轴贴标签"。

## 后续路线（设计文档第 2~6 步，均未做）

- 第 2 步：LLM 角色判定兜底（生成病历前对逐字稿判"医：/患："，可融进现有 prompt）。
- 第 3 步：医生声纹注册（qc-server `doctor_voiceprint` 表 + s2s 末尾余弦匹配标注角色；声纹属敏感个人信息，需明示同意 + 加密存储）。
- 第 4 步：试点诊室双声道采音（左右声道即角色）。
- 第 5~6 步：FunASR CAM++（中文、可离线，替代 HF 门控的 pyannote 3.1——内网部署必须预打包模型去掉 HF token 依赖）+ DER 评测门禁（10~20 段真实门诊录音标注集）。
