/**
 * PCDeck Pro - Low-Latency Batched AudioWorklet Mic Processor
 * Batches 512 mono Float32 samples (~10.67ms @ 48kHz) into Int16 PCM
 * and transfers zero-copy off the main thread (~94 WS frames/sec instead of 375).
 */

class MicWorkletProcessor extends AudioWorkletProcessor {
  constructor() {
    super();
    this.isMuted = false;
    this.gain = 1.0;
    this.batchSize = 512;
    this.batchBuf = new Int16Array(this.batchSize);
    this.batchOffset = 0;

    this.port.onmessage = (event) => {
      const data = event.data;
      if (!data) return;
      if (typeof data.isMuted === 'boolean') {
        this.isMuted = data.isMuted;
        if (this.isMuted) {
          this.batchOffset = 0;
        }
      }
      if (typeof data.gain === 'number' && Number.isFinite(data.gain)) {
        this.gain = Math.max(0.0, Math.min(4.0, data.gain));
      }
    };
  }

  process(inputs) {
    const input = inputs[0];
    if (!input || !input[0] || this.isMuted) {
      return true;
    }

    const ch = input[0];
    for (let i = 0; i < ch.length; i++) {
      let s = ch[i] * this.gain;
      if (s > 1.0) s = 1.0;
      else if (s < -1.0) s = -1.0;
      this.batchBuf[this.batchOffset++] = s < 0 ? (s * 0x8000) : (s * 0x7FFF);
      if (this.batchOffset >= this.batchSize) {
        const out = this.batchBuf;
        this.batchBuf = new Int16Array(this.batchSize);
        this.batchOffset = 0;
        this.port.postMessage(out.buffer, [out.buffer]);
      }
    }
    return true;
  }
}

registerProcessor('mic-worklet-processor', MicWorkletProcessor);
