// Microphone → mono PCM16 at 24 kHz.
// Conversion matches the xAI cookbook voice-agent web client
// (float sample clamped to [-1, 1], negative → * 0x8000, positive → * 0x7fff).
// The cookbook captures at the AudioContext native rate. /ws/voice is fixed
// at 24 kHz, so this worklet resamples before posting each block.

class PCMWorklet extends AudioWorkletProcessor {
  process(inputs) {
    const channels = inputs[0];
    if (!channels || !channels[0] || channels[0].length === 0) {
      return true;
    }
    const input = channels[0];
    const ratio = sampleRate / 24000;
    const count = Math.max(0, Math.floor(input.length / ratio));
    if (count === 0) {
      return true;
    }
    const pcm = new Int16Array(count);
    for (let i = 0; i < count; i++) {
      const pos = i * ratio;
      const left = Math.floor(pos);
      const right = Math.min(left + 1, input.length - 1);
      const mix = input[left] * (1 - (pos - left)) + input[right] * (pos - left);
      const sample = Math.max(-1, Math.min(1, mix));
      pcm[i] = sample < 0 ? sample * 0x8000 : sample * 0x7fff;
    }
    this.port.postMessage(pcm.buffer, [pcm.buffer]);
    return true;
  }
}

registerProcessor("pcm-worklet", PCMWorklet);
