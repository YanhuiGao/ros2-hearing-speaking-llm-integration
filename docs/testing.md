# Testing and validation

Historical development evidence is not a certification of the final working tree. The project handover records STT component tests (155 combined), SpeechSynthesizer (71/71), AudioPlayer (93/93), speaking regression (469/469), and combined installed regression (213/213). Counts overlap and must not be summed. Preserve package test directories.

The final CPU configuration uses Whisper small.en, greedy decoding, sample_len=64, condition_on_previous_text=false and a robot-domain initial prompt. Five completed Echo turns averaged 4.30 seconds of inference. Earlier small.en runs averaged approximately 6.56 seconds before decoder optimization and 4.15 seconds with the P3 prompt; utterances and conditions differ. No controlled improvement in WER is claimed for these runs.

Latest evidence: Echo conversation completed; headless Gazebo server and bridges started; Groq conversation completed. The latest Ollama simulation attempt had no response, with root cause unknown. GUI movement and physical robot safety are not independently established. Full post-change regression was not performed. 

## Scope of validation and limitations

- The final local changes changed `speech_recognizer.py`, `words_publisher.py`, `hearing.yaml` and `gazebo.launch.py`. The most recent uploaded Git audit showed them modified, not yet pushed. GitHub `main` used `base.en` and GUI-capable Gazebo prior to these changes.
- The source confirms `mode:=sim` overrides the voice-motion linear speed to **0.50 m/s**; `mode:=test` retains **0.10 m/s**. These are commanded velocities, not a verified physical-robot measurement.
- A screenshot of the prior gesture project or a `/cmd_vel_test` echo cannot establish voice-driven physical movement. Use Gazebo odometry to distinguish simulation movement from command publication.
- The repository currently implements **Topics and Services**, not ROS 2 Actions. A Speak Service result or `motion_result` Topic is not an Action result.
- Full end-to-end acceptance, independent emergency-stop behaviour, a controlled STT word-error-rate evaluation and clean-machine reconstruction remain out of scope for the recorded closeout.

## Physical deployment acceptance

Pending: network discovery, exclusive velocity publisher, independent stop, robot-side timeout, low-speed direction checks, controller-loss stop, and end-to-end voice interaction. No physical test result is claimed before observation.
