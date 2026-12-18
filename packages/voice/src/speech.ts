/**
 * Provider-neutral speech interfaces (ADR-019). Implementations live in the server (they run
 * local processes); everything here is pure.
 */
export interface SpeechToText {
  readonly id: string;
  /** Transcribe a WAV file's bytes. Audio is never persisted by VibeOS. */
  transcribe(wav: Uint8Array): Promise<string>;
}

export interface TextToSpeech {
  readonly id: string;
  /** Synthesize speech as a WAV file. */
  synthesize(text: string): Promise<Uint8Array>;
}

export interface WavInfo {
  channels: number;
  sampleRate: number;
  bitsPerSample: number;
  dataBytes: number;
  durationMs: number;
}

/** Parse a PCM RIFF/WAVE header; null if the bytes are not a PCM WAV file. */
export function parseWavHeader(bytes: Uint8Array): WavInfo | null {
  if (bytes.length < 44) return null;
  const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
  const tag = (o: number) => String.fromCharCode(...bytes.subarray(o, o + 4));
  if (tag(0) !== 'RIFF' || tag(8) !== 'WAVE') return null;
  let offset = 12;
  let fmt: Omit<WavInfo, 'dataBytes' | 'durationMs'> | null = null;
  while (offset + 8 <= bytes.length) {
    const id = tag(offset);
    const size = view.getUint32(offset + 4, true);
    if (id === 'fmt ') {
      const format = view.getUint16(offset + 8, true);
      // 1 = PCM, 0xFFFE = WAVE_FORMAT_EXTENSIBLE (used for >2 channels / >16 bits)
      if (format !== 1 && format !== 0xfffe) return null;
      fmt = {
        channels: view.getUint16(offset + 10, true),
        sampleRate: view.getUint32(offset + 12, true),
        bitsPerSample: view.getUint16(offset + 22, true),
      };
    } else if (id === 'data') {
      if (!fmt || fmt.channels === 0 || fmt.sampleRate === 0 || fmt.bitsPerSample === 0)
        return null;
      const dataBytes = Math.min(size, bytes.length - offset - 8);
      const bytesPerSecond = fmt.sampleRate * fmt.channels * (fmt.bitsPerSample / 8);
      return { ...fmt, dataBytes, durationMs: Math.round((dataBytes / bytesPerSecond) * 1000) };
    }
    offset += 8 + size + (size % 2);
  }
  return null;
}

/** Build a minimal 16-bit PCM WAV (used by tests and silence padding). */
export function pcmWav(samples: Int16Array, sampleRate: number, channels = 1): Uint8Array {
  const data = samples.byteLength;
  const out = new Uint8Array(44 + data);
  const v = new DataView(out.buffer);
  const put = (o: number, s: string) => {
    for (let i = 0; i < 4; i += 1) out[o + i] = s.charCodeAt(i);
  };
  put(0, 'RIFF');
  v.setUint32(4, 36 + data, true);
  put(8, 'WAVE');
  put(12, 'fmt ');
  v.setUint32(16, 16, true);
  v.setUint16(20, 1, true);
  v.setUint16(22, channels, true);
  v.setUint32(24, sampleRate, true);
  v.setUint32(28, sampleRate * channels * 2, true);
  v.setUint16(32, channels * 2, true);
  v.setUint16(34, 16, true);
  put(36, 'data');
  v.setUint32(40, data, true);
  out.set(new Uint8Array(samples.buffer, samples.byteOffset, data), 44);
  return out;
}
