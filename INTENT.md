# edgekit: intent (working name)

Why this project exists and what success means. The design is in [`SPEC.md`](SPEC.md); how to work in this repo is in [`CLAUDE.md`](CLAUDE.md).

## Purpose

An open-source Python toolkit that takes an NVIDIA Jetson from a fresh JetPack install to a running object-detection model. It diagnoses and sets up the software environment, then returns the most accurate engine that meets the latency target, within the allowed accuracy drop, or refuses and says why.

## Who it is for and the problem

- **Who uses it:** ML, deep-learning and LLM engineers (and others) with a Jetson who need a model running on the device without days of environment setup. In the long term that means any deep-learning model: detection, LLMs, foundation models for fault prediction. **v0.1 serves detection models only (see Scope).**
- **The problem:** package versions often clash, and one wrong component means parts of the pipeline cannot use the GPU, or the pipeline fails. Examples from personal experience: NumPy 2 breaking OpenCV, OpenCV built without CUDA, INT8 engines that are fast but inaccurate, and many more.
- **What good looks like:** starting from a freshly flashed Jetson with no extra dependencies, the tool delivers:
  1. a container image with every dependency installed
  2. the model using the GPU inside it
  3. the model compiled to a TensorRT engine
  4. accuracy and latency benchmarks that hold up
  5. for anything that fails, a clear diagnosis and the reason

## Scope

- v0.1: Jetson Orin family on JetPack 6.x, detection models from LibreYOLO (MIT-licensed), starting with its YOLOv9 family, batch size 1.
- Tested on: Jetson Orin Nano. Other Orin modules are "expected to work" until verified.
- Out of scope for v0.1: other Jetson generations (Xavier, Thor), non-Jetson devices (Qualcomm and others are v0.2), quantization-aware training, LLMs, multi-model pipelines.

## Definition of done (v0.1)

1. On a fresh JetPack 6.2 Orin Nano, `env` produces an image in which `doctor` passes.
2. `deploy` on a LibreYOLO YOLOv9 model fine-tuned on KAIST thermal chooses an engine and writes a complete report.
3. A bad INT8 engine (unrepresentative calibration data) is rejected by `deploy`, with the reason in the report.
4. Unit tests and CI pass; hardware tests pass on the Orin Nano.
5. README with a quickstart; the Claude Code skill can run `deploy` and explain its report.
6. On the demo project, a report-only `clean` lists the dominated engines with reasons; `clean --apply` deletes exactly those and keeps the chosen engine.