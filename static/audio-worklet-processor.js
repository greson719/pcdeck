/**
 * PCDeck Pro - Adaptive Low-Latency AudioWorklet Processor
 *
 * 1. Dedicated high-priority audio thread immune to DOM reflows and UI gestures.
 * 2. Adaptive jitter cushion: starts fast (55ms prebuffer / 65ms target) on clean Wi-Fi,
 *    automatically widens on underruns (up to 150ms), and gently decays back when stable.
 * 3. Gentle PLL (±0.6% max) with wide deadband to prevent audible pitch wobble.
 * 4. Fractional linear resampling + zero-discontinuity micro-envelope fades.
 * 5. Reports real playback state transitions back to the UI thread for smart loading state.
 */

class PCDeckAudioPlayerProcessor extends AudioWorkletProcessor {
  constructor() {
    super();

    // 2-second stereo ring buffer (supports up to 96kHz)
    this.RING_SIZE = 96000 * 2;
    this.bufferL = new Float32Array(this.RING_SIZE);
    this.bufferR = new Float32Array(this.RING_SIZE);
    this.writePos = 0;
    this.readPos = 0;
    this.available = 0;
    this.fracPos = 0.0;
    this.srcRate = 48000;
    this.channels = 2;

    // Buffer state & crossfade envelope
    this.isPrebuffering = true;
    this.hasStartedOnce = false;
    this.fadeGain = 0.0;
    this.lastSampleL = 0.0;
    this.lastSampleR = 0.0;

    // Smooth PLL rate drift tracking
    this.currentRateMult = 1.0;
    this.targetRateMult = 1.0;

    // Low-latency baseline (clean Wi-Fi) with adaptive expansion when real underruns occur
    this.TARGET_BUFFER_MS = 45;
    this.MAX_CEILING_MS = 110;
    this.MIN_REBUFFER_MS = 38;
    this.MAX_TARGET_MS = 145;
    this.MAX_REBUFFER_MS = 115;
    this.PREBUFFER_THRESHOLD_MS = 40;
    this.targetBufferMs = this.TARGET_BUFFER_MS;
    this.rebufferThresholdMs = this.MIN_REBUFFER_MS;
    this.prebufferThresholdMs = this.PREBUFFER_THRESHOLD_MS;
    this.cleanBlocks = 0;
    this.underrunCount = 0;
    this.lastStateReport = -1;

    this.port.onmessage = (event) => {
      const msg = event.data;
      if (!msg) return;

      if (msg.type === 'cfg') {
        const sr = Number(msg.sampleRate);
        const ch = Number(msg.channels);
        this.srcRate = (Number.isFinite(sr) && sr >= 8000) ? sr : 48000;
        this.channels = (ch === 1 || ch === 2) ? ch : 2;
        return;
      }

      if (msg.type === 'reset') {
        this.writePos = 0;
        this.readPos = 0;
        this.available = 0;
        this.fracPos = 0.0;
        this.isPrebuffering = true;
        this.hasStartedOnce = false;
        this.fadeGain = 0.0;
        this.lastSampleL = 0.0;
        this.lastSampleR = 0.0;
        this.currentRateMult = 1.0;
        this.targetRateMult = 1.0;
        this.targetBufferMs = this.TARGET_BUFFER_MS;
        this.rebufferThresholdMs = this.MIN_REBUFFER_MS;
        this.prebufferThresholdMs = this.PREBUFFER_THRESHOLD_MS;
        this.cleanBlocks = 0;
        this.underrunCount = 0;
        this.lastStateReport = -1;
        return;
      }

      if (msg instanceof ArrayBuffer) {
        if (msg.byteLength < 2) return;
        const evenLen = msg.byteLength & ~1;
        const buf = evenLen === msg.byteLength ? msg : msg.slice(0, evenLen);
        const int16 = new Int16Array(buf);
        const ch = this.channels === 1 ? 1 : 2;
        const frames = Math.floor(int16.length / ch);
        if (frames <= 0) return;

        for (let i = 0; i < frames; i++) {
          const sL = int16[i * ch] / 32768.0;
          const sR = ch > 1 ? int16[i * ch + 1] / 32768.0 : sL;
          this.bufferL[this.writePos] = sL;
          this.bufferR[this.writePos] = sR;
          this.writePos = (this.writePos + 1) % this.RING_SIZE;
        }
        this.available = Math.min(this.RING_SIZE, this.available + frames);
      }
    };
  }

  _reportState(playing, bufferedMs) {
    const stateCode = playing ? 1 : 0;
    if (stateCode !== this.lastStateReport) {
      this.lastStateReport = stateCode;
      try {
        this.port.postMessage({
          type: 'state',
          playing,
          bufferedMs: Math.round(bufferedMs),
          targetMs: Math.round(this.targetBufferMs),
          underruns: this.underrunCount,
        });
      } catch (e) {}
    }
  }

  process(inputs, outputs, parameters) {
    const output = outputs[0];
    if (!output || output.length === 0) return true;

    const outL = output[0];
    const outR = output.length > 1 ? output[1] : output[0];
    const bufLen = outL.length; // 128 samples

    const hwRate = typeof sampleRate !== 'undefined' ? sampleRate : 48000;
    const baseRatio = this.srcRate / hwRate;
    const bufferedMs = (this.available / this.srcRate) * 1000;

    // 1. Fast Startup / Adaptive Re-buffering Gate
    const neededMs = this.hasStartedOnce ? this.rebufferThresholdMs : this.prebufferThresholdMs;
    const neededThreshold = Math.round(this.srcRate * (neededMs / 1000));

    if (this.isPrebuffering) {
      if (this.available < neededThreshold) {
        outL.fill(0);
        if (outR !== outL) outR.fill(0);
        return true;
      }
      this.isPrebuffering = false;
      this.hasStartedOnce = true;
      this._reportState(true, bufferedMs);
    }

    // 2. Buffer Underrun / Adaptive Jitter Expansion
    if (this.available <= 2) {
      for (let i = 0; i < bufLen; i++) {
        if (this.fadeGain > 0.0) {
          this.fadeGain = Math.max(0.0, this.fadeGain - (1.0 / 32));
          outL[i] = this.lastSampleL * this.fadeGain;
          if (outR !== outL) outR[i] = this.lastSampleR * this.fadeGain;
        } else {
          outL[i] = 0;
          if (outR !== outL) outR[i] = 0;
        }
      }
      this.lastSampleL = 0.0;
      this.lastSampleR = 0.0;
      this.isPrebuffering = true;
      this.cleanBlocks = 0;
      this.underrunCount++;
      this.targetBufferMs = Math.min(this.MAX_TARGET_MS, this.targetBufferMs + 18);
      this.rebufferThresholdMs = Math.min(this.MAX_REBUFFER_MS, this.rebufferThresholdMs + 14);
      this._reportState(false, bufferedMs);
      return true;
    }

    // Slowly tighten cushion back toward low-latency floor after ~10s of clean playback
    this.cleanBlocks++;
    if (this.cleanBlocks >= 3600) {
      this.cleanBlocks = 0;
      if (this.targetBufferMs > this.TARGET_BUFFER_MS) {
        this.targetBufferMs = Math.max(this.TARGET_BUFFER_MS, this.targetBufferMs - 8);
      }
      if (this.rebufferThresholdMs > this.MIN_REBUFFER_MS) {
        this.rebufferThresholdMs = Math.max(this.MIN_REBUFFER_MS, this.rebufferThresholdMs - 6);
      }
    }

    // 3. Ceiling Safety: Drain stale backlog if tab was backgrounded or Wi-Fi burst arrived
    const maxCeilingMs = Math.max(this.MAX_CEILING_MS, this.targetBufferMs + 65);
    if (bufferedMs > maxCeilingMs) {
      const targetFrames = Math.round(this.srcRate * (this.targetBufferMs / 1000));
      const excess = this.available - targetFrames;
      if (excess > 0) {
        this.readPos = (this.readPos + excess) % this.RING_SIZE;
        this.available -= excess;
      }
    }

    // 4. Gentle PLL Drift Tracking with Wide Deadband (max +-0.6%, zero audible pitch wobble)
    const deadLow = this.targetBufferMs - 20;
    const deadHigh = this.targetBufferMs + 30;
    if (bufferedMs > deadHigh) {
      this.targetRateMult = 1.0 + Math.min(0.006, (bufferedMs - deadHigh) * 0.00008);
    } else if (bufferedMs < deadLow) {
      this.targetRateMult = 1.0 - Math.min(0.006, (deadLow - bufferedMs) * 0.00008);
    } else {
      this.targetRateMult = 1.0;
    }

    this.currentRateMult = this.currentRateMult * 0.996 + this.targetRateMult * 0.004;
    const effectiveRatio = baseRatio * this.currentRateMult;

    // 5. High-Fidelity Resampling with Linear Interpolation & Volume Ramp
    for (let i = 0; i < bufLen; i++) {
      if (this.available <= 1) {
        this.fadeGain = Math.max(0.0, this.fadeGain - (1.0 / 16));
        outL[i] = this.lastSampleL * this.fadeGain;
        if (outR !== outL) outR[i] = this.lastSampleR * this.fadeGain;
        continue;
      }

      if (this.fadeGain < 1.0) {
        this.fadeGain = Math.min(1.0, this.fadeGain + (1.0 / 48));
      }

      const idx0 = this.readPos;
      const idx1 = (this.readPos + 1) % this.RING_SIZE;
      const alpha = this.fracPos;

      const sL = this.bufferL[idx0] * (1.0 - alpha) + this.bufferL[idx1] * alpha;
      const sR = this.bufferR[idx0] * (1.0 - alpha) + this.bufferR[idx1] * alpha;

      outL[i] = sL * this.fadeGain;
      if (outR !== outL) outR[i] = sR * this.fadeGain;

      this.lastSampleL = sL;
      this.lastSampleR = sR;

      this.fracPos += effectiveRatio;
      if (this.fracPos >= 1.0) {
        const step = Math.floor(this.fracPos);
        this.fracPos -= step;
        this.readPos = (this.readPos + step) % this.RING_SIZE;
        this.available = Math.max(0, this.available - step);
      }
    }

    return true;
  }
}

try {
  registerProcessor('pcdeck-audio-player-worklet', PCDeckAudioPlayerProcessor);
} catch (e) {}
