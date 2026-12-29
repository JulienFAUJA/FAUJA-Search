# Photo module notices

FAUJA Search v1.1.0b1 · Windows x64 · 2026-12-29

## Models

Google's [MediaPipe Object Detector](https://ai.google.dev/edge/mediapipe/solutions/vision/object_detector) supplies the original SSD MobileNet V2 and EfficientDet-Lite0 models. Google AI Edge documents its [default Apache 2.0 terms for MediaPipe models](https://github.com/google-ai-edge/mediapipe/issues/6355#issuecomment-5997480830). The [Apache License 2.0](licenses/Apache-2.0.txt) accompanies these files.

The files in this directory are **modified, single-class derivatives** made for FAUJA Search. They retain the `person` class and its detection outputs. Their classification heads and label metadata were reduced to that class. SSD was calibrated on 60 separate images and quantized to INT8 with [LiteRT Quantizer](https://github.com/google-ai-edge/LiteRT/tree/main/litert_quantizer). It accepts a normalized float input. EfficientDet already used INT8 and accepts a byte input. No training or calibration images are included.

| File | SHA-256 |
|---|---|
| [Original SSD MobileNet V2 FP32, revision 1](https://storage.googleapis.com/mediapipe-models/object_detector/ssd_mobilenet_v2/float32/1/ssd_mobilenet_v2.tflite) | `b8ccb1a25d45455ba52e85f26531948e1cb75efeb94c7c3d456d54fd4d6fbdd2` |
| Modified `person_ssd8s.tflite` | `8a1a8a829d6608802cda3aab07472f4eabde0ff01d25b3837ee95ba3a9ce7d53` |
| [Original EfficientDet-Lite0 INT8, revision 1](https://storage.googleapis.com/mediapipe-models/object_detector/efficientdet_lite0/int8/1/efficientdet_lite0.tflite) | `0720bf247bd76e6594ea28fa9c6f7c5242be774818997dbbeffc4da460c723bb` |
| Modified `person_det08.tflite` | `7d3989cca56392de5219b5b555bdd424fc7794f1300bd2151fb77c7f6adbb5ef` |

## CPU inference and decoding

- `libLiteRt.dll` is the unmodified Windows x64 DLL from [ai-edge-litert 2.5.0](https://pypi.org/project/ai-edge-litert/2.5.0/). Google AI Edge distributes the [source](https://github.com/google-ai-edge/LiteRT/tree/v2.5.0) under [Apache 2.0](licenses/Apache-2.0.txt). See [CPU dependency notices](licenses/LiteRT-dependencies.txt) for XNNPACK and related libraries. The declarations in the adapter match the [C API](https://github.com/google-ai-edge/LiteRT/blob/v2.5.0/tflite/core/c/c_api.h) and [XNNPACK delegate header](https://github.com/google-ai-edge/LiteRT/blob/v2.5.0/tflite/delegates/xnnpack/xnnpack_delegate.h) from that version.
- `people_cpu.dll` contains the [FAUJA Search adapter](src/people_cpu.cpp), covered by [MPL 2.0](https://www.mozilla.org/MPL/2.0/), and the statically linked TurboJPEG library from [libjpeg-turbo 3.2.2](https://github.com/libjpeg-turbo/libjpeg-turbo/releases/tag/3.2.2). **This software is based in part on the work of the Independent JPEG Group.** See the [Modified BSD license and notices](licenses/libjpeg-turbo.txt) and [Independent JPEG Group terms](licenses/Independent-JPEG-Group.txt).
- Windows Imaging Component and the Microsoft Visual C++ Redistributable are system dependencies. The build uses MinGW-w64 and the GCC runtime exception. The [package notices](../../../../licenses/NOTICE.txt) cover the toolchain.
- The [build procedure](src/README.md) lists the exact inputs. The filter loads only the selected model and the CPU library. It does not install packages or contact an inference service.
