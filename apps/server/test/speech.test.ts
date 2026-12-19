import { describe, expect, it } from 'vitest';
import { CommandStt, cleanTranscript } from '../src/speech.ts';

describe('cleanTranscript', () => {
  it('drops whisper non-speech labels, so noise reads as no speech', () => {
    for (const label of [
      ' (static)\n',
      '[BLANK_AUDIO]',
      ' (indistinct chatter)',
      '(speaking in foreign language)',
      ' *music* ',
    ])
      expect(cleanTranscript(label)).toBe('');
  });

  it('keeps the words around a label', () => {
    expect(cleanTranscript(' (static) Add a test\n for the parser. [BLANK_AUDIO]')).toBe(
      'Add a test for the parser.',
    );
  });
});

describe('CommandStt', () => {
  it('returns the cleaned transcript of the command', async () => {
    const stt = new CommandStt('whisper -f {wav}', async () => ({ stdout: ' (static)\n' }));
    expect(await stt.transcribe(new Uint8Array(44))).toBe('');
  });
});
